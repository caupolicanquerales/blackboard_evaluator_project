"""_lib records: the append-only ledger line (flock-serialized) and the atomic
state files (attempt counters) - a reader sees the old record or the new one,
never half of either."""
import fcntl
import json
import os
import time

from ._board import attempts_dir, ensure_dirs, ledger_dir


def log(message, **kwargs):
    """The one stamped, flushed console line (replaces the drain's monkey-patched
    `builtins.print`): a tagged `[phase] ...` message gets a wall clock so a resume's replay
    and live progress are distinguishable; the flush means a stopped run loses no line."""
    kwargs.setdefault("flush", True)
    text = str(message)
    print((time.strftime("%H:%M:%S") + " " + text) if text.lstrip().startswith("[") else text,
          **kwargs)


def _atomic_write(path, text):
    """Sibling temp file + os.replace: a reader sees the OLD record or the NEW one,
    never half of either. A plain write_text() truncates in place, so a watcher
    killed mid-write used to leave torn JSON - which park_state() then misreads as
    'parked' (a silent lockout) while attempts_bump() silently resets the counter
    (a retry storm past the ceiling). State files must not depend on the writer's
    death being polite."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def attempts_bump(role, key):
    ensure_dirs()
    path = attempts_dir() / f"{role}.{key}.json"
    data = {"attempts": 0}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {"attempts": 0}
    data["attempts"] = int(data.get("attempts", 0)) + 1
    data["last"] = time.time()
    data.pop("inflight", None)   # the outcome is recorded: the session did not crash
    _atomic_write(path, json.dumps(data))
    return data["attempts"]


def attempts_peek(role, key):
    """(attempts, crashes) recorded so far; legacy files lack crashes."""
    try:
        data = json.loads((attempts_dir() / f"{role}.{key}.json").read_text(encoding="utf-8"))
        return int(data.get("attempts", 0)), int(data.get("crashes", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0, 0


def attempts_mark_inflight(role, key):
    """Claim time: record that a session is starting WITHOUT counting an attempt. A record
    still inflight when the next claim arrives means the holder died before an outcome
    (stale-lock crash): that is counted in `crashes`, never as a spent attempt.
    Returns (attempts, crashes)."""
    ensure_dirs()
    path = attempts_dir() / f"{role}.{key}.json"
    data = {"attempts": 0, "last": time.time()}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, json.JSONDecodeError):
            pass
    data.setdefault("attempts", 0)
    data.setdefault("last", time.time())
    if data.get("inflight"):
        data["crashes"] = int(data.get("crashes", 0)) + 1
    data["inflight"] = time.time()
    _atomic_write(path, json.dumps(data))
    return int(data["attempts"]), int(data.get("crashes", 0))


def attempts_reset(role, key):
    for suffix in (".json", ".last-refusal.txt"):
        try:
            (attempts_dir() / f"{role}.{key}{suffix}").unlink()
        except FileNotFoundError:
            pass


def repeated_refusal(role, key, reason):
    """True when the previous refusal of this key carried the SAME verdict text: a session
    that fails identically twice has diagnosed a blocker a third session cannot move."""
    path = attempts_dir() / f"{role}.{key}.last-refusal.txt"
    try:
        previous = path.read_text(encoding="utf-8")
    except OSError:
        previous = None
    try:
        path.write_text(reason, encoding="utf-8")
    except OSError:
        pass
    return previous == reason

def ledger(event, role=None, key=None, **fields):
    """One JSON line per transition. The append is serialized under a LOCK_EX
    flock: concurrent watchers that finish the same instant still land whole
    lines, never interleaved halves of two records."""
    ensure_dirs()
    line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event,
            "role": role, "key": str(key) if key is not None else None}
    line.update({k: v for k, v in fields.items() if v is not None})
    record = json.dumps(line, ensure_ascii=False) + "\n"
    with open(ledger_dir() / "swarm.jsonl", "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            fh.write(record)
            fh.flush()
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)
