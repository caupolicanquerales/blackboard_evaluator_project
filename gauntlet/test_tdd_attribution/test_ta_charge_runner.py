"""test_tdd_attribution/test_ta_charge_runner.py: sections test_b_charge_precedence, test_f_runner_output, test_h_tester_batch (source order = the chain; the folder is the module)."""
from pathlib import Path as _Path
from ._shared import (
    builtins,
    contextlib,
    dispatchers,
    io,
    json,
    prompts,
    re,
    settings,
    status,
    subprocess,
    task,
    tdd_engine,
    test_gate,
)


def test_b_charge_precedence(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- B. charge precedence: own frozen test first ------------------------------
    (ROOT / "blackboard" / "queue" / "T1-050-p.json").write_text(
        json.dumps(task(tid="T1-050", export="BoxTest", deps=[], stage=1,
                       path="src/test/java/x/WidgetTest.java")))
    blamed = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
              "missing_symbols": [],
              "member_demands": [], "failures": [], "counts": {},
              "blamed_files": ["WidgetTest.java"],
              "problem_kinds": [{"file": "WidgetTest.java", "line": 10, "kind": "other"}],
              "excerpt": [f"{ROOT}/proj/src/test/java/x/WidgetTest.java:[10,3] error: incompatible types: A cannot be converted to B"]}
    mine = task(tid="T2-010", export="Widget", deps=("T1-050",))
    other = task(tid="T2-011", export="Widget", deps=("T1-999",))
    check("B1 the frozen test's own implementer is charged for its compile errors",
          tdd_engine._blocked_by_peers(blamed, mine) is False)
    check("B2 peers defer on a conversion defect they do not own",
          tdd_engine._blocked_by_peers(blamed, other) is True)


def test_f_runner_output(engine_world):
    import _lib
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        _lib.log("[run ] tagged line")      # M5: the stamped log, not a patched builtins.print
        _lib.log("plain passthrough")
    lines = buf.getvalue().splitlines()
    check("F1 tagged lines carry an HH:MM:SS clock",
          bool(re.match(r"^\d{2}:\d{2}:\d{2} \[run \] tagged line$", lines[0])), lines[0])
    check("F2 untagged output passes through untouched", lines[1] == "plain passthrough", lines[1])
    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        rc = status.main()
    out2 = buf2.getvalue()
    check("F3 status renders the board without error", rc == 0 and "quarantined" in out2, out2[:160])


