"""tdd_engine._grants: _log_wait, wait_snapshot, _source_is_proven_poison, quarantine_dependents ..."""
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
    _WAIT_LOGGED,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_note_on_quarantine': '_attribution',
    '_warn_unrevertable_poison': '_attribution',
    'FatalPipeline': '_pending',
    '_surface_rollback_hole': '_terminal',
}


def _log_wait(task_id, detail):
    """Print a defer reason only when it changes (or every 5 minutes at most).

    Watch mode re-polls every few seconds: an unchanged 'waiting for peers' verdict
    repeated across passes produced thousands of identical log lines per hour (W3)
    while doing zero work. Same reason + same task in a later pass stays silent.
    """
    import time as _time
    reason = (detail or "")[:200]
    previous = _WAIT_LOGGED.get(task_id)
    if previous and previous[0] == reason and _time.time() - previous[1] < 300:
        return
    _WAIT_LOGGED[task_id] = (reason, _time.time())
    print(f"[wait  ] {task_id} waiting for peers: {reason}")

def wait_snapshot():
    """Last deferral reason per task: what the operator needs to see when a drain
    stops making progress (consumed by the pipeline's stuck-pass breaker)."""
    return {task_id: reason for task_id, (reason, _ts) in _WAIT_LOGGED.items()}

def _source_is_proven_poison(source):
    """Did SOURCE's quarantine evidence prove CODE BROKEN IN THE TREE?

    A WOVEN-CLEAN failure (the tree compiles, the suite completes, only the source unit's
    own tests are red) or a cascade reason (the source was never adjudicated) says NOTHING
    about whether dependents compile. Reverting their woven payloads anyway holes the tree
    and converts one stall into a rollback cascade - each undone class breaks another
    unit's WOVEN-CLEAN probe, which reverts that unit in turn (2026-11-18 live:
    SliceTestSupport was reverted because T2-035 was re-quarantined; the support class
    imported nothing broken, and the whole test tree stopped compiling for every sibling).
    Unreadable evidence stays conservative-revert: an unknown verdict may not poison the
    shared tree.
    """
    for f in settings.ERROR_DIR.glob(f"{source}-*"):
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return True
        err = str(rec.get("error") or "")
        return "WOVEN-CLEAN" not in err and not err.startswith("dependsOn")
    return True

def quarantine_dependents(failed_id, tasks, files, dependents, remaining):
    """Send every transitive dependent of a failed task to the error queue."""
    pending = [failed_id]
    while pending:
        source = pending.pop()
        for dependent_id in dependents.get(source, []):
            if dependent_id not in remaining:
                continue
            dependent_task = tasks[dependent_id]
            if dependent_task["stage"] == 0:
                continue
            file = files[dependent_id]
            reason = f"dependsOn {source} not resolvable in queue or complete"
            has_payload = (settings.CODER_CHANGES_DIR / f"{dependent_id}.json").is_file()
            if dependent_task["stage"] == settings.TDD_STAGE and has_payload:
                reason += (" [WOVEN-UNVERIFIED: this unit's payload is already spliced into the "
                           "source tree but its gate never ran; if OTHER units hang or fail to "
                           "compile, suspect this file]")
            task_queue.send_to_error(file, reason, dependent_task)
            print(f"[error] {file.name}: {reason}")
            if (dependent_task["stage"] == settings.TDD_STAGE and has_payload
                    and _source_is_proven_poison(source)):
                if dispatchers.revert_weave(dependent_task, discard_payload=False):
                    hole = _surface_rollback_hole(dependent_task)
                    if hole:
                        print(f"[hole  ] {dependent_task['id']}:{hole}")
                        _note_on_quarantine(dependent_task["id"], hole)
                else:
                    _warn_unrevertable_poison(dependent_task)
            elif (dependent_task["stage"] == settings.TDD_STAGE and has_payload):
                print(f"[keep ] {dependent_task['id']}: woven payload kept through the cascade - "
                      f"its blocker {source} is not proven poison for the tree (behavioral or "
                      "never-adjudicated), and reverting a victim is how one stall becomes a "
                      "rollback chain")
            remaining.discard(dependent_id)
            pending.append(dependent_id)

