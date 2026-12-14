"""test_tdd_attribution/test_ta_attribution.py: sections test_a_attribution_a, test_a_attribution_b, test_a_attribution_c, test_a_attribution_d, test_a_attribution_e (source order = the chain; the folder is the module)."""
from ._shared import (
    _Path,
    demand_verdict,
    dispatchers,
    json,
    task,
    tdd_engine,
    test_gate,
)


def test_a_attribution_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    t_box = task(export="com.x.Channel")
    v = demand_verdict([{"member": "compute(java.lang.Object)", "owner": "Channel", "kind": "method"}])
    check("A1 method demand on MY exported type charges me",
          tdd_engine._own_type_member_demand(v, t_box) is True)
    check("A2 demand owned by a peer does not charge me",
          tdd_engine._own_type_member_demand(
              demand_verdict([{"member": "save(Order)", "owner": "Repository", "kind": "method"}]), t_box) is False)
    # nested-vs-top-level: class demand whose member is NOT resolvable elsewhere -> mine
    (ROOT / "blackboard" / "queue" / "T2-001-p.json").write_text(json.dumps(t_box))
    nested = demand_verdict([{"member": "Row", "owner": "Channel", "kind": "class"}])
    check("A3 unresolvable class located in my type is a nested gap I own",
          tdd_engine._own_type_member_demand(nested, t_box) is True)
    # the same phrasing where the member IS someone else's export -> not mine
    peer = task(tid="T2-002", export="Row")
    (ROOT / "blackboard" / "queue" / "T2-002-p.json").write_text(json.dumps(peer))
    check("A4 class located in my type that another unit exports is NOT my gap",
          tdd_engine._own_type_member_demand(nested, t_box) is False)
    # hole detector subtraction
    holes_plain = tdd_engine._unresolvable_missing({"status": "compile_error", "missing_symbols": ["Ghost"],
                                                    "member_demands": []}, t_box)
    check("A5 unattributable missing type is a scheduling hole", holes_plain == ["Ghost"], str(holes_plain))
    holes_cond = tdd_engine._unresolvable_missing(
        {"status": "compile_error", "missing_symbols": ["Row2"],
         "member_demands": [{"member": "Row2", "owner": "Channel", "kind": "class"}]}, t_box)
    check("A6 demand-attached symbol is conditional, not a hole (false-abort guard)",
          holes_cond == [], str(holes_cond))


def test_a_attribution_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    global kind_task, port_file
    # problem_kinds drives cascade-vs-structural and the moving-port deferral WITHOUT
    # the engine reading a single message phrase (fields present, text would lie).
    KINDS = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
             "missing_symbols": [],
             "member_demands": [], "failures": [], "counts": {},
             "excerpt": [f"{ROOT}/proj/src/main/java/x/Channel.java:[4,1] totally unrelated prose"],
             "blamed_files": ["Channel.java"],
             "problem_kinds": [{"file": "Channel.java", "line": 4, "kind": "supertype",
                                "supertypes": ["Gateway"]}]}
    kind_task = task(tid="T2-601", export="Chan", path="src/main/java/x/Channel.java",
                     deps=("T1-601",))
    (ROOT / "blackboard" / "queue" / "T1-601-p.json").write_text(json.dumps(
        task(tid="T1-601", export="ChanTest", deps=[], stage=1,
             path="src/test/java/x/ChanTest.java")))
    (ROOT / "blackboard" / "queue" / "T2-601-p.json").write_text(json.dumps(kind_task))
    (ROOT / "blackboard" / "queue" / "T2-602-p.json").write_text(json.dumps(
        task(tid="T2-602", export="Gateway")))
    check("A7 supertype problem defers while the peer owns the port (field-driven)",
          tdd_engine._peer_supertype_conflict(kind_task, KINDS) is True)
    check("A7b full precedence: own-file structural + peer supertype -> DEFER, not charge",
          tdd_engine._blocked_by_peers(KINDS, kind_task) is True)
    check("A8 cascade kind keeps own-file blame from charging the victim",
          tdd_engine._own_structural(
              {**KINDS, "problem_kinds": [{"file": "Channel.java", "line": 4,
                                           "kind": "missing-symbol"}]},
              "Channel.java", []) is False)
    check("A9 structural kind charges my own file",
          tdd_engine._own_structural(KINDS, "Channel.java", []) is True)
    (_Path(ROOT) / "proj" / "src" / "main" / "java" / "x").mkdir(parents=True, exist_ok=True)
    port_file = _Path(ROOT) / "proj" / "src" / "main" / "java" / "x" / "Gateway.java"
    check("A10 deferral intact while the port is NOT on the tree",
          tdd_engine._blocked_by_peers(KINDS, kind_task) is True)
    port_file.write_text("package x;\npublic interface Gateway { void send(); }\n")
    check("A11 materialized port + own structural defect -> CHARGE, not defer",
          tdd_engine._blocked_by_peers(KINDS, kind_task) is False)


