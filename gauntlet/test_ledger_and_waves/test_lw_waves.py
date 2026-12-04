"""test_ledger_and_waves/test_lw_waves.py: sections test_c_wave_gate_sharing, test_d_attempt_ledger_grants, test_e_auto_grant (source order = the chain; the folder is the module)."""
from ._shared import (
    LEDGER_TASK,
    attempt_ledger,
    json,
    settings,
    task,
    tdd_engine,
    test_gate,
)


def test_c_wave_gate_sharing(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- C. wave gate sharing ------------------------------------------------------
    calls = []
    def scripted_tool(*results):
        seq = list(results)

        def fake(root, command, timeout):
            calls.append(command)
            return seq.pop(0) if seq else {"status": "not_run", "reason": "script exhausted"}
        return fake
    DECISIVE = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                "classes": {}, "missing_symbols": ["Ghost"], "failures": [], "counts": {},
                "excerpt": ["cannot find symbol: class Ghost"]}
    test_gate._tool_result = scripted_tool(DECISIVE)
    reason_a, res_a = test_gate.wave_gate_verdict(task(tid="T2-501", project="pc1"), "./mvnw -Dtest=X test")
    n = len(calls)
    reason_b, res_b = test_gate.wave_gate_verdict(task(tid="T2-502", project="pc1"), "./mvnw -Dtest=Y test")
    check("C1 decisive module failure is shared: sibling costs ZERO builds",
          len(calls) == n and reason_b and "compile_error" in reason_b, str(calls))
    test_gate._tool_result = scripted_tool(
        {"verdict_version": 2, "status": "error", "exit_code": 1, "classes": {},
         "excerpt": ["boot crash"]})
    reason_e, _ = test_gate.wave_gate_verdict(task(tid="T2-503", project="pc2"), "./mvnw -Dtest=Z test")
    check("C2 boot crash without class evidence is decisive too", reason_e and "status=error" in reason_e)
    test_gate._tool_result = scripted_tool(
        {"verdict_version": 2, "status": "passed", "exit_code": 0, "classes": {}},
        {"verdict_version": 2, "status": "passed", "exit_code": 0,
         "classes": {"com.x.WTest": "passed"}, "counts": {"run": 2},
         # O2: the selector->class join is the TOOL's typed answer (unit_match), not an
         # engine stem guess; the pin's behavior (per-class routing keeps a green selector
         # from re-billing) is unchanged.
         "unit_match": {"selector": "WTest", "class_key": "com.x.WTest", "candidates": 1}})
    reason_g, res_g = test_gate.wave_gate_verdict(task(tid="T2-504", project="pc3"), "./mvnw -Dtest=WTest test")
    check("C3 per-class evidence keeps routing (green selector)",
          reason_g is None and res_g.get("status") == "passed")


