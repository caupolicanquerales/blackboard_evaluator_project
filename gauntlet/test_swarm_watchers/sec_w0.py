# --- W0: the execution-side pair, pinned as the record->artifact->ready join -------
import verification as _ver
import task_queue as _tq  # noqa: E402  (the law tree is on sys.path via _lib)
import workspace as _ws  # noqa: E402
_FIX_SLUG = "ai-chat-agent"
_real_docker, _root = _ver.docker_access, _ws.project_root_for(_FIX_SLUG)
try:
    _ver.docker_access = lambda *a, **k: (True, "gauntlet: generator image reachable")
    _c_wake = agents["container"].wake()
    _ver.docker_access = lambda *a, **k: (False, "gauntlet: docker unreachable")
    _c_blocked = agents["container"].wake()
    _ver.docker_access = lambda *a, **k: (True, "gauntlet: generator image reachable")
    (_root / "pom.xml").parent.mkdir(parents=True, exist_ok=True)
    _container = __import__("sys").modules[agents["container"].__module__]
    _rows = [r for _t in _tq.load_index().values()
             if str(_t.get("export", "")) == settings.BUILD_MANIFEST_EXPORT
             for r in _container._manifest_rows(_t)]

    def _deps(rows):
        return "<dependencies>" + "".join(
            "<dependency><groupId>%s</groupId><artifactId>%s</artifactId><scope>%s</scope>"
            "</dependency>" % (*c.split(":")[:2], s) for c, s in rows) + "</dependencies>"

    _boms = [r for r in _rows if r[1] == "import"]
    (_root / "pom.xml").write_text(
        "<project><dependencyManagement>" + _deps(_rows) + "</dependencyManagement></project>",
        encoding="utf-8")
    _c_managed_only = _container._all_declared(_rows, _root / "pom.xml")
    (_root / "pom.xml").write_text(
        "<project><dependencyManagement>" + _deps(_boms) + "</dependencyManagement>"
        + _deps([r for r in _rows if r[1] != "import"]) + "</project>", encoding="utf-8")
    _c_done = agents["container"].wake()
    _p_before = agents["planner"].wake()
    for _tid, _task in sorted(_tq.load_index().items()):
        if _tid in _tq.database_task_ids(_FIX_SLUG) and _task.get("path"):
            _mig = _root / str(_task["path"])
            _mig.parent.mkdir(parents=True, exist_ok=True)
            _mig.write_text("-- gauntlet: storage delivered\n", encoding="utf-8")
    _p_ready = agents["planner"].wake()
finally:
    _ver.docker_access = _real_docker
check("M0 this suite's working set is CLOSED: the board, the scratch channel and the "
      "generated-project root all resolve inside its own TMP - so no wake assertion below "
      "can be answered by another module's tree (an unredirected project root would let "
      "foreign delivered SQL silence the 'storage not delivered' blocker)",
      all(_under(_p, TMP)
          for _p in (settings.COMPLETE_DIR, settings.DOMAIN_DIR, settings.PROJECTS_DIR,
                     settings.TMP_BASE, _ws_isolate.project_root_for("probe")))
      and _lib.board_root() == BOARD,
      f"root={_ws_isolate.project_root_for('probe')} tmp={TMP} board={_lib.board_root()}")
check("W0 the execution-side pair wakes on data, not on hope: the container wakes on a "
      "scaffold record whose artifact is missing, goes SILENT when the marker exists (the "
      "same record->file join the drain's stage-0 resume guard applies, so watcher and "
      "drain never double-bill), refuses to claim at all when docker is unreachable, and "
      "the planner stays asleep while the strategy's drivers have no delivered storage "
      "files, waking the moment the plan is ready",
      _c_wake == [_FIX_SLUG] and _c_blocked == [] and _c_done == []
      and not (_c_managed_only and any(s != "import" for _c, s in _rows))
      and _p_before == [] and _p_ready == [_FIX_SLUG],
      f"{_c_wake} blocked={_c_blocked} after={_c_done} "
      f"planner(before={_p_before}, ready={_p_ready})")

# --- W0b: nothing builds a project folder before the plan upstream is lawful -------
import plan_obligations as _po  # noqa: E402
_strategy_file = _po.ddd.strategy_path(_FIX_SLUG)
_maps = {p: p.read_bytes() for p in settings.CONTEXT_MAP_DIR.glob("context-map-*.json")}
_lawful = _strategy_file.read_bytes()
_marker = (_root / "pom.xml").read_bytes()
# wake() also closes delivered records; later sections need this queue as it was
_queued = {p: p.read_bytes() for p in settings.QUEUE_DIR.glob("*.json")}
(_root / "pom.xml").unlink()                  # the scaffold is owed again
try:
    _ver.docker_access = lambda *a, **k: (True, "gauntlet: generator image reachable")
    _upstream = {}
    for _case in ("lawful", "unlawful", "absent", "unmapped"):
        _strategy_file.write_bytes(_lawful)
        if _case == "unlawful":
            _strategy_file.write_text("{}", encoding="utf-8")
        elif _case == "absent":
            _strategy_file.unlink()
        elif _case == "unmapped":
            for _p in _maps:
                _p.unlink()
        _upstream[_case] = (agents["container"].wake(), _po.obligation(
            settings.DATABASE_AGENT, _FIX_SLUG))
