"""Task closure: every production type the unit tests import must have a producer task.

The architect decomposes work by "units", but stage-1 tests import whole
collaborator graphs (ports, events, exceptions, repositories). A test suite that
is compiled or imported as a whole goes red for everyone on a single
producer-less import. This module finds those gaps and can emit the missing
stage-2 producers (+ matching stage-3 evaluators) through the normal validated
queue writer. Reading imports is language grammar and lives in the ecosystem
adapters (`stacks`); this module only turns gaps into tasks.

Usage:
  python3 witness/closure.py            # report gaps
  python3 witness/closure.py --emit     # queue missing producer/refactor tasks

Requires a project root previously selected by a run (default: the
first projects/<seed> layout is resolved through workspace at call time).
"""
import argparse
import json
import posixpath
import sys
import tempfile
from pathlib import Path

import settings
import stacks
import task_queue
import workspace

MAX_REPORT = 6


def _kind_hint(name: str) -> str:
    lowered = name.lower()
    if lowered.endswith("event"):
        return "domain event (record) carrying the fields the tests construct"
    if lowered.endswith("port") or "publisher" in lowered:
        return "domain port interface with exactly the methods the tests invoke or stub"
    if lowered.endswith("repository"):
        return "repository port interface with the find/save operations the tests stub"
    if lowered.endswith("exception"):
        return "domain exception thrown where the tests expect it"
    if lowered.endswith("status") or lowered.endswith("state") or lowered.endswith("hold"):
        return "domain enum/aggregate the tests reference"
    return "domain collaborator defined from its test usages only"


def gaps(service_root: Path, slug: str, index: dict) -> list:
    """Producer-less references of one domain, grounded in the project's OWN tree.

    A tree no adapter claims returns nothing: closure must never fabricate work it
    cannot ground. Each gap records its `layout` (the adapter key) so the emitted
    task lands in the right source layout.
    """
    eco = stacks.closure_adapter(service_root)
    if eco is None:
        return []
    return [{**gap, "layout": eco.key} for gap in eco.closure_gaps(Path(service_root), slug, index)]


def _build_task(stage: int, task_id: str, slug: str, gap: dict, scaffold_id: str, tester_id: str | None) -> dict:
    rel_path = posixpath.normpath(stacks.BY_KEY[gap["layout"]].gap_path(gap))
    segments = set(rel_path.split("/"))
    layer = ("application" if "application" in segments else
             "infrastructure" if "infrastructure" in segments else
             "interface" if segments & {"interface", "api", "rest"} else
             "domain")
    depends = [scaffold_id] + ([tester_id] if tester_id else [])
    return {
        "id": task_id,
        "targetAgent": settings.STAGE_AGENTS[stage],
        "stage": stage,
        "dependsOn": depends,
        "path": rel_path,
        "kind": settings.STAGE_KINDS[stage][0],
        "layer": layer,
        "ast_hints": {"package": gap["package"] or slug, "implements": [],
                      "dependencies": [], "methods": []},
        "feature": None,
        "export": gap["class"],
        "intent": (f"Bounded context {slug}: define {gap['class']} ({_kind_hint(gap['class'])}) in "
                   f"package {gap['package']}. Contract is fixed by its usage in {gap['test']}; "
                   "implement the smallest correct type that satisfies every usage."),
        "project": slug,
    }


def emit_all(report=print) -> int:
    root = workspace.get_project_root()
    emitted = 0
    for service in sorted((root / settings.PROJECTS_SUBDIR).glob("*")) if (root / settings.PROJECTS_SUBDIR).is_dir() else []:
        slug = service.name
        for gap in gaps(service, slug, task_queue.load_index(include_error=True)):
            scaffold_id = task_queue.scaffold_task_id(slug)
            index = task_queue.load_index(include_error=True)
            tester_id = next((t["id"] for _, t in sorted(index.items())
                              if t.get("project") == slug and t.get("stage") == settings.TESTER_STAGE
                              and gap["test"] in str(t.get("path", ""))), None)
            if tester_id is None:
                # The reference came from a woven MAIN file (a coder collaborated with a
                # type nobody scheduled): inherit the tester of the unit that OWNS that
                # file, so the producer's contract is anchored to a real red record.
                ref_stem = Path(str(gap["test"])).stem
                owner = next((t for _, t in sorted(index.items())
                              if t.get("project") == slug and t.get("stage") == settings.TDD_STAGE
                              and Path(str(t.get("path", ""))).stem == ref_stem), None)
                if owner:
                    tester_id = next((str(dep) for dep in owner.get("dependsOn", [])
                                      if str(dep).startswith("T1-")), None)
            t2_id = task_queue.next_task_id(settings.TDD_STAGE)
            batch = [_build_task(settings.TDD_STAGE, t2_id, slug, gap, scaffold_id, tester_id)]
            t3_id = task_queue.next_task_id(3)
            t3 = _build_task(3, t3_id, slug, gap, scaffold_id, tester_id)
            t3["dependsOn"] = [t2_id]
            batch.append(t3)
            tmp = Path(tempfile.mkdtemp(prefix="closure-"))
            paths = []
            for task in batch:
                p = tmp / f"{task['id']}-{slug}.json"
                p.write_text(json.dumps(task, indent=2) + "\n", encoding="utf-8")
                paths.append(str(p))
            reason = task_queue.emit_tasks(paths)
            if reason:
                report(f"[closure] skipped {slug}/{gap['class']}: {reason}")
                continue
            emitted += len(batch)
    return emitted


def main() -> int:
    ap = argparse.ArgumentParser(description="Report or close task-closure gaps (test imports without producers).")
    ap.add_argument("--emit", action="store_true", help="queue the missing stage-2/3 tasks")
    ap.add_argument("--project-root", help="generated project root (default: engine layout under projects/)")
    args = ap.parse_args()
    if args.project_root:
        workspace.set_project_root(args.project_root)

    total = 0
    root = workspace.get_project_root()
    services = sorted((root / settings.PROJECTS_SUBDIR).glob("*")) if (root / settings.PROJECTS_SUBDIR).is_dir() else []
    for service in services:
        found = gaps(service, service.name, task_queue.load_index(include_error=True))
        total += len(found)
        names = [g["class"] for g in found][:MAX_REPORT]
        print(f"{service.name:16} gaps={len(found):2} {names}")
    if args.emit:
        print("---- emitting ----")
        print("emitted tasks:", emit_all())
    return 0 if total or args.emit else 1


if __name__ == "__main__":
    sys.exit(main())
