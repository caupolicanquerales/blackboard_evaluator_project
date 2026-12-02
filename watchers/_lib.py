"""_lib - the physical layer of the blackboard swarm: locks, parks, sessions,
ledger. This file knows no workflow: it does not know what any role does, in
what order they run, or that any order exists. Each agent script states its OWN
obligation - wake(board predicate), brief(session), gate(artifact law) - and
this module only executes that loop without races, without duplicates and
without a supervisor.

Stigmergy law of this design:
  - the ARTIFACT is the record: a role is "done" when its gate passes on the
    board, not when some dispatcher marked a status; there is no work queue,
    because an obligation with unmet wake conditions simply never fires;
  - a lock is an O_EXCL file: two live instances of the SAME agent race for one
    work key, exactly one creates the lock, the other skips this tick;
  - attempts are data: attempts/<role>.<key>.json counts runs; at the ceiling
    the key parks in parked/<role>.<key>.json WITH the input facts captured -
    the park auto-opens when those bytes move (a re-plan heals; a retry storm
    does not);
  - every transition appends one JSON line to ledger/swarm.jsonl: without a
    supervisor this file IS the observability, and `status` is just its tail.
"""
import json
import os
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLACKBOARD = Path(os.environ.get("SWARM_BOARD_DIR", str(ROOT / "blackboard")))

# Which CLI starts a session decides WHICH profile tree the agent id resolves in:
#   github   -> .github/agents/<agent-id>.agent.md  (copilot CLI, --agent "<frontmatter name>")
#   opencode -> .opencode/agents/<agent-id>.md      (opencode CLI, --agent <file stem>)
# Resolution order: --backend flag > SWARM_BACKEND env > the watcher's own declared
# `backend` attribute. Nothing guesses silently: the watcher preflights the profile
# FILE before the first billed call and writes a "launch" line to the ledger naming
# the exact profile it is starting.
BACKENDS = ("github", "opencode")
PROFILE_TREES = {"github": ROOT / ".github" / "agents",
                 "opencode": ROOT / ".opencode" / "agents"}
PROFILE_SUFFIX = {"github": ".agent.md", "opencode": ".md"}
ENV_DEFAULT_BACKEND = os.environ.get("SWARM_BACKEND")
LOCKS = BLACKBOARD / "locks"
PARKS = BLACKBOARD / "parked"
ATTEMPTS = BLACKBOARD / "swarm-attempts"
LEDGER = BLACKBOARD / "ledger"

BOARD_DIRS = (LOCKS, PARKS, ATTEMPTS, LEDGER)


def ensure_dirs():
    for d in BOARD_DIRS:
        d.mkdir(parents=True, exist_ok=True)


def _law_paths():
    """Import the orchestrator tree as the LAW LIBRARY it is: prompts (carriers),
    ddd (gates), task_queue (emit), workspace, the backend session runner. None
    of these schedules anything by themselves; importing them runs no driving
    code. This seam is what 'the agents invoke the functions directly' means."""
    base = str(ROOT / "witness")
    for rel in ("", "orchestration", "task_contract", "task_creation", "backends"):
        p = str(os.path.join(base, rel)) if rel else base
        if p not in sys.path:
            sys.path.insert(0, p)


# the bootstrap is path-only: importing agents._lib makes the law library
# importable at once, so every agent's wake() can state its obligation in law
# terms without repeating a bootstrapping dance first
_law_paths()


