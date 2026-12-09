"""_lib park: the attempt ceiling's landing place and its release rule - a park
opens only when the recorded facts move AND, for parks that recorded blocking
verdicts, none of those verdicts survives (strictly stricter, never looser)."""
import json
import time

from ._board import ensure_dirs, parks_dir
from ._records import _atomic_write, attempts_reset, ledger


def park(role, key, facts, reason, await_=None):
    ensure_dirs()
    _atomic_write(parks_dir() / f"{role}.{key}.json",
                  json.dumps({"parked_at": time.time(), "facts": facts,
                              "await": [str(a) for a in (await_ or ())][:8],
                              "reason": str(reason)[:1800]}, indent=1))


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
