"""tdd_stage2 - the event-driven green phase (stage 2), shared by its four watchers.

The retired `execute_with_tdd` loop (`invoke -> weave -> gate -> retry`) lived inside one
process under one lock. Each step is now an artifact on the board and each artifact has its own
watcher, so no process calls another and every step is claimed, tracked and billed alone:

    agent-coder    writes   coder-changes/<T2>.json            (the LLM session; only paid step)
    tool-code-weaver  wakes on a payload whose sha has no weave-results/<T2>.json  -> weaves it
    green-gate     wakes on a woven payload with no verdict    -> green-verdicts/<T2>.json,
                   moves the unit to complete/ or charges the attempt ledger (the ONLY writer of both)
    agent-coder    wakes again on a red verdict / bounced payload that carries feedback

This module holds the pure board predicates (what is owed, what is stale) and the single
decision procedure `charge_failure` - the attempt-ledger semantics of the old loop: contract
scoped budget, failure-signature short circuit, informed grants capped by MAX_INFORMED_GRANTS.
"""
import hashlib
import json
import os
import re
import time
from pathlib import Path

import attempt_ledger
import lifecycle
import settings
import task_queue
import workspace

ATTEMPTS = None  # resolved at call time: settings.MAX_TDD_RETRIES


# --------------------------------------------------------------------------- bytes
def _read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def sha_bytes(*chunks):
    digest = hashlib.sha256()
    for chunk in chunks:
        digest.update(chunk if isinstance(chunk, bytes) else str(chunk).encode("utf-8", "ignore"))
        digest.update(b"\x00")
    return digest.hexdigest()


