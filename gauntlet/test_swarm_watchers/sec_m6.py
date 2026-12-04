# --- M6: the park re-opens on a SLICE-ONLY fix (strategy untouched) - the exact
#         dead-park the old strategy-only facts() produced
_sec_key = "ai-chat-agent"
_lib.park(agents["security"].role, _sec_key,
          agents["security"].facts(_sec_key), "gauntlet: stale slice join")
check("M6a a park holds while the inputs are the same bytes (no retry storm)",
      _lib.park_state(agents["security"].role, _sec_key,
                      agents["security"].facts(_sec_key)) == "parked")
_slice = BOARD / "domain" / "domain-boundary-ai-chat-agent.json"
_slice_bytes = _slice.read_bytes()
_slice.write_bytes(_slice_bytes + b" ")
check("M6b moving ONLY the slice opens the park by itself - the human fix the old "
      "facts() could never see",
      _lib.park_state(agents["security"].role, _sec_key,
                      agents["security"].facts(_sec_key)) is None
      and not (BOARD / "parked" / f"{agents['security'].role}.{_sec_key}.json").is_file())
_slice.write_bytes(_slice_bytes)
