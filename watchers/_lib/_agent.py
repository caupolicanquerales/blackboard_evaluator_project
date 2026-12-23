"""_lib agent: the base loop every role script inherits - wake, claim, session,
gate, done/refused/parked - and the status/CLI surface. It references no role and
no order: the same class would run any watcher, because sequencing lives on the
board."""
import signal
import time
from contextlib import contextmanager
from pathlib import Path

from ._backend import BACKENDS, ENV_DEFAULT_BACKEND
from ._board import ROOT, ensure_dirs, family_paths, locks_dir, parks_dir
from ._locks import _lock_record, claim, heartbeat, release
from ._park import park, park_state
import launch  # noqa: E402  (backends/ is on the path once ._board has run)
import agent_runners  # noqa: E402
from launch import CopilotArgs as _CopilotArgs  # noqa: E402
from ._records import (attempts_bump, attempts_clear_inflight, attempts_mark_inflight,
                       attempts_reset, ledger, log, repeated_refusal)

MAX_CRASHES = 3


# ---------------------------------------------------------------------- agent

class Agent:
    """The base loop every role script inherits: wake -> claim -> session ->
    gate -> done|retry|park. Subclasses define the obligation and NOTHING here
    references a role or an order: the same class would run any watcher,
    because sequencing was never in the code - it lives in the board."""
    role = "agent"
    seed = None               # optional --seed run fact (seed-reading watchers)
    target_agent = None          # the profile id (settings.*_AGENT) the backend resolves
    timeout = 900
    max_attempts = 3
    backend = None               # "github" | "opencode"; None = SWARM_BACKEND env,
                                 # else the value each watcher file declares
    auto_approve = True

    # --- obligation interface, implemented by each agent script -------------
    # ONE predicate: a role defines `keys()` and `obligation(key)`, and the loop derives
    #   wake()  = the keys whose obligation is not None
    #   gate(k) = obligation(k)
    # so what wakes a role and what lets it finish can never disagree (the strategy gap loop,
    # the planner's half-emitted batch). A role with a bespoke obligation may still override
    # wake()/gate() directly.
    def keys(self):
        return []

    def obligation(self, key):
        raise NotImplementedError   # None when nothing is owed, else the refusal text

    def wake(self):
        return [k for k in self.keys() if self.obligation(k) is not None]

    def facts(self, key):
        return {}

    def brief(self, key):
        raise NotImplementedError   # returns the session message (str)

    def gate(self, key):
        return self.obligation(key)  # returns None when the board is lawful

    @property
    def max_calls(self):
        """Session tool-call budget (the hard kill): the ONE registry number for this role's
        agent id. A role that must differ assigns `max_calls = N` on its class, which
        shadows this default."""
        import settings
        return settings.call_budget(self.target_agent)

    def blockers(self, key):
        """The verdicts that make a retry useless right now, as STRINGS.

        Optional hook, and deliberately not consulted by `wake()`: every role already
        decides its own readiness. It exists for the PARK clause - a role that parks while
        a named upstream defect is still standing is parked ON THAT DEFECT, and `_lib`
        keeps it parked until the defect's own verdict changes instead of until some
        unrelated byte of its inputs moves (see park_state). Returning the verdict TEXT is
        the point: text survives the churn that a fact hash cannot see, and it is the same
        string the operator reads. Empty (the default) means "no blocker is recorded", and
        the historical byte rule applies untouched."""
        return ()

    def route(self, reason):
        """Who can fix a refusal, as a pointer string ('' = unknowable).

        Same law as every other refusal here: name the WATCHER to run, never a scheduler.
        The default is silent; a role whose inputs are board artifacts overrides it with the
        derived producer (witness/spec_contracts.waiting_on), so the ledger line says what
        the transcript already knew."""
        return ""

    def finish(self, key, ok, reason):
        """Optional hook (printing, follow-ups)."""

    # --- mechanics -----------------------------------------------------------
    def prepare(self):
        family_paths.install()
        ensure_dirs()

    def run_once(self, verbose=True):
        self.prepare()
        outcomes = []
        try:
            keys = self.wake()
        except Exception as exc:     # a wake bug must not kill the watch loop
            print(f"[{self.role}] wake-error: {exc}")
            return outcomes
        for key in keys:
            cur = self.facts(key)
            if park_state(self.role, key, cur, [str(a) for a in (self.blockers(key) or ())]) == "parked":
                outcomes.append((key, "parked"))
                continue
            lock = claim(self.role, key, ttl=self.timeout + 180)
            if lock is None:
                outcomes.append((key, "busy-elsewhere"))
                # A lock wait is NOT silence. Every other waiting state in this engine
                # announces itself (the planner's blockers, the container's generator
                # line) - the generic skip here was the one that stayed mute, so a
                # watcher waiting on a dead holder's ttl was indistinguishable from a
                # watcher with nothing to do, or a hung one (2026-12-04: thirteen silent
                # minutes read as a broken mapping watcher). Printed ONCE per reason
                # (the age changes every tick; the reason does not), cleared ONCE on
                # takeover - the container's idiom at the seam every role can meet.
                reason = f"{self.role}.{key}: lock held elsewhere"
                if reason != getattr(self, "_last_wait_note", None):
                    self._last_wait_note = reason
                    rec = _lock_record(locks_dir() / f"{self.role}.{key}.lock")
                    age = (f" (age {int(rec[2])}s / ttl {self.timeout + 180}s)"
                           if rec else "")
                    print(f"[{self.role}] waiting (nothing billed) - {reason}{age}; "
                          "a dead holder's lock is stolen once its own ttl passes")
                continue
            if getattr(self, "_last_wait_note", None):
                self._last_wait_note = None
                print(f"[{self.role}] wait cleared - claim taken for {key}")
            planned, crashes = attempts_mark_inflight(self.role, key)
            if crashes >= MAX_CRASHES:
                reason = (f"stale-lock-crashes: {crashes} earlier sessions died before "
                          "recording an outcome")
                park(self.role, key, self.facts(key), reason,
                     [str(a) for a in (self.blockers(key) or ())], self.max_attempts)
                release(lock)
                ledger("parked", role=self.role, key=key, attempt=planned, note=reason)
                outcomes.append((key, "parked"))
                continue
            attempt = planned + 1
            ledger("claim", role=self.role, key=key, attempt=attempt)
            try:
                message = self.brief(key)
            except Exception as exc:
                attempt = attempts_bump(self.role, key)
                release(lock)
                ledger("refused", role=self.role, key=key, attempt=attempt,
                       note=f"brief: {exc}")
                # same law as the lock wait: a skip that repeats every tick is a
                # STATE, and a state with no line is indistinguishable from a
                # healthy silence (the exception TEXT is stable, so the reason key
                # dedups the wall while still announcing the first occurrence)
                note = f"{self.role}.{key}: brief-error: {exc}"
                if note != getattr(self, "_last_wait_note", None):
                    self._last_wait_note = note
                    print(f"[{self.role}] waiting (nothing billed) - {note}")
                if attempt >= self.max_attempts:
                    park(self.role, key, self.facts(key), f"brief-error: {exc}",
                         [str(a) for a in (self.blockers(key) or ())], self.max_attempts)
                    ledger("parked", role=self.role, key=key, attempt=attempt,
                           note=f"brief-error: {exc}")
                    outcomes.append((key, "parked"))
                else:
                    outcomes.append((key, f"brief-error: {exc}"))
                continue
            with self._holding(key, lock, attempt), heartbeat(lock):
                ok, note = self._session(message, key)
                gate_reason = self.gate(key) if ok else note
            if ok and gate_reason is None:
                attempts_reset(self.role, key)
                release(lock)
                ledger("done", role=self.role, key=key, attempt=attempt)
                if verbose:
                    log(f"[{self.role}] {key}: DONE (attempt {attempt})")
                self.finish(key, True, None)
                outcomes.append((key, "done"))
                continue
            attempt = attempts_bump(self.role, key)
            reason = str(gate_reason or note or "refused")
            # Both the verdicts and the owner are read AFTER the session, not at wake(): the
            # session itself may have moved the board, and a park that records yesterday's
            # blocker would lift for the wrong reason. The same holds for the facts: a park
            # keyed to the PRE-session facts self-unparks the moment the session's own writes
            # move them (park() enforces the 1,800-char cap; only the terminal print is cut).
            await_ = [str(a) for a in (self.blockers(key) or ())]
            facts_after = self.facts(key)
            tail = self.route(reason)
            if tail and tail not in reason:
                reason = f"{reason} [{tail}]"
            # The ledger must say WHY a retry cannot help, not just what the session failed to
            # write: a note that reports only the symptom sends the operator to the wrong file
            # (2026-12-03: "wrote no draft file" for four planner events while the cause was one
            # missing key in a different role's artifact).
            if await_ and not any(a[:40] in reason for a in await_):
                reason = f"{reason} [blocked until: {await_[0][:220]}]"
            if attempt >= self.max_attempts or (
                    repeated_refusal(self.role, key, reason) and attempt >= 2):
                if not await_:
                    await_ = [reason[:220]]
                park(self.role, key, facts_after, reason, await_, self.max_attempts)
                release(lock)
                ledger("parked", role=self.role, key=key, attempt=attempt, note=reason)
                if verbose:
                    log(f"[{self.role}] {key}: PARKED after {attempt} attempts - {reason[:160]}")
                self.finish(key, False, reason)
                outcomes.append((key, "parked"))
            else:
                release(lock)
                ledger("refused", role=self.role, key=key, attempt=attempt, note=reason)
                if verbose:
                    log(f"[{self.role}] {key}: refused ({attempt}/{self.max_attempts}) - {reason[:160]}")
                self.finish(key, False, reason)
                outcomes.append((key, "refused"))
        return outcomes

    @contextmanager
    def _holding(self, key, lock, attempt):
        """Say why a held session ended without an outcome. A stop signal is the operator's
        choice and costs no crash strike; an exception stays a crash and is named. SIGKILL
        and a power loss leave no line and still count."""
        def stopped(signum):
            attempts_clear_inflight(self.role, key)
            release(lock)
            ledger("interrupted", role=self.role, key=key, attempt=attempt,
                   note=signal.Signals(signum).name)

        unregister = agent_runners.on_death(stopped)
        try:
            yield
        except BaseException as exc:
            ledger("crashed", role=self.role, key=key, attempt=attempt, note=repr(exc)[:400])
            raise
        finally:
            unregister()

    def _session(self, message, key=None):
        """Launch ONE headless session for self.target_agent on the resolved backend.

        Both backends return a plain (ok, note): the copilot stream's tool-call
        count was the source of a silent-crash bug (a 3-tuple unpacked as 2), so
        the seam normalizes; call budgets stay enforced INSIDE the backend via
        hard_calls (copilot) and the watchdog timeout (both). The profile is
        preflighted here (profile_source), and the launch is recorded with the
        exact profile file the CLI is started with."""
        family_paths.install()
        if not self.target_agent:
            return (False, "watcher: target_agent not set")
        label, path = self.profile_source()
        if label is None:
            return (False, path)  # path slot carries the refusal reason
        backend = self.resolved_backend()
        ledger("launch", role=self.role, key=key, backend=backend, agent=self.target_agent,
               profile=str(Path(path).relative_to(ROOT)))
        rel = Path(path).relative_to(ROOT)

        def announce(command, ceiling, budget):
            if backend == "opencode":
                print(f"[watch] opencode run --agent {self.target_agent} ({rel})")
                return
            # The model is READ BACK FROM THE ARGV that will actually run - _lib holds no role
            # knowledge (G2), so it must not recompute it, and a printed flag that disagrees
            # with the launched one would be the worst kind of log.
            shown = (command[command.index("--model") + 1] if "--model" in command
                     else "CLI default")
            print(f"[watch] copilot -s --agent \"{label}\" --model {shown} ({rel})")

        # argv, kill ceiling (the BACKEND's policy, never a second stricter rule here) and
        # overshoot logging are launch.launch's: the drain and the watcher share one path
        return launch.launch(self.target_agent, message, backend, self.timeout,
                             profile={"file": path, "name": label}, copilot_args=_CopilotArgs(),
                             auto_approve=self.auto_approve, budget=self.max_calls,
                             cwd=str(ROOT), announce=announce)

    def resolved_backend(self):
        """Precedence: --backend instance override > SWARM_BACKEND env > the backend
        the watcher FILE declares > github. The declaration in the file is the
        indication; env/flag are the operator's override, never a guess."""
        override = self.__dict__.get("backend")
        return override or ENV_DEFAULT_BACKEND or self.__class__.backend or "github"

    def profile_source(self):
        """(label, path) for the resolved backend, or (None, refusal reason).

        THE indication rule: an agent id is launched through ONE file, and which
        file depends on the backend. Checked before any session starts - a missing
        profile must refuse the attempt with the exact path it tried, never let
        the CLI fail anonymously after billing."""
        profile, reason = launch.resolve_profile(self.target_agent, self.resolved_backend())
        if profile is None:
            return (None, reason)
        return (profile["name"], profile["file"])

    def launch_profile(self):
        """Status surface: backend, launch name, and the profile file itself."""
        label, path = self.profile_source()
        if label is None:
            return f"{self.resolved_backend()}:MISSING ({path})"
        return f"{self.resolved_backend()}:{label} ({Path(path).relative_to(ROOT)})"

    def status_line(self):
        """Operator surface: what this watcher launches, what it holds, whether
        its obligation is currently empty (SILENCE) or pending (wake list)."""
        ensure_dirs()
        parks = [p.name.split(".", 2)[1] for p in parks_dir().glob(f"{self.role}.*.json")]
        locks = list(locks_dir().glob(f"{self.role}.*.lock"))
        try:
            waking = self.wake() or ["SILENCE"]
        except Exception as exc:
            waking = [f"wake-error: {exc}"]
        return (f"[{self.role}] launches {self.launch_profile()}  working: {len(locks)}  "
                f"parked: {parks or '-'}  wake: {waking}")


    def watch(self, interval=10.0, max_ticks=0):
        """The stigmergy heartbeat: events are hints, the claim is the decision,
        so a plain poll loop is complete and crash-safe - no filesystem-notification
        dependency, and a watcher restarted from zero finds its work by looking."""
        ticks = 0
        while True:
            self.run_once()
            ticks += 1
            if max_ticks and ticks >= max_ticks:
                return ticks
            time.sleep(interval)

    def announce(self):
        """Run identity at the launch surface: echoed, ledgered, and left where an
        operator's default view of blackboard/ will find it."""
        import board_paths
        import workspace
        board, root = board_paths.board_root(), workspace.get_project_root()
        print(f"[{self.role}] board={board}  project-root={root}  backend={self.resolved_backend()}")
        ensure_dirs()
        ledger("launch", role=self.role, board=str(board), project_root=str(root))
        default = ROOT / "blackboard"
        if Path(board).resolve() != default.resolve() and default.is_dir():
            try:
                (default / "ACTIVE-BOARD.txt").write_text(
                    f"the live board for this run is {board}\n", encoding="utf-8")
            except OSError:
                pass
        foreign = workspace.foreign_trees()
        if foreign:
            print(f"[{self.role}] {len(foreign)} projects/ tree(s) not owned by this board "
                  "(see: watchers/board.py retire-foreign)")

    def main(self, argv=None):
        import argparse
        pr = argparse.ArgumentParser(prog=f"watchers/{self.role}",
                                     description=f"swarm watcher for agent {self.target_agent}")
        pr.add_argument("--once", action="store_true", help="one wake/claim/run sweep")
        pr.add_argument("--watch", action="store_true", help="poll forever")
        pr.add_argument("--interval", type=float, default=10.0)
        pr.add_argument("--ticks", type=int, default=0, help="with --watch: stop after N ticks")
        pr.add_argument("--status", action="store_true",
                        help="print backend, profile file, locks, parks, wake (exit 1 if parked)")
        pr.add_argument("--seed", metavar="FILE", default=None,
                        help="run fact for seed-reading watchers (absolute or repo-relative)")
        pr.add_argument("--backend", choices=BACKENDS, default=None,
                        help="which profile tree starts the agent: github -> "
                             ".github/agents/<id>.agent.md, opencode -> "
                             ".opencode/agents/<id>.md (default: SWARM_BACKEND env, "
                             "then this watcher's declared backend)")
        args = pr.parse_args(argv)
        if args.backend:
            self.backend = args.backend          # instance override: wins by design
        if getattr(args, "seed", None):
            self.seed = args.seed
        if args.status:
            print(self.status_line())
            return 1 if any(parks_dir().glob(f"{self.role}.*.json")) else 0
        if args.watch:
            self.announce()
            self.watch(interval=args.interval, max_ticks=args.ticks)
            return 0
        self.announce()
        outcomes = self.run_once()
        return 1 if any(o[1] == "parked" for o in outcomes) else 0
