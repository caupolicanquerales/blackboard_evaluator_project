"""test_swarm_agents - the distributed-watcher gauntlet (ADR-002).

Three families:
  W  wake predicates of the real agents, judged against a TEMP copy of the live
     plan artifacts with the settings paths redirected: silence when the board
     satisfies an obligation, firing when it does not, and dependency
     PROPAGATION (break the map, and strategy must stay silent - upstream
     unmet means downstream never wakes, with no scheduler told so);
  M  _lib mechanics under stubbed sessions: one claim per work key across two
     live instances, attempts ceiling -> park, fact move -> unpark + fresh run;
  G design guards: agents import the law and _lib, never each other; _lib
     carries no phase identifiers; watchers/board.py hosts only the two writer
     verbs - if any of these fails, the centralization is back.

No model session runs here: _session is stubbed everywhere it could fire.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import contextlib
import io
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

TMP = Path(tempfile.mkdtemp(
    prefix="swarmagents-",
    dir="/tmp/opencode" if Path("/tmp/opencode").is_dir() else None))
BOARD = TMP / "blackboard"
BOARD.mkdir(parents=True)
os.environ["SWARM_BOARD_DIR"] = str(BOARD)
# The scratch channel travels to the watcher/board subprocesses this suite spawns exactly
# like the board does: a child left on the machine's /tmp would collide with the next run
# and leave its drafts behind.
os.environ["BLACKBOARD_TMP_BASE"] = str(TMP / "scratch")
sys.path.insert(0, str(REPO / "watchers"))
import _lib  # noqa: E402

def _under(path, root):
    """True when PATH resolves inside ROOT (either may not exist yet: this judges intent)."""
    try:
        Path(str(path)).resolve().relative_to(Path(str(root)).resolve())
        return True
    except (ValueError, OSError):
        return False


def run_suite():
    """The suite body, verbatim: module-scope scripts ended in sys.exit(),
    so pytest collecting this file EXECUTED (and killed) the runner process.
    Wrapped, it is one ordinary pytest test item AND still a standalone script."""
    for d in _lib.BOARD_DIRS:
        d.mkdir(parents=True, exist_ok=True)

    import settings  # noqa: E402
    settings.ROOT = TMP
    settings.BLACKBOARD = BOARD
    settings.QUEUE_DIR = BOARD / "queue"
    settings.COMPLETE_DIR = BOARD / "complete"
    settings.ERROR_DIR = BOARD / "error"
    settings.DOMAIN_DIR = BOARD / "domain"
    settings.CONTEXT_MAP_DIR = BOARD / "context-map"
    settings.RED_PHASE_DIR = BOARD / "red-phase"
    settings.ATTEMPTS_DIR = BOARD / "attempts"
    settings.PROJECTS_DIR = TMP / "projects"
    settings.SEED_DIR = TMP / "seed"
    # the planning scratch channel too, or a draft this suite writes lands on the
    # machine's /tmp/tasks where the next run (or the next project) will find it
    settings.TMP_BASE = TMP / "scratch"
    # The generated-project root is the ONE working-set member this suite did not isolate, so a
    # delivery gate here answered from whichever world had patched workspace.project_root_for
    # last (2026-12-03, combined runs only): W0's planner asked whether the declared migrations
    # were on disk, found ANOTHER module's delivered fixture SQL, its "storage not delivered"
    # blocker vanished and the planner woke early. Isolated runs cannot see this at all - which
    # is exactly why it survived until a shuffle caught it. Same law as the settings above: a
    # suite that reads a path owns that path.
    import workspace as _ws_isolate
    _saved_project_root_for = _ws_isolate.project_root_for
    _ws_isolate.project_root_for = lambda project: TMP / "proj" / project
    for d in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR,
              settings.DOMAIN_DIR, settings.CONTEXT_MAP_DIR, settings.PROJECTS_DIR,
              settings.SEED_DIR):
        d.mkdir(parents=True, exist_ok=True)

    # HERMETIC fixtures (2026-12-02, after a live-board wipe incident proved that a
    # test suite must never read - let alone depend on - the working board): the
    # lawful plan facts are SNAPSHOTED in gauntlet/fixtures/, versioned with the
    # tests. The live blackboard is untouchable from here.
    SRC = REPO / "gauntlet" / "fixtures"
    (BOARD / "domain").mkdir(parents=True, exist_ok=True)
    (BOARD / "context-map").mkdir(parents=True, exist_ok=True)
    shutil.copy(SRC / "domain-boundary-ai-chat-agent.json", BOARD / "domain")
    shutil.copy(SRC / "context-map-ai-chat-agent.json", BOARD / "context-map")
    for _name in ("execution-strategy", "security-spec", "performance-spec", "ai-spec"):
        shutil.copy(SRC / f"{_name}-ai-chat-agent.json", BOARD / "complete")
    for _q in SRC.glob("T0-*-ai-chat-agent.json"):
        shutil.copy(_q, BOARD / "queue")
    shutil.copytree(REPO / "seed", TMP / "seed", dirs_exist_ok=True)

    import importlib  # noqa: E402
    MODULES = {"domain-boundary-discovery-specialist": "Discovery",
               "domain-context-mapping-specialist": "Mapping",
               "agent-strategy-architect": "Strategy",
               "agent-database-architect": "Database",
               "agent-security-architect": "Security",
               "agent-performance-architect": "Performance",
               "agent-ai-architect": "Ai",
               "agent-container": "Container",
               "agent-planner-architect": "Planner"}
    _SHORT = {"domain-boundary-discovery-specialist": "discovery",
              "domain-context-mapping-specialist": "mapping",
              "agent-strategy-architect": "strategy", "agent-database-architect": "database",
              "agent-security-architect": "security", "agent-performance-architect": "performance",
              "agent-ai-architect": "ai", "agent-container": "container",
              "agent-planner-architect": "planner"}
    agents = {_SHORT[name]: getattr(importlib.import_module(name), cls)()
              for name, cls in MODULES.items()}

    global _n, _f
    _n = _f = 0


    def check(name, cond, detail=""):
        global _n, _f
        _n += 1
        if cond:
            print(" PASS " + name)
            return
        _f += 1
        _fr = sys._getframe(1)   # the call site: a red line says where to look
        print(f" FAIL {name} [{Path(_fr.f_code.co_filename).name}:{_fr.f_lineno}]"
              f"  [{detail}]")


    def sweep_parks():
        for p in (BOARD / "parked").glob("*.json"):
            p.unlink()
        for p in (BOARD / "swarm-attempts").glob("*.json"):
            p.unlink()


    # --- W: wake predicates on the lawful board -----------------------------------
    sweep_parks()
    # W1 judges the PLAN producers. The container and the planner are the two phases whose
    # input is the GENERATED tree, which this fixture board deliberately does not have - so
    # their predicates are W0 below, each stated with its own premise instead of being
    # folded into an assertion that would then be about something else.
    _plan_roles = [n for n in agents if n not in ("container", "planner")]
    wakes = {n: agents[n].wake() for n in _plan_roles}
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
        (_root / "pom.xml").write_text("<project/>\n", encoding="utf-8")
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
          "can be answered by another module's tree. (2026-12-03: the project root was the one "
          "path this suite never redirected, and in a combined run a foreign world's delivered "
          "migration SQL silenced the 'storage not delivered' blocker, so the planner appeared "
          "to wake early. Isolated runs could not show it.)",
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
          and _p_before == [] and _p_ready == [_FIX_SLUG],
          f"{_c_wake} blocked={_c_blocked} after={_c_done} "
          f"planner(before={_p_before}, ready={_p_ready})")
    check("W1 a complete lawful plan board wakes NOTHING: the artifacts ARE the "
          "records, no dispatcher exists to hand out done-status, and every idle plan "
          "producer costs zero sessions",
          all(w == [] for w in wakes.values()), str(wakes))
    # --- W7: the planner delegates the wave; it must not lose the base class's promises ---
    # The risk in a delegating watcher is silent: if the profile preflight or the backend
    # resolution is bypassed, the run bills sessions on the wrong tree (or on a missing
    # profile) and the ledger looks healthy. So both are judged on the CALL, stubbed at the
    # flow boundary - no CLI, no token.
    import plan_flow as _pf
    _planner, _seen, _wave = agents["planner"], {}, _pf._plan_domain_tasks
    _pf._plan_domain_tasks = lambda args, impl, slug: (
        _seen.update(args=args, impl=impl.__name__, slug=slug) or (True, ""))
    try:
        _want_impl = ("opencode_backend"
                      if _planner.resolved_backend() == "opencode" else "copilot_backend")
        _ok, _note = _planner._session("header", _FIX_SLUG)
        _a = _seen.get("args")
        _delegated = (_ok and _seen.get("slug") == _FIX_SLUG
                      and _seen.get("impl") == _want_impl
                      and getattr(_a, "timeout", None) == _planner.session_timeout
                      and getattr(_a, "no_auto", None) == (not _planner.auto_approve)
                      and hasattr(_a, "copilot_bin")
                      == (_planner.resolved_backend() == "github"))
        _seen.clear()
        _planner.backend = "gitlab"
        _ok2, _note2 = _planner._session("header", _FIX_SLUG)
        _refused = (_ok2 is False and not _seen and "gitlab" in str(_note2))
    finally:
        _pf._plan_domain_tasks = _wave
        _planner.backend = None
    check("W7 the planner hands the wave to plan_flow with the RESOLVED backend module and "
          "the args that path reads (session timeout, no_auto, and copilot's bin/tool only on "
          "the github tree), and an unresolvable profile refuses BEFORE the wave runs - no "
          "session is billed on a tree it cannot name",
          _delegated and _refused, f"delegated={_delegated} refused={_refused} {_note2}")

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

    # --- W5: the backend INDICATION. A watcher must state which profile tree starts
    #         its agent; nothing resolves by silent default. The declaration is tested
    #         BEHAVIORALLY (the resolved launch + the profile preflight), never by
    #         greping the file: an agent that resolves and preflights is declaring.
    _saved_backend_env = os.environ.pop("SWARM_BACKEND", None)
    try:
        for _name, _ag in agents.items():
            _declared = type(_ag).backend
            _lbl, _pth = _ag.profile_source()
            check(f"W5.{_name} declares a backend the precedence honors: the class "
                  "declaration resolves (no env, no flag) and its profile preflight is "
                  "FOUND before any bill",
                  _declared in _lib.BACKENDS and _ag.resolved_backend() == _declared
                  and _lbl is not None, f"{_declared} {_lbl} {_pth}")
    finally:
        if _saved_backend_env is not None:
            os.environ["SWARM_BACKEND"] = _saved_backend_env
    _d = agents["discovery"]
    _label, _path = _d.profile_source()
    check("W5b github backend resolves the agent id to its .github profile file and the "
          "frontmatter launch name",
          _label == "Domain Boundary Discovery Specialist"
          and str(_path).endswith(".github/agents/domain-boundary-discovery-specialist.agent.md"),
          f"{_label} {_path}")
    _d.__dict__["backend"] = "opencode"  # simulates --backend / SWARM_BACKEND precedence
    _label2, _path2 = _d.profile_source()
    check("W5c the SAME watcher on the opencode backend points at the .opencode tree "
          "(agent id as label) - one indication, two possible homes, never ambiguous",
          _label2 == "domain-boundary-discovery-specialist"
          and str(_path2).endswith(".opencode/agents/domain-boundary-discovery-specialist.md"),
          f"{_label2} {_path2}")
    _d.__dict__["backend"] = "github"
    _d.target_agent = "no-such-agent-xyz"
    _bad, _why = _d.profile_source()
    check("W5-selftest a missing profile REFUSES with the exact path it looked for - "
          "the indication is checked, not decorative (a resolver that always passed "
          "would make W5b/c meaningless)",
          _bad is None and "no-such-agent-xyz" in str(_why) and ".agent.md" in str(_why),
          str(_why)[:140])
    _d.target_agent = "domain-boundary-discovery-specialist"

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

    # --- M: _lib mechanics under stubbed sessions ----------------------------------
    (TMP / "watchme.md").write_text("v1")


    _start = threading.Barrier(2)
    _held = threading.Event()
    _rival_skipped = threading.Event()
    _outcomes = {}

    class _Twin(_lib.Agent):
        role = "twin"
        max_attempts = 3

        def __init__(self):
            self.ran = []
            self.fail = True

        def wake(self):
            return ["job"]

        def facts(self, key):
            return {"seed": _lib.sha256(TMP / "watchme.md")}

        def brief(self, key):
            return "stub-message"

        def gate(self, key):
            return None if (TMP / "done.flag").is_file() else "flag not written"

        def _session(self, message, key=None):
            # HOLD the claim while the rival attempts it. Without the hold a fast first tick
            # releases before the second thread is even scheduled, the second claim is then
            # legitimately granted, and M1 reports "two sessions ran" for a law that held -
            # a load-dependent false red (seen while a parallel deep run competed for CPU).
            # The wait is bounded, so a real deadlock fails the check instead of hanging.
            _held.set()
            _rival_skipped.wait(10)
            self.ran.append(message)
            if not self.fail:
                (TMP / "done.flag").write_text("ok")
            return (True, "stub")


    a, b = _Twin(), _Twin()

    def _tick(name, agent):
        _start.wait()                       # both instances enter run_once together
        _outcomes[name] = agent.run_once(verbose=False)
        if not agent.ran:                   # this one found the claim held: it skipped
            _rival_skipped.set()

    threads = [threading.Thread(target=_tick, args=(n, x)) for n, x in (("a", a), ("b", b))]
    [o.start() for o in threads]
    _held.wait(10)
    [o.join(30) for o in threads]
    _res = sorted(str(v) for v in _outcomes.values())
    check("M1 two live instances of the SAME agent, one work key: exactly one "
          "session ran - the O_EXCL lock IS the claim, the loser skips the tick "
          "without error, retry or coordination traffic",
          len(a.ran) + len(b.ran) == 1
          and _res.count("[('job', 'busy-elsewhere')]") == 1
          and not any("parked" in r or "brief-error" in r for r in _res),
          f"a={len(a.ran)} b={len(b.ran)} outcomes={_res}")

    sweep_parks()
    a.ran.clear()
    ticks = [a.run_once(verbose=False) for _ in range(4)]
    attempts = json.loads((BOARD / "swarm-attempts" / "twin.job.json").read_text())
    check("M2 a failing obligation burns exactly max_attempts sessions and parks: "
          "the ceiling is a file, so it also holds across process restarts - and "
          "the tick after the park runs NO session at all",
          attempts["attempts"] == a.max_attempts
          and (BOARD / "parked" / "twin.job.json").is_file()
          and len(a.ran) == a.max_attempts
          and ticks[-1] == [("job", "parked")],
          f"attempts={attempts} ran={len(a.ran)} last={ticks[-1]}")

    (TMP / "watchme.md").write_text("v2 - the re-plan moved the bytes")
    a.fail = False
    before = len(a.ran)
    out = a.run_once(verbose=False)
    check("M3 a fact change OPENS the park by itself: the next tick runs again with "
          "a fresh attempt budget, and the satisfied gate lands DONE (§1.4's "
          "anti-storm rule, now expressed entirely as file state)",
          out == [("job", "done")] and not (BOARD / "parked" / "twin.job.json").is_file()
          and len(a.ran) == before + 1, str(out))

    # --- M4: the stale-lock takeover is race-free. A lock file carries a creation
    #         TOKEN; a steal needs the O_EXCL takeover marker for THAT token, and the
    #         post-marker re-read refuses to delete bytes the stealer never observed.
    #         (The old sequence let two watchers waking on one dead lock unlink each
    #         other's fresh claim and BOTH believe they hold it.)
    _lk = _lib.LOCKS / "twin3.job.lock"
    _stale = {"pid": 999998, "token": "cafebabe000011112222333344445555", "at": 0, "ttl": 1}
    _lk.write_text(json.dumps(_stale), encoding="utf-8")
    os.utime(_lk, (0, 0))
    _got = _lib.claim("twin3", "job", ttl=60)
    _rec = json.loads(_got.read_text(encoding="utf-8")) if _got else {}
    check("M4 a stale lock is stolen once: the takeover writes a fresh unique token and "
          "this pid, and a second claim on that fresh lock finds nothing to steal",
          _got is not None and _rec.get("token") and _rec["token"] != _stale["token"]
          and _rec.get("pid") == os.getpid()
          and _lib.claim("twin3", "job", ttl=60) is None, str(_rec)[:120])
    if _got is not None:
        _lib.release(_got)
    # a rival that won the takeover marker first: this watcher skips the tick AND
    # leaves the observed lock alone - it may not plow through a live takeover
    _lk.write_text(json.dumps(_stale), encoding="utf-8")
    os.utime(_lk, (0, 0))
    _marker = _lib.LOCKS / f"twin3.job.{_stale['token']}.takeover"
    _marker.touch()
    _rival = _lib.claim("twin3", "job", ttl=60)
    check("M4b while a rival owns the takeover marker for the stale generation, claim "
          "REFUSES without unlinking anything: the double-kill of the fresh lock is gone",
          _rival is None and _lk.is_file())
    _marker.unlink()
    _lk.unlink(missing_ok=True)

    # --- M4c/M4d: the silent-skip fix (2026-12-04 live: the mapping watcher waited on a
    #         dead holder's ttl for 13 minutes with an EMPTY log - indistinguishable from
    #         a broken or hung process, because the generic busy path printed nothing).
    #         A lock wait is a waiting STATE: it announces itself once per reason and
    #         closes once on takeover, exactly like every other waiting line in the engine.
    class _Waiter(_lib.Agent):
        role = "twin4"

        def __init__(self):
            self.ran = []

        def wake(self):
            return ["job"]

        def facts(self, key):
            return {"stub": _lib.sha256_text("waiter")}

        def brief(self, key):
            return "stub-message"

        def gate(self, key):
            return None

        def _session(self, message, key=None):
            self.ran.append(message)
            return (True, "stub")

    _w4 = _lib.LOCKS / "twin4.job.lock"
    _w4.write_text(json.dumps({"pid": os.getpid(), "token": "livegen00001",
                               "at": 0, "ttl": 1080}), encoding="utf-8")
    _w = _Waiter()
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _r1 = _w.run_once(verbose=False)
        _r2 = _w.run_once(verbose=False)
    _waits = [x for x in _buf.getvalue().splitlines() if "waiting (nothing billed)" in x]
    check("M4c a LIVE holder's lock: the skipped tick says so exactly ONCE across ticks "
          "(the age moves, the reason does not), bills nothing and runs no session - the "
          "generic busy path is no longer silence",
          _r1 == [("job", "busy-elsewhere")] and _r2 == [("job", "busy-elsewhere")]
          and len(_waits) == 1 and "twin4.job" in _waits[0]
          and not _w.ran, _buf.getvalue()[:220])
    _lib.release(_w4)
    _buf2 = io.StringIO()
    with contextlib.redirect_stdout(_buf2):
        _r3 = _w.run_once(verbose=False)
    _txt2 = _buf2.getvalue()
    check("M4d the takeover after release prints exactly one clear line and runs the "
          "session - the wait bookend closes (verbose=False keeps DONE silent)",
          _r3 == [("job", "done")] and len(_txt2.splitlines()) == 1
          and "wait cleared" in _txt2 and len(_w.ran) == 1, _txt2[:200])
    (TMP / "done.flag").unlink(missing_ok=True)
    (BOARD / "swarm-attempts" / "twin4.job.json").unlink(missing_ok=True)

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

    # --- M6: the park re-opens on a SLICE-ONLY fix (strategy untouched) - the exact
    #         dead-park the old strategy-only facts() produced
    _sec_key = "ai-chat-agent"
    _lib.park(agents["security"].role, _sec_key,
              agents["security"].facts(_sec_key), "gauntlet: stale slice join")
    check("M6a a park holds while the inputs are the same bytes (no retry storm)",
          _lib.park_state(agents["security"].role, _sec_key,
                          agents["security"].facts(_sec_key)) == "parked")
    _slice = BOARD / "domain" / "domain-boundary-ai-chat-agent.json"
    _slice_bytes = _slice.read_bytes()
    _slice.write_bytes(_slice_bytes + b" ")
    check("M6b moving ONLY the slice opens the park by itself - the human fix the old "
          "facts() could never see",
          _lib.park_state(agents["security"].role, _sec_key,
                          agents["security"].facts(_sec_key)) is None
          and not (BOARD / "parked" / f"{agents['security'].role}.{_sec_key}.json").is_file())
    _slice.write_bytes(_slice_bytes)

    # --- M8: the AWAIT clause (2026-12-03). The strategy was rewritten twice while it still
    #         named no `tech_stack`; each rewrite moved the fact hash, each moved hash unparked
    #         the wave, and every one of those sessions died on the same unreadable input. A
    #         park now records the blocking VERDICTS and lifts on bytes-moved AND verdict-gone,
    #         which is STRICTLY STRICTER than the byte rule - never looser - so no role can
    #         park-spin faster than before and no new obligation is blinded to a fix.
    _m8_role, _m8_key = agents["strategy"].role, "strategies"
    _m8_facts = agents["strategy"].facts(_m8_key)
    _m8_verdict = ("execution-strategy-ai-chat-agent.json names no stack language: the planner "
                   "resolves the tech-stack skill from it")
    _m8_park = BOARD / "parked" / f"{_m8_role}.{_m8_key}.json"
    _m8_saved = _m8_park.read_bytes() if _m8_park.is_file() else None
    _lib.park(_m8_role, _m8_key, _m8_facts, "gauntlet: stackless strategy", [_m8_verdict])
    check("M8a moving bytes while the SAME verdict still stands keeps the park shut (a retry "
          "cannot help; the fact hash alone used to buy another billed session per rewrite)",
          _lib.park_state(_m8_role, _m8_key, dict(_m8_facts, moved="sha256:1"),
                          [_m8_verdict]) == "parked" and _m8_park.is_file())
    check("M8b and the clause is strictly stricter, never looser: the verdict gone but the "
          "inputs UNCHANGED still keeps the park shut (the byte rule alone would not lift it "
          "either, and a park must never open faster than it used to)",
          _lib.park_state(_m8_role, _m8_key, _m8_facts, []) == "parked"
          and _m8_park.is_file())
    check("M8c the fix opens it: bytes moved AND no recorded verdict survives -> unpark, and "
          "the attempts counter resets so the role gets a full budget again",
          _lib.park_state(_m8_role, _m8_key, dict(_m8_facts, moved="sha256:1"),
                          ["execution-strategy-ai-chat-agent.json declares no surfaces"]) is None
          and not _m8_park.is_file()
          and not (_lib.ATTEMPTS / f"{_m8_role}.{_m8_key}.json").is_file())
    _lib.park(_m8_role, "noawait", _m8_facts, "gauntlet: historical shape")
    check("M8d a park with NO await clause keeps the historical byte behaviour byte for byte "
          "(M6 and every existing obligation are untouched by this feature)",
          _lib.park_state(_m8_role, "noawait", dict(_m8_facts, moved="sha256:1"),
                          [_m8_verdict]) is None
          and not (_lib.PARKS / f"{_m8_role}.noawait.json").is_file())
    import ddd  # noqa: E402  (witness arrives on sys.path through _lib)
    _patched = ddd.validate_strategy
    ddd.validate_strategy = lambda _s: _m8_verdict
    try:
        _m8_live = [str(b) for b in (agents["strategy"].blockers(_m8_key) or ())]
    finally:
        ddd.validate_strategy = _patched
    check("M8e the clause is the GATE'S OWN verdict, not a copy of it: blockers() reads "
          "ddd.validate_strategy live, so a park can never record a stale reason while the "
          "board moved on (the same accessor the wake and the pipeline consult)",
          _m8_live and _m8_verdict in _m8_live
          and [str(b) for b in (agents["strategy"].blockers(_m8_key) or ())] == [],
          str(_m8_live)[:200])
    if _m8_saved is not None:
        _m8_park.write_bytes(_m8_saved)
    else:
        _m8_park.unlink(missing_ok=True)

    # --- M9: the board is READ WHEN USED. These paths were import-time constants, so in one
    #         process the first module to import _lib fixed the board for every later module:
    #         an order-dependent gauntlet failure where a lock file "vanished" (it was written
    #         to another module's temp board all along) - the same class settings.model_for
    #         already forbids.
    _m9_token = _lib.snapshot_board()
    try:
        os.environ["SWARM_BOARD_DIR"] = str(TMP / "board-one")
        _m9_a = (_lib.PARKS, _lib.ATTEMPTS, _lib.LEDGER)
        os.environ["SWARM_BOARD_DIR"] = str(TMP / "board-two")
        _m9_b = (_lib.PARKS, _lib.ATTEMPTS, _lib.LEDGER)
        os.environ["SWARM_BOARD_DIR"] = ""
        _m9_empty = _lib.BLACKBOARD
        _m9_strict = all(hasattr(_lib, n) is False for n in ("NO_SUCH_ATTR", "PARK"))
    finally:
        _lib.restore_board(_m9_token)
    check("M9 _lib resolves board paths at access time, not at import: two env values in one "
          "process yield two boards, an EMPTY value falls back to the repo board rather than "
          "the cwd, and the compat attributes still refuse unknown names (so a typo cannot "
          "silently read None)",
          all(_x.parent == TMP / "board-one" for _x in _m9_a)
          and all(_x.parent == TMP / "board-two" for _x in _m9_b)
          and _m9_empty == _lib.ROOT / "blackboard" and _m9_strict,
          f"{_m9_a} {_m9_b} {_m9_empty}")
    _m9_shadow = [k for k in ("BLACKBOARD", "LOCKS", "PARKS", "ATTEMPTS", "LEDGER", "BOARD_DIRS")
                  if k in _lib.__dict__]
    check("M9b no redirect leaves a SHADOW behind: a setattr-style snapshot installs a real "
          "module attribute that outranks the accessor forever, pinning the whole process (and "
          "every later child session) to one board - the live-board leak this replaces",
          not _m9_shadow, str(_m9_shadow))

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

    # --- M8: board --emit refuses a cross-agent id collision CLEANLY and NAMES the
    #         next free id: the brief computes NEXT FREE T0 ID before the session runs,
    #         so a racing agent may have taken it - the retry must not re-derive blind
    import task_queue  # noqa: E402  (the law tree is on sys.path via _lib)
    _dup_src = sorted((BOARD / "queue").glob("T0-*.json"))[0]
    _dup = json.loads(_dup_src.read_text(encoding="utf-8"))
    (TMP / "colliding-draft.json").write_text(json.dumps([_dup]), encoding="utf-8")
    _reason = task_queue.emit_tasks([str(TMP / "colliding-draft.json")]) or ""
    _m = re.search(r"renumber this task to (T\d-\d{3})", _reason)
    check("M8 an emit against a taken id is refused with the exact next free id, free "
          "on the board (collision -> clean retry, never a silent double-write)",
          bool(_reason) and _dup["id"] in _reason and _m is not None
          and _m.group(1) not in task_queue.load_index(), _reason[:220])

    # --- M9: the ledger append is serialized under a flock: two watchers finishing the
    #         same instant land WHOLE lines, never interleaved halves (this file IS the
    #         observability - a corrupt line is a lost transition)
    _led = BOARD / "ledger" / "swarm.jsonl"
    _before = len(_led.read_text(encoding="utf-8").splitlines()) if _led.is_file() else 0


    def _spam(tag):
        for i in range(120):
            _lib.ledger("gauntlet-spam", role="spam", key=tag, note=("x" * 300) + f"#{i}")


    _threads = [threading.Thread(target=_spam, args=(_t,)) for _t in ("A", "B")]
    [o.start() for o in _threads]
    [o.join() for o in _threads]
    _bad = 0
    for _ln in _led.read_text(encoding="utf-8").splitlines()[_before:]:
        try:
            _rec9 = json.loads(_ln)
            if _rec9.get("event") != "gauntlet-spam" or not str(_rec9.get("note", "")).startswith("xxx"):
                _bad += 1
        except json.JSONDecodeError:
            _bad += 1
    check("M9 concurrent ledger appends never interleave: 240 fat lines from two "
          "writers land 240 parseable records",
          _bad == 0, f"{_bad} corrupt line(s)")

    # --- M10: state-file writes are atomic (sibling tmp + os.replace): a reader can
    #          never catch attempts or park mid-truncation - a killed writer used to
    #          leave torn JSON that park_state() GUESSED as parked and attempts_bump()
    #          silently reset to zero (the ceiling, defeated by a SIGKILL)
    _atq = _lib.ATTEMPTS / "atomic.job.json"
    _reads, _corrupt = [], []
    _stop = threading.Event()


    def _reader():
        while not _stop.is_set():
            try:
                _reads.append(json.loads(_atq.read_text(encoding="utf-8")).get("attempts"))
            except FileNotFoundError:
                pass
            except (OSError, ValueError):
                _corrupt.append("torn")


    def _bumps():
        for _ in range(400):
            _lib.attempts_bump("atomic", "job")


    _w = threading.Thread(target=_bumps)
    _rs = [threading.Thread(target=_reader) for _ in range(3)]
    _w.start()
    [o.start() for o in _rs]
    _w.join()
    _stop.set()
    [o.join() for o in _rs]
    _final = json.loads(_atq.read_text(encoding="utf-8"))
    check("M10 attempts_bump never exposes a torn record: every concurrent reader parse "
          f"succeeded ({len(_reads)} reads), the counter landed exact ({_final['attempts']}"
          "/400), and no .tmp litter survives",
          not _corrupt and _final["attempts"] == 400
          and not list(_lib.ATTEMPTS.glob("*.tmp")) and not list(_lib.PARKS.glob("*.tmp")),
          f"corrupt={len(_corrupt)} reads={len(_reads)} final={_final.get('attempts')}")
    _lib.park("atomic", "job", {"f": "1"}, "gauntlet: atomicity")
    _pq = _lib.PARKS / "atomic.job.json"
    check("M10b park() lands whole: the record parses straight away (no half-written JSON "
          "for park_state to misread) and the tmp sibling is gone",
          json.loads(_pq.read_text(encoding="utf-8"))["reason"] == "gauntlet: atomicity"
          and not list(_lib.PARKS.glob("*.tmp")))
    _pq.unlink()
    _atq.unlink()

    # --- G: design guards (the coupling this redesign exists to kill) --------------
    # Every guard below judges the IMPORTED modules and their RUNTIME state, never
    # their source text: a refactor that preserves the graph stays green, and a
    # regression in the graph fails even if the strings it used to grep survive.
    # (W and M above already EXECUTED every watcher's wake/gate/facts once - lazy
    # function-level imports would have bound their module objects by now.)
    _watcher_mods = {name: importlib.import_module(name) for name in MODULES}
    cross = []
    for _name, _m in _watcher_mods.items():
        for _v in vars(_m).values():
            _vn = getattr(_v, "__name__", "")
            if isinstance(_v, type(sys)) and _vn in MODULES and _vn != _name:
                cross.append(f"{_name} imported {_vn}")
    check("G1 no agent imports another agent: the coupling is absent from every "
          "watcher's RUNTIME namespace after all predicates have executed - order "
          "lives in the board, not in an import graph",
          not cross, str(cross))
    check("G1b every agent leans on the shared mechanics: _lib is the same module "
          "object in all seven namespaces (one seam, no forks)",
          all(getattr(m, "_lib", None) is _lib for m in _watcher_mods.values()))
    check("G2 _lib is pure mechanics: it imports no settings (so it can hold no role "
          "constant), and the M block just ran the base loop over an ARBITRARY role "
          "('twin') through claim/session/gate/park - role-agnosticism proven, not "
          "greped",
          not hasattr(_lib, "settings")
          and not any(hasattr(_lib, token) for token in
                      ("DISCOVERY_AGENT", "MAPPING_AGENT", "ARCHITECT_STRATEGY_AGENT",
                       "DATABASE_AGENT", "SECURITY_AGENT", "PERFORMANCE_AGENT", "AI_AGENT")),
          "role knowledge leaked into _lib's namespace")
    # --- G2b: the launch seam is EXECUTED here, not merely inspected. On 2026-12-03 a free
    #         name (`settings`) inside _lib.Agent._session passed G2 - which checks the
    #         namespace - and then raised NameError inside every real github session, parking
    #         three roles without billing a single call. The CLI is stubbed, so this proves the
    #         path, the argv and the ledger line for BOTH trees at zero cost.
    import agent_runners as _ar
    import opencode_backend as _ob  # noqa: F401  (patched through the same module object)
    import copilot_backend as _cb
    _cb_hard_ceiling = _cb.hard_kill_ceiling
    _Seam = type("Seam", (_lib.Agent,), {
        "role": "seam", "target_agent": settings.ARCHITECT_STRATEGY_AGENT,
        "wake": lambda s: [], "brief": lambda s, k: "SEAM-MESSAGE", "gate": lambda s, k: None})
    _seen_cmd = {}

    def _cap_o(command, timeout, cwd, *a, **k):
        _seen_cmd["opencode"] = list(command)
        return (True, "")

    def _cap_g(command, timeout, cwd, *a, **k):
        _seen_cmd["github"] = list(command)
        _seen_cmd["github_hard"] = k.get("hard_calls")
        return (True, "", 0)

    _real_runners = (_ar.run_agent, _cb.run_agent)
    os.environ["SWARM_SUPERVISOR_MODEL"] = "seam-model-id"
    seam_err = {}
    try:
        _ar.run_agent = _cap_o
        s_o = _Seam()
        s_o.backend = "opencode"
        try:
            ok_o, note_o = s_o._session("SEAM-MESSAGE", "k")
        except Exception as exc:          # a broken seam must REPORT, not abort the suite
            ok_o, note_o = False, f"{type(exc).__name__}: {exc}"
            seam_err["opencode"] = note_o
        _cb.run_agent = _cap_g
        s_g = _Seam()
        s_g.backend = "github"
        try:
            ok_g, note_g = s_g._session("SEAM-MESSAGE", "k")
        except Exception as exc:
            ok_g, note_g = False, f"{type(exc).__name__}: {exc}"
            seam_err["github"] = note_g
    finally:
        _ar.run_agent, _cb.run_agent = _real_runners
        os.environ.pop("SWARM_SUPERVISOR_MODEL", None)

    def _model_of(cmd):
        return cmd[cmd.index("--model") + 1] if cmd and "--model" in cmd else None

    _seam_launch = sum(1 for e in ([json.loads(l) for l in
                                    (_lib.LEDGER / "swarm.jsonl").read_text().splitlines()]
                                   if (_lib.LEDGER / "swarm.jsonl").is_file() else [])
                       if e.get("event") == "launch" and e.get("role") == "seam")
    check("G2b the launch seam runs on BOTH backends: no NameError from _lib (which must never "
          "import settings), the argv that would actually be exec'd carries the operator's "
          "--model for each tree, the ledger records both launches, and the copilot kill "
          "ceiling is the BACKEND's policy - not a second, stricter number invented per entry "
          "point (2026-12-03: the watcher armed the raw budget, the pipeline armed the slacked "
          "one, and every role died 'one call past the cap' with its work unfinished)",
          bool(ok_o) and bool(ok_g)
          and _model_of(_seen_cmd.get("opencode", [])) == "seam-model-id"
          and _model_of(_seen_cmd.get("github", [])) == "seam-model-id"
          and _seam_launch == 2
          and _seen_cmd.get("github_hard") == _cb_hard_ceiling(s_g.max_calls)
          and _seen_cmd.get("github_hard") != s_g.max_calls,
          f"ok=({ok_o},{note_o},{ok_g},{note_g}) seam_err={seam_err} models="
          f"{ {k: _model_of(v) for k, v in _seen_cmd.items() if isinstance(v, list)} } "
          f"hard={_seen_cmd.get('github_hard')} budget={getattr(s_g, 'max_calls', None)} "
          f"launches={_seam_launch}")
    r_bad = subprocess.run([sys.executable, str(REPO / "watchers" / "board.py"),
                            "--lint", str(TMP / "definitely-missing.json")],
                           capture_output=True, text=True)
    check("G3b the writer CLI is real, not a stub: --lint on a missing file exits "
          "nonzero with an ERR line (the lint contract the carriers quote)",
          r_bad.returncode != 0 and "ERR" in r_bad.stdout, f"{r_bad.returncode} {r_bad.stdout[:120]}")

    # --- G4: the header is a DATA SLIP, judged on what the session RECEIVES. The
    #         profile carries identity, law, scope and budget; the session store carries
    #         attribution (agent_of_session). The old guard greped builder source for
    #         banned prose; this one RENDERS the brief over the fixture board and reads
    #         the slip - an unresolved {placeholder} or an identity sentence in the
    #         RENDERED message is the regression; a reflow of the builder source is not.
    #         (Profile-side guards - headers, budgets, permissions, mirror parity -
    #         moved to the registry suite gauntlet/test_agent_contracts.py.)
    import importlib  # noqa: E402
    import session_audit  # noqa: E402  (the law tree is on sys.path via _lib)


    def _classify_by_store():
        role, _unit = session_audit.classify("DOMAIN: demo\nWRITE: x.json",
                                             agent_name="Blackboard Security Architect")
        legacy, _ = session_audit.classify("You are the blackboard security architect for "
                                           "this repository. Run your workflow...")
        return role == "security" and legacy == "security"


    _UNRESOLVED = re.compile(r"\{[a-z_][a-z_0-9]*\}")
    _G4_KEYS = {"discovery": None, "mapping": None, "strategy": "strategies",
                "database": "ai-chat-agent", "security": "ai-chat-agent",
                "performance": "ai-chat-agent", "ai": "ai-chat-agent"}
    for _name, _key in _G4_KEYS.items():
        _rendered = agents[_name].brief(_key)
        check(f"G4.{_name} the rendered brief is a complete working set: engine-computed "
              "paths, zero unresolved placeholders (template correctness of a Python "
              "function - what the model reads is graded by bench_live, not here)",
              not _UNRESOLVED.findall(_rendered)
              and any(k in _rendered for k in ("DOMAIN", "SEED:", "READ FOLDER", "DOMAINS")),
              _rendered[:160])
    check("G4d attribution comes from the store, not the prose: session_audit.classify "
          "maps the recorded agentDisplayName to a role, so a header that never says who "
          "the agent is still costs-audit-tracks (historic message markers keep working)",
          _classify_by_store())

    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nSWARM-WATCHERS SUITE: {_n - _f}/{_n}")
    print(f"   FAILED: {'none' if _f == 0 else str(_f) + ' case(s)'}")
    return 1 if _f else 0


def test_swarm_watchers():
    assert run_suite() == 0


if __name__ == "__main__":
    sys.exit(run_suite())
