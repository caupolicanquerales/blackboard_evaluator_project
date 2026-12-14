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
    """The attempt ledger, now `tdd_stage2.charge_failure` / `informed_state` (the green gate is its
    only writer): contract-scoped budget, failure-signature short circuit, informed grants."""
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    import tdd_stage2
    settings.MAX_TDD_RETRIES = 3
    SAME = ("test gate: status=compile_error; exit_code=1; blame: a.java:[2,5] cannot find symbol "
            "symbol: method compute(String) location: class com.x.Chan")
    attempt_ledger.clear("T2-900")
    verdict1, _ = tdd_stage2.charge_failure(LEDGER_TASK, SAME)
    verdict2, text2 = tdd_stage2.charge_failure(LEDGER_TASK, SAME)
    check("D1 in-run identical repeats stop at the 2nd failure (no third paid session)",
          verdict1 == "retry" and verdict2 == "quarantine" and "signature identical" in text2, text2)
    # exhausted ledger on an unchanged contract: the granted attempt is ONE informed session
    sig_same = tdd_stage2.failure_signature(SAME)
    contract = attempt_ledger.contract_hash(LEDGER_TASK)
    attempt_ledger.write("T2-900", contract=contract, consumed=3, signature=sig_same,
                         fed="some-older-shown-failure", reason=SAME, grants=0)
    action, feedback = tdd_stage2.informed_state(LEDGER_TASK)
    led2 = attempt_ledger.read("T2-900")
    check("D2 granted attempt: ONE informed session carrying the last failure",
          action == "session" and feedback == SAME and led2["consumed"] == 2, str(led2))
    tdd_stage2.mark_fed(LEDGER_TASK)
    check("D3 the shown failure is marked fed", attempt_ledger.read("T2-900").get("fed") == sig_same)
    # the world did not move since the verdict (fresh memo): a SHOWN failure closes with ZERO sessions
    attempt_ledger.write("T2-900", consumed=3)
    fp = json.dumps({"memo_version": 5, "payload": 0, "tree": test_gate._tree_fingerprint(ROOT / "proj")},
                    sort_keys=True)
    (settings.GATE_CACHE_DIR / "T2-900.json").write_text(
        json.dumps({"fingerprint": fp, "reason": "x", "result": None}))
    action4, text4 = tdd_stage2.informed_state(LEDGER_TASK)
    check("D4 repeat of a SHOWN failure on an unchanged world closes with ZERO sessions",
          action4 == "quarantine" and "already informed" in text4, str(text4))
    check("D6 grants count PAID sessions only: D2 granted one, D4's zero-close spent none",
          int(attempt_ledger.read("T2-900").get("grants") or 0) == 1)
    (settings.QUEUE_DIR / "T2-900-p.json").write_text(json.dumps(LEDGER_TASK))
    tdd_stage2.complete_unit(LEDGER_TASK)
    check("D5 green clears the ledger and moves the unit to complete/",
          attempt_ledger.read("T2-900") == {} and (settings.COMPLETE_DIR / "T2-900-p.json").is_file())
    (settings.COMPLETE_DIR / "T2-900-p.json").unlink()
    (settings.GATE_CACHE_DIR / "T2-900.json").unlink(missing_ok=True)


def test_e_grants_cap_is_enforced_where_every_restore_passes(engine_world):
    """`autogrant_progressing` (the retired watch-loop grant model) is gone: the cap on informed
    grants lives in `tdd_stage2.informed_state`, the one place every restore passes through."""
    W = engine_world
    check = W.check
    import lifecycle
    import tdd_stage2
    check("E0 the orphaned auto-grant selector is retired", not hasattr(tdd_engine, "autogrant_progressing"))
    attempt_ledger.clear("T2-900")
    contract = attempt_ledger.contract_hash(LEDGER_TASK)
    attempt_ledger.write("T2-900", contract=contract, consumed=3, signature="sigD", fed="sigE",
                         reason="boom", grants=settings.MAX_INFORMED_GRANTS)
    action, text = tdd_stage2.informed_state(LEDGER_TASK)
    check("E1 grants at the cap: no session, terminal exhausted",
          action == "quarantine" and text.startswith("exhausted:") and lifecycle.is_exhausted("T2-900"), text)
    attempt_ledger.write("T2-900", contract=contract, consumed=3, signature="sigD", fed="sigE",
                         reason="boom", grants=settings.MAX_INFORMED_GRANTS - 1)
    lifecycle.apply_override("T2-900")
    grants_before = lifecycle.read("T2-900")["grants"]
    action2, feedback2 = tdd_stage2.informed_state(LEDGER_TASK)
    check("E2 below the cap one informed attempt is still granted (and counted in the lifecycle)",
          action2 == "session" and feedback2 == "boom"
          and lifecycle.read("T2-900")["grants"] == grants_before + 1)
    attempt_ledger.clear("T2-900")