def test_h_tester_batch(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    def t1task(tid, export, path, hints=None):
        base = {"id": tid, "targetAgent": settings.STAGE_AGENTS[1], "stage": settings.TESTER_STAGE,
                "dependsOn": ["T0-001"], "path": path, "kind": "test", "layer": "domain",
                "feature": None, "export": export, "intent": "test it", "project": "p"}
        if hints is not None:
            base["ast_hints"] = hints
        return base
    peers = [t1task(f"T1-80{i}", ch, f"src/test/java/{ch.lower()}/{ch}Test.java")
             for i, ch in enumerate("ABCD")]
    for p_ in peers:
        (settings.QUEUE_DIR / f"{p_['id']}-p.json").write_text(json.dumps(p_))
    check("H1 cross-unit batching is retired: every unit is claimed, tracked and billed alone",
          not hasattr(tdd_engine, "_testless_peers") and not hasattr(tdd_engine, "_payloadless_peers")
          and not hasattr(tdd_engine, "BATCH_MIN_PEERS"))
    pinning = {"package": "com.demo.shared", "implements": [],
               "dependencies": [{"type": "Widget", "task_id": "T2-800"}], "methods": []}
    widget = {"id": "T2-800", "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
              "dependsOn": [], "path": "src/main/java/x/Widget.java", "kind": "code",
              "layer": "domain", "feature": None, "export": "Widget", "intent": "build",
              "project": "p",
              "ast_hints": {"package": "com.demo.shared", "implements": [], "dependencies": [],
                            "methods": [{"signature": "Widget(int w)", "returns": ""}]}}
    (settings.QUEUE_DIR / "T2-800-p.json").write_text(json.dumps(widget))
    msg_h = prompts.build_task_message(t1task("T1-805", "Echo", "src/test/java/e/EchoTest.java",
                                              hints=pinning))
    check("H3 tester message inlines the collaborator API truth (T1-018 fix: the pin the "
          "frozen test compiles against must be IN the message - injected DATA, prose aside)",
          "Widget(int w)" in msg_h and "T2-800" in msg_h)
    orphan = t1task("T1-806", "Foxtrot", "src/test/java/f/FTest.java",
                    hints={"package": "x", "implements": [],
                           "dependencies": [{"type": "Ghost", "task_id": "T2-899"}], "methods": []})
    msg_o = prompts.build_task_message(orphan)
    check("H4 unsatisfiable pin surfaces as a plan hole, never a guess",
          "NOT FOUND" in msg_o and "PLAN HOLE" in msg_o)
    bm = prompts.build_batch_message(peers[:4])
    check("H5 batch routing picks the STAGE's instruction set (a tester batch carrying the "
          "coder duty line is a router bug, not a prompt choice)",
          "BATCH MODE" in bm and "produce and persist a payload" not in bm)
    check("H6 tester batch budget scales per unit",
          settings.call_budget(settings.STAGE_AGENTS[1], 4)
          == settings.TESTER_BATCH_FIRST_CALLS + 4 * settings.TESTER_BATCH_CALLS_PER_UNIT)
    check("H7 single tester budget unchanged by the batch model",
          settings.call_budget(settings.STAGE_AGENTS[1], 1)
          == settings.AGENT_CALL_BUDGETS[settings.STAGE_AGENTS[1]])
    (proj := ROOT / "proj").mkdir(exist_ok=True)
    (proj / "pom.xml").write_text("<project/>\n")
    rdir = proj / "src" / "test" / "java" / "r"
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "RecoveredTest.java").write_text("// test on disk, red record never written\n")
    rt = t1task("T1-810", "Recovered", "src/test/java/r/RecoveredTest.java")
    seen = {}
    orig_run = dispatchers.subprocess.run
    def fake_run(cmd, **kw):
        joined = " ".join(str(c) for c in cmd)
        key = "tool" if "run-test-tool" in joined else "writer" if "write-red-phase" in joined else "other"
        seen[key] = joined
        class R:
            returncode = 0
            stdout = json.dumps({"status": "compile_error", "exit_code": 1, "missing_symbols": [],
                                 "failures": [], "counts": {}, "classes": {}})
        return R()
    dispatchers.subprocess.run = fake_run
    derived = dispatchers.derive_red_phase(rt)
    dispatchers.subprocess.run = orig_run
    check("H8 missing red is DERIVED from the test file (zero sessions)",
          derived and "tool" in seen and "-Dtest=RecoveredTest" in seen["tool"]
          and "writer" in seen, str(seen))
    ghost = t1task("T1-811", "Nothing", "src/test/java/r/NothingTest.java")
    check("H9 no test on disk: recovery refuses, session path preserved",
          dispatchers.derive_red_phase(ghost) is False)
    # command synthesis: the tester's own four shapes, from path alone
    check("H10 scoped command shapes derived from path+markers",
          test_gate.command_from_test_path("src/test/java/x/ATest.java", proj) == "./mvnw -Dtest=ATest test"
          and test_gate.command_from_test_path("src/a_test.py", proj).startswith("python3 -m pytest")
          and test_gate.command_from_test_path("src/a.rb", proj) is None)


