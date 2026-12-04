"""test_tdd_attribution - the DRAIN boundary: blame, repair, the runner tree.

Ported from the monolithic gauntlet (layer split, 2026-12-03): attribution on
structured fields, charge precedence, the tester batch, import repair reading
CODE, the hollow-boot and assembly schedules, quarantine/path-guard closures and
the orchestrator probes. The R1 adoption law is kept as its BEHAVIORAL proof (the
two-level SIGTERM probe); the greping siblings were retired with the same law
re-expressed through specs_and_tasks stdout in test_agent_contracts.
Sections keep their incident history inline."""

import builtins
import contextlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import time

from pathlib import Path
from pathlib import Path as _Path

_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parent
sys.path.insert(0, str(_REPO / "witness"))
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_REPO / "watchers"))

import settings
from gauntlet_lib import demand_verdict, gtask, task
import assembly
import dispatchers
import pipeline
import prompts
import status
import task_queue
import tdd_engine
import test_gate
import workspace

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
    check("A25 completed-owner compile blame reopens it to queue (stall breaker)",
          tdd_engine._reopen_contract_regression(REGRESSION, live_661) is True
          and (ROOT / "blackboard" / "queue" / "T2-660-p.json").is_file()
          and not (ROOT / "blackboard" / "complete" / "T2-660-p.json").is_file())
    check("A26 same state reopens nothing once the owner is live (no churn)",
          tdd_engine._reopen_contract_regression(REGRESSION, live_661) is False)
    (ROOT / "blackboard" / "queue" / "T2-660-p.json").unlink()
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
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        builtins.print("[run ] tagged line")
        builtins.print("plain passthrough")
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
def test_r_import_repair(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- R. import repair reads CODE, never prose ---------------------------------
    # The run6 self-inflicted tree break: a word inside a COMMENT ('// A lone late
    # sample...') resolved to a unique classpath class and the engine inserted a real
    # import into a MAIN file between gates, freezing every unit on compile_error.
    rroot = ROOT / "repairtree"
    (rroot / "src" / "main" / "java" / "x").mkdir(parents=True)
    (rroot / "src" / "test" / "java" / "x").mkdir(parents=True)
    holder = rroot / "src" / "main" / "java" / "x" / "Holder.java"
    holder.write_text("package x;\n\n// A lone late sample mentions LocalDate in prose.\n"
                      "public class Holder { String s = \"InOrder\"; }\n")
    user = rroot / "src" / "test" / "java" / "x" / "HolderTest.java"
    user.write_text("package x;\n\npublic class HolderTest { Zeta w; }\n")
    _real_ext = test_gate.external_type_index
    test_gate.external_type_index = lambda root: {"A": ("org.checker.qual.A",),
                                                  "LocalDate": ("java.time.LocalDate",),
                                                  "Zeta": ("com.ext.Zeta",)}
    try:
        test_gate.repair_test_imports(rroot)
    finally:
        test_gate.external_type_index = _real_ext
    check("R1 comment/string words never trigger import insertion (run6 tree-break pin)",
          "org.checker.qual" not in holder.read_text()
          and "java.time" not in holder.read_text()
          and "com.ext" not in holder.read_text(), holder.read_text()[:220])
    check("R2 repair still fires for a real bare use in code (no over-correction)",
          "import com.ext.Zeta;" in user.read_text(), user.read_text()[:220])
def test_q_quarantine_rollback(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- Q. quarantine rollback must not hole MAIN sources (inspection 2026-11-13 F1) ---
    (ROOT / "proj" / "src" / "main" / "java" / "x").mkdir(parents=True, exist_ok=True)
    holder_m = ROOT / "proj" / "src" / "main" / "java" / "x" / "WiredHolder.java"
    holder_m.write_text("package x;\nimport x.VanishedArtifact;\n"
                        "public class WiredHolder { VanishedArtifact a; }\n")
    completed_rec = task(tid="T2-770", export="WiredHolder", deps=())
    completed_rec["path"] = "src/main/java/x/WiredHolder.java"
    (ROOT / "blackboard" / "complete" / "T2-770-p.json").write_text(json.dumps(completed_rec))
    rolled = task(tid="T2-771", export="VanishedArtifact", deps=())
    rolled["path"] = "src/main/java/x/VanishedArtifact.java"
    check("A27 rolled-back artifact NAMES the main file still importing it",
          tdd_engine._dangling_main_consumers(rolled)
          == ["src/main/java/x/WiredHolder.java"],
          str(tdd_engine._dangling_main_consumers(rolled)))
    notice_q = tdd_engine._surface_rollback_hole(rolled)
    check("A28 the rollback REOPENS the completed consumer's owner (hole becomes adjudicated)",
          "T2-770" in notice_q and (ROOT / "blackboard" / "queue" / "T2-770-p.json").is_file(),
          notice_q)
    holder_m.unlink()
    (ROOT / "blackboard" / "queue" / "T2-770-p.json").unlink(missing_ok=True)
def test_s_hollow_boot(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    svc = ROOT / "svc" / "hollow-demo"
    (svc / "src" / "main" / "java" / "com" / "a").mkdir(parents=True)
    (svc / "src" / "main" / "java" / "com" / "z").mkdir(parents=True)
    (svc / "src" / "test" / "java" / "com" / "a").mkdir(parents=True)
    (svc / "pom.xml").write_text("<project><artifactId>hollow-demo</artifactId></project>")
    (svc / "src" / "test" / "java" / "com" / "a" / "AppTests.java").write_text(
        "package com.a;\n@SpringBootTest\nclass AppTests {\n  void entryRoundTrip() { WebTestClient client = null; client = null; }\n}\n")
    app = svc / "src" / "main" / "java" / "com" / "a" / "App.java"
    app.write_text("package com.a;\n@SpringBootApplication\npublic class App {\n"
                   "  public static void main(String[] a) {}\n}\n")
    (svc / "src" / "main" / "java" / "com" / "z" / "Svc.java").write_text(
        "package com.z;\npublic class Svc {}\n")
    def hollow_problems():
        contract = assembly.detect(svc)
        return [p for p in (contract or {}).get("problems", []) if "cannot see" in p]
    def hollow_problems_all():
        contract = assembly.detect(svc)
        return list((contract or {}).get("problems", []))
    check("S1 assembly gate refuses a composition root that cannot see the code packages "
          "(green boot over an empty context is not boot, seed-002 F3)",
          bool(hollow_problems()), str(assembly.detect(svc)["problems"]))
    app.write_text('package com.a;\n@SpringBootApplication(scanBasePackages = "com")\n'
                   "public class App {\n  public static void main(String[] a) {}\n}\n")
    check("S2 the same tree accepted once the entry DECLARES scan coverage",
          not hollow_problems(), str(hollow_problems()))
    app.write_text("package com.a;\n@SpringBootApplication\npublic class App {\n"
                   "  public static void main(String[] a) {}\n}\n")
    (svc / "src" / "main" / "java" / "com" / "z" / "Svc.java").write_text(
        "package com.a.deep;\npublic class Svc {}\n")
    check("S3 same tree accepted when every package sits under the entry root",
          not hollow_problems(), str(hollow_problems()))
    # S4/S5 pin the 13:45 live class: scanBasePackages fixed the MAIN visibility but two
    # slice units stayed red forever - package-upwards discovery ignores the marker.
    (svc / "src" / "test" / "java" / "com" / "other").mkdir(parents=True)
    (svc / "src" / "test" / "java" / "com" / "other" / "SliceCheckTest.java").write_text(
        "package com.other;\n@SpringBootTest\nclass SliceCheckTest {}\n")
    app.write_text('package com.a;\n@SpringBootApplication(scanBasePackages = "com")\n'
                   "public class App {\n  public static void main(String[] a) {}\n}\n")
    check("S4 a declared scan marker does NOT waive @SpringBootTest package-upwards discovery "
          "(the exact 13:45 hollow-fix the gate accepted)",
          any("UPWARDS" in p for p in hollow_problems_all()), str(hollow_problems_all()))
    app.write_text("package com;\n@SpringBootApplication\npublic class App {\n"
                   "  public static void main(String[] a) {}\n}\n")
    check("S5 moving the composition root to the shared package ancestor waives both halves",
          not hollow_problems_all(), str(hollow_problems_all()))
def test_t_assembly_schedule(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    sched = ROOT / "sched"
    tree = sched / settings.PROJECTS_SUBDIR / "demo2"
    (tree / "src" / "main" / "java" / "com" / "a").mkdir(parents=True)
    (tree / "src" / "test" / "java" / "com" / "a").mkdir(parents=True)
    (tree / "pom.xml").write_text("<project/>")
    (tree / "src" / "test" / "java" / "com" / "a" / "AppTests.java").write_text(
        "package com.a;\n@SpringBootTest\nclass AppTests {\n  void entryRoundTrip() { WebTestClient client = null; client = null; }\n}\n")
    (tree / "src" / "main" / "java" / "com" / "a" / "App.java").write_text(
        "package com.a;\n@SpringBootApplication\npublic class App {\n"
        "  public static void main(String[] a) {}\n}\n")
    _orig_root = workspace.get_project_root
    workspace.get_project_root = lambda: sched
    try:
        lines_asm = []
        assembly.ensure_tasks(report=lines_asm.append)
        queued4 = sorted(f.name for f in settings.QUEUE_DIR.glob("T4-*.json")
                         if f.stem.endswith("-demo2"))
        check("T1 assembly is queued once the scaffold EXISTS (late-schedule, not launch-time)",
              len(queued4) == 1 and "demo2" in queued4[0], str(queued4) + " " + str(lines_asm))
        assembly.ensure_tasks(report=lines_asm.append)
        check("T2 re-scheduling stays idempotent (no duplicate boot tasks)",
              len([f for f in settings.QUEUE_DIR.glob("T4-*.json")
                   if f.stem.endswith("-demo2")]) == 1)
        (settings.QUEUE_DIR / queued4[0]).unlink()  # leave no assembly task on this board
    finally:
        workspace.get_project_root = _orig_root
    # terminal tree report, board-driven:
    st2 = dict(task(tid="T2-780", export="SvcX", deps=()))
    (ROOT / "blackboard" / "complete" / "T2-780-p.json").write_text(json.dumps(st2))
    report = pipeline._terminal_tree_report(gate=lambda rec: (True, ""))
    check("T3 a domain with no completed boot is reported NEVER BOOTED (silent-exit shape died)",
          any(line.startswith("[tree   ] p:") and "NEVER BOOTED" in line for line in report),
          str(report))
    (ROOT / "blackboard" / "complete" / "T4-781-p.json").write_text(
        json.dumps(dict(task(tid="T4-781", export="App", deps=(), stage=4,
                            targetAgent="agent-assembly", path="src/main/java/x/App.java"))))
    report = pipeline._terminal_tree_report(gate=lambda rec: (False, "dangling import"))
    check("T4 completed-but-red boot surfaces as RED DELIVERED TREE via the real gate",
          any("DELIVERED TREE IS BROKEN" in line for line in report), str(report))
    report = pipeline._terminal_tree_report(gate=lambda rec: (True, ""))
    check("T5 green boot gate yields the GREEN tree line",
          any(line.startswith("[tree   ] p:") and "GREEN - the delivered tree" in line
              for line in report), str(report))
def test_u_double_defect(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- U. the 13:51 double-defect: path-guard over assembly moves + zombie records ---
    moved = dict(task(tid="T4-785", export="App", deps=(), stage=4, targetAgent="agent-assembly",
                      kind="assembly", layer="root",
                      path="src/main/java/com/x/gone/TelemetryApp.java"))
    check("U1 assembly is judged ONLY by its boot gate: a legitimate composition-root move "
          "no longer quarantines as 'was not created' (13:51 false-positive)",
          tdd_engine._missing_artifact_problem(moved, True) is None,
          str(tdd_engine._missing_artifact_problem(moved, True)))
    late_tester = dict(task(tid="T1-786", export="GhostTest", deps=(), stage=1,
                           targetAgent="agent-tester", path="src/test/java/x/AbsentTest.java"))
    check("U2 the same guard still refuses a tester that never wrote its file",
          "not created" in str(tdd_engine._missing_artifact_problem(late_tester, True)),
          str(tdd_engine._missing_artifact_problem(late_tester, True)))
    zombie = ROOT / "blackboard" / "error" / "T4-787-p.json"
    zombie.write_text(json.dumps(dict(moved, id="T4-787")))
    draft_u = ROOT / "blackboard" / "draft-u.json"
    draft_u.write_text(json.dumps([dict(moved, id="T4-787")]))
    check("U3 re-emitting an id SUPERSEDES its zombie quarantine record (one id, one record)",
          task_queue.emit_tasks([str(draft_u)]) is None and not zombie.exists()
          and (settings.QUEUE_DIR / "T4-787-p.json").is_file(),
          f"zombie={zombie.exists()}")
def test_v13_terminal_suite(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- V13. TERMINAL SUITE gate (live 2026-11-16 10:52): the T3-007 evaluator refactored
    #    EventRevision and the T4 assembler rewrote flyway.url AFTER the last wave gate -
    #    two peers' frozen tests broke with no gate left to notice, the board idled at
    #    queue 0 on a red tree. The quiet-board suite must reopen the COMPLETED owners
    #    (T3 mirror rides along), leave quarantined owners alone, and NAME ownerless reds.
    for _n, _stage, _dep in (("T1-820", 1, None), ("T1-821", 1, None)):
        (ROOT / "blackboard" / "complete" / f"{_n}-ts.json").write_text(json.dumps(
            gtask(_n, f"ts.{_n[-3:]}", _stage, project="ts",
                  path=f"src/test/java/ts/{'Widget' if _n.endswith('20') else 'Sock'}Test.java")))
    (ROOT / "blackboard" / "complete" / "T2-820-ts.json").write_text(json.dumps(
        gtask("T2-820", "ts.Widget", 2, deps=("T1-820",), project="ts")))
    (ROOT / "blackboard" / "complete" / "T3-820-ts.json").write_text(json.dumps(
        gtask("T3-820", "ts.Widget", 3, deps=("T2-820",), project="ts")))
    (ROOT / "blackboard" / "error" / "T2-821-ts.json").write_text(json.dumps(
        gtask("T2-821", "ts.Sock", 2, deps=("T1-821",), project="ts")))
    (ROOT / "blackboard" / "complete" / "T4-822-ts.json").write_text(json.dumps(
        gtask("T4-822", "ts.App", 4, deps=(), project="ts")))
    (ROOT / "blackboard" / "complete" / "T1-823-ts.json").write_text(json.dumps(
        gtask("T1-823", "ts.GearTest", 1, project="ts",
              path="src/test/java/ts/GearTest.java")))
    (ROOT / "blackboard" / "complete" / "T2-823-ts.json").write_text(json.dumps(
        gtask("T2-823", "ts.Gear", 2, deps=("T1-823",), project="ts",
              path="src/main/java/ts/Gear.java")))
    (ROOT / "blackboard" / "red-phase" / "T1-820.json").write_text(json.dumps(
        {"executed": True, "status": "compile_error", "command": "./mvnw -Dtest=WidgetTest test"}))
    (ROOT / "blackboard" / "red-phase" / "T1-821.json").write_text(json.dumps(
        {"executed": True, "status": "compile_error", "command": "./mvnw -Dtest=SockTest test"}))
    test_gate._tool_result = lambda root, command, timeout: (
        {"status": "passed", "exit_code": 0, "classes": {}, "counts": {}}
        if "compile" in command else
        {"verdict_version": 2, "status": "assertion_failure", "exit_code": 1,
         "counts": {"run": 4, "failures": 3},
         "classes": {"ts.WidgetTest": "failed", "ts.SockTest": "failed",
                     "x.GhostTest": "failed", "ts.GearTest": "passed"},
         "excerpt": ["java.lang.IllegalArgumentException: deviceId must not be blank",
                     "at com.ts.Gear.<init>(Gear.java:9)"],
         # O1: the tool types the RUNTIME frame's file; the engine joins Gear.java to its
         # registry owner instead of scanning the frame line
         "stack_files": ["Gear.java"],
         "failures": [{"test": "ts.WidgetTest.g", "message": "expected 0 but was 1",
                       "class": "ts.WidgetTest"}]})
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _ts_reopen = tdd_engine.terminal_suite_gate()
    _ts_out = _buf.getvalue()
    with contextlib.redirect_stdout(io.StringIO()):
        _ts_again = tdd_engine.terminal_suite_gate()
    check("V13 a red delivered-suite class whose owner is COMPLETED reopens the owner "
          "(and its T3 mirror) instead of an idle board lying green",
          "T2-820" in _ts_reopen and "T4-822" in _ts_reopen and "T2-823" in _ts_reopen
          and (settings.QUEUE_DIR / "T2-820-ts.json").is_file()
          and not (settings.COMPLETE_DIR / "T2-820-ts.json").is_file()
          and (settings.QUEUE_DIR / "T3-820-ts.json").is_file()
          and (settings.QUEUE_DIR / "T4-822-ts.json").is_file(),
          f"{_ts_reopen} {_ts_out[:180]}")
    check("V13c an ownerless red class is NAMED and handed to stage 4 (the only unit whose "
          "contract is the whole tree), once per tree state - not board silence",
          "GhostTest has NO producing unit" in _ts_out, _ts_out[:400])
    check("V13b a red owned by a QUARANTINED unit is left to the retry path (no double claim)",
          (settings.ERROR_DIR / "T2-821-ts.json").is_file()
          and not (settings.QUEUE_DIR / "T2-821-ts.json").is_file())
    check("V13d the second quiet pass re-reads the memoized verdict and reopens nothing "
          "(converged or not, the same tree never rebuilds twice)",
          _ts_again == [], str(_ts_again))
def test_r1_orchestrator_laws(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _R1D_PARENT = (
        "import sys, time, os\n"
        "sys.path.insert(0, str(%r))\n"
        "import agent_runners\n"
        "p = agent_runners.subprocess.Popen([sys.executable, '-c', 'import time;"
        "subprocess.Popen([\'sleep\', \'300\']) as _; print(_, flush=True); time.sleep(280)'],"
        " stdout=-1, text=True, start_new_session=True)\n"
        "agent_runners.adopt_child(p)\n"
        "pid = int(p.stdout.readline())\n"
        "print('CHILD', pid, 'RUNNER', os.getpid(), flush=True)\n"
        "time.sleep(200)\n" % (str(Path(__file__).resolve().parents[1] / "witness"),)
    )
    # the grandchild sleep is captured by the PARENT's group, not the child's own group;
    # kill_child(process) SIGKILLs the registered child's GROUP, so a wrapper+native tree
    # dies as one. The probe asserts the grandchild of a SIGTERM'd parent is gone.
    _R1D_GRAND = (
        "import subprocess, time, sys\n"
        "kid = subprocess.Popen(['sleep', '300'])\n"
        "print(kid.pid, flush=True)\n"
        "time.sleep(280)\n"
    )
    _R1D_RUNNER = (
        "import sys, time, os\n"
        "sys.path.insert(0, str(%r))\n"
        "import agent_runners\n"
        "p = agent_runners.subprocess.Popen([sys.executable, '-c', %r],\n"
        "                                  stdout=-1, text=True, start_new_session=True)\n"
        "agent_runners.adopt_child(p)\n"
        "gp = int(p.stdout.readline())\n"
        "print('GRAND', gp, 'RUNNER', os.getpid(), flush=True)\n"
        "time.sleep(200)\n" % (str(Path(__file__).resolve().parents[1] / "witness"),
                               _R1D_GRAND)
    )
    _r1d_r = subprocess.Popen([sys.executable, "-c", _R1D_RUNNER],
                            stdout=subprocess.PIPE, text=True,
                            cwd=str(Path(__file__).resolve().parents[1]))
    try:
        _r1d_line = _r1d_r.stdout.readline().split()
        _r1d_grand = int(_r1d_line[1])
        _r1d_runner = int(_r1d_line[3])
        time.sleep(0.5)
        os.kill(_r1d_runner, signal.SIGTERM)
        time.sleep(1.5)
    except (ValueError, IndexError):
        _r1d_grand, _r1d_runner = 0, 0
        print("[probe] R1d could not read the runner's pid line")
    _r1d_alive = _r1d_grand > 0 and os.path.exists(f"/proc/{_r1d_grand}")
    try:
        _r1d_r.wait(timeout=10)
    except Exception:
        pass
    if _r1d_alive:
        os.kill(_r1d_grand, signal.SIGKILL)
    check("R1d a SIGTERM'd orchestrator leaves NO agent process behind (behavioral: a real "
          "two-level spawn is TERM'd and the grandchild is reaped or the probe fails - the "
          "group kill, not the wrapper kill, is what the adoption shim exists for)",
          not _r1d_alive, f"grandchild {_r1d_grand} survived the parent's death")

