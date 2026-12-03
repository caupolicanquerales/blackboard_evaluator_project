"""test_ledger_and_waves - the ATTEMPT boundary: budgets, grants, wave state.

Ported from the monolithic gauntlet (layer split, 2026-12-03): decisive verdicts
cost one build per shared gate state, the attempt ledger with its granted
informed attempts, and auto-grant selection with the storm guards intact.
Judgment runs through attempt_ledger and tdd_engine over the session board."""

import json
import sys

from pathlib import Path
from pathlib import Path as _Path

_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parent
sys.path.insert(0, str(_REPO / "witness"))
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_REPO / "watchers"))

import settings
from gauntlet_lib import task
import attempt_ledger
import tdd_engine
import test_gate



# --- shared builders and plan-shaped constants (module scope on purpose:

#     the sections are one chained incident suite; promoting the vocabulary

#     makes every chunk independently runnable and kills the duplicate defs

#     the AST split left behind) ---

LEDGER_TASK = task(tid="T2-900", export="Chan")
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



# --- LAW: the wave-review gate is ONE bounded outcome pass -------------------
def test_wave_review_once_then_quarantine(engine_world):
    """After a converged, green wave, ONE outcome gate reads the board against what
    the plan and the seed PROMISED (never against a style). An unseen finding is
    routed once through the remedy the finding itself names (replan_domain: watchers
    re-fire by predicate); the SAME finding surviving its replan quarantines to a
    single error/ record; every sighting after that is silence. No permanent
    inspector, no loop - the gate provably cannot re-trigger the plan a second time."""
    W = engine_world
    check = W.check
    s = W.settings
    import wave_review
    slug = "wrq"
    seed = s.SEED_DIR / "wrq_description.md"
    seed.parent.mkdir(parents=True, exist_ok=True)
    seed.write_text("# Seed\nThe service exports reports.\n\n## Acceptance\n"
                    "- the `ghost-widget-42` artifact ships and answers GET /ghost\n"
                    "- the queue drain closes within the declared bound\n", encoding="utf-8")
    # lawful strategy, patched to cite THIS seed
    src = _REPO / "gauntlet" / "fixtures" / "execution-strategy-ai-chat-agent.json"
    strat = json.loads(src.read_text(encoding="utf-8"))
    strat["slug"] = slug
    strat.setdefault("metadata", {})["source_description"] = str(seed)
    strat_path = s.COMPLETE_DIR / f"execution-strategy-{slug}.json"
    strat_path.parent.mkdir(parents=True, exist_ok=True)
    strat_path.write_text(json.dumps(strat), encoding="utf-8")

    findings = wave_review.review_domain(slug)
    check("RV0 review grades OUTCOMES: an acceptance name no artifact carries is a "
          "finding; a style the plan declares is never one",
          any("ghost-widget-42" in f for f in findings)
          and not any("layer" in f for f in findings), str(findings)[:220])

    replanned, quarantined = wave_review.route_findings(slug)
    sigs = {wave_review.signature(f) for f in findings}
    ok1 = set(replanned) == sigs and not quarantined and not strat_path.exists()
    # the replanned wave delivered: strategy back on the board, gap unchanged
    strat_path.write_text(json.dumps(strat), encoding="utf-8")
    replanned2, quarantined2 = wave_review.route_findings(slug)
    err_files = list(s.ERROR_DIR.glob(f"review-*-{slug}.json")) if s.ERROR_DIR.is_dir() else []
    ok2 = not replanned2 and set(quarantined2) == sigs \
        and len(err_files) == len(sigs) and strat_path.exists()
    # third sighting: silence - never re-routed, never re-replanned, never re-quarantined
    replanned3, quarantined3 = wave_review.route_findings(slug)
    err_files3 = list(s.ERROR_DIR.glob(f"review-*-{slug}.json")) if s.ERROR_DIR.is_dir() else []
    ok3 = not replanned3 and not quarantined3 and len(err_files3) == len(sigs)
    # green board: the gate vacates (a seed without an Acceptance section opts out)
    seed.write_text("# Seed\nNo acceptance section here.\n", encoding="utf-8")
    quiet = wave_review.review_domain(slug)
    check("RV1 an unseen finding is routed EXACTLY ONCE via the remedy its own law "
          "names (replan archives the plan; watchers re-fire by predicate)", ok1,
          f"{replanned} {quarantined}")
    check("RV2 a finding surviving its replan QUARANTINES once - one error/ record, "
          "the delivered plan untouched", ok2, f"{replanned2} {quarantined2} {err_files}")
    check("RV3 and then it is SILENT forever: bounded without an inspector loop", ok3,
          f"{replanned3} {quarantined3} {len(err_files3)}")
    check("RV4 no acceptance section, no verdicts: the seed owns its criteria (opt-out "
          "is lawful) and the gate vacates", quiet == [], str(quiet)[:200])
    strat_path.unlink(missing_ok=True)
    seed.unlink(missing_ok=True)
    for f in list((s.BLACKBOARD / "review").glob(f"{slug}.json")) + list(
            (s.ERROR_DIR / "").glob(f"review-*-{slug}.json") if s.ERROR_DIR.is_dir() else []):
        f.unlink(missing_ok=True)