def test_i_red_guard(engine_world, tmp_path=None):
    """Red-phase guard: scope, vacuity lint, red quality, skipped-only verdicts (TDD audit S1-1..3)."""
    import importlib.util, red_guard, tempfile
    W = engine_world
    check = W.check
    proj = W.ROOT / "proj"
    tdir = proj / "src" / "test" / "java" / "g"
    tdir.mkdir(parents=True, exist_ok=True)
    mdir = proj / "src" / "main" / "java" / "g"
    mdir.mkdir(parents=True, exist_ok=True)
    (proj / "pom.xml").write_text("<project/>")
    t1 = task(tid="T1-900", export="GTest", deps=[], stage=1, path="src/test/java/g/GTest.java")
    t1["project"] = "proj"
    before = red_guard.snapshot(t1)
    (tdir / "GTest.java").write_text("class GTest { @Test void a_b_c() { assertEquals(1, g.run()); } }")
    (mdir / "G.java").write_text("class G {}")
    reason = red_guard.enforce_scope(t1, before)
    check("I1 production edit by the tester is reverted and refused",
          bool(reason) and not (mdir / "G.java").exists() and (tdir / "GTest.java").exists(), str(reason))
    for body, ok in (("@Disabled @Test void a_b_c() { assertEquals(1, g.run()); }", False),
                     ("@Test void a_b_c() { assertTrue(true); }", False),
                     ("@Test void a_b_c() { g.run(); }", False),
                     ("@Test void a_b_c() { assertEquals(1, g.run()); }", True)):
        (tdir / "GTest.java").write_text("class GTest { " + body + " }")
        check(f"I2 lint {'accepts' if ok else 'rejects'}: {body[:30]}",
              (red_guard.lint_test(t1) is None) == ok)
    check("I3 non-red verdicts are refused",
          bool(red_guard.validate_red(t1, {"status": "not_run"}))
          and bool(red_guard.validate_red(t1, {"status": "error"}))
          and red_guard.validate_red(t1, {"status": "assertion_failure", "counts": {"run": 1}}) is None)
    spec = importlib.util.spec_from_file_location("rtt", settings.RUN_TEST_TOOL)
    rtt = importlib.util.module_from_spec(spec); spec.loader.exec_module(rtt)
    out = "Tests run: 2, Failures: 0, Errors: 0, Skipped: 2, Time elapsed: 0.1 s - in g.GTest\n"
    check("I4 an all-skipped class is never green",
          rtt.parse_classes(out) == {} and rtt.parse_counts(out).get("skipped") == 2)


def test_j_coder_guard(engine_world):
    """Coder guard: judged cannot edit the judge, empty bodies refused, self-staged input accepted."""
    import red_guard, importlib.util
    W = engine_world
    check = W.check
    proj = W.ROOT / "proj"
    tdir = proj / "src" / "test" / "java" / "j"
    mdir = proj / "src" / "main" / "java" / "j"
    tdir.mkdir(parents=True, exist_ok=True)
    mdir.mkdir(parents=True, exist_ok=True)
    t1 = task(tid="T1-950", export="JTest", deps=[], stage=1, path="src/test/java/j/JTest.java")
    t1["project"] = "proj"
    t2 = task(tid="T2-950", export="J", deps=("T1-950",))
    t2["project"] = "proj"
    test_file = tdir / "JTest.java"
    test_file.write_text("class JTest { @Test void a_b_c() { assertEquals(1, new J().run()); } }")
    (settings.RED_PHASE_DIR / "T1-950.json").write_text(json.dumps(
        {"task_id": "T1-950", "executed": True, "status": "compile_error"}))
    check("J1 red seal stores hash + frozen copy", red_guard.stamp_record(t1)
          and json.loads((settings.RED_PHASE_DIR / "T1-950.json").read_text())["test_sha256"])
    before = red_guard.snapshot(t2)
    test_file.write_text("class JTest { @Test void a_b_c() { assertTrue(true); } }")
    (mdir / "J.java").write_text("class J { int run() { return 1; } }")
    reason = red_guard.enforce_scope(t2, before, strict=True)
    check("J2 coder session edits (test AND production) are reverted",
          bool(reason) and "assertEquals" in test_file.read_text() and not (mdir / "J.java").exists(), str(reason))
    test_file.write_text("tampered")
    note = red_guard.restore_frozen_test(t2)
    check("J3 a tampered frozen test is restored before the gate",
          bool(note) and "assertEquals" in test_file.read_text(), str(note))
    writer = _Path(__file__).resolve().parents[2] / ".opencode/skills/read-write-file-ddd/writer-coder-changes/write-coder-changes.py"
    spec = importlib.util.spec_from_file_location("wcc", writer)
    wcc = importlib.util.module_from_spec(spec); spec.loader.exec_module(wcc)
    base = {"id": "T2-950", "project": "proj", "targetFile": "src/main/java/j/J.java", "export": "J",
            "method": "run", "language": "java", "framework": "spring", "skill": "s", "signature": "int run()",
            "returns": "int", "imports": [], "missing": []}
    check("J4 empty body without members is refused",
          bool(wcc.validate({**base, "body": ""}, "T2-950")))
    check("J5 empty body + members that never declare the method is refused",
          bool(wcc.validate({**base, "body": " ", "members": ["private int x;"]}, "T2-950")))
    check("J6 empty body + members declaring the method is accepted",
          not wcc.validate({**base, "body": "", "members": ["public int run() { return 1; }"]}, "T2-950"))


