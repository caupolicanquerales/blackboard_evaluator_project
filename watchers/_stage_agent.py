"""_stage_agent - the shared body of the four execution-side watchers (stages 1-4).

`agent-tester`, `agent-coder`, `agent-evaluator` and `agent-assembly` are ordinary
`_lib.Agent` roles over `blackboard/queue/`:

  obligation  a queued record of MY stage whose `dependsOn` are all complete (and whose
              domain's container watcher is not holding the project root)
  facts       `attempt_ledger.contract_hash(task)` + a digest of the queue/complete ids, so
              a park opens when the contract or the board moves
  blockers    the quarantine verdict of the key's own record (error/), verbatim
  session     ONE task through the engine that always executed it: `tdd_engine.drain_queue`
              restricted to this stage and this key, with the backend's own invoke seam -
              tdd_engine / test_gate / attempt_ledger / assembly keep every gate and every
              attempt ledger; this file schedules, it does not judge.

Nothing here names a role: a stage number and an agent id arrive as class attributes.
"""
import hashlib
import json
import time
from argparse import Namespace
from pathlib import Path

import _lib
import attempt_ledger
import locks
import settings
import task_queue
import tdd_engine


class StageAgent(_lib.Agent):
    stage = None
    timeout = 3600               # ONE wake = one unit through its whole TDD ladder (also the lock TTL)
    max_attempts = 1             # the engine's own attempt ledger owns retries; a quarantine parks
    backend = "github"

    # ------------------------------------------------------------------ obligation
    def _mode_ok(self):
        return settings.DRAIN_MODE in settings.DRAIN_MODES

    def _ready(self):
        """{id: task} of queued, valid, stage-ready records of this stage (pure reads)."""
        if not self._mode_ok():
            return {}
        complete = task_queue.complete_task_ids()
        out = {}
        for _key, _file, task, reason in task_queue.read_queue():
            if reason or not isinstance(task, dict) or task.get("stage") != self.stage:
                continue
            deps = task.get("dependsOn")
            if not all(str(dep) in complete for dep in (deps if isinstance(deps, list) else [])):
                continue
            lock = _lib.locks_dir() / f"agent-container.{task.get('project')}.lock"
            if lock.exists() and locks.lock_verdict(lock)[0] == "live":
                continue                 # the container watcher holds this domain's root
            out[str(task["id"])] = task
        return out

    def keys(self):
        return sorted(self._ready())

    def obligation(self, key):
        task = self._ready().get(key)
        if task is None:
            return None
        return (f"{key} (stage {self.stage}, {task.get('path')}) is queued with every "
                "dependency complete")

    # ----------------------------------------------------------------------- facts
    # The artifacts a stage's wake or verdict READS: sibling payloads, AST contracts, weave
    # results and gate verdicts. A deferred coder waits on exactly these, so a park that
    # ignored them stalled until some unrelated task completed.
    ARTIFACT_DIRS = ("CODER_CHANGES_DIR", "AST_CONTEXT_DIR", "WEAVE_RESULTS_DIR", "GATE_CACHE_DIR",
                     "GREEN_VERDICTS_DIR")

    @classmethod
    def artifact_digest(cls):
        """sha256 over (dir, file, size, mtime_ns) of every artifact file: cheap, and it moves
        the moment a sibling's payload or a tool/gate result is written or rewritten."""
        entries = []
        for name in cls.ARTIFACT_DIRS:
            folder = getattr(settings, name)
            if not folder.is_dir():
                continue
            for file in sorted(folder.glob("*.json")):
                try:
                    stat = file.stat()
                except OSError:
                    continue
                entries.append((name, file.name, stat.st_size, stat.st_mtime_ns))
        return hashlib.sha256(json.dumps(entries).encode()).hexdigest()

    def facts(self, key):
        task = task_queue.load_index().get(key) or {}
        board = sorted(task_queue.load_index()) + ["|"] + sorted(task_queue.complete_task_ids())
        return {"contract": attempt_ledger.contract_hash(task) if task else "absent",
                "board": hashlib.sha256(json.dumps(board).encode()).hexdigest(),
                "artifacts": self.artifact_digest()}

    def blockers(self, key):
        for path in sorted(settings.ERROR_DIR.glob(f"{key}-*.json")):
            try:
                reason = json.loads(path.read_text(encoding="utf-8")).get("error")
            except (OSError, ValueError):
                reason = None
            if reason:
                return [f"{key} quarantined in error/: {str(reason)[:200]}"]
        return ()

    def brief(self, key):
        task = task_queue.load_index().get(key) or {}
        return f"{key} stage {self.stage} -> {task.get('targetAgent')} ({task.get('path')})"

    # --------------------------------------------------------------------- session
    def prepare(self):
        super().prepare()
        self.before_wake()

    def before_wake(self):
        """Hook: zero-session scheduling that precedes the wake (assembly queues its task).

        The base consumes the reopen REQUESTS other gates filed against this stage's completed
        units (`reopen/<id>.json`): the owner puts its own unit back, bounded by MAX_REOPENS."""
        task_queue.apply_reopen_requests(self.stage)

    def _args(self, key, backend_name):
        args = Namespace(stage=self.stage, only=key, limit=1, parallel=1, watch=False,
                         timeout=900, no_auto=not self.auto_approve, interval=5,
                         verify="typecheck",
                         verify_scope="task", verify_timeout=300, seed=None, output=None)
        args.backend = backend_name           # the resolved backend travels with the pass
        if backend_name == "github":
            import copilot_backend
            args.copilot_bin = copilot_backend.DEFAULT_COPILOT_BIN
            args.allow_tool = copilot_backend.DEFAULT_ALLOW_TOOL
        return args

    PROJECT_WAIT = 1800

    def _session(self, message, key=None):
        """One stage session at a time per project: a weave, a build or a test run by one
        watcher must never overlap another's on the same tree (shared target/, fingerprints,
        and the scope checks that undo foreign edits)."""
        task = task_queue.load_index().get(key) or {}
        project = str(task.get("project") or "")
        if not project:
            return self._session_unlocked(message, key)
        deadline = time.time() + self.PROJECT_WAIT
        lock = _lib.claim("stage-project", project, ttl=self.timeout + 180)
        while lock is None and time.time() < deadline:
            time.sleep(5)
            lock = _lib.claim("stage-project", project, ttl=self.timeout + 180)
        if lock is None:
            return (False, f"{key} deferred: project {project} busy with another stage session")
        try:
            with _lib.heartbeat(lock):
                return self._session_unlocked(message, key)
        finally:
            _lib.release(lock)

    def _session_unlocked(self, message, key=None):
        import importlib
        if not self._mode_ok():
            return (False, f"DRAIN_MODE {settings.DRAIN_MODE!r}: stage watchers need one of "
                           f"{list(settings.DRAIN_MODES)}")
        label, path = self.profile_source()
        if label is None:
            return (False, path)
        backend_name = self.resolved_backend()
        _lib.ledger("launch", role=self.role, key=key, backend=backend_name,
                    agent=self.target_agent, profile=str(Path(path).relative_to(_lib.ROOT)))
        impl = importlib.import_module("opencode_backend" if backend_name == "opencode"
                                       else "copilot_backend")
        try:
            impl.run_pass(self._args(key, backend_name))
        except tdd_engine.FatalPipeline as fatal:
            return (False, f"fatal: {fatal}")
        complete = task_queue.complete_task_ids()
        if key in complete:
            return (True, "")
        for path in sorted(settings.ERROR_DIR.glob(f"{key}-*.json")):
            try:
                reason = json.loads(path.read_text(encoding="utf-8")).get("error")
            except (OSError, ValueError):
                reason = None
            return (False, f"{key} quarantined: {str(reason or 'see error/')[:300]}")
        return (False, f"{key} deferred: the engine left it queued (peers or a dependency "
                       "outstanding) - nothing billed beyond this pass")
