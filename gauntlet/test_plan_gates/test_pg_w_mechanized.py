"""test_plan_gates/test_pg_w_mechanized.py: sections test_w_mechanized_rules_a, test_w_mechanized_rules_b, test_w_mechanized_rules_c (source order = the chain; the folder is the module)."""
from ._shared import (
    contextlib,
    emit,
    gtask,
    io,
    json,
    settings,
    sig_hints,
    tdd_engine,
    test_gate,
)


def test_w_mechanized_rules_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- W. the MECHANIZED plan rules (k)/(m)/(n): the machine half of the 2026-11-16
    #    artifact findings (orphaned rule service F1, discarded boolean signal F2,
    #    double registration duty F8). Fixtures use the exact incident shapes.
    wl_hints = {"package": "com.w", "implements": [], "dependencies": [],
                "methods": [{"signature": "Flux<Event> out()", "returns": "Flux<Event>"}]}
    island = gtask("T2-900", "Feeder", 2, project="wl", path="src/main/java/w/Feeder.java",
                  hints=wl_hints)
    rc_w = emit([island])
    check("W1 a unit whose table PUBLISHES a stream and nobody pins it is REFUSED at emit "
          "(the F1 orphan: registered, green-tested, never executed)",
          bool(rc_w) and "PUBLISHES a stream" in str(rc_w), str(rc_w)[:200])
    envelope = gtask("T2-917", "StreamEnvelope", 2, project="wv",
                     path="src/main/java/w/StreamEnvelope.java", hints={
        "package": "com.w", "implements": [], "dependencies": [],
        "methods": [{"signature": "Mono<ResponseEntity<Flux<Event>>> stream()",
                     "returns": "Mono<ResponseEntity<Flux<Event>>>"}]})
    rc_w = emit([envelope])
    check("W1e the ENVELOPED publisher is caught too (2026-11-24 seed-002: an SSE endpoint "
          "wrapped as Mono<ResponseEntity<Flux<...>>> hid from the start-of-type match and "
          "passed the unconsumed-source gate - the repair pass called it a workaround): the "
          "stream type counts ANYWHERE in the return, so an envelope is no escape",
          bool(rc_w) and "PUBLISHES a stream" in str(rc_w), str(rc_w)[:200])
    consumer_hints = {"package": "com.w", "implements": [],
                      "dependencies": [{"type": "Feeder", "task_id": "T2-900"}],
                      "methods": [{"signature": "go()", "returns": "void"}]}
    consumer = gtask("T2-901", "Drain", 2, deps=("T2-900",), project="wl",
                     path="src/main/java/w/Drain.java", hints=consumer_hints)
    rc_w = emit([island, consumer])
    check("W2 the same source ACCEPTS once a real consumer pins it (dependency edge, "
          "not a mention)", rc_w is None, str(rc_w)[:200])
    wiring_hints = {"package": "com.w", "implements": [],
                    "dependencies": [{"type": "Feeder2", "task_id": "T2-902"}],
                    "methods": [{"signature": "Feeder2 feeder2()", "returns": "Feeder2"}]}
    island2 = gtask("T2-902", "Feeder2", 2, project="wm",
                      path="src/main/java/w/Feeder2.java", hints={
        "package": "com.w", "implements": [], "dependencies": [],
        "methods": [{"signature": "Flux<Event> out()", "returns": "Flux<Event>"}]})
    wiring = gtask("T2-903", "Wiring", 2, deps=("T2-902",), project="wm",
                   path="src/main/java/w/Wiring.java", hints=wiring_hints)
    rc_w = emit([island2, wiring])
    check("W2b a WIRING unit's pin does NOT count as consumption - the config unit that "
          "FACTORIES the orphan is exactly today's F1 shape (factory edge != consumer)",
          bool(rc_w) and "PUBLISHES a stream" in str(rc_w), str(rc_w)[:200])
    boundary = gtask("T2-904", "Feeder4", 2, project="wn",
                     path="src/main/java/w/Feeder4.java",
                     intent="Publishes the window Flux for out-of-process analytics "
                            "subscribers; no in-tree consumer.", hints={
                         "package": "com.w", "implements": [], "dependencies": [],
                         "methods": [{"signature": "Flux<Event> out()", "returns": "Flux<Event>"}]})
    rc_w = emit([boundary])
    check("W3 the boundary exemption is honored ONLY when the UNIT's own intent declares "
          "the out-of-process surface (rule (i)'s vocabulary, per source)",
          rc_w is None, str(rc_w)[:200])
    sig = gtask("T2-905", "Pub", 2, project="wp", path="src/main/java/w/Pub.java",
               hints=sig_hints)
    rc_w = emit([sig])
    check("W4 a tabled SIGNAL return (boolean / Mono<Boolean>) with no `semantics` naming "
          "both outcomes is REFUSED (F2: an unowned false branch is a silent drop)",
          bool(rc_w) and "SIGNAL" in str(rc_w), str(rc_w)[:200])


