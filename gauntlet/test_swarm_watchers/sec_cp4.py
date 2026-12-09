# --- OB1-OB6 (M3): ONE obligation predicate behind every plan role's wake() and gate().
#     `plan_obligations.obligation(role, key)` is None or a Reason; the base loop derives
#     wake() = the keys with an obligation and gate(k) = obligation(k), so what wakes a role
#     and what lets it finish cannot disagree. No session is started here: predicates only.
import importlib.util as _ob_ilu
import plan_obligations as _ob_po
import task_queue as _ob_tq
import ddd as _ob_ddd
import spec_contracts as _ob_sc

_OB_SLUG = "ai-chat-agent"
_OB_ROLES = ("mapping", "strategy", "database", "security", "performance", "ai", "planner")
_OB_DIRS = (BOARD / "complete", BOARD / "queue", BOARD / "context-map", BOARD / "domain")


def _ob_snapshot():
    return {p: p.read_bytes() for d in _OB_DIRS for p in d.glob("*.json")}


def _ob_restore(snap):
    for d in _OB_DIRS:
        for p in d.glob("*.json"):
            if p not in snap:
                p.unlink()
    for p, data in snap.items():
        p.write_bytes(data)


def _ob_planner_ready():
    """The suite's planner is asleep until the declared storage is delivered (W0): deliver it."""
    import workspace as _ob_ws
    _root = _ob_ws.project_root_for(_OB_SLUG)
    for _tid, _task in sorted(_ob_tq.load_index().items()):
        if _tid in _ob_tq.database_task_ids(_OB_SLUG) and _task.get("path"):
            _mig = _root / str(_task["path"])
            _mig.parent.mkdir(parents=True, exist_ok=True)
            _mig.write_text("-- gauntlet: storage delivered\n", encoding="utf-8")
    (_root / "pom.xml").parent.mkdir(parents=True, exist_ok=True)
    (_root / "pom.xml").write_text("<project/>\n", encoding="utf-8")


# Earlier sections leave the shared board in whatever state their last mutation needed: judge
# these predicates on the PRISTINE lawful fixture board, and put the old state back after.
_ob_entry_state = _ob_snapshot()
_ob_restore({})
for _d in _OB_DIRS:
    _d.mkdir(parents=True, exist_ok=True)
shutil.copy(SRC / f"domain-boundary-{_OB_SLUG}.json", BOARD / "domain")
shutil.copy(SRC / f"context-map-{_OB_SLUG}.json", BOARD / "context-map")
for _name in ("execution-strategy", "security-spec", "performance-spec", "ai-spec"):
    shutil.copy(SRC / f"{_name}-{_OB_SLUG}.json", BOARD / "complete")
for _q in SRC.glob(f"T0-*-{_OB_SLUG}.json"):
    shutil.copy(_q, BOARD / "queue")
sweep_parks()
_ob_planner_ready()
_ob_security = BOARD / "complete" / f"security-spec-{_OB_SLUG}.json"


def _ob_mut_none():
    pass


def _ob_mut_no_security():
    _ob_security.unlink()


def _ob_mut_no_performance():
    (BOARD / "complete" / f"performance-spec-{_OB_SLUG}.json").unlink()


def _ob_mut_no_ai():
    (BOARD / "complete" / f"ai-spec-{_OB_SLUG}.json").unlink()


def _ob_mut_question():
    doc = json.loads(_ob_security.read_text(encoding="utf-8"))
    doc["open_questions"] = list(doc.get("open_questions") or []) + ["Retention period: not stated."]
    _ob_security.write_text(json.dumps(doc), encoding="utf-8")


def _ob_mut_no_strategy():
    (BOARD / "complete" / f"execution-strategy-{_OB_SLUG}.json").unlink()


def _ob_mut_no_maps():
    for p in (BOARD / "context-map").glob("*.json"):
        p.unlink()


def _ob_mut_no_scaffold():
    for p in (BOARD / "queue").glob(f"T0-001-*.json"):
        p.unlink()


