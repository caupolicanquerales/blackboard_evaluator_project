"""tdd_engine._execute: _failure_signature, _tdd_attempt_state, _missing_artifact_problem, execute_with_tdd, _t3_foreign_symbols ..."""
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
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_identifier_tokens': '_attribution',
    'DeferredTask': '_pending',
    '_pending_symbols_of': '_pending',
}


def _failure_signature(reason):
    """Digit-normalized identity of a gate failure (status, blamed files, messages).

    Line/column shifts and test counters move when a payload shifts - the defect does
    not. Two failures sharing a signature are the engine's provable repeat: a further
    coder session re-sends the same transcript against the same contract to re-derive
    the same failure, which is exactly the T2 token storm (one unit, 7 paid sessions,
    identical blame). Pure text: nothing here knows a toolchain.
    """
    import re
    text = re.sub(r"\d+", "#", str(reason or ""))
    return " ".join(text.split()).lower()[:1200]

def _tdd_attempt_state(task):
    """(contract, consumed, rejections, last_signature) from the attempt ledger.

    A moved contract (task record, red record or AST contract bytes) resets the memory:
    past failures describe work that no longer exists. An exhausted SAME-contract unit
    back in the queue (a --retry restore) gets exactly one informed extra attempt
    instead of a fresh blind three-session storm.
    """
    ledger = attempt_ledger.read(task["id"])
    contract = attempt_ledger.contract_hash(task)
    consumed = int(ledger.get("consumed") or 0)
    rejections = int(ledger.get("bounces") or 0)
    last_sig = ledger.get("signature") or None
    if ledger and ledger.get("contract") != contract:
        consumed, rejections, last_sig = 0, 0, None
    return ledger, contract, consumed, rejections, last_sig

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
    """Run one task. Stage 2 retries the coder with the verification log, up to MAX_TDD_RETRIES.

    invoke(feedback) -> (ok, reason): runs the agent and checks its output exists.
    verify() -> (ok, reason): for stage 2 first weaves the coder payload into the
    source tree, then re-runs the recorded test (green gate), then the build gate.
    Agent failures are not retried; only verification failures are. A `weave-reject:`
    reason is the WEAVER TOOL refusing the payload shape (the unit's code never ran),
    so it is bounced straight back to the coder without consuming a TDD attempt.

    Stage 2 additionally answers to the attempt ledger (``attempt_ledger``): attempts
    and bounces are consumed for the unit's LIFETIME under its contract, not per pass;
    a failure whose signature repeats a recorded one short-circuits the remaining
    attempts; and a restored unit starts its first session INFORMED - by the ledger's
    last failure (no payload on disk) or, when a payload survives, by a FREE
    re-verification that either closes the unit unbilled (green), closes it at zero
    sessions (failure already shown to a coder), or informs the granted attempt with
    the replayed verdict itself.
    """
    is_tdd = task["stage"] == settings.TDD_STAGE
    attempts = settings.MAX_TDD_RETRIES if task["stage"] in (settings.TDD_STAGE,
                                                             settings.ASSEMBLY_STAGE) else 1
    ledger, contract, consumed, rejections, last_sig = (
        _tdd_attempt_state(task) if is_tdd else ({}, "", 0, 0, None))
    granted_informed = False
    if is_tdd and consumed >= attempts:
        print(f"[tdd ] {task['id']} ledger holds {consumed} consumed attempts for an "
              "unchanged contract; granting one informed attempt")
        consumed = attempts - 1
        granted_informed = True
    feedback = None
    if is_tdd and last_sig and ledger.get("reason"):
        payload = settings.ROOT / "blackboard" / "coder-changes" / f"{task['id']}.json"
        if not payload.is_file():
            feedback = str(ledger["reason"])
            attempt_ledger.write(task["id"], fed=last_sig)
            print(f"[tdd ] {task['id']} no payload on disk: first session starts "
                  "informed by the ledger's last failure")
        elif granted_informed:
            # A granted informed attempt must NEVER be spent on the blind skip-agent
            # replay: it re-derives the memo verdict and burns the grant (a restored unit
            # was once charged 0 sessions there, its demand never shown to any coder).
            # Run the re-verification
            # FIRST, for free: green closes the unit unbilled (the §13.1 win), an
            # already-shown failure closes out at zero sessions, and anything else
            # INFORMS the granted attempt with the replay's own verdict.
            try:
                replay_ok, replay_reason = verify()
            except DeferredTask:
                raise                       # deferral charges nothing; the grant survives
            if replay_ok:
                attempt_ledger.clear(task["id"])
                print(f"[tdd ] {task['id']} restored re-verification: green, no session billed")
                return True, ""
            replay_sig = _failure_signature(replay_reason)
            if ledger.get("fed") and replay_sig == ledger.get("fed"):
                print(f"[tdd ] {task['id']} replay repeats an already-informed failure: "
                      "closing out with zero sessions")
                return False, f"{replay_reason} [failure already informed to a coder session]"
            feedback = str(replay_reason)
            attempt_ledger.write(task["id"], fed=replay_sig)
            print(f"[tdd ] {task['id']} replay failed on a demand never shown to the "
                  "coder: the granted attempt now runs INFORMED")
    reason = ""

    def _persist(charged, bounces, last_reason=None, sig=None):
        if not is_tdd:
            return
        fields = {"contract": contract, "consumed": charged, "bounces": bounces}
        if last_reason is not None:
            fields["reason"] = str(last_reason)[:1500]
            fields["signature"] = sig
        attempt_ledger.write(task["id"], **fields)

    # The grant is SPENT only now, at the moment the attempt actually bills a coder
    # session. Free replay paths that ran before (green close, already-shown close,
    # deferral) must NOT consume it: run5-run8 measured grants 8/3 and 9/3 on units
    # whose grants were all closed at zero sessions - the cap was being eaten by the
    # very mechanism designed to spend nothing.
    if granted_informed:
        attempt_ledger.write(task["id"],
                             grants=int((attempt_ledger.read(task["id"]).get("grants")
                                         or 0)) + 1)

    while consumed < attempts:
        ok, reason = invoke(feedback)
        if not ok:
            return False, reason
        if is_tdd:
            # a finished session may have written this unit's payload
            dispatchers.invalidate_payload_cache()
        try:
            ok, reason = verify()
        except DeferredTask:
            _persist(consumed, rejections)   # deferral charges nothing; keep the memory
            raise
        if ok:
            attempt_ledger.clear(task["id"])
            return True, ""
        if reason.startswith("weave-reject") and rejections < settings.MAX_WEAVE_REJECT_BOUNCES:
            rejections += 1
            print(f"[tdd ] {task['id']} payload rejected by the weaver (bounce "
                  f"{rejections}/{settings.MAX_WEAVE_REJECT_BOUNCES}); re-asking coder "
                  "without charging an attempt")
            _persist(consumed, rejections)
            feedback = reason
            continue
        # weave-reject past the bounce cap behaves like any gate failure: it charges
        consumed += 1
        sig = _failure_signature(reason) if is_tdd else None
        _persist(consumed, rejections, reason, sig)
        if is_tdd and sig and sig == last_sig:
            remaining = attempts - consumed
            if remaining > 0:
                print(f"[tdd ] {task['id']} gate failure repeats a recorded failure "
                      f"(same signature); not burning {remaining} further coder session(s)")
            reason = f"{reason} [failure signature identical to a previous attempt's]"
            break
        last_sig = sig
        feedback = reason
        if consumed < attempts:
            attempt_ledger.write(task["id"], fed=sig)
            print(f"[tdd ] {task['id']} verification failed (attempt {consumed}/{attempts}); "
                  "retrying coder with log")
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

def _reopen_contract_regression(result, task):
    """Contract-regression reopen (17:04 live shape): the module-wide compile error
    sits in the MAIN file of a COMPLETED unit - it wove green against an older binding
    and a later weave moved that binding under it. That file is the root defect, but a
    completed task is invisible to every deferral rule, so live peers wait on it
    forever and the drain can only stall. Hand it back to its owner's attempt budget
    (board state only - payload and ledger stay; the engine re-adjudicates honestly).
    Returns True when at least one unit was reopened."""
    if not isinstance(result, dict) or result.get("status") not in ("compile_error", "error"):
        return False
    blamed = set(result.get("blamed_files") or [])   # O1: typed blame, no text scan
    if not blamed:
        return False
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
    reopened = False
    for tid in hits[:2]:                      # bounded board churn per verdict
        if task_queue.reopen_completed(tid):
            reopened = True
    return reopened

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
