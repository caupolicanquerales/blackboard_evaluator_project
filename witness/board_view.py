"""board_view - the ONE read-only view of the swarm plane of a board: parks, locks, attempts
and the ledger (`swarm.jsonl`).

`witness/status.py` (the operator's cumulative counters) and `watchers/doctor.py` (the
X-ray) used to read different slices of the same directories, so two tools asked about one
board could print different truths. Both now render from here, so their park/lock counts
cannot differ. Every function resolves the board AT CALL TIME (`board_paths`) and writes
nothing.
"""
import json
import time
from pathlib import Path

import board_paths
import locks


def _json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _split(name):
    """('role', 'key') of a '<role>.<key>.<ext>' state file name."""
    parts = name.split(".")
    return (parts[0], parts[1]) if len(parts) >= 3 else (parts[0], "")


def parks(role=None):
    """Every park on the board: [{name, role, key, reason, law_fp, released, await}]."""
    out = []
    folder = board_paths.parks_dir()
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        who, key = _split(path.name)
        if role and who != role:
            continue
        rec = _json(path)
        out.append({"name": path.name, "role": who, "key": key,
                    "reason": str(rec.get("reason") or ""),
                    "law_fp": str(rec.get("law_fp") or "legacy"),
                    "released": int(rec.get("released") or 0),
                    "await": [str(a) for a in (rec.get("await") or [])]})
    return out


def locks_held(role=None):
    """Every lock on the board: [{name, role, key, verdict, detail, age, ttl}]."""
    out = []
    folder = board_paths.locks_dir()
    for path in sorted(folder.glob("*.lock")) if folder.is_dir() else []:
        who, key = _split(path.name)
        if role and who != role:
            continue
        verdict, detail = locks.lock_verdict(path)
        try:
            age = int(time.time() - path.stat().st_mtime)
        except OSError:
            age = -1
        out.append({"name": path.name, "role": who, "key": key, "verdict": verdict,
                    "detail": detail, "age": age, "ttl": _json(path).get("ttl") or 0})
    return out


def attempts():
    """Every attempt record: [{name, role, key, attempts, crashes}]."""
    out = []
    folder = board_paths.attempts_dir()
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        who, key = _split(path.name)
        rec = _json(path)
        out.append({"name": path.name, "role": who, "key": key,
                    "attempts": int(rec.get("attempts") or 0),
                    "crashes": int(rec.get("crashes") or 0)})
    return out


def ledger_lines():
    path = board_paths.ledger_dir() / "swarm.jsonl"
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def ledger_tail(n=10):
    """The last N ledger lines as dicts; a line that does not parse is {'raw': line}."""
    out = []
    for line in (ledger_lines()[-n:] if n > 0 else []):
        try:
            out.append(json.loads(line))
        except ValueError:
            out.append({"raw": line})
    return out


def counts():
    return {"parks": len(parks()), "locks": len(locks_held()),
            "attempts": len(attempts()), "ledger": len(ledger_lines())}


def summary_line():
    c = counts()
    return (f"swarm plane at {board_paths.board_root()}: parks {c['parks']}   "
            f"locks {c['locks']}   attempts {c['attempts']}   ledger {c['ledger']} line(s)")


def render(tail=5):
    """The plane as printable lines (status.py appends them, doctor prints the same rows)."""
    lines = [summary_line()]
    for lk in locks_held():
        label = {"live": "LIVE (never stolen)", "dead-wait": "WAITING",
                 "stale": "STEALABLE NOW"}.get(lk["verdict"], lk["verdict"])
        lines.append(f"  lock {lk['name']}: {label} - {lk['detail']}, "
                     f"age {lk['age']}s / ttl {lk['ttl']}s")
    for pk in parks():
        lines.append(f"  park {pk['name']}: law_fp {pk['law_fp'][:8]} released "
                     f"{pk['released']} - {pk['reason'][:160]}")
        for a in pk["await"][:2]:
            lines.append(f"      awaiting: {a[:200]}")
    for e in ledger_tail(tail):
        if "raw" in e:
            lines.append(f"  ledger (unparseable): {e['raw'][:80]}")
        else:
            lines.append(f"  ledger {e.get('ts')} {str(e.get('event', '')):8s} {e.get('role')} "
                         f"{e.get('key') or ''} {(e.get('note') or '')[:80]}")
    return lines