def test_a_attribution_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    global BEANY, repo_task, validator_task
    port_file.unlink()
    # A12-A14: context-boot bean demands (the live T2-012 deadlock): while a PENDING peer
    # owns the demanded bean the booting unit defers (zero cost, payload stays woven - a
    # quarantine revert would hole the whole test tree); it is charged only when the bean
    # is its OWN export, or when no pending peer owns it (honest, capped surfacing).
    BEANY = {"status": "assertion_failure", "exit_code": 1, "missing_symbols": [],
             "member_demands": [], "failures": [{"test": "x.RepoTest.append", "message": "boom"}],
             "counts": {"run": 3, "failures": 0, "errors": 3},
             "bean_demands": ["com.x.SampleValidator"]}
    validator_task = task(tid="T2-061", export="com.x.SampleValidator")
    repo_task = task(tid="T2-062", export="com.x.EventLogRepository")
    (ROOT / "blackboard" / "queue" / "T2-061-p.json").write_text(json.dumps(validator_task))
    (ROOT / "blackboard" / "queue" / "T2-062-p.json").write_text(json.dumps(repo_task))
    check("A12 boot demand for a pending peer's bean DEFERS the booting unit (message would lie)",
          tdd_engine._blocked_by_peers({**BEANY, "status": "assertion_failure"}, repo_task) is True)
    check("A13 boot demand for the unit's OWN exported type CHARGES (make my type a bean)",
          tdd_engine._blocked_by_peers(BEANY, validator_task) is False)
    (ROOT / "blackboard" / "queue" / "T2-061-p.json").unlink()
    (ROOT / "blackboard" / "complete" / "T2-061-p.json").write_text(json.dumps(validator_task))
    check("A14 boot demand no pending peer owns CHARGES (surfacing, not deadlock)",
          tdd_engine._blocked_by_peers(BEANY, repo_task) is False)
    (ROOT / "blackboard" / "complete" / "T2-061-p.json").unlink()
    # A15-A17: the quarantine revert policy (live T2-003 domain freeze): reverting a
    # payload the completed suite PROVED harmless deletes a type peers' files import and
    # holes the whole tree; reverting stays exactly for compile poison and unknown verdicts.
    keep_task = task(tid="T2-070", export="com.x.SampleValidator")
    (ROOT / "blackboard" / "coder-changes" / "T2-070.json").write_text(
        json.dumps({"targetFile": "src/main/java/x/SampleValidator.java"}))
    (ROOT / "blackboard" / "weave-results" / "T2-070.json").write_text(json.dumps({"status": "ok"}))
    test_gate._write_memo(keep_task, "red", {"verdict_version": 2, "status": "assertion_failure",
                                             "exit_code": 1, "failures": [], "counts": {}})
    check("A15 assertion_failure + payload woven in a COMPLETED suite = proven harmless -> KEEP",
          tdd_engine._payload_proven_harmless(keep_task) is True)
    test_gate._write_memo(keep_task, "red", {"verdict_version": 2, "status": "compile_error",
                                             "exit_code": 1, "missing_symbols": ["X"],
                                             "failures": [], "counts": {}})
    check("A16 compile_error verdict -> classic revert (poison or unknown)",
          tdd_engine._payload_proven_harmless(keep_task) is False)
    (ROOT / "blackboard" / "weave-results" / "T2-070.json").unlink()
    test_gate._write_memo(keep_task, "red", {"verdict_version": 2, "status": "assertion_failure",
                                             "exit_code": 1, "failures": [], "counts": {}})
    check("A17 nothing spliced into the tree -> nothing to keep",
          tdd_engine._payload_proven_harmless(keep_task) is False)


