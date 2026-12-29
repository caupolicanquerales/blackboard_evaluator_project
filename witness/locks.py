"""witness locks: the O_EXCL claim, its takeover marker, release, and the PID +
heartbeat liveness rule. The lock IS the claim (ADR-002): two instances race, one
session runs. Shared by the watchers (`watchers/_lib/_locks.py` re-exports it) and by
the drain / planner wave, so every plane that touches a (role, key) excludes the others.

THE LIVENESS RULE (one function, `lock_verdict`, read by `claim` and by doctor):
  * the holder's pid is alive AND its heartbeat is within HEARTBEAT_GRACE -> never stolen,
    however old the lock is (a long session is not a dead one);
  * otherwise the historical rule: stealable once the lock is older than its own ttl
    (dead pids and legacy locks without a heartbeat)."""
import contextlib
import json
import os
import socket
import threading
import time
import uuid
from pathlib import Path

import board_paths

ROOT = Path(__file__).resolve().parents[1]
HEARTBEAT_INTERVAL = 30
HEARTBEAT_GRACE = 90


board_root = board_paths.board_root
locks_dir = board_paths.locks_dir


def pid_alive(pid):
    if not pid:
        return True                      # unreadable generation: age rules apply
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False


def _read(path):
    try:
        loaded = json.loads(Path(path).read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):
        return {}


def _lock_record(path):
    """(token, pid, age_seconds) of a lock file, or None when the file is gone.
    Unreadable or marker-less (legacy) bytes yield an empty token: still one
    observable generation - what a stealer unlinks must be the bytes it saw."""
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return None
    data = _read(path)
    return (str(data.get("token") or ""), data.get("pid"), age)


def lock_verdict(path, ttl=None):
    """(state, detail) for a lock file; states: 'live' (never stolen), 'dead-wait'
    (stealable once ttl passes), 'stale' (stealable now), 'gone'."""
    path = Path(path)
    rec = _lock_record(path)
    if rec is None:
        return ("gone", "no lock")
    data = _read(path)
    ttl = ttl if ttl is not None else (data.get("ttl") or 0)
    age = rec[2]
    beat = data.get("heartbeat")
    if beat is not None and pid_alive(rec[1]):
        since = time.time() - float(beat)
        if since <= HEARTBEAT_GRACE:
            return ("live", f"holder alive (pid {rec[1]}), heartbeat {int(since)}s ago")
    if data.get("host") == socket.gethostname() and not pid_alive(rec[1]):
        return ("stale", f"holder pid {rec[1]} is dead on this host: stealable NOW")
    if age <= ttl:
        who = "holder dead" if not pid_alive(rec[1]) else "no live heartbeat"
        return ("dead-wait", f"{who}: stealable in {int(ttl - age)}s")
    return ("stale", "holder dead or silent and past ttl: stealable NOW")


def _takeover(marker, ttl):
    """Win the sole right to steal ONE lock generation: an O_EXCL marker keyed to
    that generation's token. A marker left behind by a stealer that died mid
    takeover is itself stealable once older than ttl, so a crash never wedges a key."""
    for attempt in (0, 1):
        try:
            os.close(os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            if attempt:
                return False
            try:
                if time.time() - marker.stat().st_mtime <= ttl:
                    return False
                marker.unlink()
            except OSError:
                return False
    return False


def claim(role, key, ttl):
    """Atomic mutual exclusion: O_EXCL create wins; anything else means someone is
    working. A lock that `lock_verdict` calls stale is stolen only by the ONE process
    that wins the takeover marker for the exact token it observed, and only while the
    file still carries that token: an unlink-then-create sequence would let two
    watchers that woke on the same stale lock delete EACH OTHER's fresh claim and
    both believe they hold it."""
    ld = locks_dir()
    ld.mkdir(parents=True, exist_ok=True)
    lock = ld / f"{role}.{key}.lock"
    token = uuid.uuid4().hex
    for attempt in (0, 1):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if attempt:
                return None
            rec = _lock_record(lock)
            if rec is None:
                continue  # released between the open and the record read: retry now
            if lock_verdict(lock, ttl)[0] != "stale":
                return None
            observed = rec[0]
            marker = ld / f"{role}.{key}.{observed or 'unreadable'}.takeover"
            if not _takeover(marker, ttl):
                return None  # a rival owns this takeover: skip this tick
            try:
                fresh = _lock_record(lock)
                if fresh is None or fresh[0] == observed:
                    lock.unlink(missing_ok=True)
            finally:
                marker.unlink(missing_ok=True)
            continue
        now = time.time()
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"pid": os.getpid(), "token": token, "at": now,
                                 "ttl": ttl, "heartbeat": now,
                                 "host": socket.gethostname()}))
        return lock
    return None


