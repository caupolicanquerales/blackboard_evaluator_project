"""tdd_stage2 - the event-driven green phase (stage 2), shared by its four watchers.

The `execute_with_tdd` loop (`invoke -> weave -> gate -> retry`) would live inside one
process under one lock. Each step is now an artifact on the board and each artifact has its own
watcher, so no process calls another and every step is claimed, tracked and billed alone:

    agent-coder    writes   coder-changes/<T2>.json            (the LLM session; only paid step)
    tool-code-weaver  wakes on a payload whose sha has no weave-results/<T2>.json  -> weaves it
    green-gate     wakes on a woven payload with no verdict    -> green-verdicts/<T2>.json, and is
                   the ONLY writer of the unit's `complete/` move. The attempt charge and the verdict
                   go through THIS module's `charge_failure` / `write_verdict` (the single writers of
                   `consumed` and green-verdicts/), called by whichever role detects the failure:
                   green-gate for a gate verdict, agent-coder for its own no-payload/unchanged session
                   (disjoint failures - never charged twice).
    agent-coder    wakes again on a red verdict / bounced payload that carries feedback

This module holds the pure board predicates (what is owed, what is stale) and the single
decision procedure `charge_failure` - the attempt-ledger semantics: contract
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
import stacks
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


def tool_sha(kind):
    """Identity of the tool's executable ("ast" | "weaver"): a rebuilt artifact is a new input."""
    prefix = {"ast": "AST", "weaver": "WEAVER"}[kind]
    root = _env(f"{prefix}_TOOL_ROOT")
    name = _env(f"{prefix}_JAR_NAME")
    if not root:
        return "no-tool-root"
    base = Path(root)
    base = base if base.is_absolute() else settings.ROOT / base
    candidates = [base] if base.is_file() else (
        [base / folder / name for folder in ("", *stacks.BUILD_OUTPUT_DIRS)] if name else [])
    digest = next((d for d in map(sha_file, candidates) if d), None)
    identities = [digest or "no-artifact"]
    if kind == "ast":
        python_root = _env("AST_PYTHON_TOOL_ROOT")
        if python_root:
            python_base = Path(python_root)
            python_base = python_base if python_base.is_absolute() else settings.ROOT / python_base
            python_files = sorted(
                path for path in python_base.rglob("*")
                if path.is_file() and path.suffix in (".py", ".toml")
                and not any(part in {".venv", "__pycache__", ".git"} for part in path.parts)
            )
            identities.extend(sha_file(path) or "<absent>" for path in python_files)
    return sha_bytes(*identities)[:16] if len(identities) > 1 else identities[0][:16]


def weaver_identity():
    """Identity of the whole weaver: its executable AND the dispatcher that drives it. A fix in
    either makes an earlier refusal of the same payload worth re-judging."""
    scripts = sorted(settings.CODE_WEAVER_DISPATCHER.parent.rglob("*.py"))
    python_root = _env("WEAVER_PYTHON_TOOL_ROOT")
    tool_files = []
    if python_root:
        base = Path(python_root)
        base = base if base.is_absolute() else settings.ROOT / base
        tool_files = sorted(
            path for path in base.rglob("*")
            if path.is_file() and path.suffix in (".py", ".toml")
            and not any(part in {".venv", "__pycache__", ".git"} for part in path.parts)
        )
    return sha_bytes(tool_sha("weaver"), *(sha_file(p) for p in (*scripts, *tool_files)))[:16]


def rejection_is_stale(result):
    """True when a weave result refused its payload under a DIFFERENT weaver than today's."""
    return (result.get("outcome") in ("payload_invalid", "rejected_charged")
            and bool(result.get("weaver_sha")) and result["weaver_sha"] != weaver_identity())


def discard_stale_verdict(task_id):
    """Drop the verdict a stale rejection produced, so the gate judges the re-woven payload."""
    if rejection_is_stale(weave_result(task_id)) and verdict(task_id).get("payload_sha") == payload_sha(task_id):
        (settings.GREEN_VERDICTS_DIR / f"{task_id}.json").unlink(missing_ok=True)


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
    """sha256(test || red record || production file || tool artifact): what the extractor reads."""
    index = index if index is not None else task_queue.load_index(include_error=True)
    project = t1_task.get("project", "")
    production = b"<none>"
    for peer in index.values():
        if peer.get("stage") == settings.TDD_STAGE and t1_task["id"] in (peer.get("dependsOn") or []):
            production = _file_bytes(workspace.task_path(project, peer.get("path", "")))
            break
    return sha_bytes(_file_bytes(workspace.task_path(project, t1_task.get("path", ""))),
                     _file_bytes(settings.RED_PHASE_DIR / f"{t1_task['id']}.json"),
                     production, tool_sha("ast"))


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
    missing = [key for key in ("targetFile", "export") if not isinstance(data.get(key), str)]
    if missing:
        return f"payload lacks string field(s): {', '.join(missing)}"
    channels = ("members", "declarations", "operations", "imports", "decorators", "bases")
    if any(isinstance(data.get(key), list) and data[key] for key in channels):
        return None
    if any(isinstance(data.get(key), str) and data[key].strip() for key in ("method", "body")):
        return None
    return "payload has no content channel"


