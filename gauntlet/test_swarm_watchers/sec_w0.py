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
check("W1 a complete lawful plan board wakes NOTHING: the artifacts ARE the "
      "records, no dispatcher exists to hand out done-status, and every idle plan "
      "producer costs zero sessions",
      all(w == [] for w in wakes.values()), str(wakes))