def test_a_attribution_d(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # A18: the T2-003 domain freeze. The demanded class IS on the tree (woven by its
    # producer, gate or no gate): what is missing is a REGISTRATION someone can write in
    # their own file - deferring every demanding unit (including the plan's wiring unit)
    # deadlocks the domain, so CHARGE; ledger caps bound the bystander churn.
    (ROOT / "blackboard" / "queue" / "T2-061-p.json").write_text(json.dumps(validator_task))
    (ROOT / "proj" / "src" / "main" / "java" / "x" / "SampleValidator.java").write_text(
        "package x;\npublic class SampleValidator { }\n")
    check("A18 materialized bean class + pending peer owner -> CHARGE (no domain deadlock)",
          tdd_engine._blocked_by_peers(BEANY, repo_task) is False)
    (ROOT / "proj" / "src" / "main" / "java" / "x" / "SampleValidator.java").unlink()
    check("A18b same demand, class NOT materialized -> defer stays (waiting can resolve it)",
          tdd_engine._blocked_by_peers(BEANY, repo_task) is True)
    # A19: attribution must read the FULL blame evidence. The wave digest's selector-filtered
    # excerpt hid the peer-owned wiring file, and the demand-owner unit was billed 3 attempts
    # for a call site it does not own (seed-002 rerun 14:03, T2-017).
    wiring = task(tid="T2-077", export="TelemetryWiringConfiguration")
    (ROOT / "blackboard" / "queue" / "T2-077-p.json").write_text(json.dumps(wiring))
    PEER_OWNED = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                  "missing_symbols": ["ReorderWindow(com.pulse.properties)"],
                  "member_demands": [{"member": "ReorderWindow(properties)", "owner": "ReorderWindow",
                                      "kind": "constructor"}],
                  "failures": [], "counts": {}, "excerpt": [],
                  # O1 (2026-11-25): the tool positions every compile error and TYPES the
                  # blame set; the excerpt prose that used to drive this decision is
                  # DISPLAY ONLY. Behavior pin unchanged: the peer-owned wiring file's
                  # owner defers while its call site is unadjudicated.
                  "blamed_files": ["TelemetryWiringConfiguration.java"],
                  "problem_kinds": [{"file": "TelemetryWiringConfiguration.java", "line": 32,
                                     "kind": "other"}]}
    demanded = task(tid="T2-076", export="com.x.ReorderWindow", deps=("T1-076",))
    check("A19 every blamed MAIN file belongs to a queued peer -> demand owner DEFERS",
          tdd_engine._blocked_by_peers(PEER_OWNED, demanded) is True)
    (ROOT / "blackboard" / "queue" / "T2-077-p.json").unlink()
    # A20: the partial-tree storm (2026-11-12 14:2x). A quarantined sibling whose payload
    # was DISCARDED leaves its class absent from the tree - every bystander gate would pay
    # 3 blind charges against that hole. It now holds the wave gate like an unwoven peer.
    (ROOT / "blackboard" / "error" / "T2-620-p.json").write_text(
        json.dumps(task(tid="T2-620", export="Ghost")))
    check("A20 dead sibling with discarded payload holds the wave gate",
          "T2-620" in tdd_engine._sibling_payloads_pending(kind_task))
    (ROOT / "blackboard" / "error" / "T2-621-p.json").write_text(json.dumps(task(tid="T2-621", export="Kept")))
    (ROOT / "blackboard" / "coder-changes" / "T2-621.json").write_text('{"id": "T2-621"}')
    check("A21 dead sibling whose payload SURVIVES does not hold the wave (class is woven)",
          "T2-621" not in tdd_engine._sibling_payloads_pending(kind_task))
    (ROOT / "blackboard" / "coder-changes" / "T2-621.json").unlink()
    check("A22 the same sibling holds the wave once its payload is gone",
          "T2-621" in tdd_engine._sibling_payloads_pending(kind_task))


