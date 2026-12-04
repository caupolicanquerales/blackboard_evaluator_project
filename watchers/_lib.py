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
import fcntl
import json
import os
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Which CLI starts a session decides WHICH profile tree the agent id resolves in:
#   github   -> .github/agents/<agent-id>.agent.md  (copilot CLI, --agent "<frontmatter name>")
#   opencode -> .opencode/agents/<agent-id>.md      (opencode CLI, --agent <file stem>)
# Resolution order: --backend flag > SWARM_BACKEND env > the watcher's own declared
# `backend` attribute. Nothing guesses silently: the watcher preflights the profile
# FILE before the first billed call and writes a "launch" line to the ledger naming
# the exact profile it is starting.
#
# These three ARE import-time: the profile trees are the repository's layout (code, not
# per-run state) and the backend default is a launch decision the watcher resolves once,
# before any child session exists. Board paths are per-run state and are read at access
# time - see board_root().
BACKENDS = ("github", "opencode")
PROFILE_TREES = {"github": ROOT / ".github" / "agents",
                 "opencode": ROOT / ".opencode" / "agents"}
PROFILE_SUFFIX = {"github": ".agent.md", "opencode": ".md"}
ENV_DEFAULT_BACKEND = os.environ.get("SWARM_BACKEND")


def set_board(path=None):
    """Point EVERY board path at PATH for this process; None returns to the environment.
    Returns the previous value so a caller can restore exactly what it found.

    The redirect WRITES `SWARM_BOARD_DIR` rather than keeping a private second variable, and
    that is the whole point: a hidden override would OUTRANK the environment, so a suite that
    redirected by env (as the watcher tree has always done) would be silently re-pointed by
    whoever set the override last - reproduced 2026-12-03 when a combined shuffle run failed
    `test_swarm_watchers` while the same module passed alone. One variable, read at access
    time, inherited by every child session: the parent and the child cannot disagree because
    there is nothing for them to disagree about.

    `_lib.PARKS = ...` is NOT a redirect: the paths resolve at access time, and an ASSIGNMENT
    installs a real module attribute that outranks the accessor forever, pinning the process
    to one board. That is how the gauntlet wrote
    `parked/agent-security-architect.ai-chat-agent.json` into the LIVE board (caught by the
    runner's own mutation guard) - and a park left in the real board is not cosmetic: the next
    watcher for that role and key reads it and stays silent."""
    prev = os.environ.get("SWARM_BOARD_DIR")
    if path:
        os.environ["SWARM_BOARD_DIR"] = str(path)
    else:
        os.environ.pop("SWARM_BOARD_DIR", None)
    return prev


def snapshot_board():
    """The board redirect in force, as one token for restore_board()."""
    return (None, os.environ.get("SWARM_BOARD_DIR"))


def restore_board(token):
    """Undo a snapshot_board(). Passing None means 'no board but the environment default'."""
    _override, env = token or (None, None)
    if env is None:
        os.environ.pop("SWARM_BOARD_DIR", None)
    else:
        os.environ["SWARM_BOARD_DIR"] = env


def board_root():
    """The board this process writes to, resolved AT ACCESS TIME.

    These paths used to be module constants computed once at import, from the environment as
    it stood then. That broke two ways (2026-12-03, order-dependent gauntlet failure):
      * several test modules in ONE process each set `SWARM_BOARD_DIR` before importing
        `_lib`, but only the first import ran - so the later module silently drove its
        assertions against ANOTHER module's temp board, and a lock file it waited for never
        existed (`No such file or directory: .../swarm-attempts/twin.job.json`);
      * an operator who exported the board after launching a watcher got the repo board.

    The repo's own law already answers this - `settings.model_for` is "read at call time: an
    operator, a bench run or a test sets the environment and every later session follows
    without a reload". The board is state, and state is read when it is used. An EMPTY value
    counts as unset: `SWARM_BOARD_DIR=""` used to resolve to the current directory, which is
    a board nobody intended."""
    return Path(os.environ.get("SWARM_BOARD_DIR") or str(ROOT / "blackboard"))


def locks_dir():
    return board_root() / "locks"


def parks_dir():
    return board_root() / "parked"


def attempts_dir():
    return board_root() / "swarm-attempts"


def ledger_dir():
    return board_root() / "ledger"


def board_dirs():
    return (locks_dir(), parks_dir(), attempts_dir(), ledger_dir())


# Back-compat for every `_lib.PARKS`-style consumer (10 call sites in this repo, and none of
# them from-imports, which is what makes this safe): the attribute still exists, but it is
# computed on access instead of frozen at import.
_PATH_ATTRS = {"BLACKBOARD": board_root, "LOCKS": locks_dir, "PARKS": parks_dir,
               "ATTEMPTS": attempts_dir, "LEDGER": ledger_dir, "BOARD_DIRS": board_dirs}


