"""test_smoke_e2e - the whole pipeline as THREE deterministic fixture runs.

The hundreds of per-rule micro cases answer "does this gate refuse this shape"; the
three smokes answer the question an operator actually asks: "does the system still
carry a business description all the way to a completed, verified board - and when it
CANNOT, does it stop cleanly instead of looping?" Everything LLM-shaped is a scripted
response (the Agent._session seam and execute_with_tdd's invoke/verify callbacks), so
these runs are deterministic, billed zero, and break only on real regressions.

  SMOKE-1 happy path:      seed -> discovery -> mapping -> strategy(+scaffold emit)
                           -> database -> specs -> TDD unit closes -> board complete.
  SMOKE-2 failure loop:    the verify gate fails once on a demand the unit can answer
                           -> the engine retries the coder INFORMED -> green closeout.
  SMOKE-3 hard stop:       an agent that keeps emitting an invalid artifact parks at
                           max_attempts (no infinite wake loop); a fact change heals the
                           park; an always-failing TDD unit closes at its attempt ceiling
                           with "TDD failed after N attempts" and the loop terminates.

Shared plumbing lives in gauntlet_lib; artifact STRUCTURE is asserted against
witness/artifact_schemas.py, never against prompt text.
"""

import json
import os
import shutil
import sys

from itertools import count
from pathlib import Path

_HERE = Path(__file__).resolve().parents[1]
_REPO = _HERE.parent
sys.path.insert(0, str(_REPO / "witness"))
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_REPO / "watchers"))
_BOARD_SEQ = count()

import artifact_schemas
import gauntlet_lib
import pytest

FIX_SLUG = "ai-chat-agent"
FIXTURES = _REPO / "gauntlet" / "fixtures"
_SETTING_KEYS = ("ROOT", "BLACKBOARD", "QUEUE_DIR", "COMPLETE_DIR", "ERROR_DIR",
                 "DOMAIN_DIR", "CONTEXT_MAP_DIR", "RED_PHASE_DIR", "ATTEMPTS_DIR",
                 "GATE_CACHE_DIR", "SEED_DIR", "PROJECTS_DIR")
def _board(w, name):
    """One isolated swarm board + redirected settings + _lib primitives.

    `_lib.set_board()` is the seam, and the environment is set to match: the in-process
    primitives and any watcher SUBPROCESS this world spawns must resolve the same board, or a
    child writes the repository's live board while the assertions look elsewhere (2026-12-03:
    assigning `_lib.PARKS` stopped having any effect once the paths resolve at access time, so
    gauntlet parks landed in the real board - where the next live watcher reads them and goes
    silent)."""
    import _lib
    board = w.ROOT / name
    base = board / "blackboard"          # the engine layout: the reader resolves
    board.mkdir(parents=True, exist_ok=True)  # "blackboard/<dir>" under settings.ROOT
    _lib.set_board(base)
    s = w.settings
    s.ROOT = board
    s.BLACKBOARD = base
    s.QUEUE_DIR = base / "queue"
    s.COMPLETE_DIR = base / "complete"
    s.ERROR_DIR = base / "error"
    s.DOMAIN_DIR = base / "domain"
    s.CONTEXT_MAP_DIR = base / "context-map"
    s.RED_PHASE_DIR = base / "red-phase"
    s.ATTEMPTS_DIR = base / "attempts"
    s.GATE_CACHE_DIR = base / "gate-cache"
    s.SEED_DIR = board / "seed"
    s.PROJECTS_DIR = board / "projects"
    for d in (s.QUEUE_DIR, s.COMPLETE_DIR, s.ERROR_DIR, s.DOMAIN_DIR, s.CONTEXT_MAP_DIR,
              s.ATTEMPTS_DIR, s.SEED_DIR, s.PROJECTS_DIR,
              board / "coder-changes", board / "weave-results", board / "archive"):
        d.mkdir(parents=True, exist_ok=True)
    for d in _lib.BOARD_DIRS:
        d.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES.parent.parent / "seed" / "003_description.md",
                s.SEED_DIR / "003_description.md")
    return board