def test_d_attempt_ledger_grants(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- D. attempt ledger + granted informed attempts -----------------------------
    settings.MAX_TDD_RETRIES = 3
    SAME = ("test gate: status=compile_error; exit_code=1; blame: a.java:[2,5] cannot find symbol "
            "symbol: method compute(String) location: class com.x.Chan")
    payload = ROOT / "blackboard" / "coder-changes" / "T2-900.json"
    def drive(verdicts, payload_present=False, reset=True):
        state = {"sessions": [], "queue": list(verdicts)}

        def invoke(feedback):
            if payload_present and feedback is None:
                return True, ""
            state["sessions"].append(feedback)
            payload.write_text('{"id": "T2-900"}')
            return True, ""

        def verify():
            return state["queue"].pop(0) if state["queue"] else (False, "script exhausted")
        if reset:
            attempt_ledger.clear("T2-900")
            payload.unlink(missing_ok=True)
        ok, reason = tdd_engine.execute_with_tdd(LEDGER_TASK, invoke, verify)
        if not ok and not payload_present:
            payload.unlink(missing_ok=True)
        return len(state["sessions"]), ok, reason, state["sessions"], attempt_ledger.read("T2-900")
    n1, ok1, r1, f1, led1 = drive([(False, SAME), (False, SAME), (False, SAME)])
    check("D1 in-run identical repeats stop at 2 sessions", n1 == 2 and "signature identical" in r1)
    # exhausted ledger WITH payload on disk (the run18 trap): the granted attempt must
    # replay for free and then bill exactly ONE informed session - never burn on blind skip.
    sig_same = tdd_engine._failure_signature(SAME)
    LEDGER_CONTRACT = attempt_ledger.contract_hash(LEDGER_TASK)
    attempt_ledger.write("T2-900", contract=LEDGER_CONTRACT, consumed=3,
                         signature=sig_same, fed="some-older-shown-failure")
    payload.write_text('{"id": "T2-900"}')
    n2, ok2, r2, f2, led2 = drive([(False, SAME), (False, SAME)], payload_present=True, reset=False)
    check("D2 granted attempt: free replay then ONE informed session", n2 == 1 and f2 and f2[0] is not None, str(f2))
    check("D3 the shown failure is marked fed", led2.get("fed") == sig_same)
    payload.write_text('{"id": "T2-900"}')
    n3, ok3, r3, f3, led3 = drive([(False, SAME)], payload_present=True, reset=False)
    check("D4 repeat of a SHOWN failure on an unchanged world closes with ZERO sessions",
          n3 == 0 and "already informed" in r3)
    check("D6 grants count PAID sessions only: D2 billed one, D4's zero-close spent none",
          int(led3.get("grants") or 0) == 1, str(led3.get("grants")))
    attempt_ledger.clear("T2-900")
    n5, ok5, r5, f5, led5 = drive([(True, "")])
    check("D5 green clears the ledger", led5 == {} and n5 == 1)


def test_e_auto_grant(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- E. auto-grant selection ---------------------------------------------------
    attempt_ledger.clear("T2-900")
    err = ROOT / "blackboard" / "error"
    for f in list(err.glob("*.json")) + list((ROOT / "blackboard" / "queue").glob("T2-9*.json")):
        f.unlink(missing_ok=True)
    base_ledger = attempt_ledger.contract_hash(LEDGER_TASK)
    # budgeted quarantine
    attempt_ledger.write("T2-910", contract=base_ledger, consumed=1, signature="sigA", fed="sigZ")
    (err / "T2-910-p.json").write_text(json.dumps(task(tid="T2-910", export="A910")))
    # exhausted, failure shown, world unmoved (fresh memo)
    attempt_ledger.write("T2-911", contract=base_ledger, consumed=3, signature="sigB", fed="sigB")
    (err / "T2-911-p.json").write_text(json.dumps(task(tid="T2-911", export="A911")))
    fp = json.dumps({"memo_version": 5, "payload": 0,
                     "tree": test_gate._tree_fingerprint(ROOT / "proj")}, sort_keys=True)
    (settings.GATE_CACHE_DIR / "T2-911.json").write_text(json.dumps({"fingerprint": fp, "reason": "x", "result": None}))
    # exhausted, shown, world MOVED (no memo)
    attempt_ledger.write("T2-912", contract=base_ledger, consumed=3, signature="sigC", fed="sigC")
    (err / "T2-912-p.json").write_text(json.dumps(task(tid="T2-912", export="A912")))
    # grants at cap, unshown
    attempt_ledger.write("T2-913", contract=base_ledger, consumed=3, signature="sigD", fed="sigE",
                         grants=settings.MAX_INFORMED_GRANTS)
    (err / "T2-913-p.json").write_text(json.dumps(task(tid="T2-913", export="A913")))
    # cascade whose blocker is being granted in this batch
    (err / "T2-914-p.json").write_text(json.dumps(
        task(tid="T2-914", export="A914", deps=["T2-910"], error="dependsOn T2-910 not resolvable")))
    # cascade whose blocker is still quarantined
    (err / "T2-915-p.json").write_text(json.dumps(
        task(tid="T2-915", export="A915", deps=["T2-913"], error="dependsOn T2-913 not resolvable")))
    # cascade-shaped quarantine WITH an unspent-budget ledger: must be governed by the
    # dependency, never by the budget rule (the live T2-041 ping-pong bug)
    attempt_ledger.write("T2-915", contract=base_ledger, consumed=0, signature="sigF")
    tdd_engine.task_queue.load_valid_tasks = lambda: ([], set())
    restored = tdd_engine.autogrant_progressing()
    check("E1 budgeted unit restored", "T2-910" in restored)
    check("E2 shown+exhausted on UNMOVED world stays quarantined", "T2-911" not in restored)
    check("E3 shown+exhausted on MOVED world restored (replay will tell)", "T2-912" in restored)
    check("E4 grants cap holds even for unshown failures", "T2-913" not in restored)
    check("E5 cascade unwinds in the same batch", "T2-914" in restored)
    check("E6 cascade behind a staying quarantine stays", "T2-915" not in restored)
    check("E7 cascade shape outranks the budget rule (no ping-pong)", "T2-915" not in restored)
