# --- W6: upstream-readiness is an EXISTENCE test, not a vacuous pass
#         (2026-12-02 live: a new-slug slice without strategy made security,
#         performance and AI wake - ddd.validate_strategy returns None for a
#         MISSING file, so "not refused" is not "ready"; the old pipeline was
#         saved only because its slugs came from strategy files themselves).
strat = BOARD / "complete" / "execution-strategy-ai-chat-agent.json"
backup_strat = strat.read_bytes()
sec_f = BOARD / "complete" / "security-spec-ai-chat-agent.json"
perf_f = BOARD / "complete" / "performance-spec-ai-chat-agent.json"
ai_f = BOARD / "complete" / "ai-spec-ai-chat-agent.json"
saved = {f: f.read_bytes() for f in (sec_f, perf_f, ai_f)}
strat.unlink()
for f in (sec_f, perf_f, ai_f):
    f.unlink()
wakes = {"strategy": agents["strategy"].wake(), "database": agents["database"].wake(),
         "security": agents["security"].wake(), "performance": agents["performance"].wake(),
         "ai": agents["ai"].wake()}
check("W6 with no strategy file on disk: the STRATEGY watcher wakes (its own artifact "
      "is the obligation) while every downstream watcher stays SILENT even with specs "
      "absent - readiness is upstream EXISTENCE + validity, never the absence of a "
      "refusal (the ordering the board must enforce agent-by-agent)",
      wakes == {"strategy": ["strategies"], "database": [], "security": [],
                "performance": [], "ai": []},
      str(wakes))
strat.write_bytes(backup_strat)
check("W6b the same watchers WAKE the moment the strategy exists and is lawful, with "
      "specs still missing (discriminating: W6 passed on absence, not on breakage)",
      agents["strategy"].wake() == []
      and agents["security"].wake() == ["ai-chat-agent"]
      and agents["performance"].wake() == ["ai-chat-agent"]
      and agents["ai"].wake() == ["ai-chat-agent"])
for f, b in saved.items():
    f.write_bytes(b)
