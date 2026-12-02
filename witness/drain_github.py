#!/usr/bin/env python3
"""Drain entry (GitHub Copilot backend) - TRANSITIONAL, ADR-002.

The orchestrator is gone: the PLAN runs in `watchers/` (each role wakes from the
board), `watchers/board.py` hosts the writer verbs, and THIS script only drains
the queue the swarm produced (stages 0-4 + terminal gates) until the drain
watchers arrive. Same queue contract as ``drain_opencode.py``; the only
difference is headless activation through the Copilot CLI using the profiles in
``.github/agents/``.
"""
import sys

import family_paths  # noqa: F401  - first project import: registers the family
                      # folders (orchestration/, task_contract/, task_creation/)
                      # on sys.path so the flat imports below resolve post-split.
import copilot_backend
import pipeline


def main():
    parser = pipeline.build_parser(
        "Blackboard drain (GitHub Copilot CLI): the swarm's watchers planned the board; "
        "this entry only executes the queue (container/tester/coder/evaluator/assembly)."
    )
    parser.add_argument("--copilot-bin", default=copilot_backend.DEFAULT_COPILOT_BIN,
                        help="copilot binary (or COPILOT_BIN)")
    parser.add_argument("--allow-tool", default=copilot_backend.DEFAULT_ALLOW_TOOL,
                        help="comma-separated tools granted to agents")
    args = parser.parse_args()
    return pipeline.run(args, copilot_backend)


if __name__ == "__main__":
    sys.exit(main())
