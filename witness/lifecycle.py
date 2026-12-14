"""Cross-stage lifecycle ledger: `blackboard/lifecycle/<task-id>.json`.

The per-stage memories (`attempt_ledger`, the watcher attempt files) answer "how many tries
does THIS contract have left"; they reset when a unit goes green or its contract moves. This
ledger answers the question no reset can touch: how much has this TASK cost in total. It is
what makes the process finite - a completed unit that keeps being reopened, a quarantine that
keeps being restored, a deterministic tool that keeps failing on the same bytes all end in the
terminal `exhausted` state instead of looping.

Fields and their single writer (every mutation is a locked read-modify-write of one file):

| field             | written by                                              |
|-------------------|---------------------------------------------------------|
| sessions_billed   | `tdd_engine._drain` (the one place a session is billed) |
| charged           | `tdd_engine._execute` (a TDD attempt charged)           |
| bounces           | `tdd_engine._execute` (a free weave-reject bounce)      |
| grants            | `tdd_engine._execute` (an informed attempt granted)     |
| reopens           | `plan_board.request_reopen` (a reopen request filed)    |
| restores          | `plan_board.retry_error_tasks` (an operator restore)    |
| tool_failures     | `dispatchers` (a tool run on an input hash failed)      |
| extra / overrides | `plan_board.retry_error_tasks` with the explicit override |
| state / reason    | `mark_exhausted` / the override                         |

Stack-agnostic: it counts and stores strings.
"""
import fcntl
import json
import os
import time

import settings

EXHAUSTED_PREFIX = "exhausted:"
_FIELDS = {"sessions_billed": 0, "charged": 0, "bounces": 0, "grants": 0, "reopens": 0,
           "restores": 0, "overrides": 0, "tool_failures": {},
           "extra": {"sessions": 0, "reopens": 0, "restores": 0},
           "state": "active", "reason": ""}


def path_for(task_id):
    return settings.LIFECYCLE_DIR / f"{task_id}.json"


def read(task_id):
    """The task's ledger with every field present (a missing file is a fresh task)."""
    try:
        data = json.loads(path_for(task_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    out = json.loads(json.dumps(_FIELDS))
    out.update({k: v for k, v in data.items() if k in _FIELDS})
    out["extra"] = {**_FIELDS["extra"], **(data.get("extra") if isinstance(data.get("extra"), dict) else {})}
    out["id"] = task_id
    return out


def _update(task_id, mutate):
    """Locked read-modify-write; returns what `mutate` returned. Concurrent watchers never lose a count."""
    folder = settings.LIFECYCLE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"{task_id}.lock", "a", encoding="utf-8") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        try:
            data = read(task_id)
            result = mutate(data)
            data["updated"] = int(time.time())
            tmp = path_for(task_id).with_name(f"{task_id}.json.tmp")
            tmp.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                           encoding="utf-8")
            os.replace(tmp, path_for(task_id))
            return result
        finally:
            fcntl.flock(guard, fcntl.LOCK_UN)


def _bump(field):
    def record(task_id, amount=1):
        def mutate(data):
            data[field] = int(data.get(field) or 0) + amount
            return data[field]
        return _update(task_id, mutate)
    record.__name__ = f"record_{field}"
    return record


record_session = _bump("sessions_billed")
record_charge = _bump("charged")
record_bounce = _bump("bounces")
record_grant = _bump("grants")


def cap(task_id, name):
    """The effective hard cap: the setting plus whatever an operator override added."""
    base = {"sessions": settings.MAX_SESSIONS_PER_TASK, "reopens": settings.MAX_REOPENS,
            "restores": settings.MAX_RESTORES}[name]
    return base + int(read(task_id)["extra"].get(name) or 0)


def mark_exhausted(task_id, reason):
    text = str(reason)
    if not text.startswith(EXHAUSTED_PREFIX):
        text = f"{EXHAUSTED_PREFIX} {text}"

    def mutate(data):
        data["state"], data["reason"] = "exhausted", text[:400]
    _update(task_id, mutate)
    return text


def is_exhausted(task_id):
    return read(task_id)["state"] == "exhausted"


def session_block(task_id):
    """Reason a NEW billed session may not start (and the task is marked exhausted), else None."""
    data = read(task_id)
    limit = cap(task_id, "sessions")
    if data["state"] == "exhausted" or data["sessions_billed"] >= limit:
        return mark_exhausted(task_id, f"{data['sessions_billed']} billed sessions reached the "
                                       f"per-task cap of {limit} (MAX_SESSIONS_PER_TASK)")
    return None


def try_reopen(task_id):
    """Atomically take one reopen of a COMPLETED unit; False when its reopen budget is spent."""
    def mutate(data):
        limit = settings.MAX_REOPENS + int(data["extra"].get("reopens") or 0)
        if int(data["reopens"]) >= limit:
            return False
        data["reopens"] = int(data["reopens"]) + 1
        return True
    return _update(task_id, mutate)


def restore_block(task_id, override=False):
    """Reason an operator restore is refused, else None. `override` is the explicit budget grant."""
    data = read(task_id)
    if override:
        return None
    if data["state"] == "exhausted":
        return (f"{task_id} is exhausted ({data['reason'] or 'hard cap hit'}); "
                "restore with --override-budget to grant a fresh budget")
    if data["restores"] >= cap(task_id, "restores"):
        return (f"{task_id} was restored {data['restores']} time(s), the MAX_RESTORES cap; "
                "restore with --override-budget to grant a fresh budget")
    return None


def record_restore(task_id):
    return _bump("restores")(task_id)


def apply_override(task_id):
    """Operator budget override: a fresh full budget on every cap, state back to active."""
    def mutate(data):
        data["overrides"] = int(data["overrides"]) + 1
        data["extra"]["sessions"] = int(data["extra"].get("sessions") or 0) + settings.MAX_SESSIONS_PER_TASK
        data["extra"]["reopens"] = int(data["extra"].get("reopens") or 0) + settings.MAX_REOPENS
        data["extra"]["restores"] = int(data["extra"].get("restores") or 0) + settings.MAX_RESTORES
        data["tool_failures"] = {}
        data["state"], data["reason"] = "active", ""
    _update(task_id, mutate)


def tool_block(task_id, tool, input_hash):
    """Reason a tool must not run again on these exact bytes, else None. A deterministic tool
    that failed on an input fails identically on a rerun: one rerun is allowed (infra flake),
    then the input is refused. A success never counts."""
    failures = int(read(task_id)["tool_failures"].get(f"{tool}:{input_hash}") or 0)
    if failures >= 1 + settings.MAX_TOOL_RERUNS:
        return (f"{tool} already failed {failures} time(s) on this exact input "
                f"(MAX_TOOL_RERUNS={settings.MAX_TOOL_RERUNS}); an identical rerun cannot differ - "
                "change the input")
    return None


def tool_record(task_id, tool, input_hash, ok):
    """Record a run on an input. `ok=None` (an infrastructure fault: the tool never judged the
    input) counts for nothing - the bytes were not refused, the environment was."""
    if ok is None:
        return
    key = f"{tool}:{input_hash}"

    def mutate(data):
        if ok:
            data["tool_failures"].pop(key, None)
        else:
            data["tool_failures"][key] = int(data["tool_failures"].get(key) or 0) + 1
    _update(task_id, mutate)