def test_w_mechanized_rules_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    fixed_hints = json.loads(json.dumps(sig_hints))
    fixed_hints["methods"][0]["semantics"] = ("true = buffered for the appender; false = the "
                                              "bounded sink dropped it, the caller must reject 503")
    rc_w = emit([gtask("T2-906", "Pub6", 2, project="wp", path="src/main/java/w/Pub6.java",
                   hints=fixed_hints)])
    check("W4b the same signal ACCEPTS once `semantics` spells both outcomes", rc_w is None,
          str(rc_w)[:200])
    mono_sig = {"package": "com.w", "implements": [], "dependencies": [],
                "methods": [{"signature": "Mono<Boolean> append(Event e)", "returns": "Mono<Boolean>"}]}
    rc_w = emit([gtask("T2-907", "App7", 2, project="wq", path="src/main/java/w/App7.java",
                   hints=mono_sig)])
    check("W4c the wrapped reactive form Mono<Boolean> is a signal too (the F3 dropped-"
          "duplicate path rode exactly this spelling)", bool(rc_w) and "SIGNAL" in str(rc_w),
          str(rc_w)[:200])
    owner8 = gtask("T2-908", "Widget8", 2, project="wr",
                   path="src/main/java/w/Widget8.java",
                   intent="Implementation unit; registers itself as a managed component.",
                   hints={"package": "com.w", "implements": [], "dependencies": [],
                          "methods": [{"signature": "go()", "returns": "void"}]})
    maker8 = gtask("T2-909", "Wiring8", 2, deps=("T2-908",), project="wr",
                   path="src/main/java/w/Wiring8.java", hints={
        "package": "com.w", "implements": [],
        "dependencies": [{"type": "Widget8", "task_id": "T2-908"}],
        "methods": [{"signature": "Widget8 widget8()", "returns": "Widget8"}]})
    rc_w = emit([owner8, maker8])
    check("W5 a product claimed by TWO registration duties (own intent registers itself + "
          "a wiring factory returns it) is REFUSED - factory XOR self-register (F8)",
          bool(rc_w) and "TWO registration" in str(rc_w), str(rc_w)[:200])
    owner8b = dict(owner8, id="T2-920", export="Widget9",
                   path="src/main/java/w/Widget9.java", intent="Plain unit; the wiring "
                   "unit is the only registration duty.")
    owner8b["ast_hints"] = json.loads(json.dumps(owner8["ast_hints"]))
    maker8b = dict(maker8, id="T2-921", export="Wiring9",
                   path="src/main/java/w/Wiring9.java")
    maker8b["dependsOn"] = ["T2-920"]
    maker8b["ast_hints"] = json.loads(json.dumps(maker8["ast_hints"]))
    maker8b["ast_hints"]["dependencies"][0] = {"type": "Widget9", "task_id": "T2-920"}
    maker8b["ast_hints"]["methods"][0] = {"signature": "Widget9 widget9()", "returns": "Widget9"}
    rc_w = emit([owner8b, maker8b])
    check("W5b ONE registration mechanism (factory only) is the accepted shape",
          rc_w is None, str(rc_w)[:200])
    # W6: range-claim -> constructor semantics (2026-11-16: `revision (>=1)` lived only in
    # the producer's intent prose; the collaborator TABLE is what consumer testers receive,
    # and four frozen fixtures fabricated revision=0 and died on a test nobody could edit).
    ctor_hints = {"package": "com.w", "implements": [], "dependencies": [],
                  "methods": [{"signature": "Sample6(int revision)", "returns": ""}]}
    claim = gtask("T2-922", "Sample6", 2, project="ws",
                  intent="record; revision (>=1, else IllegalArgumentException)",
                  path="src/main/java/w/Sample6.java", hints=ctor_hints)
    rc_w = emit([claim])
    check("W6 an intent stating a constructor ARGUMENT INVARIANT is refused when the "
          "constructor's table entry carries no `semantics` (the bound must reach the "
          "consumer units' injected collaborator table, not live only in prose)",
          bool(rc_w) and "semantics" in str(rc_w) and "Sample6" in str(rc_w), str(rc_w)[:200])
    claim_ok = gtask("T2-923", "Sample7", 2, project="ws",
                     intent="record; revision (>=1, else IllegalArgumentException)",
                     path="src/main/java/w/Sample7.java",
                     hints={"package": "com.w", "implements": [], "dependencies": [],
                            "methods": [{"signature": "Sample7(int revision)", "returns": "",
                                         "semantics": "revision >= 1; first revision is 1; "
                                                      "consumers build via received()"}]})
    rc_w = emit([claim_ok])
    check("W6b the same claim ACCEPTS once the constructor entry spells the bound in "
          "`semantics` (the tester-facing construction contract is complete)",
          rc_w is None, str(rc_w)[:200])


