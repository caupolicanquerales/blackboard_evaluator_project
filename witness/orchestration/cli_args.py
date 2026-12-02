"""cli_args - the shared CLI surface for the DRAIN entry scripts only.

The plan verbs left this parser with the planner-ladder migration (ADR-002):
--lint/--emit belong to watchers/board.py (the writer CLI the carriers speak),
--replan/--plan-only/--force belonged to a scheduler that no longer exists -
re-planning a fact is done by changing the fact and letting the watchers fire.
"""
import argparse

import settings


def build_parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--seed", metavar="FILE",
                        help="business description (root resolution; default: first seed/*_description.md)")
    parser.add_argument("--output", metavar="DIR", help="generated project root (default: projects/<seed title>)")
    parser.add_argument("--watch", action="store_true", help="poll the queue continuously")
    parser.add_argument("--interval", type=int, default=5, help="seconds between polls in watch mode")
    parser.add_argument("--timeout", type=int, default=900, help="seconds before an agent run is aborted")
    parser.add_argument("--verify", choices=settings.VERIFY_MODES, default="typecheck",
                        help="post-task compile/check gate run in the project root")
    parser.add_argument("--verify-scope", choices=("task", "global"), default="task", help="verification scope")
    parser.add_argument("--verify-timeout", type=int, default=300, help="seconds before verification times out")
    parser.add_argument("--limit", type=int, default=0, help="stop after N tasks (0 = no limit)")
    parser.add_argument("--parallel", type=int, default=1,
                        help="concurrent domains during drain (one task per project in flight)")
    parser.add_argument("--retry", nargs="*", metavar="ID", default=None,
                        help="move quarantined tasks back to the queue (all, or ids matching these patterns), then drain")
    parser.add_argument("--skip-docker-check", action="store_true",
                        help="do not gate the queue drain on a reachable Docker daemon")
    return parser