def _ensure_task_parent(task):
    """Create the parent folder of a stage-1 test path before any agent runs.

    Copilot's create tool refuses to write when the parent folder is missing, and every
    greenfield package starts absent: without this the tester burns 2-3 extra calls
    (mkdir + re-write, ~50K tokens re-sent for the rest of its session).
    """
    if task.get("stage") != settings.TESTER_STAGE:
        return
    try:
        workspace.task_path(task["project"], task["path"]).parent.mkdir(
            parents=True, exist_ok=True)
    except (OSError, KeyError, TypeError):
        pass

def _build_manifest_duty(task):
    """True when a stage-0 task OWNS a build file but is not the scaffold itself.

    The scaffold CREATES the build file (export marker `project_scaffold`: file on disk = done);
    a build-manifest duty MODIFIES the one the scaffold made - its artifact is always already on
    disk, so existence proves nothing (2026-11-18 live: the skip-agent resume guard 'completed'
    the queued manifest duty in 3 seconds without a session, and the next close-out fataled on
    the very gap the duty was scheduled to fill).
    """
    return (task.get("stage") == 0 and task.get("kind") == "bootstrap"
            and Path(str(task.get("path", ""))).name in settings.BUILD_FILE_NAMES
            and str(task.get("export", "")).strip() != task_queue.SCAFFOLD_EXPORT)

def _manifest_duty_pending(project):
    """True when the QUEUE holds an unfinished stage-0 build-manifest duty for the domain.

    Such a duty rewrites the classpath that `scan_red_phase_gaps` reads, and heap order runs it
    before any stage-1 work; fataling at the resume gate on a gap that the queued duty exists to
    fill deadlocks the board forever (the remedy is only valid AFTER stage 0 ran).
    """
    for file in sorted(settings.QUEUE_DIR.glob("T0-*.json")):
        try:
            task = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(task, dict) and task.get("project") == project and _build_manifest_duty(task):
            return True
    return False

def _tester_close_out(task, before=None):
    """Deterministic stage-1 close-out: validate red, seal the record, guard classpath holes.

    Shared by the after-session path and the resume-skip, so a tester killed mid-session
    (valid red record on disk, no [done], no contract) is finished WITHOUT re-billing a
    full agent session.
    """
    import red_guard
    scope = red_guard.enforce_scope(task, before)
    if scope:
        return False, scope
    lint = red_guard.lint_test(task)
    if lint:
        return False, lint
    # The red is the ENGINE's own observation: the test is always re-run here and the
    # record rewritten through the official writer - an agent-written record (forged,
    # stale, or run against another command) is never evidence.
    derived = dispatchers.derive_red_phase(task)
    problem = dispatchers.red_phase_problem(task)
    if derived and not problem:
        red_guard.stamp_record(task)
    if problem:
        return False, problem
    gap = dispatchers.red_phase_dependency_gap(task)
    if gap:
        # A foreign package is most often a tester-invented import path for a type with a
        # unique owner elsewhere: the deterministic repair can reroute it. Give it the
        # chance BEFORE aborting - then re-derive the red record from the repaired file.
        project_root = workspace.project_root_for(task.get("project", ""))
        if test_gate.canonicalize_tree(project_root):
            dispatchers.rerecord_red_phase(task)
            gap = dispatchers.red_phase_dependency_gap(task)
    if gap:
        raise FatalPipeline(
            f"{task['id']} tests import {len(gap)} package(s) no task produces and "
            f"the scaffold classpath lacks: {', '.join(gap)}. Stage 2 cannot edit the "
            "build file, so every gate of this domain would fail forever. Remedy: the plan "
            "omitted the build-manifest duty that owns these coordinates - emit a stage-0 "
            "bootstrap task (layer root, feature null, dependsOn empty, path = the stack's "
            "build file, export = its base name, intent = the generator-native ids plus any "
            "catalog-absent artifact required test-scoped) through the orchestrator's --emit "
            "and relaunch; the drain runs stage 0 before the remaining stage-1 work.")
    # The AST contract is NOT produced here: `tool-ast-extractor` wakes on the sealed red record and
    # agent-coder wakes on `tdd_stage2.ast_context_valid(T1)`. Closing out the tester ends at the seal.
    return True, ""

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
