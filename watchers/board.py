#!/usr/bin/env python3
"""board - the writer CLI every swarm agent's carrier already speaks: the ONLY
two verbs an agent needs from the old runner world, hosted scheduler-free.

    python3 watchers/board.py --lint <draft.json>      the single-file law
    python3 watchers/board.py --emit <draft.json> ...  the batch claim + queue writes

Nothing of the old driver's polling, fanning or phase flags survives here: this
file imports the law (task_queue) and exits with its verdict. The ordering that
used to sit around these calls now lives in each agent's wake().
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402  (bootstrap: adds the witness law tree)

_lib._law_paths()
import task_queue  # noqa: E402


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog="board", description="blackboard writer CLI (law only)",
                                epilog="also: board.py unpark <role> <key> --note \"...\"")
    p.add_argument("--lint", metavar="FILE")
    p.add_argument("--emit", nargs="+", metavar="FILE")
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["unpark"]:
        u = argparse.ArgumentParser(prog="board unpark",
                                    description="delete a park, reset attempts, write the ledger event")
        u.add_argument("role")
        u.add_argument("key")
        u.add_argument("--note", default="")
        ua = u.parse_args(argv[1:])
        if _lib.unpark(ua.role, ua.key, ua.note):
            print(f"UNPARKED {ua.role}.{ua.key}")
            return 0
        print(f"no park for {ua.role}.{ua.key}")
        return 1
    args = p.parse_args(argv)
    if args.lint:
        text = str(task_queue.lint_draft(args.lint) or "")
        print(text)
        return 0 if text.lstrip().startswith("LINT-CLEAN") else 1
    if args.emit:
        reason = task_queue.emit_tasks(args.emit)
        if reason:
            print(reason)
            return 1
        print("EMITTED")
        return 0
    p.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