def __getattr__(name):
    resolve = _PATH_ATTRS.get(name)
    if resolve is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return resolve()


def ensure_dirs():
    for d in board_dirs():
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


def sha256_text(text):
    """The same digest over bytes that are not a file (queue state, records):
    facts() must be able to hash derived inputs, not only on-disk artifacts."""
    import hashlib
    return "sha256:" + hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def facts_of(paths):
    return {str(p): sha256(p) for p in paths}


def ledger(event, role=None, key=None, **fields):
    """One JSON line per transition. The append is serialized under a LOCK_EX
    flock: concurrent watchers that finish the same instant still land whole
    lines, never interleaved halves of two records."""
    ensure_dirs()
    line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event,
            "role": role, "key": str(key) if key is not None else None}
    line.update({k: v for k, v in fields.items() if v is not None})
    record = json.dumps(line, ensure_ascii=False) + "\n"
    with open(ledger_dir() / "swarm.jsonl", "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            fh.write(record)
            fh.flush()
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


# ------------------------------------------------------------------ primitives

def _lock_record(path):
    """(token, pid, age_seconds) of a lock file, or None when the file is gone.
    Unreadable or marker-less (legacy) bytes yield an empty token: still one
    observable generation - what a stealer unlinks must be the bytes it saw."""
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return None
    data = {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded
    except (OSError, ValueError):
        pass
    return (str(data.get("token") or ""), data.get("pid"), age)


def _takeover(marker, ttl):
    """Win the sole right to steal ONE lock generation: an O_EXCL marker keyed to
    that generation's token. A marker left behind by a stealer that died mid
    takeover is itself stealable once older than ttl, so a crash never wedges a key."""
    for attempt in (0, 1):
        try:
            os.close(os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            if attempt:
                return False
            try:
                if time.time() - marker.stat().st_mtime <= ttl:
                    return False
                marker.unlink()
            except OSError:
                return False
    return False


def claim(role, key, ttl):
    """Atomic mutual exclusion: O_EXCL create wins; anything else means someone is
    working. A stale lock (older than ttl) is stolen only by the ONE process that
    wins the takeover marker for the exact token it observed, and only while the
    file still carries that token: the old unlink-then-create sequence let two
    watchers that woke on the same stale lock delete EACH OTHER's fresh claim and
    both believe they hold it. The token makes generations distinguishable; the
    marker serializes stealers of one generation; the post-marker re-read refuses
    to delete bytes the stealer never observed."""
    ensure_dirs()
    lock = locks_dir() / f"{role}.{key}.lock"
    token = uuid.uuid4().hex
    for attempt in (0, 1):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if attempt:
                return None
            rec = _lock_record(lock)
            if rec is None:
                continue  # released between the open and the record read: retry now
            if rec[2] <= ttl:
                return None
            observed = rec[0]
            marker = locks_dir() / f"{role}.{key}.{observed or 'unreadable'}.takeover"
            if not _takeover(marker, ttl):
                return None  # a rival owns this takeover: skip this tick
            try:
                fresh = _lock_record(lock)
                # unlink ONLY the generation that was observed dead; if a takeover
                # landed between the observation and the marker, these bytes are not
                # ours to remove (fresh None: the file is already gone - nothing to do)
                if fresh is None or fresh[0] == observed:
                    lock.unlink(missing_ok=True)
            finally:
                marker.unlink(missing_ok=True)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"pid": os.getpid(), "token": token, "at": time.time(),
                                 "ttl": ttl}))
        return lock
    return None


def release(lock):
    try:
        Path(lock).unlink()
    except (OSError, TypeError):
        pass