_ob_snap = _ob_snapshot()
_ob_bad, _ob_awake = [], 0
for _mut in (_ob_mut_none, _ob_mut_no_security, _ob_mut_no_performance, _ob_mut_no_ai,
             _ob_mut_question, _ob_mut_no_strategy, _ob_mut_no_maps, _ob_mut_no_scaffold):
    try:
        _mut()
        for _role in _OB_ROLES:
            _a = agents[_role]
            _wake = _a.wake()
            _owed = [k for k in _a.keys() if _a.obligation(k) is not None]
            _ob_awake += 1 if _wake else 0
            if _wake != _owed:
                _ob_bad.append(f"{_mut.__name__}/{_role}: wake {_wake} != owed {_owed}")
            for _k in _a.keys():
                _g, _o = _a.gate(_k), _a.obligation(_k)
                if (_g is None) != (_o is None) or (_g is not None and str(_g) != str(_o)):
                    _ob_bad.append(f"{_mut.__name__}/{_role}/{_k}: gate {_g!r} != obligation {_o!r}")
    finally:
        _ob_restore(_ob_snap)
check("OB1 across all seven plan roles and eight mutated boards, wake() is exactly the keys "
      "whose obligation is not None and gate(k) is the same verdict (None, or the same "
      "text) - the predicate cannot diverge because there is only one; and the mutations "
      "do wake roles (a permanently silent predicate would pass by accident)",
      not _ob_bad and _ob_awake >= 6, f"{_ob_bad[:4]} awake={_ob_awake}")

check("OB2 no plan role overrides gate() and none re-implements wake() but the planner's "
      "wait-note wrapper: the loop's defaults ARE the contract (a role that restates them "
      "can drift from the predicate again)",
      all("gate" not in vars(type(agents[r])) for r in _OB_ROLES)
      and all("wake" not in vars(type(agents[r])) for r in _OB_ROLES if r != "planner"),
      str([(r, sorted(set(vars(type(agents[r]))) & {"gate", "wake"})) for r in _OB_ROLES]))

# OB3: a lawful spec that files a question the strategy never routes. Before M3 the strategy
# role woke on it but its gate never looked, so a session that routed nothing reported DONE
# and the next tick billed it again, forever. Now the gate refuses and the key parks.
_ob_strategy = agents["strategy"]
_ob_snap = _ob_snapshot()
_ob_outcomes = []
try:
    _ob_mut_question()
    _ob_strategy.brief = lambda key: "OB3-brief"
    _ob_strategy._session = lambda message, key=None: (True, "")
    for _ in range(_ob_strategy.max_attempts + 1):
        _ob_outcomes.append(_ob_strategy.run_once(verbose=False)[0][1])
    _ob_gate = _ob_strategy.gate("strategies")
finally:
    del _ob_strategy.brief, _ob_strategy._session
    _ob_restore(_ob_snap)
    sweep_parks()
check("OB3 a strategy with unrouted_gaps parks instead of looping: every session that routes "
      "nothing is REFUSED (the gate reads the gap) and the key parks at the ceiling, where it "
      "used to report DONE and be re-billed on the next tick",
      _ob_outcomes == ["refused"] * (_ob_strategy.max_attempts - 1) + ["parked", "parked"]
      and getattr(_ob_gate, "code", None) == "unrouted-gap", f"{_ob_outcomes} {_ob_gate!r}")

# OB4: a half-emitted batch keeps the planner awake, and finishing the emit silences it.
_ob_planner = agents["planner"]
_ob_snap = _ob_snapshot()
_ob_draft = _ob_tq.draft_path(_OB_SLUG, _ob_ddd.ROOT_CONTEXT)
_ob_draft.parent.mkdir(parents=True, exist_ok=True)


def _ob_task(tid):
    return {"id": tid, "project": _OB_SLUG, "stage": int(tid[1]), "targetAgent": "agent-coder",
            "dependsOn": [], "path": f"src/{tid}.java", "export": f"X{tid[2:].replace('-', '')}"}


