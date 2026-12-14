"""tdd_engine._terminal: _safe_read, terminal_suite_gate, _dangling_main_consumers, _surface_rollback_hole"""
import sys
from importlib import import_module as _im
import heapq
import json
import re
import shutil
import time
from pathlib import Path
import attempt_ledger
import assembly
import dispatchers
import refactor_audit
import settings
import task_queue
import test_gate
import tasks
import telemetry
import verification
import workspace
from ._vocab import (
    _TERMINAL_SUITE_SEEN,
    _TERMINAL_T4_ATTRIBUTED,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
}


def _safe_read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

def terminal_suite_gate():
    """TERMINAL SUITE gate (live 2026-11-16 10:52 shape). The stage-3 evaluator and the
    stage-4 assembler edit production files AFTER the last wave gate ran: each is judged
    only by what it owns (the scoped final test, the boot smoke). When such an edit
    breaks a PEER's frozen test no gate ever fires again - the board fell silent at
    queue 0 while the delivered suite was red, the same exit-lie family as 2026-11-12's
    "89/96 + boot green, tree does not compile". On a quiet board the pipeline runs the
    WHOLE frozen suite over the delivered tree (the wave's own memoized verdict, keyed
    by tree fingerprint: an unchanged tree costs zero builds), attributes every red
    class to its producing unit through the stage-1 pair (class stem == test file
    stem, the same stem-equality the wave gate uses) and reopens the COMPLETED owners
    onto their attempt budgets. Reds owned by quarantined units are left to the normal
    retry path; ownerless reds are NAMED in the report - a red nobody owns is an
    operator fact, not board silence. Returns the reopened ids."""
    reopened = []
    # include_error: a red class whose OWNER is quarantined must read as "the
    # quarantine owns it" (deferred), not as "NO producing unit" - the owner map is
    # built from twos, and excluding error records made the quarantined owner
    # invisible, dressing a known quarantine up as an ownerless mystery (2026-11-16).
    index = task_queue.load_index(include_error=True)
    error_ids = {str(rec.get("id")) for f in settings.ERROR_DIR.glob("*.json")
                 if isinstance(rec := _safe_read(f), dict)}
    projects = sorted({str(rec.get("project", "")) for rec in index.values()
                       if str(rec.get("project", ""))})
    for slug in projects:
        twos = [(tid, rec) for tid, rec in sorted(index.items())
                if str(rec.get("project", "")) == slug
                and int(rec.get("stage") or 0) == settings.TDD_STAGE]
        if not twos:
            continue
        root = workspace.project_root_for(slug)
        if not root.is_dir():
            continue
        command = ""
        for _, rec in twos:
            record = test_gate.red_phase_record(rec) or {}
            command = str(record.get("command") or "").strip()
            if command:
                break
        suite = test_gate._suite_command(command) if command else None
        if not suite:
            continue
        fixed = test_gate.canonicalize_tree(root)   # O4 boundary
        if fixed:
            print(f"[suite ] {slug}: repaired missing imports in {fixed} test file(s)")
        fp = test_gate._tree_fingerprint(root)
        # Same stamp the per-unit wave gate uses: a tree the wave already judged is
        # served from cache; a tree an evaluator/assembler moved re-runs ONCE.
        stamp = f"{slug}-{test_gate.WAVE_GRAMMAR}-{fp}"
        cache_file = settings.GATE_CACHE_DIR / f"wave-{stamp}.json"
        data = None
        if cache_file.is_file():
            try:
                data = json.loads(cache_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = None
        if data is None:
            data = test_gate._run_suite_once(root, suite, stamp)
        if not isinstance(data, dict):
            continue
        if (data.get("status") == "error" and not (data.get("counts") or {}).get("run")
                and test_gate._fork_boot_corruption(root)):
            # same refusal as the per-unit wave door: a fork that died on corrupted
            # build output is a tooling wound, not a verdict on the delivered tree
            cache_file.unlink(missing_ok=True)
            # O4 boundary: ONE heal knows which derived outputs exist (maven target,
            # gradle build, generic out, truncated .tsbuildinfo) - the terminal gate
            # no longer hardcodes the Maven directory name
            test_gate.heal_interrupted_build(root)
            data = test_gate._run_suite_once(root, suite, stamp)
            if not isinstance(data, dict):
                continue
        classes = data.get("classes") or {}
        reds = sorted(str(k) for k, v in classes.items() if v != "passed")
        if not reds and data.get("status") not in ("passed", None):
            reds = [f"<tree-wide {data.get('status')}>"]
        if not reds:
            continue
        owners = {}
        for tid, rec in twos:
            for dep in rec.get("dependsOn") or []:
                pair = index.get(str(dep))
                if pair and int(pair.get("stage") or 0) == 1:
                    # (O2 2026-11-25) The declared EXPORT is the join key first - it is
                    # the class name the suite reports. The file stem stays as a second
                    # tier only because lint keeps stage-1 stem == export; a skill edit
                    # that renames files cannot desync an export-keyed join.
                    export = str(tasks.exported_product(pair) or "")
                    tiers = [export.split(".")[-1] if export else "",
                             str(pair.get("path", "")).split("/")[-1].rsplit(".", 1)[0]]
                    for key in tiers:
                        if key:
                            owners.setdefault(key.lower(), tid)
        deferred, ownerless, mine = [], [], []
        # A red class whose failure is a MOCKABILITY gap on a FOREIGN closed type is a
        # victim: its owner cannot edit either the frozen test or the peer's modifier.
        # The class below (mock_impossible -> producer) charges whoever closed the type.
        mock_closed = {str(t) for t in data.get("mock_impossible") or []}
        mock_victims = set()
        for fl in (data.get("failures") or []) if mock_closed else []:
            mt = str((fl or {}).get("mock_type") or "")
            if mt not in mock_closed:
                continue
            # (O2) the tool types the failing class; the test-name tail is legacy shape
            cls = str(fl.get("class") or "")
            base = (cls.split(".")[-1] if cls else
                    str(fl.get("test", "")).rsplit(".", 1)[0].split("$")[0].split(".")[-1]).lower()
            owner = owners.get(base)
            op = tasks.exported_product(index.get(owner)) if owner and index.get(owner) else ""
            if owner and op != mt:
                mock_victims.add(base)
        for key in reds:
            base = key.split("$")[0].split(".")[-1].lower()
            if base in mock_victims:
                continue
            owner = owners.get(base)
            if owner is None:
                ownerless.append(key)
            elif owner in error_ids:
                deferred.append(f"{key} (owner {owner} is quarantined)")
            else:
                mine.append((owner, key))
        # FILE blame over class blame when the evidence names a main file: a red test
        # class is often poisoned by a COLLABORATOR's source (2026-11-16: an evaluator
        # added a constructor guard to TelemetrySample.java; SampleValidatorTest - which
        # legitimately builds invalid samples for the VALIDATOR to judge - went red, and
        # the validator's owner T2-008 was charged for a file it must not touch).
        # O1: the verdict's blamed_files field is the blame set; ownership is the
        # task registry (declared path basename -> id), never a text scan.
        file_owner = {}
        for f in settings.COMPLETE_DIR.glob("T2-*.json"):
            rec = _safe_read(f)
            if not isinstance(rec, dict) or str(rec.get("project", "")) != slug:
                continue
            base = str(rec.get("path", "")).replace("\\", "/").split("/")[-1]
            if base:
                file_owner[base] = str(rec.get("id", ""))
        for name in ((data.get("blamed_files") or [])
                    + (data.get("stack_files") or [])):   # O1: compile + runtime blame, both typed
            blame = file_owner.get(name)
            if blame and blame not in error_ids:
                mine.append((blame, f"file:{name}"))
        # MOCKABILITY reds: the file that closed a mocked type is the producer's, never
        # the mocking unit's (its test is frozen and the modifier is a foreign file).
        for tname in data.get("mock_impossible") or []:
            for tid, rec in twos:
                if tasks.exported_product(rec) == str(tname) and tid not in error_ids:
                    mine.append((tid, f"mock-closed:{tname}"))
        acted = False
        for owner, _key in sorted(set(mine)):
            if task_queue.request_reopen(owner, "terminal-suite", f"delivered suite red: {_key}") == "filed":
                reopened.append(owner)
                acted = True
        # Ownerless integration reds belong to STAGE 4: assembly is the only unit whose
        # contract is the WHOLE tree, and its boot gate ran at ITS moment - a later
        # evaluator edit that breaks the boot had no owner left to charge (2026-11-16:
        # the scaffold smoke class sat red with no producing unit while the board idled).
        if ownerless:
            for tid, rec in sorted(index.items()):
                if (str(rec.get("project", "")) == slug
                        and int(rec.get("stage") or 0) == 4
                        and (slug, fp) not in _TERMINAL_T4_ATTRIBUTED
                        and task_queue.request_reopen(
                            tid, "terminal-suite", "ownerless integration red") == "filed"):
                    _TERMINAL_T4_ATTRIBUTED.add((slug, fp))
                    reopened.append(tid)
                    acted = True
                    break
        signature = (slug, fp)
        if signature not in _TERMINAL_SUITE_SEEN or acted:
            _TERMINAL_SUITE_SEEN.add(signature)
            lines = [f"[suite ] {slug}: delivered suite is RED - "
                     f"{len(reds)} class(es) failed after the last wave"]
            for owner, key in sorted(set(mine)):
                lines.append(f"[suite ] {slug}: reopen requested for {owner} (owner of {key})")
            for note in sorted(set(deferred)):
                lines.append(f"[suite ] {slug}: {note} - the quarantine already owns it")
            for key in sorted(set(ownerless)):
                lines.append(f"[suite ] {slug}: {key} has NO producing unit - the "
                             "operator reads this, the board does not hide it")
            print("\n".join(lines))
    return sorted(set(reopened))

def _dangling_main_consumers(task):
    """Main-source files that still reference the product of a unit whose payload is
    being rolled back (seed-002 rerun F1: quarantine deleted DefaultIngestTelemetryUseCase.java
    and left TelemetryWiringConfiguration.java - a COMPLETED unit's file - importing a type
    that no longer exists; nothing re-adjudicates after the last verdict, so the DELIVERED
    tree stopped compiling while the board still reported 89/96 + boot green).

    Text-level and stack-neutral: word-boundary reference to the exported product name in
    any non-test source of the domain other than the unit's own file. The consumers are
    usually innocent and their owners did nothing wrong - the rollback is the defect -
    so they are NOT reopened (that would bill a healthy unit for its peer's quarantine);
    they are NAMED: in the log, and appended to the quarantine record the operator reads.
    """
    name = tasks.exported_product(task)
    if not name or not tasks.is_type_shape(name):
        return []
    pattern = re.compile(r"\b" + re.escape(name) + r"\b")
    own = str(task.get("path", "")).split("/")[-1]
    hits = set()
    for f in test_gate.source_files(workspace.project_root_for(task.get("project", ""))):
        parts = {p.lower() for p in f.parts}
        if parts & {"test", "tests"} or f.name == own:
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if pattern.search(text):
            hits.add(str(f.relative_to(workspace.project_root_for(task.get("project", "")))))
    return sorted(hits)

def _surface_rollback_hole(task):
    """Act on a destructive revert: consumers OWNED by a completed unit go back to their
    owner (the module-wide gate will defer them at zero bill while the symbol's owner
    stays quarantined, and the queue stops lying about being empty); consumers NOBODY
    owns (assembly-era files) can only be NAMED: log + appended to the quarantine record.
    Returns the notice text ("" when the revert left no hole)."""
    dangling = _dangling_main_consumers(task)
    if not dangling:
        return ""
    owners = {}
    for rec_file in sorted(settings.COMPLETE_DIR.glob("T*-*.json")):
        if not rec_file.name.startswith(("T2-", "T3-", "T4-")):
            continue
        try:
            rec = json.loads(rec_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(rec, dict) or rec.get("project") != task.get("project"):
            continue
        owners.setdefault(str(rec.get("path", "")).replace("\\", "/").split("/")[-1],
                          str(rec.get("id", "")))
    reopened, orphaned = [], []
    for rel in dangling:
        owner = owners.get(rel.split("/")[-1])
        if owner and owner != task["id"] and task_queue.request_reopen(
                owner, task["id"], "rolled-back artifact still imported") in ("filed", "pending"):
            reopened.append(f"{rel} -> {owner} reopened")
        else:
            orphaned.append(rel)
    tail = ("" if not orphaned else
            " - UNOWNED production files import a rolled-back artifact: the delivered "
            "tree does not compile; restore this unit with --retry or rewire the named "
            "files before delivery")
    return (" [DANGLING-CONSUMERS: " + "; ".join(reopened + orphaned)[:400] +
            f" still reference {tasks.exported_product(task)} after this rollback{tail}]")

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