def weave_result(task_id):
    return _read_json(settings.WEAVE_RESULTS_DIR / f"{task_id}.json") or {}


def verdict(task_id):
    return _read_json(settings.GREEN_VERDICTS_DIR / f"{task_id}.json") or {}


# ---------------------------------------------------------------------------- OWNERSHIP
# Single-writer discipline for the stage-2 outcome artifacts. The WRITES are each one function
# here; the CALLS come from whichever role detects the failure, and the two paths are disjoint:
#
#   complete/ move   -> complete_unit  -> ONLY green-gate (a gate green). Stages 0/1/3/4 complete
#                       through their own drain, never this function.
#   attempt `consumed` -> charge_failure -> green-gate (a gate red) OR agent-coder (its own
#                       no-payload / unchanged session). Disjoint failures: never charged twice.
#   green-verdicts/  -> write_verdict  -> green-gate (adjudication) OR agent-coder (its own
#                       session failure recorded as a red).
#
# So green-gate is the sole writer of the `complete/` move; the charge and the verdict are written
# by one function each, invoked by the detecting role. The exclusive, must-not-race invariant is the
# `complete/` move, and that is green-gate's alone.

def write_verdict(task, status, reason="", **extra):
    """The single writer of `green-verdicts/<T2>.json`. Called by the role that DETECTS a stage-2
    outcome: green-gate for a gate verdict (green/red/deferred/quarantined), agent-coder for a
    session failure it caught itself (no payload / unchanged payload). See OWNERSHIP above."""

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

    Attempts are per CONTRACT (MAX_TDD_RETRIES), a failure whose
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
    """Quarantine a failed stage-2 unit: record, rollback, cascade."""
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


# --------------------------------------------------------------------------- operator isolation
def poisoned_test_rel(record):
    """This unit's frozen test (its T1's `test_path`): the file whose references to the unit's
    now-absent class keep the module from compiling once the unit is quarantined."""
    t1 = tester_id_of(record)
    if not t1:
        return None
    red = _read_json(settings.RED_PHASE_DIR / f"{t1}.json") or {}
    return red.get("test_path") or None


def isolate_domain(project, apply=False, note=""):
    """Operator verb (`board.py isolate-domain`): unblock a domain whose sibling is permanently
    exhausted, so the healthy units can gate.

    A quarantined sibling whose payload was discarded leaves its frozen test in the module, and
    that test references the sibling's absent class - so the module cannot compile and every healthy
    sibling is held forever. The one-wave gate is correct to hold, but it is silent.
    This marks each such sibling ISOLATED (green-gate stops holding on it) and, with `--apply`,
    MOVES its frozen test aside to `<project>/.isolated/` so the module compiles without it. The
    move is recorded on the sibling's error record (`isolated_test` / `isolated_test_backup`), so it
    is reversible by hand. Returns report lines; a dry-run (the default) changes nothing.
    """
    report = []
    root = workspace.project_root_for(project)
    for f in sorted(settings.ERROR_DIR.glob(f"T2-*-{project}.json")):
        pid = f.name.split("-")[0] + "-" + f.name.split("-")[1]
        record = _read_json(f) or {}
        if record.get("isolated") or (settings.CODER_CHANGES_DIR / f"{pid}.json").is_file():
            continue
        test_rel = poisoned_test_rel(record)
        moved = None
        if apply and test_rel:
            test_abs = root / test_rel
            if test_abs.is_file():
                isolated_dir = root / ".isolated"
                isolated_dir.mkdir(exist_ok=True)
                backup = isolated_dir / Path(test_rel).name
                test_abs.replace(backup)
                moved = backup
        record["isolated"] = True
        record["isolated_note"] = str(note or "")
        if test_rel:
            record["isolated_test"] = test_rel
        if moved is not None:
            record["isolated_test_backup"] = str(moved)
        state = "exhausted" if record.get("exhausted") else "quarantined"
        if apply:
            f.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            report.append(f"ISOLATED {pid} ({state})"
                          + (f": moved {test_rel} -> {moved}" if moved else ""))
        else:
            report.append(f"WOULD-ISOLATE {pid} ({state})"
                          + (f": would move {test_rel} to .isolated/" if test_rel else ""))
    if not report:
        report.append(f"no quarantined payloadless sibling holds {project} (nothing to isolate)")
    return report
