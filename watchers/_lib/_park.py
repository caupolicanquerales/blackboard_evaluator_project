"""_lib park: the attempt ceiling's landing place and its release rule - a park
opens only when the recorded facts move AND, for parks that recorded blocking
verdicts, none of those verdicts survives (strictly stricter, never looser)."""
import json
import time

from ._board import attempts_dir, ensure_dirs, family_paths, parks_dir
from ._records import _atomic_write, attempts_reset, ledger


def _current_fp(role):
    family_paths.install()
    import law_fingerprint
    return law_fingerprint.law_fp(role)


def park(role, key, facts, reason, await_=None, max_attempts=None):
    """Write the park with the facts AFTER the session, the law_fp it was judged under, and
    the `released` counter carried over from a law-driven release (see park_state)."""
    ensure_dirs()
    released = 0
    ap = attempts_dir() / f"{role}.{key}.json"
    try:
        released = int(json.loads(ap.read_text(encoding="utf-8")).get("released", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    rec = {"parked_at": time.time(), "facts": facts,
           "await": [str(a) for a in (await_ or ())][:8],
           "reason": str(reason)[:1800],
           "law_fp": _current_fp(role), "released": released}
    if max_attempts:
        rec["max_attempts"] = int(max_attempts)
    _atomic_write(parks_dir() / f"{role}.{key}.json", json.dumps(rec, indent=1))


def unpark(role, key, note=""):
    """Operator verb (board.py unpark): delete the park, reset attempts, write the ledger
    event. Returns False when there was no park."""
    path = parks_dir() / f"{role}.{key}.json"
    existed = path.is_file()
    path.unlink(missing_ok=True)
    attempts_reset(role, key)
    if existed:
        ledger("unparked", role=role, key=key, note=note or "operator unpark")
    return existed


def _law_gate(path, data, role, key):
    """Law-fingerprint rule (Rule 5/6). Legacy parks adopt the current law_fp (no mass
    release at deploy). A moved law_fp releases the park ONCE: the attempts record keeps
    one attempt in hand and a `released` counter, so a repeat failure under the same law_fp
    re-parks (park() carries the counter) and stays parked. Returns True when released."""
    cur = _current_fp(role)
    recorded = data.get("law_fp")
    if not recorded:
        data["law_fp"] = cur
        data.setdefault("released", 0)
        _atomic_write(path, json.dumps(data, indent=1))
        return False
    if recorded == cur:
        return False
    released = int(data.get("released", 0)) + 1
    mx = int(data.get("max_attempts") or 0)
    path.unlink(missing_ok=True)
    ensure_dirs()
    _atomic_write(attempts_dir() / f"{role}.{key}.json",
                  json.dumps({"attempts": max(mx - 1, 0), "last": time.time(),
                              "released": released}))
    ledger("unparked", role=role, key=key,
           note=f"law_fp moved {str(recorded)[:8]} -> {cur[:8]} (release #{released})")
    return True


def park_state(role, key, current_facts, current_await=None):
    """None when no park; 'parked' while the inputs are the SAME bytes that
    caused it (retrying them would loop); auto-UNPARK when they moved (the
    re-plan that changed the fact is exactly the fix a park waits for).

    THE AWAIT CLAUSE (2026-12-03). A park created with `await_` records the blocking
    VERDICTS that were true when it parked, and the byte rule alone is then too generous:
    the parked role re-bills on any edit to its inputs, even an edit that leaves every
    verdict standing. Live cost of that: the strategy was rewritten twice while it still
    named no stack, each rewrite moved the fact hash, each moved hash unparked the planner,
    and every one of those sessions burned itself out on the same unreadable input. So a
    park that carries verdicts lifts when the inputs moved AND none of those verdicts
    survives - strictly STRICTER than the byte rule, never looser, which means an existing
    obligation can still open a park exactly as it did before and a role can never park-spin
    faster than it used to. A park with no await clause keeps the historical byte behaviour
    exactly untouched: no other role's sequencing changes.
    """
    path = parks_dir() / f"{role}.{key}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "parked"
    if isinstance(data, dict) and _law_gate(path, data, role, key):
        return None
    recorded = [str(a) for a in (data.get("await") or [])]
    if recorded:
        still = set(recorded) & {str(a) for a in (current_await or ())}
        if still:
            # The blocker this park was created ON is still the truth: an unrelated edit to
            # some other input must not buy another session that fails the same way.
            return "parked"
        if data.get("facts") != current_facts:
            path.unlink(missing_ok=True)
            attempts_reset(role, key)
            ledger("unparked", role=role, key=key, note="blocker cleared")
            return None
        return "parked"
    if data.get("facts") != current_facts:
        path.unlink(missing_ok=True)
        attempts_reset(role, key)
        ledger("unparked", role=role, key=key, note="input facts moved")
        return None
    return "parked"