try:
    for _p in (BOARD / "queue").glob("T[123]-*.json"):
        _p.unlink()
    _ob_draft.write_text(json.dumps([_ob_task("T1-901"), _ob_task("T1-902")]), encoding="utf-8")
    _ob_before = _ob_planner.wake()
    (BOARD / "queue" / f"T1-901-{_OB_SLUG}.json").write_text(json.dumps(_ob_task("T1-901")))
    _ob_partial = _ob_planner.wake()
    _ob_why = _ob_planner.obligation(_OB_SLUG)
    (BOARD / "queue" / f"T1-902-{_OB_SLUG}.json").write_text(json.dumps(_ob_task("T1-902")))
    _ob_done = _ob_planner.wake()
    _ob_planned = _ob_po.planned(_OB_SLUG)
finally:
    _ob_draft.unlink(missing_ok=True)
    _ob_restore(_ob_snap)
check("OB4 a partial batch keeps the planner awake and says which tasks are unemitted "
      "(before: some stage 1..3 task counted as planned and the half-emitted domain stayed "
      "silent forever); once every drafted task is on the board it goes silent",
      _ob_before == [_OB_SLUG] and _ob_partial == [_OB_SLUG] and _ob_done == []
      and _ob_planned and getattr(_ob_why, "code", None) == "partial-batch"
      and "T1-902" in str(_ob_why), f"{_ob_before} {_ob_partial} {_ob_why!r} {_ob_done}")

# OB5: planned-ness is per domain: another domain's tasks never count for this one.
_ob_snap = _ob_snapshot()
try:
    for _p in (BOARD / "queue").glob("T[123]-*.json"):
        _p.unlink()
    (BOARD / "queue" / "T1-950-other.json").write_text(json.dumps(
        {**_ob_task("T1-950"), "project": "other-domain"}))
    _ob_global = any((m := settings.ID_PATTERN.match(t)) and int(m.group(1)) >= 1
                     for t in _ob_tq.load_index())      # the legacy "any task on the board" answer
    _ob_mine = _ob_po.planned(_OB_SLUG)
    _ob_wake = _ob_planner.wake()
finally:
    _ob_restore(_ob_snap)
check("OB5 the restart guard is per domain: another domain's stage 1..3 task makes the legacy "
      "global answer True but leaves this domain unplanned (planned() False, planner awake) - "
      "the global-vs-per-slug mismatch behind the skipped second domain",
      _ob_global is True and _ob_mine is False and _ob_wake == [_OB_SLUG], f"{_ob_global} {_ob_mine} {_ob_wake}")

# OB6: the doctor names what a woken role owes (wake because:) and why a silent role is held.
_ob_spec = _ob_ilu.spec_from_file_location("doctor_ob", REPO / "watchers" / "doctor.py")
_ob_doc = _ob_ilu.module_from_spec(_ob_spec)
_ob_spec.loader.exec_module(_ob_doc)
_ob_snap = _ob_snapshot()
try:
    _ob_mut_no_security()
    _ob_buf = io.StringIO()
    with contextlib.redirect_stdout(_ob_buf):
        _ob_doc._laws()
    _ob_awake_out = _ob_buf.getvalue()
    _ob_restore(_ob_snap)
    _ob_mut_no_strategy()
    _ob_buf = io.StringIO()
    with contextlib.redirect_stdout(_ob_buf):
        _ob_doc._laws()
    _ob_silent_out = _ob_buf.getvalue()
finally:
    _ob_restore(_ob_snap)
check("OB6 doctor prints `wake because: <obligation>` for a woken role (not the old "
      "post-session `refuses until`) and `silent because: ... blocked` for a role whose "
      "upstream holds it back",
      f"wake because: [{_OB_SLUG}]" in _ob_awake_out and "refuses until" not in _ob_awake_out
      and "silent because" in _ob_silent_out and "execution strategy" in _ob_silent_out,
      _ob_awake_out[-300:] + "|" + _ob_silent_out[-300:])

_ob_restore(_ob_entry_state)
sweep_parks()
