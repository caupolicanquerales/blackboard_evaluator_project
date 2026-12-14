"""test_smoke_e2e/test_se_recovery.py: sections test_smoke_failure_loop_routes_and_recovers, test_smoke_hard_stop_parks_and_heals (source order = the chain; the folder is the module)."""
from ._world import (
    FIXTURES,
    FIX_SLUG,
    _watchers,
    artifact_schemas,
    gauntlet_lib,
    json,
    shutil,
    w_smoke,
)


def test_smoke_failure_loop_routes_and_recovers(w_smoke):
    """Verify fails ONCE with the coder-answerable demand -> retry is INFORMED (the
    failure log rides the feedback) -> green. No session re-runs blind; the loop ends."""
    w, board = w_smoke
    seen = []

    def invoke(feedback=None):
        seen.append(feedback)
        return (True, "")

    state = {"calls": 0}

    def verify():
        state["calls"] += 1
        if state["calls"] == 1:
            return (False, "cannot find symbol open(String) in Box")
        return (True, "")

    unit = gauntlet_lib.task("T4-011", "com.x.Box", deps=("T1-011",), stage=4, project="smokez")
    ok, reason = w.tdd_engine.execute_with_tdd(unit, invoke, verify)
    assert ok, reason
    assert len(seen) == 2
    assert seen[0] is None and seen[1], \
        f"the retry must carry the failure log as feedback: {seen}"


def test_smoke_hard_stop_parks_and_heals(w_smoke):
    """Two halts that used to be infinite loops, now bounded and self-describing:
    (a) a watcher whose artifact is lawless parks at max_attempts with its input facts
        and stays silent until a FACT moves (then heals through);
    (b) a TDD unit that never verifies closes at the attempt ceiling with the ledger
        holding its signature - the loop TERMINATES, the board records why."""
    w, board = w_smoke
    import _lib
    s = w.settings

    # upstream ready, spec NOT: the security obligation is awake from tick one. The
    # slice seeded here is deliberately MUTATED (an extra lawful field) so restoring
    # the fixture bytes later is a real FACT MOVE - the park's release condition.
    mutated = json.loads((FIXTURES / f"domain-boundary-{FIX_SLUG}.json").read_text(encoding="utf-8"))
    mutated["gauntlet_smoke"] = True
    (s.DOMAIN_DIR / f"domain-boundary-{FIX_SLUG}.json").write_text(
        json.dumps(mutated), encoding="utf-8")
    shutil.copy(FIXTURES / f"context-map-{FIX_SLUG}.json", s.CONTEXT_MAP_DIR)
    shutil.copy(FIXTURES / f"execution-strategy-{FIX_SLUG}.json", s.COMPLETE_DIR)

    broken = json.loads((FIXTURES / f"security-spec-{FIX_SLUG}.json").read_text(encoding="utf-8"))
    broken["duties"] = []          # schema-valid shape, unlawful duties - the gate refuses

    ag = next(a for a in _watchers(w) if a.role == "agent-security-architect")
    calls = []

    def bad_session(message, key=None):
        calls.append(key)
        (s.COMPLETE_DIR / f"security-spec-{FIX_SLUG}.json").write_text(
            json.dumps(broken), encoding="utf-8")
        return (True, "scripted-lawless")

    ag._session = bad_session
    results = [ag.run_once(verbose=False) for _ in range(ag.max_attempts + 2)]
    ticks_parked = [i for i, tick in enumerate(results)
                    if tick == [(FIX_SLUG, "parked")]]
    assert len(calls) == 2, f"sessions must stop when the same verdict repeats: {calls}"
    assert ticks_parked == list(range(1, ag.max_attempts + 2)), \
        f"park from the ceiling tick, silent after: {ticks_parked}"
    park_f = _lib.PARKS / f"{ag.role}.{FIX_SLUG}.json"
    park = json.loads(park_f.read_text(encoding="utf-8"))
    assert artifact_schemas.validate_artifact("park", park) == [], park
    assert park["facts"], "a park without facts can never heal"

    # a fact move (the upstream slice is repaired) opens the park WITHOUT touching the
    # spec: wake fires again, the scripted session now publishes the LAWFUL artifact.
    slice_f = s.DOMAIN_DIR / f"domain-boundary-{FIX_SLUG}.json"
    shutil.copy(FIXTURES / f"domain-boundary-{FIX_SLUG}.json", slice_f)
    good = json.loads((FIXTURES / f"security-spec-{FIX_SLUG}.json").read_text(encoding="utf-8"))

    def good_session(message, key=None):
        calls.append(key)
        (s.COMPLETE_DIR / f"security-spec-{FIX_SLUG}.json").write_text(
            json.dumps(good), encoding="utf-8")
        return (True, "scripted-lawful")

    ag._session = good_session
    out = ag.run_once(verbose=False)
    assert out == [(FIX_SLUG, "done")], out
    assert not park_f.exists(), "the heal must drop the park record"

    # (b) the TDD ceiling: always-failing verify terminates in bounded attempts
    inv = []

    def invoke(feedback=None):
        inv.append(feedback)
        return (True, "")

    def verify_never():
        return (False, "missing symbol Ghost")

    unit = gauntlet_lib.task("T4-012", "com.x.G", deps=("T1-012",), stage=4, project="smokez")
    ok, reason = w.tdd_engine.execute_with_tdd(unit, invoke, verify_never)
    assert not ok and f"after {w.settings.MAX_TDD_RETRIES} attempts" in reason, reason
    assert len(inv) <= w.settings.MAX_TDD_RETRIES + 1, "TDD must be bounded by the ledger"
