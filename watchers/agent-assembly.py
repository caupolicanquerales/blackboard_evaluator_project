#!/usr/bin/env python3
"""agent-assembly - obligation: every queued stage-4 record whose dependsOn are all complete.

An ADR-002 watcher over `blackboard/queue/` (see `_stage_agent.py`): the wake is the
stage-ready record, the session is ONE task through `tdd_engine` (restricted to this stage and
this key), the gates and the attempt ledger stay `tdd_engine` / `test_gate` /
`attempt_ledger` / `assembly`. Its task is queued by `assembly.ensure_tasks()` (zero sessions, idempotent) before every wake; the boot gate is `assembly.gate`.
Runs only when `settings.DRAIN_MODE` is "watchers" (`SWARM_DRAIN_MODE`).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
from _stage_agent import StageAgent  # noqa: E402
import json  # noqa: E402
import assembly  # noqa: E402
import tdd_engine  # noqa: E402
import wave_review  # noqa: E402


class Assembly(StageAgent):
    role = 'agent-assembly'
    target_agent = settings.STAGE_AGENTS[4]
    stage = 4

    backend = "github"           # INDICATION: .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches the tree)

    def before_wake(self):
        super().before_wake()
        # the stage-4 task exists only once the scaffold's smoke test does: schedule it each
        # tick (directory reads only, no session), exactly as the old drain loop did per pass
        assembly.ensure_tasks(report=lambda *_a, **_k: None)
        # wave convergence (what the drain ran on a quiet board): ONE bounded outcome gate,
        # memoized per tree fingerprint, zero sessions - only once nothing is left queued
        if not any(settings.QUEUE_DIR.glob("*.json")):
            try:
                if tdd_engine.terminal_suite_gate():
                    verdict = wave_review.sweep()
                    if verdict:
                        _lib.log(f"[review] {json.dumps(verdict)[:400]}")
            except Exception as exc:        # a report must never stop the wake
                _lib.log(f"[review] convergence gate skipped: {exc}")


if __name__ == "__main__":
    sys.exit(Assembly().main())
