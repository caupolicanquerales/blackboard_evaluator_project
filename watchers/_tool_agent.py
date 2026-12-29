"""_tool_agent - the shared body of the deterministic TOOL watchers (no LLM, no profile).

A tool is an agent without a model: the same `_lib.Agent` loop (wake -> claim -> session -> gate ->
done | refused | parked), where the "session" is a subprocess and the gate is the artifact the
tool owes. Nothing calls a tool and a tool calls nothing: it wakes on an input artifact whose
content hash it has no output for, writes ONE output artifact, and the next role's wake
predicate reads that artifact.

Subclasses define `keys()`, `obligation(key)`, `facts(key)` and `run_tool(key)`. Every run is a
`tool-run` line in `blackboard/ledger/swarm.jsonl` (key, input sha, duration, outcome).
"""
import random
import time

import _lib


class ToolAgent(_lib.Agent):
    tool = ""
    backend = "none"             # no profile tree: a tool never launches a model session
    timeout = 180
    max_attempts = 1             # a deterministic tool rerun on identical bytes cannot differ

    # ------------------------------------------------------------------ session = the tool run
    def brief(self, key):
        return f"{self.tool} {key}"

    def run_tool(self, key):
        raise NotImplementedError   # -> (ok, note)

    def run_inputs(self, key):
        """Fields recorded on the `tool-run` ledger line (input sha, tool sha, ...)."""
        return {}

    def _session(self, message, key=None):
        started = time.time()
        try:
            ok, note = self.run_tool(key)
        except Exception as exc:    # a tool bug must park the key, never kill the watch loop
            ok, note = False, f"{self.tool} crashed: {exc}"
        _lib.ledger("tool-run", role=self.role, key=key, tool=self.tool, ok=bool(ok),
                    seconds=round(time.time() - started, 2), note=str(note)[:200], **self.run_inputs(key))
        return ok, note

    # ------------------------------------------------------------------ operator surface
    def resolved_backend(self):
        return "tool"

    def profile_source(self):
        return (self.tool, self.role)

    def launch_profile(self):
        return f"tool:{self.tool} (deterministic, no LLM session)"


class project_lock:
    """The per-project tree lock (`stage-project.<project>`): a weave, a build or a test run by
    one watcher must never overlap another's on the same tree. Waits (bounded) for a live holder."""

    WAIT = 1800

    def __init__(self, project, ttl):
        self.project, self.ttl, self.lock = str(project), ttl, None

    def __enter__(self):
        deadline = time.time() + self.WAIT
        self.lock = _lib.claim("stage-project", self.project, ttl=self.ttl)
        if self.lock is None:
            _lib.mark_await("stage-project", self.project)   # ask long stage roles to yield to us
        try:
            while self.lock is None and time.time() < deadline:
                # Fairness law (shared with _stage_agent._session): a FIXED poll synchronises the
                # waiters, so a tester that releases and instantly re-claims always beats a tool
                # that woke on the same tick -> the weave/gate starve and NO code is produced.
                # We jitter the poll AND raise the awaiting marker, so a stage role defers a bounded
                # time and this sub-second tool wins the next window. Scheduling only.
                time.sleep(random.uniform(1.0, 4.0))
                _lib.mark_await("stage-project", self.project)   # refresh: prove the waiter is alive
                self.lock = _lib.claim("stage-project", self.project, ttl=self.ttl)
            if self.lock is None:
                raise RuntimeError(f"project {self.project} busy with another stage session")
        finally:
            _lib.clear_await("stage-project", self.project)   # served or gave up: stop asking
        self._beat = _lib.heartbeat(self.lock)
        self._beat.__enter__()
        return self

    def __exit__(self, *exc):
        try:
            self._beat.__exit__(*exc)
        finally:
            _lib.release(self.lock)
        return False