def _publish(role, board, w):
    """The scripted LLM turn for each watcher role: write that role's lawful artifact."""
    s = w.settings
    if role == "domain-boundary-discovery-specialist":
        shutil.copy(FIXTURES / f"domain-boundary-{FIX_SLUG}.json",
                    s.DOMAIN_DIR / f"domain-boundary-{FIX_SLUG}.json")
    elif role == "domain-context-mapping-specialist":
        shutil.copy(FIXTURES / f"context-map-{FIX_SLUG}.json",
                    s.CONTEXT_MAP_DIR / f"context-map-{FIX_SLUG}.json")
    elif role == "agent-strategy-architect":
        shutil.copy(FIXTURES / f"execution-strategy-{FIX_SLUG}.json",
                    s.COMPLETE_DIR / f"execution-strategy-{FIX_SLUG}.json")
        draft = board / "draft-scaffold.json"
        draft.write_text(json.dumps([json.loads(
            (FIXTURES / f"T0-001-{FIX_SLUG}.json").read_text(encoding="utf-8"))]))
        reason = w.task_queue.emit_tasks([str(draft)])
        assert reason is None, f"scaffold emit refused: {reason}"
    elif role == "agent-database-architect":
        tasks = [json.loads(f.read_text(encoding="utf-8"))
                 for f in sorted(FIXTURES.glob(f"T0-0*-{FIX_SLUG}.json"))
                 if f.name not in (f"T0-001-{FIX_SLUG}.json", f"T0-007-{FIX_SLUG}.json")]
        draft = board / "draft-db.json"
        draft.write_text(json.dumps(tasks))
        reason = w.task_queue.emit_tasks([str(draft)])
        assert reason is None, f"database emit refused: {reason}"
        mig = w.workspace.project_root_for(FIX_SLUG) / tasks[0]["path"]
        mig.parent.mkdir(parents=True, exist_ok=True)
        mig.write_text("-- scripted migration\nCREATE TABLE scripted (id INT);\n")
    elif role == "agent-security-architect":
        shutil.copy(FIXTURES / f"security-spec-{FIX_SLUG}.json",
                    s.COMPLETE_DIR / f"security-spec-{FIX_SLUG}.json")
    elif role == "agent-performance-architect":
        shutil.copy(FIXTURES / f"performance-spec-{FIX_SLUG}.json",
                    s.COMPLETE_DIR / f"performance-spec-{FIX_SLUG}.json")
    elif role == "agent-ai-architect":
        shutil.copy(FIXTURES / f"ai-spec-{FIX_SLUG}.json",
                    s.COMPLETE_DIR / f"ai-spec-{FIX_SLUG}.json")
def _watchers(w):
    import importlib
    order = ["domain-boundary-discovery-specialist", "domain-context-mapping-specialist",
             "agent-strategy-architect", "agent-database-architect",
             "agent-security-architect", "agent-performance-architect",
             "agent-ai-architect"]
    out = []
    for name in order:
        mod = importlib.import_module(name)
        cls = next(v for v in vars(mod).values()
                   if isinstance(v, type) and getattr(v, "role", None) == name)
        out.append(cls())
    return out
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
    assert len(calls) == ag.max_attempts, f"sessions must stop AT the ceiling: {calls}"
    assert ticks_parked == list(range(ag.max_attempts - 1, ag.max_attempts + 2)), \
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
@pytest.fixture
def w_smoke(engine_world):
    """The smoke tests reuse the SESSION world (one boot, one settings module) but on
    a private board dir: save the originals BEFORE the first mutation, restore after.
    A second EngineWorld would re-point settings globally and poison every module
    that runs later in the process."""
    import _lib
    import workspace as _ws
    w = engine_world
    # NOT a getattr/setattr snapshot: the board paths resolve at access time, so reading them
    # here yields PATHS, and writing them back would install module attributes that shadow the
    # accessors for the rest of the process - pinning every later test (and every child
    # session inheriting the env) to whichever board this fixture happened to see.
    saved_lib = _lib.snapshot_board()
    saved_set = {k: getattr(w.settings, k) for k in _SETTING_KEYS}
    saved_project_root = _ws.snapshot_project_root()
    board = _board(w, f"swarm-{next(_BOARD_SEQ)}")
    try:
        yield w, board
    finally:
        _lib.restore_board(saved_lib)
        for k, v in saved_set.items():
            setattr(w.settings, k, v)
        _ws.restore_project_root(saved_project_root)