finally:
    _ver.docker_access = _real_docker
    _strategy_file.write_bytes(_lawful)
    for _p, _bytes in _maps.items():
        _p.write_bytes(_bytes)
    (_root / "pom.xml").write_bytes(_marker)
    for _p, _bytes in _queued.items():
        _p.write_bytes(_bytes)
        (settings.COMPLETE_DIR / _p.name).unlink(missing_ok=True)
check("W0b a queued T0 record is not a verdict: the container wakes only on lawful context "
      "maps AND a lawful strategy, and the database architect owes nothing before that",
      _upstream["lawful"][0] == [_FIX_SLUG]
      and all(_upstream[c] == ([], None) for c in ("unlawful", "absent", "unmapped")),
      str(_upstream))

_saved_root, _fact = _ws.snapshot_project_root(), _ws._root_fact()
_saved_fact = _fact.read_bytes() if _fact.is_file() else None
try:
    agents["strategy"].brief("strategies")
    _pinned = _ws.board_project_root()
    _early = _pinned.exists()
finally:
    _ws.restore_project_root(_saved_root)
    if _saved_fact is None:
        _fact.unlink(missing_ok=True)
    else:
        _fact.write_bytes(_saved_fact)
check("W0c the strategy brief pins the project root without creating its folder",
      _under(_pinned, TMP) and not _early, f"{_pinned} exists={_early}")

# --- W0e: the brief and the park identity use the GATE's predicate, floor included ----
# The live-run defect this pins away: a strategy that is schema-valid but whose step log is
# neither metered nor declared uncounted was briefed "STRATEGY ALREADY LAWFUL" (the brief
# re-derived lawful from validate_strategy alone), the billed session wrote nothing, and the
# gate's unlawful-floor refusal parked the tier on a defect the brief hid. ONE predicate
# (plan_obligations.strategy_ready), three readers: gate, brief, blockers.
import json as _json  # noqa: E402
_NOVEL = "gauntlet boundary nobody counts"
_strategy_doc = _json.loads(_lawful)
_step_logs = (_strategy_doc.get("observability") or {}).setdefault("step_logs", {})
_first_ctx = next(iter(_step_logs), None)
if _first_ctx is not None and isinstance(_step_logs[_first_ctx], list):
    _step_logs[_first_ctx].append(_NOVEL)          # a step no metric pairs with
(_strategy_doc["observability"])["uncounted_steps"] = []   # and not declared uncounted
_saved_root2 = _ws.snapshot_project_root()
_e = {}
try:
    _strategy_file.write_text(_json.dumps(_strategy_doc), encoding="utf-8")
    _e = {
        "schema_ok": _po.ddd.validate_strategy(_FIX_SLUG) is None,
        "floor": _po.strategy_floor(_FIX_SLUG),
        "not_ready": not _po.strategy_ready(_FIX_SLUG),
        "brief": agents["strategy"].brief("strategies"),
        "blocked": [str(b) for b in (agents["strategy"].blockers("strategies") or ())],
    }
finally:
    _ws.restore_project_root(_saved_root2)
    _strategy_file.write_bytes(_lawful)
    _brief_lawful = agents["strategy"].brief("strategies")
_author_line = next((l for l in _e["brief"].splitlines()
                     if l.startswith("AUTHOR THE STRATEGY FOR:")), "")
_lawful_line = next((l for l in _e["brief"].splitlines()
                     if l.startswith("STRATEGY ALREADY LAWFUL ON THIS BOARD:")), "")
check("W0e a schema-valid but floor-dirty strategy is an AUTHOR target whose brief carries the "
      "gate's floor verdict verbatim and whose blockers name it too - a repair session can never "
      "be briefed 'already lawful' while the gate still refuses; a lawful strategy is not",
      _e["schema_ok"] and _NOVEL in _e["floor"] and _e["not_ready"]
      and _FIX_SLUG in _author_line and _FIX_SLUG not in _lawful_line
      and "GATE REFUSALS" in _e["brief"] and _NOVEL in _e["brief"]
      and any(_NOVEL in b for b in _e["blocked"])
      and _FIX_SLUG not in next((l for l in _brief_lawful.splitlines()
                                 if l.startswith("AUTHOR THE STRATEGY FOR:")), "")
      and "GATE REFUSALS" not in _brief_lawful
      and agents["strategy"].blockers("strategies") == [],
      f"schema_ok={_e['schema_ok']} author_line={_author_line!r} "
      f"refusal={'GATE REFUSALS' in _e['brief']} blockers={_e['blocked'][:1]}")
check("W1 a complete lawful plan board wakes NOTHING: the artifacts ARE the "
      "records, no dispatcher exists to hand out done-status, and every idle plan "
      "producer costs zero sessions",
      all(w == [] for w in wakes.values()), str(wakes))
