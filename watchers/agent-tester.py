#!/usr/bin/env python3
"""agent-tester - obligation: every queued stage-1 record whose dependsOn are all complete.

An ADR-002 watcher over `blackboard/queue/` (see `_stage_agent.py`): the wake is the
stage-ready record, the session is ONE task through `tdd_engine` (restricted to this stage and
this key), the gates and the attempt ledger stay `tdd_engine` / `test_gate` /
`attempt_ledger` / `assembly`. The red phase: the test file and its recorded red verdict.
Runs only when `settings.DRAIN_MODE` is "watchers" (`SWARM_DRAIN_MODE`).

The pair is this stage's own artifact: a test file and a sealed, engine-verified red record.
An interrupted session leaves the pair half-written in either direction, and a legitimate red
fails on exactly the symbols its unit never emitted - so an orphan half-pair poisons the
whole-tree compile of every SIBLING unit's red evidence, and one poison quarantines the whole
domain chain. `before_wake` heals the pair state from board facts only (records, red-phase
verdicts, the declared paths): no names, no stage special cases beyond the pair's own shape.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
import workspace  # noqa: E402
from _stage_agent import StageAgent  # noqa: E402


class Tester(StageAgent):
    role = 'agent-tester'
    target_agent = settings.STAGE_AGENTS[1]
    stage = 1

    backend = "github"           # INDICATION: .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches the tree)

    # ------------------------------------------------------------------ pair heal
    def before_wake(self):
        super().before_wake()
        self._drop_incomplete_pairs()

    def _drop_incomplete_pairs(self):
        """Drop every queued stage-1 unit's HALF pair: a test file with no red record, or a
        record the engine never verified (together with its file). A verified pair is a sealed
        red and stays untouched; a COMPLETED unit's file is a frozen contract and is never a
        target. Nothing else in the tree is read or removed: the files dropped are exactly the
        `path` the records name. The unit's own session re-writes the pair."""
        dropped = []
        for file in sorted(settings.QUEUE_DIR.glob("T1-*.json")):
            try:
                task = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(task, dict) or int(task.get("stage") or 0) != 1:
                continue
            tid, rel = str(task.get("id", "")), str(task.get("path", "")).strip()
            if not tid or not rel:
                continue
            record = settings.RED_PHASE_DIR / f"{tid}.json"
            test_file = workspace.project_root_for(str(task.get("project", ""))) / rel
            if record.is_file():
                try:
                    verified = bool(json.loads(record.read_text(encoding="utf-8"))
                                    .get("engine_verified"))
                except (OSError, ValueError):
                    verified = False
                if verified:
                    continue
                record.unlink()
                if test_file.is_file():
                    test_file.unlink()
                dropped.append(tid)
            elif test_file.is_file():
                test_file.unlink()
                dropped.append(tid)
        for tid in dropped:
            print(f"[{self.role}] {tid}: dropped an incomplete red pair - an unsealed file or "
                  "an unverified record poisons every sibling's whole-tree red compile, and "
                  "one poison quarantines the domain chain")


if __name__ == "__main__":
    sys.exit(Tester().main())
