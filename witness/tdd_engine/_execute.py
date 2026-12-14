"""tdd_engine._execute: _missing_artifact_problem, execute_with_tdd, _t3_foreign_symbols ..."""
import sys
from importlib import import_module as _im
import heapq
import json
import re
import shutil
import time
from pathlib import Path
import attempt_ledger
import lifecycle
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
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_identifier_tokens': '_attribution',
    'DeferredTask': '_pending',
    'ExhaustedTask': '_pending',
    '_pending_symbols_of': '_pending',
}


def _missing_artifact_problem(task, ok):
    """The 'session wrote its file' guard, as a decision a test can reach.
    Only stages whose CONTRACT is "write this recorded file" are judged by it:
    tester, evaluator, scaffold. Stage 2 coders weave through the AST tool (the
    tree moves per payload, not per session), and stage 4 assembly is judged by
    its deterministic BOOT GATE alone - the mandated composition-root repair may
    MOVE the entry class to the shared ancestor package, retiring the path
    recorded at emit time (seed-002 rerun 13:51: the correct move was quarantined
    as 'was not created' and only self-healed because the per-pass reschedule
    re-emitted the task with the FRESH detected path).
    Returns a reason string or None."""
    if not ok or task.get("stage") in (settings.TDD_STAGE, settings.ASSEMBLY_STAGE):
        return None
    expected = workspace.task_path(task["project"], task.get("path", ""))
    if expected.exists():
        return None
    return f"agent finished but {task['path']} was not created"

def execute_with_tdd(task, invoke, verify):
    """Run one NON-green-phase unit (stages 0, 1, 3, 4) through its bounded attempts.

    invoke(feedback) -> (ok, reason): runs the agent and checks its output exists.
    verify() -> (ok, reason): the engine-side gate. Agent failures are not retried; only
    verification failures are, and only for stage 4 (assembly: MAX_TDD_RETRIES attempts, the
    failure log as feedback). Every other stage gets exactly one attempt.

    Stage 2 is NOT run here: the green phase is event-driven (`tdd_stage2`), one watcher per step
    (agent-coder writes the payload, tool-code-weaver weaves it, tool-green-gate judges it), and its
    attempt ledger (contract-scoped budget, signature short-circuit, capped informed grants) lives
    in `tdd_stage2.charge_failure` / `informed_state`.

    A lifecycle cap (`ExhaustedTask`) stops the unit at once and marks it exhausted.
    """
    if task["stage"] == settings.TDD_STAGE:
        raise ValueError(f"{task['id']}: stage 2 is event-driven (tdd_stage2), not drained")
    attempts = settings.MAX_TDD_RETRIES if task["stage"] == settings.ASSEMBLY_STAGE else 1
    feedback = None
    reason = ""
    consumed = 0
    while consumed < attempts:
        try:
            ok, reason = invoke(feedback)
        except ExhaustedTask as spent:
            return False, lifecycle.mark_exhausted(task["id"], str(spent))
        if not ok:
            return False, reason
        try:
            ok, reason = verify()
        except ExhaustedTask as spent:
            return False, lifecycle.mark_exhausted(task["id"], str(spent))
        if ok:
            return True, ""
        consumed += 1
        lifecycle.record_charge(task["id"])
        feedback = reason
        if consumed < attempts:
            print(f"[tdd ] {task['id']} verification failed (attempt {consumed}/{attempts}); "
                  "retrying with log")
    if attempts > 1:
        reason = f"TDD failed after {attempts} attempts: {reason}"
    return False, reason

def _t3_foreign_symbols(task, result):
    """Symbols the evaluator's module build misses while a LIVE sibling T2 unit still
    owns them (queued OR quarantined).

    The evaluator gate compiles the WHOLE module: while the owner of CorrelationContext
    was being re-attempted, thirteen evaluators died - and were CHARGED - on that peer's
    absence (seed-002 rerun 15:30: collateral storm with zero information value).
    (O1 2026-11-25) The candidates come from the TYPED verdict - `missing_symbols`,
    normalized by the tool from the build output - never from CamelCase scraping of
    the reason string: the intersection with real pending exports is the decision,
    and a decision that bills nothing must still not rest on prose.
    """
    if not isinstance(result, dict):
        return set()
    raw = " ".join(str(item) for item in (result.get("missing_symbols") or []))
    toks = {t for t in _identifier_tokens(raw)
            if t[:1].isupper() and tasks.is_type_shape(t)}
    return toks & _pending_symbols_of(task.get("project", ""), task.get("id", ""))

def _reopen_contract_regression_owners(result, task):
    """Contract-regression reopen (17:04 live shape): the module-wide compile error
    sits in the MAIN file of a COMPLETED unit - it wove green against an older binding
    and a later weave moved that binding under it. That file is the root defect, but a
    completed task is invisible to every deferral rule, so live peers wait on it
    forever and the drain can only stall. Ask the owner's watcher to re-adjudicate it
    (a reopen REQUEST, bounded by MAX_REOPENS - payload and ledger stay).
    Returns True when at least one request is open; raises ExhaustedTask when every owner's
    reopen budget is spent."""
    if not isinstance(result, dict) or result.get("status") not in ("compile_error", "error"):
        return []
    blamed = set(result.get("blamed_files") or [])   # O1: typed blame, no text scan
    if not blamed:
        return []
    completed = {}
    for f in settings.COMPLETE_DIR.glob("T2-*.json"):
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(rec, dict) or rec.get("project") != task.get("project"):
            continue
        path = str(rec.get("path", "")).replace("\\", "/")
        if path:
            completed[path.split("/")[-1]] = str(rec.get("id", ""))
    hits = sorted({completed[name] for name in blamed if name in completed} - {task["id"]})
    outcomes = {}
    for tid in hits[:2]:                      # bounded board churn per verdict
        outcomes[tid] = task_queue.request_reopen(
            tid, task["id"], "contract regression: its completed file no longer compiles")
    if "refused" in outcomes.values() and not any(o in ("filed", "pending") for o in outcomes.values()):
        # every owner's reopen budget is spent: the requester answers for its own failure
        raise ExhaustedTask("contract-regression owner(s) "
                            f"{', '.join(hits[:2])} exhausted their reopen budget (MAX_REOPENS)")
    return sorted(tid for tid, state in outcomes.items() if state in ("filed", "pending"))

def _reopen_contract_regression(result, task):
    """True when at least one reopen request is open (see `_reopen_contract_regression_owners`)."""
    return bool(_reopen_contract_regression_owners(result, task))


# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
