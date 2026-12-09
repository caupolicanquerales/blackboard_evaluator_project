"""_lib locks: re-export of witness/locks.py (the O_EXCL claim, its takeover marker,
release, PID + heartbeat liveness). The primitives live in the witness so the drain and
the planner wave exclude the watchers through the very same lock files."""
from ._board import ensure_dirs, _law_paths

_law_paths()
import locks as _w  # noqa: E402

_lock_record = _w._lock_record
_takeover = _w._takeover
release = _w.release
touch = _w.touch
heartbeat = _w.heartbeat
lock_verdict = _w.lock_verdict
HEARTBEAT_GRACE = _w.HEARTBEAT_GRACE


def claim(role, key, ttl):
    ensure_dirs()
    return _w.claim(role, key, ttl)