def test_k_refactor_guard(engine_world):
    """Evaluator guard: tests/manifests restored, broken refactor undone, engine verdict overrides the claim."""
    import red_guard, refactor_audit
    W = engine_world
    check = W.check
    proj = W.ROOT / "proj"
    tdir = proj / "src" / "test" / "java" / "k"
    mdir = proj / "src" / "main" / "java" / "k"
    tdir.mkdir(parents=True, exist_ok=True)
    mdir.mkdir(parents=True, exist_ok=True)
    (proj / "pom.xml").write_text("<project/>")
    (W.ROOT / "blackboard" / "queue" / "T1-960-proj.json").write_text(json.dumps(
        task(tid="T1-960", export="KTest", deps=[], stage=1, path="src/test/java/k/KTest.java")))
    (W.ROOT / "blackboard" / "queue" / "T2-960-proj.json").write_text(json.dumps(
        task(tid="T2-960", export="K", deps=("T1-960",))))
    t3 = task(tid="T3-960", export="K", deps=("T2-960",), stage=3)
    t3["project"] = "proj"
    check("K1 stage 3 resolves its T1 through T2", red_guard.tester_id_of(t3) == "T1-960")
    src = mdir / "K.java"
    src.write_text("class K { int a() { return 1; } }")
    (tdir / "KTest.java").write_text("class KTest { @Test void a_b_c() { assertEquals(1, new K().a()); } }")
    before = red_guard.snapshot(t3)
    sources = refactor_audit.snapshot_sources(t3)
    src.write_text("class K { int a() { return 2; } }")
    (tdir / "KTest.java").write_text("class KTest { @Test void a_b_c() { assertEquals(2, new K().a()); } }")
    (proj / "pom.xml").write_text("<project>changed</project>")
    reverted = red_guard.refactor_scope(t3, before)
    check("K2 the evaluator's test and manifest edits are restored, source edits kept",
          len(reverted) == 2 and "assertEquals(1" in (tdir / "KTest.java").read_text()
          and (proj / "pom.xml").read_text() == "<project/>" and "return 2" in src.read_text(), str(reverted))
    red_guard.restore_sources(t3, sources)
    check("K3 a refactor that broke the unit is undone from the pre-session sources",
          "return 1" in src.read_text())
    settings.EVALUATE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (settings.EVALUATE_RESULTS_DIR / "T3-960.json").write_text(json.dumps(
        {"executed": True, "final_test": {"status": "passed"}}))
    refactor_audit.attach_engine_verdict(t3, {"status": "assertion_failure", "counts": {"run": 1}}, reverted)
    art = json.loads((settings.EVALUATE_RESULTS_DIR / "T3-960.json").read_text())
    check("K4 the engine's verdict overrides the self-report",
          art["final_test"]["status"] == "assertion_failure" and art["final_test"]["engine_verified"]
          and art["agent_final_test"]["status"] == "passed" and art["engine_reverted_files"])