def sha_file(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _file_bytes(path):
    try:
        return Path(path).read_bytes()
    except OSError:
        return b"<absent>"


def _env(key):
    if os.environ.get(key):
        return os.environ[key]
    env_file = settings.ROOT / ".env"
    try:
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = (part.strip() for part in line.split("=", 1))
                if name == key:
                    return value
    except OSError:
        pass
    return ""


def jar_sha(kind):
    """Identity of the tool's executable ("ast" | "weaver"): a rebuilt jar is a new input."""
    prefix = {"ast": "AST", "weaver": "WEAVER"}[kind]
    root = _env(f"{prefix}_TOOL_ROOT")
    name = _env(f"{prefix}_JAR_NAME")
    if not root:
        return "no-tool-root"
    base = Path(root)
    base = base if base.is_absolute() else settings.ROOT / base
    jar = base if base.is_file() else base / "target" / name
    digest = sha_file(jar)
    return digest[:16] if digest else "no-jar"


# --------------------------------------------------------------------------- ast contract
def tester_id_of(task):
    for dep in task.get("dependsOn") or []:
        if str(dep).startswith("T1-"):
            return str(dep)
    return None


def red_record_valid(t1_id):
    """An engine-stamped, executed, legitimate red record (the tester's close-out sealed it)."""
    import red_guard
    record = _read_json(settings.RED_PHASE_DIR / f"{t1_id}.json")
    return bool(record and record.get("executed") is True and record.get("engine_verified")
                and record.get("test_sha256") and record.get("status") in red_guard.VALID_RED)


def ast_inputs_sha(t1_task, index=None):
    """sha256(test || red record || production file || tool jar): what the extractor reads."""
    index = index if index is not None else task_queue.load_index(include_error=True)
    project = t1_task.get("project", "")
    production = b"<none>"
    for peer in index.values():
        if peer.get("stage") == settings.TDD_STAGE and t1_task["id"] in (peer.get("dependsOn") or []):
            production = _file_bytes(workspace.task_path(project, peer.get("path", "")))
            break
    return sha_bytes(_file_bytes(workspace.task_path(project, t1_task.get("path", ""))),
                     _file_bytes(settings.RED_PHASE_DIR / f"{t1_task['id']}.json"),
                     production, jar_sha("ast"))


def ast_context_valid(t1_id, index=None):
    """The unit's AST contract exists, holds a contract, and was extracted from CURRENT inputs."""
    import dispatchers
    if dispatchers.ast_file_problem(t1_id):
        return False
    index = index if index is not None else task_queue.load_index(include_error=True)
    t1 = index.get(t1_id)
    data = _read_json(settings.AST_CONTEXT_DIR / f"{t1_id}.json") or {}
    return bool(t1) and data.get("inputs_sha") == ast_inputs_sha(t1, index)


# --------------------------------------------------------------------------- payload / weave / verdict
def payload_path(task_id):
    return settings.CODER_CHANGES_DIR / f"{task_id}.json"


def payload_sha(task_id):
    return sha_file(payload_path(task_id))


def payload_schema_problem(task_id):
    data = _read_json(payload_path(task_id))
    if data is None:
        return "payload is not a JSON object"
    missing = [key for key in ("targetFile", "export", "method", "body") if not isinstance(data.get(key), str)]
    return f"payload lacks string field(s): {', '.join(missing)}" if missing else None


def weave_result(task_id):
    return _read_json(settings.WEAVE_RESULTS_DIR / f"{task_id}.json") or {}


def verdict(task_id):
    return _read_json(settings.GREEN_VERDICTS_DIR / f"{task_id}.json") or {}


def write_verdict(task, status, reason="", **extra):
    settings.GREEN_VERDICTS_DIR.mkdir(parents=True, exist_ok=True)
    record = {"task_id": task["id"], "payload_sha": payload_sha(task["id"]), "status": status,
              "reason": str(reason)[:1500], "at": int(time.time()), **extra}
    path = settings.GREEN_VERDICTS_DIR / f"{task['id']}.json"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return record


def tree_fingerprint(task):
    import test_gate
    return test_gate._tree_fingerprint(workspace.project_root_for(task.get("project", "")))


# --------------------------------------------------------------------------- the attempt ledger
def failure_signature(reason):
    """Digit-normalized identity of a gate failure: the defect, not the line numbers."""
    return " ".join(re.sub(r"\d+", "#", str(reason or "")).split()).lower()[:1200]


def ledger_state(task):
    """(ledger, contract, consumed, bounces, last_signature): a moved contract resets the memory."""
    ledger = attempt_ledger.read(task["id"])
    contract = attempt_ledger.contract_hash(task)
    consumed, bounces = int(ledger.get("consumed") or 0), int(ledger.get("bounces") or 0)
    last = ledger.get("signature") or None
    if ledger and ledger.get("contract") != contract:
        consumed, bounces, last = 0, 0, None
        if ledger.get("grants"):
            attempt_ledger.write(task["id"], grants=0)     # grants are per contract
            ledger = {**ledger, "grants": 0}
    return ledger, contract, consumed, bounces, last


def record_bounce(task):
    """The weaver bounced the payload: True while the free-bounce budget (per contract) allows it."""
    _ledger, contract, consumed, bounces, _last = ledger_state(task)
    if bounces >= settings.MAX_WEAVE_REJECT_BOUNCES:
        return False
    attempt_ledger.write(task["id"], contract=contract, consumed=consumed, bounces=bounces + 1)
    lifecycle.record_bounce(task["id"])
    return True


def charge_failure(task, reason):
    """Charge one failed attempt. Returns ("retry", feedback) or ("quarantine", detail).

    The old loop's rules, unchanged: attempts are per CONTRACT (MAX_TDD_RETRIES), a failure whose
    signature repeats a recorded one ends the unit early, and the lifecycle ledger counts the charge.
    """
    _ledger, contract, consumed, bounces, last = ledger_state(task)
    signature = failure_signature(reason)
    consumed += 1
    lifecycle.record_charge(task["id"])
    repeated = bool(last) and signature == last
    attempt_ledger.write(task["id"], contract=contract, consumed=consumed, bounces=bounces,
                         reason=str(reason)[:1500], signature=signature)
    if repeated and consumed < settings.MAX_TDD_RETRIES:
        return "quarantine", (f"TDD failed after {settings.MAX_TDD_RETRIES} attempts: {reason} "
                              "[failure signature identical to a previous attempt's]")
    if consumed >= settings.MAX_TDD_RETRIES:
        return "quarantine", f"TDD failed after {settings.MAX_TDD_RETRIES} attempts: {reason}"
    return "retry", str(reason)


def informed_state(task):
    """What a restored/failed unit owes its next coder session: ("session", feedback) | ("quarantine", detail).

    Below the budget the last failure rides as feedback. At the budget, an unchanged contract gets ONE
    informed attempt per grant (capped by MAX_INFORMED_GRANTS, enforced HERE so no restore path
    bypasses it) - unless the failure was already shown to a coder on an unmoved world.
    """
    import test_gate
    ledger, _contract, consumed, _bounces, _last = ledger_state(task)
    reason = str(ledger.get("reason") or "") or None
    shown = bool(ledger.get("signature")) and ledger.get("fed") == ledger.get("signature")
    if consumed < settings.MAX_TDD_RETRIES:
        return "session", (None if shown else reason)
    if shown and not test_gate.verdict_tree_stale(task):
        return "quarantine", f"{reason} [failure already informed to a coder session]"
    grants = int(ledger.get("grants") or 0)
    if grants >= settings.MAX_INFORMED_GRANTS:
        return "quarantine", lifecycle.mark_exhausted(
            task["id"], f"{grants} informed grants already spent on this contract "
                        f"(MAX_INFORMED_GRANTS={settings.MAX_INFORMED_GRANTS}); needs a new contract "
                        "or an operator budget override")
    attempt_ledger.write(task["id"], consumed=settings.MAX_TDD_RETRIES - 1, grants=grants + 1)
    lifecycle.record_grant(task["id"])
    return "session", reason


def mark_fed(task):
    ledger = attempt_ledger.read(task["id"])
    if ledger.get("signature"):
        attempt_ledger.write(task["id"], fed=ledger["signature"])


# --------------------------------------------------------------------------- unit outcomes
def queued_task(task_id):
    """The task record while it is still QUEUED (a completed or quarantined unit is nobody's wake)."""
    file = next(iter(settings.QUEUE_DIR.glob(f"{task_id}-*.json")), None)
    return _read_json(file) if file is not None else None


def _queue_file(task_id):
    return next(iter(settings.QUEUE_DIR.glob(f"{task_id}-*.json")), None)


def complete_unit(task):
    """Move a green unit to complete/: the green gate is the ONLY caller."""
    file = _queue_file(task["id"])
    if file is not None:
        file.replace(settings.COMPLETE_DIR / file.name)
    attempt_ledger.clear(task["id"])
    print(f"[done] {task['id']}")


def quarantine_unit(task, detail):
    """Quarantine a failed stage-2 unit exactly as the retired drain did: record, rollback, cascade."""
    import dispatchers
    import tdd_engine
    file = _queue_file(task["id"])
    if file is None:
        return False
    harmless = tdd_engine._payload_proven_harmless(task)
    if harmless:
        detail = (detail + " [WOVEN-CLEAN: payload compiles and the suite completes with it in the "
                           "tree - left woven for peers; only this unit's own tests are red]")
    kept, _complete = task_queue.load_valid_tasks()
    by_id = {t["id"]: t for _f, t in kept}
    files = {t["id"]: f for f, t in kept}
    dependents = {}
    for _f, t in kept:
        for dep in t.get("dependsOn") or []:
            dependents.setdefault(dep, []).append(t["id"])
    remaining = set(by_id) - {task["id"]}
    task_queue.send_to_error(file, detail, task)
    print(f"[fail] {task['id']}: {detail}")
    if not harmless and not str(detail).startswith("dependsOn"):
        if dispatchers.revert_weave(task, discard_payload=True):
            notice = tdd_engine._surface_rollback_hole(task)
            if notice:
                print(f"[hole  ] {task['id']}:{notice}")
                tdd_engine._note_on_quarantine(task["id"], notice)
        else:
            tdd_engine._warn_unrevertable_poison(task)
    elif harmless:
        print(f"[keep ] {task['id']}: payload stays woven - reverting would hole every file that "
              "imports this unit's types")
    tdd_engine.quarantine_dependents(task["id"], by_id, files, dependents, remaining)
    return True