def test_w_mechanized_rules_c(engine_world, monkeypatch):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # W7: the MOCKABILITY gap (2026-11-16 15:17: an evaluator sealed an event interface and
    # the CONSUMER's seven stub-based tests died - the consumer burned its whole life budget
    # on a file it must not touch). Runner normalizes `mock_impossible`/failure.mock_type;
    # the engine charges the producer that CLOSED the type, never the mocking victim, and an
    # own-product closure stays the unit's own fault.
    (settings.ROOT / "blackboard" / "complete" / "T2-930-wt.json").write_text(json.dumps(
        gtask("T2-930", "EvtClosed", 2, project="wt", path="src/main/java/w/EvtClosed.java",
              hints={"package": "com.w", "implements": [], "dependencies": [],
                     "methods": [{"signature": "payload()", "returns": "String"}]})))
    (settings.ROOT / "blackboard" / "complete" / "T1-931-wt.json").write_text(json.dumps(
        gtask("T1-931", "StubberTest", 1, project="wt",
              path="src/test/java/w/StubberTest.java")))
    (settings.ROOT / "blackboard" / "complete" / "T2-931-wt.json").write_text(json.dumps(
        gtask("T2-931", "Stubber", 2, deps=("T1-931",), project="wt",
              path="src/main/java/w/Stubber.java", hints={
                  "package": "com.w", "implements": [],
                  "dependencies": [{"type": "EvtClosed", "task_id": "T2-930"}],
                  "methods": [{"signature": "go()", "returns": "void"}]})))
    mock_result = {"status": "assertion_failure", "exit_code": 1, "counts": {"run": 7, "errors": 7},
                   "mock_impossible": ["EvtClosed"],
                   "failures": [{"test": "w.StubberTest.stubs", "mock_type": "EvtClosed",
                                 "message": "Mockito cannot mock this class"}]}
    _stubber = json.load(open(settings.ROOT / "blackboard" / "complete" / "T2-931-wt.json"))
    check("W7 a mockability gap on a FOREIGN closed type defers the mocking unit and names "
          "its producer (_mock_impossible_owner -> T2-930, not the victim T2-931)",
          tdd_engine._mock_impossible_owner(mock_result, _stubber) == "T2-930"
          and tdd_engine._blocked_by_peers(mock_result, _stubber) is True)
    _self = json.load(open(settings.ROOT / "blackboard" / "complete" / "T2-930-wt.json"))
    check("W7b closing the type the unit ITSELF ships is its own contract's problem "
          "(no foreign owner -> charged normally)",
          tdd_engine._mock_impossible_owner(mock_result, _self) is None)
    (settings.ROOT / "blackboard" / "red-phase" / "T1-931.json").write_text(json.dumps(
        {"executed": True, "status": "compile_error",
         "command": "./mvnw -q -Dtest=StubberTest test"}))
    _mp1 = test_gate._tool_result = lambda root, command, timeout: (
    {"status": "passed", "exit_code": 0, "classes": {}, "counts": {}}
    if "compile" in command else
    {"status": "assertion_failure", "exit_code": 1, "counts": {"run": 7, "errors": 7},
     "classes": {"w.StubberTest": "failed"},
     "mock_impossible": ["EvtClosed"],
     "failures": [{"test": "w.StubberTest.stubs", "mock_type": "EvtClosed",
                   "message": "Mockito cannot mock this class"}],
     "excerpt": []})
    monkeypatch.setattr(test_gate, '_tool_result', _mp1)
    with contextlib.redirect_stdout(io.StringIO()):
        _wt_reopen = tdd_engine.terminal_suite_gate()
    check("W7c the terminal suite gate charges the CLOSED-type producer (T2-930 reopened) "
          "and leaves the victim's completed record (T2-931) alone",
          "T2-930" in _wt_reopen and "T2-931" not in _wt_reopen, str(_wt_reopen))
