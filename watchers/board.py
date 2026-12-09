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

import task_queue  # noqa: E402


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog="board", description="blackboard writer CLI (law only)",
                                epilog="also: board.py unpark <role> <key> --note \"...\" ; "
                                       "board.py migrate-typed <slug> --dry-run|--apply ; "
                                       "board.py retry [ids...] ; board.py tree-report")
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
    if argv[:1] == ["retry"]:
        restored = task_queue.retry_error_tasks(argv[1:])
        print(f"RESTORED {len(restored)} quarantined task(s) to the queue")
        return 0
    if argv[:1] == ["tree-report"]:
        import drain_report
        for line in drain_report.terminal_tree_report():
            print(line)
        return 0
    if argv[:1] == ["migrate-typed"]:
        m = argparse.ArgumentParser(prog="board migrate-typed",
                                    description="upgrade a domain's gen-1 (prose) drafts to "
                                                "gen-2 typed fields at zero billing")
        m.add_argument("slug")
        mode = m.add_mutually_exclusive_group(required=True)
        mode.add_argument("--dry-run", action="store_true")
        mode.add_argument("--apply", action="store_true")
        ma = m.parse_args(argv[1:])
        import plan_migrate
        report = plan_migrate.migrate_typed(ma.slug, apply=ma.apply)
        total = sum(len(v) for v in report.values())
        for name, changes in sorted(report.items()):
            for tid, added in sorted(changes.items()):
                print(f"{'MIGRATED' if ma.apply else 'WOULD ADD'} {name} {tid}: "
                      + ", ".join(sorted(added)))
        print(f"{'APPLIED' if ma.apply else 'DRY-RUN'}: {total} record(s) gain typed fields"
              + (" (pre-images archived)" if ma.apply and total else ""))
        return 0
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
