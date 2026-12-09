"""test_tdd_attribution/test_ta_charge_runner.py: sections test_b_charge_precedence, test_f_runner_output, test_h_tester_batch (source order = the chain; the folder is the module)."""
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
    sib = tdd_engine._testless_peers(peers[0])
    check("H1 testless peers gathered, self first",
          sib[0]["id"] == "T1-800" and {"T1-801", "T1-802", "T1-803"} <= {s["id"] for s in sib},
          str([s["id"] for s in sib]))
    done_test = ROOT / "proj" / "src" / "test" / "java" / "b"
    done_test.mkdir(parents=True, exist_ok=True)
    (done_test / "BTest.java").write_text("// exists now\n")
    sib2 = tdd_engine._testless_peers(peers[0])
    check("H2 units with a test on disk leave the batch",
          "T1-801" not in {s["id"] for s in sib2} and {"T1-802", "T1-803"} <= {s["id"] for s in sib2},
          str([s["id"] for s in sib2]))
    (done_test / "BTest.java").unlink()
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