def test_a_attribution_e(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    (ROOT / "blackboard" / "error" / "T2-620-p.json").unlink()
    (ROOT / "blackboard" / "error" / "T2-621-p.json").unlink()
    # A23: the deferral CYCLE (14:58 live). The wiring unit's OWN file structurally broken
    # ("constructor ... cannot be applied") while a peer class it must call is still pending:
    # deferring on the pending symbol while the class owner defers on the wiring file parks
    # BOTH forever. Own structural blame always charges - nothing defers it.
    (ROOT / "blackboard" / "queue" / "T2-623-p.json").write_text(json.dumps(task(
        tid="T2-623", export="TelemetryWiringConfiguration",
        path="src/main/java/com/pulsestream/telemetry/shared/config/TelemetryWiringConfiguration.java")))
    (ROOT / "blackboard" / "queue" / "T2-624-p.json").write_text(json.dumps(
        task(tid="T2-624", export="ReorderWindow")))
    CYCLE = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
             "missing_symbols": ["ReorderWindow"],
             "member_demands": [], "failures": [], "counts": {},
             "blamed_files": ["TelemetryWiringConfiguration.java"],
             "problem_kinds": [{"file": "TelemetryWiringConfiguration.java", "line": 32,
                                "kind": "other"}]}
    wiring_task = task(tid="T2-623", export="TelemetryWiringConfiguration",
                       path="src/main/java/com/pulsestream/telemetry/shared/config/TelemetryWiringConfiguration.java")
    check("A23 own-file STRUCTURAL blame charges even while a peer symbol is pending (cycle breaker)",
          tdd_engine._blocked_by_peers(CYCLE, wiring_task) is False)
    for f in ("T2-623-p.json", "T2-624-p.json"):
        (ROOT / "blackboard" / "queue" / f).unlink()
    (ROOT / "blackboard" / "coder-changes" / "T2-630.json").write_text(
        json.dumps({"id": "T2-630", "targetFile": "src/main/java/x/CorrelationContext.java"}))
    _dispatch_real = dispatchers._dispatch
    dispatchers._dispatch = lambda *a, **k: (
        1, "ERROR: Cannot derive a Java type name from export: final CorrelationContext",
        "code-weaver failed: ERROR: Cannot derive a Java type name from export: final CorrelationContext")
    reason_24 = dispatchers.run_code_weaver_dispatcher(
        task(tid="T2-630", export="CorrelationContext"))
    dispatchers._dispatch = _dispatch_real
    (ROOT / "blackboard" / "coder-changes" / "T2-630.json").unlink()
    check("A24 weaver shape-rejection returns 'weave-reject:' (bounce class, attempt-free)",
          bool(reason_24) and reason_24.startswith("weave-reject:"), str(reason_24))
    # A25/A26: contract-regression reopen (live 17:04). A completed unit's OWN main file
    # stopped compiling when a later weave moved a binding it consumes: the file is the
    # root defect, but completed tasks are invisible to every deferral rule - live peers
    # wait forever and the drain can only stall. The owner goes back to the queue.
    (ROOT / "blackboard" / "complete" / "T2-660-p.json").write_text(json.dumps(
        task(tid="T2-660", export="OldThing", path="src/main/java/x/OldThing.java")))
    REGRESSION = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                  "missing_symbols": [], "member_demands": [], "failures": [], "counts": {},
                  "blamed_files": ["OldThing.java"],
                  "problem_kinds": [{"file": "OldThing.java", "line": 9, "kind": "other"}]}
    live_661 = task(tid="T2-661", export="Consumer61")
    _a25_filed = tdd_engine._reopen_contract_regression(REGRESSION, live_661) is True
    _a25_request = (ROOT / "blackboard" / "reopen" / "T2-660.json").is_file()
    tdd_engine.task_queue.apply_reopen_requests(2)     # the OWNER's watcher consumes the request
    check("A25 completed-owner compile blame files a reopen request its owner consumes (stall breaker)",
          _a25_filed and _a25_request
          and (ROOT / "blackboard" / "queue" / "T2-660-p.json").is_file()
          and not (ROOT / "blackboard" / "complete" / "T2-660-p.json").is_file())
    check("A26 same state reopens nothing once the owner is live (no churn)",
          tdd_engine._reopen_contract_regression(REGRESSION, live_661) is False)
    (ROOT / "blackboard" / "queue" / "T2-660-p.json").unlink()