def _frontmatter_name(path):
    """The copilot --agent label lives in the profile's YAML frontmatter `name:`.
    Read here, locally: the indication check must not depend on the law tree's
    module state (settings.ROOT relocations must never hide a real profile)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    for line in text[3:end].splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "name":
            name = value.strip().strip('"').strip("'")
            return name or None
    return None


def sha256(path):
    p = Path(path)
    if not p.is_file():
        return "missing"
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def facts_of(paths):
    return {str(p): sha256(p) for p in paths}


def ledger(event, role=None, key=None, **fields):
    ensure_dirs()
    line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event,
            "role": role, "key": str(key) if key is not None else None}
    line.update({k: v for k, v in fields.items() if v is not None})
    with open(LEDGER / "swarm.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ primitives

def claim(role, key, ttl):
    """Atomic mutual exclusion: O_EXCL create wins; a stale lock (its holder is
    dead past ttl) is stolen; anything else means someone is working."""
    ensure_dirs()
    lock = LOCKS / f"{role}.{key}.lock"
    for attempt in (0, 1):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                age = time.time() - lock.stat().st_mtime
            except FileNotFoundError:
                continue  # released between stat calls: retry immediately
            if age > ttl and attempt == 0:
                try:
                    lock.unlink()
                except FileNotFoundError:
                    pass
                continue
            return None
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"pid": os.getpid(), "at": time.time(), "ttl": ttl}))
        return lock
    return None


def release(lock):
    try:
        Path(lock).unlink()
    except (OSError, TypeError):
        pass


def attempts_bump(role, key):
    ensure_dirs()
    path = ATTEMPTS / f"{role}.{key}.json"
    data = {"attempts": 0}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {"attempts": 0}
    data["attempts"] = int(data.get("attempts", 0)) + 1
    data["last"] = time.time()
    path.write_text(json.dumps(data), encoding="utf-8")
    return data["attempts"]


def attempts_reset(role, key):
    try:
        (ATTEMPTS / f"{role}.{key}.json").unlink()
    except FileNotFoundError:
        pass


def park(role, key, facts, reason):
    ensure_dirs()
    (PARKS / f"{role}.{key}.json").write_text(
        json.dumps({"parked_at": time.time(), "facts": facts,
                    "reason": str(reason)[:600]}, indent=1), encoding="utf-8")


def park_state(role, key, current_facts):
    """None when no park; 'parked' while the inputs are the SAME bytes that
    caused it (retrying them would loop); auto-UNPARK when they moved (the
    re-plan that changed the fact is exactly the fix a park waits for)."""
    path = PARKS / f"{role}.{key}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "parked"
    if data.get("facts") != current_facts:
        path.unlink(missing_ok=True)
        attempts_reset(role, key)
        ledger("unparked", role=role, key=key, note="input facts moved")
        return None
    return "parked"


# ---------------------------------------------------------------------- agent

class Agent:
    """The base loop every role script inherits: wake -> claim -> session ->
    gate -> done|retry|park. Subclasses define the obligation and NOTHING here
    references a role or an order: the same class would run any watcher,
    because sequencing was never in the code - it lives in the board."""
    role = "agent"
    seed = None               # optional --seed run fact (seed-reading watchers)
    target_agent = None          # the profile id (settings.*_AGENT) the backend resolves
    max_calls = 10               # session tool-call budget (hard kill)
    timeout = 900
    max_attempts = 3
    backend = None               # "github" | "opencode"; None = SWARM_BACKEND env,
                                 # else the value each watcher file declares
    auto_approve = True

    # --- obligation interface, implemented by each agent script -------------
    def wake(self):
        raise NotImplementedError

    def facts(self, key):
        return {}

    def brief(self, key):
        raise NotImplementedError   # returns the session message (str)

    def gate(self, key):
        raise NotImplementedError   # returns None when the board is lawful

    def finish(self, key, ok, reason):
        """Optional hook (printing, follow-ups)."""

    # --- mechanics -----------------------------------------------------------
    def prepare(self):
        _law_paths()
        ensure_dirs()

    def run_once(self, verbose=True):
        import copilot_backend
        self.prepare()
        outcomes = []
        for key in self.wake():
            cur = self.facts(key)
            if park_state(self.role, key, cur) == "parked":
                outcomes.append((key, "parked"))
                continue
            lock = claim(self.role, key, ttl=self.timeout + 180)
            if lock is None:
                outcomes.append((key, "busy-elsewhere"))
                continue
            attempt = attempts_bump(self.role, key)
            ledger("claim", role=self.role, key=key, attempt=attempt)
            try:
                message = self.brief(key)
            except Exception as exc:
                release(lock)
                ledger("refused", role=self.role, key=key, note=f"brief: {exc}")
                outcomes.append((key, f"brief-error: {exc}"))
                continue
            ok, note = self._session(message, key)
            gate_reason = self.gate(key) if ok else (ok, note)[1]
            if ok and gate_reason is None:
                attempts_reset(self.role, key)
                release(lock)
                ledger("done", role=self.role, key=key, attempt=attempt)
                if verbose:
                    print(f"[{self.role}] {key}: DONE (attempt {attempt})")
                self.finish(key, True, None)
                outcomes.append((key, "done"))
                continue
            reason = str(gate_reason or note or "refused")[:600]
            if attempt >= self.max_attempts:
                park(self.role, key, cur, reason)
                release(lock)
                ledger("parked", role=self.role, key=key, attempt=attempt, note=reason)
                if verbose:
                    print(f"[{self.role}] {key}: PARKED after {attempt} attempts - {reason[:160]}")
                self.finish(key, False, reason)
                outcomes.append((key, "parked"))
            else:
                release(lock)
                ledger("refused", role=self.role, key=key, attempt=attempt, note=reason)
                if verbose:
                    print(f"[{self.role}] {key}: refused ({attempt}/{self.max_attempts}) - {reason[:160]}")
                self.finish(key, False, reason)
                outcomes.append((key, "refused"))
        return outcomes

    def _session(self, message, key=None):
        """Launch ONE headless session for self.target_agent on the resolved backend.

        Both backends return a plain (ok, note): the copilot stream's tool-call
        count was the source of a silent-crash bug (a 3-tuple unpacked as 2), so
        the seam normalizes; call budgets stay enforced INSIDE the backend via
        hard_calls (copilot) and the watchdog timeout (both). The profile is
        preflighted here (profile_source), and the launch is recorded with the
        exact profile file the CLI is started with."""
        _law_paths()
        if not self.target_agent:
            return (False, "watcher: target_agent not set")
        label, path = self.profile_source()
        if label is None:
            return (False, path)  # path slot carries the refusal reason
        backend = self.resolved_backend()
        ledger("launch", role=self.role, key=key, backend=backend, agent=self.target_agent,
               profile=str(Path(path).relative_to(ROOT)))
        if backend == "opencode":
            import agent_runners, opencode_backend
            command = opencode_backend.build_command(self.target_agent, message,
                                                     self.auto_approve)
            print(f"[watch] opencode run --agent {self.target_agent} "
                  f"(.opencode/agents/{self.target_agent}.md)")
            ok, note = agent_runners.run_agent(command, self.timeout, str(ROOT))
            return (ok, note)
        import copilot_backend
        args = _CopilotArgs(profile_bin=None, allow_tool=copilot_backend.DEFAULT_ALLOW_TOOL)
        command = copilot_backend.build_copilot_command(args, {"name": label, "file": path},
                                                        message)
        print(f"[watch] copilot -s --agent \"{label}\" "
              f"({Path(path).relative_to(ROOT)})")
        result = copilot_backend.run_agent(command, self.timeout, str(ROOT),
                                           hard_calls=self.max_calls or None)
        return (result[0], result[1])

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
        backend = self.resolved_backend()
        if backend not in BACKENDS:
            return (None, f"unknown backend {backend!r} (have {list(BACKENDS)})")
        expected = PROFILE_TREES[backend] / (str(self.target_agent) + PROFILE_SUFFIX[backend])
        if not expected.is_file():
            return (None, f"backend {backend}: no profile at {expected}")
        if backend == "github":
            name = _frontmatter_name(expected)
            if not name:
                return (None, f"backend github: {expected} has no frontmatter name")
            return (name, expected)
        return (str(self.target_agent), expected)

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
        parks = [p.name.split(".", 2)[1] for p in PARKS.glob(f"{self.role}.*.json")]
        locks = list(LOCKS.glob(f"{self.role}.*.lock"))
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
            return 1 if PARKS.glob and any(PARKS.glob(f"{self.role}.*.json")) else 0
        if args.watch:
            self.watch(interval=args.interval, max_ticks=args.ticks)
            return 0
        outcomes = self.run_once()
        return 1 if any(o[1] == "parked" for o in outcomes) else 0


class _CopilotArgs:
    """copilot_backend.build_copilot_command reads .copilot_bin/.allow_tool only."""
    def __init__(self, profile_bin=None, allow_tool=None):
        import copilot_backend
        self.copilot_bin = profile_bin or copilot_backend.DEFAULT_COPILOT_BIN
        self.allow_tool = allow_tool or copilot_backend.DEFAULT_ALLOW_TOOL
