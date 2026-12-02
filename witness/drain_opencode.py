#!/usr/bin/env python3
"""Drain entry (opencode backend) - TRANSITIONAL, ADR-002.

The orchestrator is gone. The PLAN is produced by independent watchers in
``watchers/`` - each wakes from the blackboard state, runs one headless session
with its profile, and publishes through the gated writers (``watchers/board.py``
hosts --lint/--emit):

    watchers/discovery.py    -> blackboard/domain/domain-boundary-<slug>.json
    watchers/mapping.py      -> blackboard/context-map/context-map-<slug>.json
    watchers/strategy.py     -> blackboard/complete/execution-strategy-<slug>.json + scaffold T0
    watchers/database.py     -> stage-0 storage tasks + migration scripts
    watchers/security.py     -> blackboard/complete/security-spec-<slug>.json
    watchers/performance.py  -> blackboard/complete/performance-spec-<slug>.json
    watchers/ai.py           -> blackboard/complete/ai-spec-<slug>.json (by directive only)
    planner + emitter        -> transitional: this entry still drives the planner
                                wave and the batch emit until their watchers arrive

Each artifact's FULL law lives in the role's markdown profile
(``.github/agents/`` + ``.opencode/agents/``) and its abstract domain law in the
skill; nothing here restates it - see ``docs/adr/002-distributed-watchers.md``.

THIS script executes what the swarm planned: the blackboard workers drain the
queue in stage order:

   stage 0 -> agent-container  (generate the project root / scaffold, database setup)
   stage 1 -> agent-tester     (read the task and create the test)
   stage 2 -> agent-coder      (payload only; body spliced by code-weaver-dispatcher)
   stage 3 -> agent-evaluator  (inspect the implementation and refactor it)
   stage 4 -> agent-assembly   (boot the generated project; terminal gates)

Agents never talk to each other: every hand-off is a validated file on disk.
"""
import sys

import family_paths  # noqa: F401  - first project import: registers the family
                      # folders (orchestration/, task_contract/, task_creation/)
                      # on sys.path so the flat imports below resolve post-split.
import opencode_backend
import pipeline


def main():
    parser = pipeline.build_parser(
        "Blackboard drain (opencode): the swarm's watchers planned the board; "
        "this entry only executes the queue (container/tester/coder/evaluator/assembly)."
    )
    parser.add_argument("--no-auto", action="store_true", help="do not pass --auto to opencode")
    args = parser.parse_args()
    return pipeline.run(args, opencode_backend)


if __name__ == "__main__":
    sys.exit(main())