def release_dead_claims():
    """The janitor: remove every lock whose verdict is 'stale' (provably dead on this
    host, or past its own ttl). Returns the released lock names."""
    released = []
    for lock in sorted(Path(locks_dir()).glob("*.lock")):
        if lock_verdict(lock)[0] == "stale":
            lock.unlink(missing_ok=True)
            released.append(lock.name)
    return released


def touch(lock):
    """Heartbeat: refresh the lock's heartbeat (and mtime) iff the file still exists."""
    lock = Path(lock)
    data = _read(lock)
    if not data:
        return False
    data["heartbeat"] = time.time()
    tmp = lock.with_name(lock.name + ".hb")
    try:
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, lock)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def heartbeat(lock, interval=HEARTBEAT_INTERVAL):
    """Daemon thread touching `lock` every `interval` seconds while the body runs."""
    stop = threading.Event()

    def beat():
        while not stop.wait(interval):
            touch(lock)

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=2)


def release(lock):
    try:
        Path(lock).unlink()
    except (OSError, TypeError):
        pass


# --- cooperative tree-lock priority for the fast deterministic tools -------------------------
# The tree lock (`stage-project.<project>`) is shared by the long LLM stage roles and the
# sub-second tool watchers (weave, green run, extract). A stage role that holds the lock and
# releases it immediately re-claims for its next unit, so the tool can starve and NO CODE is ever
# woven in a live run - a scheduling problem, stack-neutral (no language or framework is named).
# A waiting tool raises a short-lived "awaiting" marker; a stage role that wants the same project
# yields for a BOUNDED time while the marker is FRESH, giving the quick tool its window. The
# marker self-expires if a tool dies, and the yield is capped, so this can never deadlock.
AWAIT_FRESH = 20.0      # a marker older than this is treated as an abandoned tool (ignore it)


def _await_path(role, key):
    return locks_dir() / f"{role}.{key}.awaiting"


def mark_await(role, key):
    """Raise the 'a tool is waiting for this tree lock' flag (refresh the timestamp)."""
    try:
        _await_path(role, key).write_text(
            json.dumps({"pid": os.getpid(), "at": time.time()}), encoding="utf-8")
    except OSError:
        pass


def clear_await(role, key):
    try:
        _await_path(role, key).unlink(missing_ok=True)
    except OSError:
        pass


def is_awaited(role, key, max_age=AWAIT_FRESH):
    """True while some live tool has a FRESH awaiting marker for this tree lock."""
    try:
        rec = json.loads(_await_path(role, key).read_text(encoding="utf-8"))
        return (time.time() - float(rec.get("at", 0))) <= max_age
    except (OSError, ValueError, TypeError):
        return False


@contextlib.contextmanager
def claimed(pairs, ttl):
    """Claim every (role, key) pair or none: yields None on success, else the name of
    the first busy lock (nothing is held then). Heartbeats run for the whole body."""
    held = []
    busy = None
    for role, key in pairs:
        lock = claim(role, key, ttl)
        if lock is None:
            busy = f"{role}.{key}"
            break
        held.append(lock)
    if busy:
        for lock in held:
            release(lock)
        yield busy
        return
    stack = contextlib.ExitStack()
    for lock in held:
        stack.enter_context(heartbeat(lock))
    try:
        yield None
    finally:
        stack.close()
        for lock in held:
            release(lock)
