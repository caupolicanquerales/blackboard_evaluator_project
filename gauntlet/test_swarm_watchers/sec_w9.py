# --- W9: the gap route (2026-12-03 live deadlock: a lawful security spec asked for a
#         retention rule the business description never states; the spec author may not
#         edit the strategy, and the strategy role reported DONE - so nobody awake could
#         answer and the board stalled politely). The route must wake the owner AND
#         silence itself once routed, or phase 1 would re-bill forever. Predicates and
#         facts only: no session is started here.
import spec_contracts as _sc
_sfile = BOARD / "complete" / f"execution-strategy-{_FIX_SLUG}.json"
_kfile = BOARD / "complete" / f"security-spec-{_FIX_SLUG}.json"
_s_bytes, _k_bytes = _sfile.read_bytes(), _kfile.read_bytes()
_Q = "Retention period and deletion trigger for the history log: not stated by the inputs."
try:
    _spec_doc = json.loads(_kfile.read_text(encoding="utf-8"))
    _spec_doc["open_questions"] = list(_spec_doc.get("open_questions") or []) + [_Q]
    _kfile.write_text(json.dumps(_spec_doc), encoding="utf-8")
    _gaps = _sc.unrouted_gaps(_FIX_SLUG)
    _wake_routed = agents["strategy"].wake()
    _strat = json.loads(_sfile.read_text(encoding="utf-8"))
    _strat["assumptions_resolved"] = list(_strat.get("assumptions_resolved") or []) \
        + [_sc.gap_entry("security", _Q, "not stated in the description; operator input required")]
    _sfile.write_text(json.dumps(_strat), encoding="utf-8")
    _wake_after = agents["strategy"].wake()
    _facts_moved = agents["strategy"].facts("strategies")
finally:
    _sfile.write_bytes(_s_bytes)
    _kfile.write_bytes(_k_bytes)
check("W9 a lawful spec that files an open question routes the gap to the owner of the "
      "missing input: the strategy role wakes (it had reported DONE and stayed silent), "
      "and once the strategy records the routing in assumptions_resolved the same role "
      "goes SILENT again - the route is self-limiting, never a re-billing loop",
      len(_gaps) >= 1 and _wake_routed == ["strategies"] and _wake_after == []
      and any("security-spec" in k for k in _facts_moved),
      f"gaps={len(_gaps)} wake={_wake_routed} after={_wake_after} "
      f"facts={len(_facts_moved)}")

maps = sorted((BOARD / "context-map").glob("*.json"))
saved = {p: p.read_bytes() for p in maps}
for p in maps:
    p.unlink()
w_wake = {"mapping": agents["mapping"].wake(), "strategy": agents["strategy"].wake(),
          "security": agents["security"].wake()}
check("W2 deleting the context maps wakes mapping, and the removal PROPAGATES by "
      "predicate alone: strategy and security, whose obligations begin at a "
      "lawful map, stay silent with nobody telling them the upstream moved",
      w_wake["mapping"] == ["maps"] and w_wake["strategy"] == []
      and w_wake["security"] == [], str(w_wake))
for p, b in saved.items():
    p.write_bytes(b)

spec = BOARD / "complete" / "security-spec-ai-chat-agent.json"
backup_sec = spec.read_bytes()
spec.unlink()
check("W3 a missing security spec wakes security with the DOMAIN SLUG as its "
      "work key: per-domain fan-out lives in the agent's own predicate",
      agents["security"].wake() == ["ai-chat-agent"])
spec.write_bytes(backup_sec)

slice_file = BOARD / "domain" / "domain-boundary-ai-chat-agent.json"
data = json.loads(slice_file.read_text(encoding="utf-8"))
undirected = json.loads(json.dumps(data))
undirected["ai_directive"] = {"required": False,
                              "quote": data["ai_directive"]["quote"],
                              "source": "description"}
spec_ai = BOARD / "complete" / "ai-spec-ai-chat-agent.json"
backup_ai = spec_ai.read_bytes()
slice_file.write_text(json.dumps(undirected), encoding="utf-8")
spec_ai.unlink()
check("W4 with the directive no longer required, the ai watcher stays silent "
      "even with its spec deleted: the phase skips by the agent's OWN "
      "obligation - the directive is the waiver, not a scheduler branch",
      agents["ai"].wake() == [])
slice_file.write_text(json.dumps(data), encoding="utf-8")
check("W4b the same watcher WAKES the moment the directed slice lacks its spec: "
      "the predicate reads the board live, and the flip needs no event bus",
      agents["ai"].wake() == ["ai-chat-agent"],
      "ai wake failed")
spec_ai.write_bytes(backup_ai)
check("W4-selftest the W-suite is discriminating, not decorative: the same "
      "agent objects that fired real wakeups return to silence now the board "
      "is lawful again (a permanently-silent wake() would pass W1 by accident)",
      agents["mapping"].wake() == [] and agents["security"].wake() == []
      and agents["ai"].wake() == [])