def _atomic_write(path, text):
    """Sibling temp file + os.replace: a reader sees the OLD record or the NEW one,
    never half of either. A plain write_text() truncates in place, so a watcher
    killed mid-write used to leave torn JSON - which park_state() then misreads as
    'parked' (a silent lockout) while attempts_bump() silently resets the counter
    (a retry storm past the ceiling). State files must not depend on the writer's
    death being polite."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def attempts_bump(role, key):
    ensure_dirs()
    path = attempts_dir() / f"{role}.{key}.json"
    data = {"attempts": 0}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {"attempts": 0}
    data["attempts"] = int(data.get("attempts", 0)) + 1
    data["last"] = time.time()
    _atomic_write(path, json.dumps(data))
    return data["attempts"]


def attempts_reset(role, key):
    try:
        (attempts_dir() / f"{role}.{key}.json").unlink()
    except FileNotFoundError:
        pass


def park(role, key, facts, reason, await_=None):
    ensure_dirs()
    _atomic_write(parks_dir() / f"{role}.{key}.json",
                  json.dumps({"parked_at": time.time(), "facts": facts,
                              "await": [str(a) for a in (await_ or ())][:8],
                              "reason": str(reason)[:600]}, indent=1))


def park_state(role, key, current_facts, current_await=None):
    """None when no park; 'parked' while the inputs are the SAME bytes that
    caused it (retrying them would loop); auto-UNPARK when they moved (the
    re-plan that changed the fact is exactly the fix a park waits for).

    THE AWAIT CLAUSE (2026-12-03). A park created with `await_` records the blocking
    VERDICTS that were true when it parked, and the byte rule alone is then too generous:
    the parked role re-bills on any edit to its inputs, even an edit that leaves every
    verdict standing. Live cost of that: the strategy was rewritten twice while it still
    named no stack, each rewrite moved the fact hash, each moved hash unparked the planner,
    and every one of those sessions burned itself out on the same unreadable input. So a
    park that carries verdicts lifts when the inputs moved AND none of those verdicts
    survives - strictly STRICTER than the byte rule, never looser, which means an existing
    obligation can still open a park exactly as it did before and a role can never park-spin
    faster than it used to. A park with no await clause keeps the historical byte behaviour
    exactly untouched: no other role's sequencing changes.
    """
    path = parks_dir() / f"{role}.{key}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "parked"
    recorded = [str(a) for a in (data.get("await") or [])]
    if recorded:
        still = set(recorded) & {str(a) for a in (current_await or ())}
        if still:
            # The blocker this park was created ON is still the truth: an unrelated edit to
            # some other input must not buy another session that fails the same way.
            return "parked"
        if data.get("facts") != current_facts:
            path.unlink(missing_ok=True)
            attempts_reset(role, key)
            ledger("unparked", role=role, key=key, note="blocker cleared")
            return None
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
        _law_paths()
        ensure_dirs()

    def run_once(self, verbose=True):
        self.prepare()
        outcomes = []
        for key in self.wake():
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
                if reason != getattr(self, "_last_lock_wait", None):
                    self._last_lock_wait = reason
                    rec = _lock_record(locks_dir() / f"{self.role}.{key}.lock")
                    age = (f" (age {int(rec[2])}s / ttl {self.timeout + 180}s)"
                           if rec else "")
                    print(f"[{self.role}] waiting (nothing billed) - {reason}{age}; "
                          "a dead holder's lock is stolen once its own ttl passes")
                continue
            if getattr(self, "_last_lock_wait", None):
                self._last_lock_wait = None
                print(f"[{self.role}] wait cleared - claim taken for {key}")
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
            # Both the verdicts and the owner are read AFTER the session, not at wake(): the
            # session itself may have moved the board, and a park that records yesterday's
            # blocker would lift for the wrong reason.
            await_ = [str(a) for a in (self.blockers(key) or ())]
            tail = self.route(reason)
            if tail and tail not in reason:
                reason = f"{reason} [{tail}]"
            # The ledger must say WHY a retry cannot help, not just what the session failed to
            # write: a note that reports only the symptom sends the operator to the wrong file
            # (2026-12-03: "wrote no draft file" for four planner events while the cause was one
            # missing key in a different role's artifact).
            if await_ and not any(a[:40] in reason for a in await_):
                reason = f"{reason} [blocked until: {await_[0][:220]}]"
            if attempt >= self.max_attempts:
                park(self.role, key, cur, reason, await_)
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
                                                        message, agent=self.target_agent)
        # The model is READ BACK FROM THE ARGV that will actually run - _lib holds no role
        # knowledge (G2), so it must not recompute it, and a printed flag that disagrees with
        # the launched one would be the worst kind of log.
        shown = (command[command.index("--model") + 1] if "--model" in command
                 else "CLI default")
        print(f"[watch] copilot -s --agent \"{label}\" --model {shown} "
              f"({Path(path).relative_to(ROOT)})")
        # the ceiling is the BACKEND's policy, not the watcher's: _lib holds no role
        # knowledge (G2) and must not invent a second, stricter kill rule here
        ceiling = (copilot_backend.hard_kill_ceiling(self.max_calls)
                   if self.max_calls else None)
        print(f"[live] hard kill armed at {ceiling} tool calls (budget {self.max_calls})")
        result = copilot_backend.run_agent(
            command, self.timeout, str(ROOT),
            hard_calls=ceiling)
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
