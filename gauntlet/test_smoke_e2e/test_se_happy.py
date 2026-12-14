"""test_smoke_e2e/test_se_happy.py: sections test_smoke_happy_path (source order = the chain; the folder is the module)."""
from ._world import (
    FIX_SLUG,
    _publish,
    _watchers,
    artifact_schemas,
    gauntlet_lib,
    json,
    w_smoke,
)


def test_smoke_happy_path(w_smoke):
    """seed -> complete planned board -> one TDD unit closed. Every artifact on the
    board is schema-valid; every watcher reports DONE; the ledger tells the story."""
    w, board = w_smoke
    import _lib
    agents = _watchers(w)
    for ag in agents:
        ag._session = (lambda role: (lambda message, key=None:
                                     (_publish(role, board, w) or (True, "scripted"))))(ag.role)
        outcomes = ag.run_once(verbose=False)
        assert outcomes and all(kind == "done" for _k, kind in outcomes), \
            f"{ag.role}: {outcomes}"
    # the board now holds every artifact - validate the STRUCTURE, not the prose
    s = w.settings
    for pre in ("execution-strategy", "security-spec", "performance-spec", "ai-spec"):
        doc = json.loads((s.COMPLETE_DIR / f"{pre}-{FIX_SLUG}.json").read_text(encoding="utf-8"))
        if pre == "execution-strategy":
            continue  # phase-1 strategies are law-checked by ddd.validate_strategy, schema-free by design
        kind = pre.split("-")[0]
        kind = {"security": "security", "performance": "performance", "ai": "ai"}[kind]
        assert artifact_schemas.validate_artifact("spec", doc, kind) == [], pre
    queued = [json.loads(f.read_text(encoding="utf-8")) for f in s.QUEUE_DIR.glob("T0-*.json")]
    assert queued, "no stage-0 tasks on a DONE board"
    for t in queued:
        assert artifact_schemas.validate_artifact("plan", t) == [], t["id"]
    # one TDD unit, scripted green: invoke writes the payload, verify passes the gate
    done = []

    def invoke_ok(feedback=None):
        done.append(feedback)
        return (True, "")

    def verify_ok():
        return (True, "")

    unit = gauntlet_lib.task("T4-010", "com.x.S", deps=("T1-010",), stage=4, project=FIX_SLUG)
    ok, reason = w.tdd_engine.execute_with_tdd(unit, invoke_ok, verify_ok)
    assert ok, reason
    led = (_lib.LEDGER / "swarm.jsonl").read_text(encoding="utf-8").splitlines()
    events = [json.loads(ln) for ln in led]
    done_roles = {e["role"] for e in events if e["event"] == "done"}
    assert done_roles == {a.role for a in agents}, sorted(done_roles)
    for e in events:
        assert artifact_schemas.validate_artifact("ledger_line", e) == [], \
            f"ledger line off-schema: {e}"
