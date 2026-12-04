# --- M7: the open-question stop lives in the GATE, not only in the wake. A
#         schema-valid spec that still asks questions must burn attempts toward
#         the ceiling - gate-None + wake-true was an infinite loop around max_attempts
for _name, _spec in (("performance", "performance-spec"), ("security", "security-spec"),
                     ("ai", "ai-spec")):
    _spec_file = BOARD / "complete" / f"{_spec}-ai-chat-agent.json"
    _bytes = _spec_file.read_bytes()
    _doc = json.loads(_bytes)
    _doc["open_questions"] = ["gauntlet: who owns the drain rate?"]
    _spec_file.write_text(json.dumps(_doc), encoding="utf-8")
    _g = agents[_name].gate("ai-chat-agent")
    check(f"M7 {_name} gate REFUSES a schema-valid spec with unanswered open "
          "questions (the wake already fired on them; now the same verdict counts "
          "toward the ceiling and parks cleanly)",
          _g is not None and "open question" in str(_g), str(_g)[:120])
    _spec_file.write_bytes(_bytes)
check("M7-selftest the restored specs pass the gate again (M7 judged the injected "
      "questions, not a broken fixture)",
      agents["performance"].gate("ai-chat-agent") is None
      and agents["security"].gate("ai-chat-agent") is None
      and agents["ai"].gate("ai-chat-agent") is None)
