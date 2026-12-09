#!/usr/bin/env python3
"""agent-tester - obligation: every queued stage-1 record whose dependsOn are all complete.

An ADR-002 watcher over `blackboard/queue/` (see `_stage_agent.py`): the wake is the
stage-ready record, the session is ONE task through `tdd_engine` (restricted to this stage and
this key), the gates and the attempt ledger stay `tdd_engine` / `test_gate` /
`attempt_ledger` / `assembly`. The red phase: the test file and its recorded red verdict.
Runs only when `settings.DRAIN_MODE` is "watchers" (`SWARM_DRAIN_MODE`).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
from _stage_agent import StageAgent  # noqa: E402


class Tester(StageAgent):
    role = 'agent-tester'
    target_agent = settings.STAGE_AGENTS[1]
    stage = 1

    backend = "github"           # INDICATION: .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches the tree)


if __name__ == "__main__":
    sys.exit(Tester().main())
