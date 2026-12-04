# --- M8: the AWAIT clause (2026-12-03). The strategy was rewritten twice while it still
#         named no `tech_stack`; each rewrite moved the fact hash, each moved hash unparked
#         the wave, and every one of those sessions died on the same unreadable input. A
#         park now records the blocking VERDICTS and lifts on bytes-moved AND verdict-gone,
#         which is STRICTLY STRICTER than the byte rule - never looser - so no role can
#         park-spin faster than before and no new obligation is blinded to a fix.
_m8_role, _m8_key = agents["strategy"].role, "strategies"
_m8_facts = agents["strategy"].facts(_m8_key)
_m8_verdict = ("execution-strategy-ai-chat-agent.json names no stack language: the planner "
               "resolves the tech-stack skill from it")
_m8_park = BOARD / "parked" / f"{_m8_role}.{_m8_key}.json"
_m8_saved = _m8_park.read_bytes() if _m8_park.is_file() else None
_lib.park(_m8_role, _m8_key, _m8_facts, "gauntlet: stackless strategy", [_m8_verdict])
check("M8a moving bytes while the SAME verdict still stands keeps the park shut (a retry "
      "cannot help; the fact hash alone used to buy another billed session per rewrite)",
      _lib.park_state(_m8_role, _m8_key, dict(_m8_facts, moved="sha256:1"),
                      [_m8_verdict]) == "parked" and _m8_park.is_file())
check("M8b and the clause is strictly stricter, never looser: the verdict gone but the "
      "inputs UNCHANGED still keeps the park shut (the byte rule alone would not lift it "
      "either, and a park must never open faster than it used to)",
      _lib.park_state(_m8_role, _m8_key, _m8_facts, []) == "parked"
      and _m8_park.is_file())
check("M8c the fix opens it: bytes moved AND no recorded verdict survives -> unpark, and "
      "the attempts counter resets so the role gets a full budget again",
      _lib.park_state(_m8_role, _m8_key, dict(_m8_facts, moved="sha256:1"),
                      ["execution-strategy-ai-chat-agent.json declares no surfaces"]) is None
      and not _m8_park.is_file()
      and not (_lib.ATTEMPTS / f"{_m8_role}.{_m8_key}.json").is_file())
_lib.park(_m8_role, "noawait", _m8_facts, "gauntlet: historical shape")
check("M8d a park with NO await clause keeps the historical byte behaviour byte for byte "
      "(M6 and every existing obligation are untouched by this feature)",
      _lib.park_state(_m8_role, "noawait", dict(_m8_facts, moved="sha256:1"),
                      [_m8_verdict]) is None
      and not (_lib.PARKS / f"{_m8_role}.noawait.json").is_file())
import ddd  # noqa: E402  (witness arrives on sys.path through _lib)
_patched = ddd.validate_strategy
ddd.validate_strategy = lambda _s: _m8_verdict
try:
    _m8_live = [str(b) for b in (agents["strategy"].blockers(_m8_key) or ())]
finally:
    ddd.validate_strategy = _patched
check("M8e the clause is the GATE'S OWN verdict, not a copy of it: blockers() reads "
      "ddd.validate_strategy live, so a park can never record a stale reason while the "
      "board moved on (the same accessor the wake and the pipeline consult)",
      _m8_live and _m8_verdict in _m8_live
      and [str(b) for b in (agents["strategy"].blockers(_m8_key) or ())] == [],
      str(_m8_live)[:200])
if _m8_saved is not None:
    _m8_park.write_bytes(_m8_saved)
else:
    _m8_park.unlink(missing_ok=True)