def test_m_non_jvm_layouts(engine_world):
    """Refactor snapshots and declared-type discovery read any stack's layout and grammar."""
    import refactor_audit
    import workspace
    from tdd_engine import _pending
    W = engine_world
    root = workspace.project_root_for("poly")
    for rel, text in (("app/svc.py", "class Ledger:\n    pass\n"),
                      ("internal/box.go", "type Crate struct{}\n"),
                      ("tests/test_svc.py", "class LedgerCase:\n    pass\n")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    snapshot = refactor_audit.snapshot_sources({"project": "poly"})
    W.check("M1 the refactor snapshot covers non-src/main sources and leaves tests out",
            {"app/svc.py", "internal/box.go"} <= set(snapshot)
            and "tests/test_svc.py" not in snapshot, str(sorted(snapshot)))
    types = _pending._resolvable_types("poly", "T2-999")
    W.check("M2 declared types resolve through each language's grammar",
            {"Ledger", "Crate"} <= types, str(sorted(types)))


def test_l_session_policy(engine_world):
    """Runtime session policy: allowlist + per-command caps enforced on the tool-call stream."""
    import session_policy as sp
    check = W = engine_world.check
    tester, coder, evaluator = settings.STAGE_AGENTS[1], settings.STAGE_AGENTS[2], settings.STAGE_AGENTS[3]

    def bash(cmd):
        return {"type": "tool.execution_start", "data": {"toolName": "bash", "arguments": {"command": cmd}}}

    def edit(path):
        return {"type": "tool.execution_start", "data": {"toolName": "edit", "arguments": {"path": path}}}

    p = sp.for_agent(tester)
    run = "python3 /r/.opencode/skills/tester-framework/run-test-tool.py --cwd /p --cmd './mvnw -Dtest=A test'"
    wr = "python3 /r/.opencode/skills/read-write-file-ddd/writer-red-phase/write-red-phase.py --root /r --task-id T1-1"
    check("L1 the sanctioned red pipeline passes", p.observe(bash(f"{run} | {wr}")) is None)
    check("L2 a direct build is refused", bool(sp.for_agent(tester).observe(bash("./mvnw test"))))
    check("L3 git / chained foreign command refused",
          bool(sp.for_agent(tester).observe(bash("ls && git status"))))
    # `cd` is navigation, not capability: segments are judged individually, so a bare `cd`
    # passes while `cd && <forbidden build>` still dies at the build segment - refusing the
    # bare navigation kills sessions for nothing the law forbids and cascades every
    # dependsOn descendant of the errored unit.
    check("L3b bare cd is navigation (allowed); cd chaining a build still refused; cd + "
          "sanctioned runner allowed",
          sp.for_agent(tester).observe(bash("cd /p && ls")) is None
          and bool(sp.for_agent(tester).observe(bash("cd /p && ./mvnw test")))
          and sp.for_agent(tester).observe(bash(f"cd /p && {run}")) is None)
    # one write law, two shells: a redirection or mkdir whose TARGET the agent may write
    # (the same _write_allowed predicate the write tool passes) is navigation of that law;
    # any other target keeps the blunt refusal. mkdir chaining anything foreign stays refused.
    check("L3c mkdir to a TEST path allowed, to a MAIN path refused, chained foreign "
          "segment still killed",
          sp.for_agent(tester).observe(bash("mkdir -p /p/src/test/java/x")) is None
          and bool(sp.for_agent(tester).observe(bash("mkdir -p /p/src/main/java/x")))
          and bool(sp.for_agent(tester).observe(bash("mkdir -p /p/src/test/java/x && ./mvnw test"))))
    check("L3d redirect to /tmp or a test path allowed (then segments judged); redirect to a "
          "production path refused",
          sp.for_agent(tester).observe(bash(f"{run} > /tmp/out.json")) is None
          and sp.for_agent(tester).observe(bash(f"{run} > /p/src/test/java/x/out.json")) is None
          and bool(sp.for_agent(tester).observe(bash(f"{run} > /p/src/main/resources/x.yml"))))
    check("L4 'max 2 runs' is enforced (third run-test-tool call refused)",
          p.observe(bash(run)) is None and bool(p.observe(bash(run))))
    check("L5 batch sessions scale the cap by units", sp.for_agent(tester, 4).observe(bash(run)) is None)
    check("L6 tester may not write production, may write tests",
          bool(sp.for_agent(tester).observe(edit("/p/src/main/java/a/A.java")))
          and sp.for_agent(tester).observe(edit("/p/src/test/java/a/ATest.java")) is None)
    check("L7 coder writes only coder-changes; evaluator never tests",
          bool(sp.for_agent(coder).observe(edit("/p/src/main/java/a/A.java")))
          and sp.for_agent(coder).observe(edit("/r/blackboard/coder-changes/_in/T2-1.json")) is None
          and bool(sp.for_agent(evaluator).observe(edit("/p/src/test/java/a/ATest.java")))
          and sp.for_agent(evaluator).observe(edit("/p/src/main/java/a/A.java")) is None)
    check("L8 grep with generics is not mistaken for a redirect",
          sp.for_agent(coder).observe(bash('grep -n "Map<String, X>" /p/src/test/A.java | head')) is None)
    # a pipe INSIDE a quoted argument is part of the argument, not a command boundary: a
    # read-only grep alternation is one allowed segment, never a bogus tail segment that kills a
    # compliant session and cascades its dependents. An UNQUOTED pipe/&& still splits, so the
    # build behind it dies - the teeth stand.
    check("L8b quoted pipe is an argument (grep alternation survives), unquoted && still splits",
          sp.for_agent(tester).observe(bash("grep -E 'junit|assertj' /p/pom.xml")) is None
          and bool(sp.for_agent(tester).observe(bash("grep -E junit|assertj && ./mvnw test"))))
    check("L9 other roles are untouched", sp.for_agent("agent-container") is None)
