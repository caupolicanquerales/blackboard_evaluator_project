"""_lib locks: the O_EXCL claim, its takeover marker, and release. The lock IS
the claim (ADR-002): two instances race, one session runs, a dead holder's lock
is stolen only past its own ttl and only by the winner of the marker."""
import json
import os
import time
import uuid
from pathlib import Path

from ._board import ensure_dirs, locks_dir


# ------------------------------------------------------------------ primitives

def _lock_record(path):
    """(token, pid, age_seconds) of a lock file, or None when the file is gone.
    Unreadable or marker-less (legacy) bytes yield an empty token: still one
    observable generation - what a stealer unlinks must be the bytes it saw."""
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return None
    data = {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded
    except (OSError, ValueError):
        pass
    return (str(data.get("token") or ""), data.get("pid"), age)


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
    working. A stale lock (older than ttl) is stolen only by the ONE process that
    wins the takeover marker for the exact token it observed, and only while the
    file still carries that token: the old unlink-then-create sequence let two
    watchers that woke on the same stale lock delete EACH OTHER's fresh claim and
    both believe they hold it. The token makes generations distinguishable; the
    marker serializes stealers of one generation; the post-marker re-read refuses
    to delete bytes the stealer never observed."""
    ensure_dirs()
    lock = locks_dir() / f"{role}.{key}.lock"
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
            if rec[2] <= ttl:
                return None
            observed = rec[0]
            marker = locks_dir() / f"{role}.{key}.{observed or 'unreadable'}.takeover"
            if not _takeover(marker, ttl):
                return None  # a rival owns this takeover: skip this tick
            try:
                fresh = _lock_record(lock)
                # unlink ONLY the generation that was observed dead; if a takeover
                # landed between the observation and the marker, these bytes are not
                # ours to remove (fresh None: the file is already gone - nothing to do)
                if fresh is None or fresh[0] == observed:
                    lock.unlink(missing_ok=True)
            finally:
                marker.unlink(missing_ok=True)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"pid": os.getpid(), "token": token, "at": time.time(),
                                 "ttl": ttl}))
        return lock
    return None


def release(lock):
    try:
        Path(lock).unlink()
    except (OSError, TypeError):
        pass
