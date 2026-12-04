# --- M5: facts cover EVERY input the predicate reads - hashing only the strategy
#         left parks shut after a human fixed the slice or the map (the artifact
#         that caused the refusal never moved in park_state's eyes)
for _name in ("ai", "performance", "security"):
    _cur = agents[_name].facts("ai-chat-agent")
    _joined = " ".join(_cur)
    check(f"M5 {_name} hashes strategy AND slice AND map, the exact working set its "
          "brief and gate join: any of the three moving opens the park",
          all(_k in _joined for _k in ("execution-strategy", "domain-boundary",
                                       "context-map"))
          and all(_v.startswith("sha256:") for _v in _cur.values()), _joined[:160])
_db_cur = agents["database"].facts("ai-chat-agent")
check("M5b database facts hash the QUEUE state its gate depends on (scaffold id + "
      "stage-0 records): a hand-emitted task opens the park the missing scaffold made",
      any(str(_k).startswith("queue:") and str(_v).startswith("sha256:")
          for _k, _v in _db_cur.items())
      and "execution-strategy" in " ".join(_db_cur), str(_db_cur)[:160])
_st_cur = agents["strategy"].facts("strategies")
check("M5c strategy hashes slices AND maps: its wake trigger is the map join, so a "
      "map-only repair must open the park - slice-only facts left that park shut forever",
      any("domain-boundary" in str(_k) for _k in _st_cur)
      and any("context-map" in str(_k) for _k in _st_cur)
      and all(str(_v).startswith("sha256:") for _v in _st_cur.values()),
      " ".join(_st_cur)[:160])
