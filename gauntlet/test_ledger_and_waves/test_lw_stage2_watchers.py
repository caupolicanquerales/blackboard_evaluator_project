"""test_ledger_and_waves/test_lw_stage2_watchers.py: Phase 2 - the green phase as four event-driven watchers.

tool-ast-extractor -> agent-coder -> tool-code-weaver -> tool-green-gate, coordinating through
nothing but board artifacts (`ast-context/`, `coder-changes/`, `weave-results/`, `green-verdicts/`).
The LLM session, the weaver jar, the extractor jar and the frozen-test run are stubbed: no tool and no
model runs, the wake predicates, claims, ledgers and attempt caps are the real ones."""
import importlib
import json

from ._shared import settings

import attempt_ledger
import dispatchers
import lifecycle
import task_queue
import tdd_engine
import tdd_stage2
import test_gate
import workspace

PROJECT = "e2e960"


def _agent(module, cls):
    return getattr(importlib.import_module(module), cls)()


def _world(monkeypatch, tmp_path, tid="960"):
    """A one-unit green phase: T1 complete with a sealed red record, T2 queued, a project tree."""
    monkeypatch.setenv("SWARM_BOARD_DIR", str(tmp_path / "board"))     # watchers, ledger and locks too
    root = tmp_path / "proj"
    (root / "src" / "test").mkdir(parents=True, exist_ok=True)
    (root / "src" / "main").mkdir(parents=True, exist_ok=True)
    (root / "src" / "test" / "ChanTest.java").write_text("class ChanTest {}\n")
    monkeypatch.setattr(workspace, "project_root_for", lambda project: root)
    for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR, settings.RED_PHASE_DIR,
                   settings.AST_CONTEXT_DIR, settings.CODER_CHANGES_DIR, settings.WEAVE_RESULTS_DIR,
                   settings.GREEN_VERDICTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)
        for stale in [*folder.glob("*960*"), *folder.glob("*961*")]:
            stale.unlink()
    import _lib
    for folder in (_lib.parks_dir(), _lib.attempts_dir(), _lib.locks_dir(), settings.LIFECYCLE_DIR,
                   settings.REOPEN_DIR):
        for stale in [*folder.glob("*960*"), *folder.glob("*961*")] if folder.is_dir() else []:
            stale.unlink()
    for stale in settings.ATTEMPTS_DIR.glob(f"T2-{tid}*") if settings.ATTEMPTS_DIR.is_dir() else []:
        stale.unlink()
    attempt_ledger.clear(f"T2-{tid}")
    t1 = {"id": f"T1-{tid}", "targetAgent": settings.STAGE_AGENTS[1], "stage": 1, "dependsOn": [],
          "path": "src/test/ChanTest.java", "kind": "test", "layer": "domain", "feature": None,
          "export": "Chan", "intent": "pin", "project": PROJECT}
    t2 = {"id": f"T2-{tid}", "targetAgent": settings.STAGE_AGENTS[2], "stage": 2, "dependsOn": [f"T1-{tid}"],
          "path": "src/main/Chan.java", "kind": "code", "layer": "domain", "feature": None,
          "export": "Chan", "intent": "build", "project": PROJECT}
    (settings.COMPLETE_DIR / f"T1-{tid}-{PROJECT}.json").write_text(json.dumps(t1))
    (settings.QUEUE_DIR / f"T2-{tid}-{PROJECT}.json").write_text(json.dumps(t2))
    (settings.RED_PHASE_DIR / f"T1-{tid}.json").write_text(json.dumps(
        {"task_id": f"T1-{tid}", "executed": True, "status": "compile_error", "engine_verified": True,
         "test_sha256": "abc", "test_path": "src/test/ChanTest.java"}))
    return t1, t2


def _stub_extractor(monkeypatch, ok=True, fault=None):
    ran = []

    def fake(task):
        ran.append(task["id"])
        if ok:
            (settings.AST_CONTEXT_DIR / f"{task['id']}.json").write_text(json.dumps(
                {"status": "test_contract", "context": {"calls": ["Chan()"]}, "test_contract": {"calls": ["Chan()"]}}))
        dispatchers.LAST_AST_DISPATCH[task["id"]] = ("test_contract" if ok else "unsupported", "stub")
        dispatchers.LAST_AST_FAULT[task["id"]] = fault
        return ok
    monkeypatch.setattr(dispatchers, "run_ast_dispatcher", fake)
    return ran


def test_s1_the_extractor_wakes_on_a_sealed_red_and_on_changed_inputs_only(engine_world, monkeypatch, tmp_path):
    t1, _t2 = _world(monkeypatch, tmp_path)
    ran = _stub_extractor(monkeypatch)
    extractor = _agent("ast-extractor", "AstExtractor")
    assert extractor.wake() == ["T1-960"]
    assert extractor.run_once(verbose=False) == [("T1-960", "done")]
    context = json.loads((settings.AST_CONTEXT_DIR / "T1-960.json").read_text())
    assert context["inputs_sha"] == tdd_stage2.ast_inputs_sha(t1) and context["tool_sha"]
    assert extractor.wake() == [] and ran == ["T1-960"], "same inputs: nothing owed, nothing rerun"
    (tmp_path / "proj" / "src" / "test" / "ChanTest.java").write_text("class ChanTest { /* edited */ }\n")
    assert extractor.wake() == ["T1-960"], "a changed test is a changed input"
    record = settings.RED_PHASE_DIR / "T1-960.json"
    data = json.loads(record.read_text())
    data.pop("engine_verified")
    record.write_text(json.dumps(data))
    assert extractor.wake() == [], "an agent-written record that the engine never sealed is not a wake"


def test_s2_the_extractor_caps_attempts_and_types_its_failure(engine_world, monkeypatch, tmp_path):
    _world(monkeypatch, tmp_path)
    _stub_extractor(monkeypatch, ok=False, fault="tool_missing")
    extractor = _agent("ast-extractor", "AstExtractor")
    assert extractor.max_attempts == 2
    assert extractor.run_once(verbose=False) == [("T1-960", "refused")]
    assert extractor.run_once(verbose=False) == [("T1-960", "parked")]
    error = json.loads((settings.AST_CONTEXT_DIR / "T1-960.error.json").read_text())
    assert error["kind"] == "tool_missing" and error["inputs_sha"]
    assert extractor.run_once(verbose=False) == [("T1-960", "parked")], "parked on the blocker, no third run"
    coder = _agent("agent-coder", "Coder")
    assert coder.wake() == [] and any("AST contract unavailable" in b for b in coder.blockers("T2-960"))


def test_s3_the_tester_close_out_no_longer_runs_the_extractor(engine_world):
    import inspect
    source = inspect.getsource(tdd_engine._tester_close_out)
    assert "run_ast_dispatcher" not in source and "ast_file_problem" not in source


def test_s4_the_coder_decision_follows_the_artifacts(engine_world, monkeypatch, tmp_path):
    _t1, t2 = _world(monkeypatch, tmp_path)
    coder = _agent("agent-coder", "Coder")
    assert coder._decision(t2) is None, "no valid ast-context yet: the extractor owes it first"
    monkeypatch.setattr(tdd_stage2, "ast_context_valid", lambda *a, **k: True)
    assert coder._decision(t2) == ("session", None), "first session"
    payload = settings.CODER_CHANGES_DIR / "T2-960.json"
    payload.write_text(json.dumps({"targetFile": "Chan.java", "export": "Chan", "method": "m", "body": "x"}))
    sha = tdd_stage2.payload_sha("T2-960")
    assert coder._decision(t2) is None, "a fresh payload belongs to the weaver"
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").write_text(json.dumps(
        {"payload_sha": sha, "outcome": "payload_invalid", "reason": "bad export"}))
    assert coder._decision(t2) == ("session", "bad export"), "the weaver's bounce is the feedback"
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").write_text(json.dumps({"payload_sha": sha, "outcome": "applied"}))
    assert coder._decision(t2) is None, "woven: the gate's turn"
    (settings.GREEN_VERDICTS_DIR / "T2-960.json").write_text(json.dumps(
        {"payload_sha": sha, "status": "red", "reason": "cannot find symbol"}))
    attempt_ledger.write("T2-960", contract=attempt_ledger.contract_hash(t2), consumed=1,
                         signature="cannot find symbol", reason="cannot find symbol")
    assert coder._decision(t2) == ("session", "cannot find symbol"), "the verdict is the feedback"
    tdd_stage2.mark_fed(t2)
    assert coder._decision(t2) is None, "already shown: a NEW payload is awaited"


def test_s5_the_weaver_watcher_writes_a_typed_result_and_bounds_bounces(engine_world, monkeypatch, tmp_path):
    _t1, t2 = _world(monkeypatch, tmp_path)
    payload = settings.CODER_CHANGES_DIR / "T2-960.json"
    payload.write_text(json.dumps({"targetFile": "Chan.java", "export": "Chan", "method": "m", "body": "x"}))
    weaver = _agent("code-weaver", "CodeWeaver")
    replies = iter([None])
    monkeypatch.setattr(dispatchers, "run_code_weaver_dispatcher", lambda task: next(replies))
    assert weaver.wake() == ["T2-960"]
    assert weaver.run_once(verbose=False) == [("T2-960", "done")]
    result = json.loads((settings.WEAVE_RESULTS_DIR / "T2-960.json").read_text())
    assert result["outcome"] == "applied" and result["payload_sha"] == tdd_stage2.payload_sha("T2-960")
    assert result["tree_before"] and result["tree_after"] and result["attempt_key"]
    assert weaver.wake() == [], "one attempt per payload sha: never rewoven"
    for n in range(settings.MAX_WEAVE_REJECT_BOUNCES + 1):
        payload.write_text(json.dumps({"targetFile": "Chan.java", "export": "Chan", "method": "m",
                                       "body": f"bad {n}"}))
        monkeypatch.setattr(dispatchers, "run_code_weaver_dispatcher",
                            lambda task: dispatchers.WEAVE_REJECT + " code-weaver PAYLOAD_INVALID: x")
        weaver.run_once(verbose=False)
        outcome = json.loads((settings.WEAVE_RESULTS_DIR / "T2-960.json").read_text())["outcome"]
        assert outcome == ("payload_invalid" if n < settings.MAX_WEAVE_REJECT_BOUNCES else "rejected_charged"), (n, outcome)
    payload.write_text(json.dumps({"targetFile": "Chan.java", "export": "Chan", "method": "m", "body": "env"}))
    monkeypatch.setattr(dispatchers, "run_code_weaver_dispatcher",
                        lambda task: dispatchers.TOOL_BLOCKER + " jar missing")
    assert weaver.run_once(verbose=False) == [("T2-960", "parked")]
    blocked = json.loads((settings.WEAVE_RESULTS_DIR / "T2-960.json").read_text())
    assert blocked["outcome"] == "blocked" and lifecycle.read("T2-960")["bounces"] == settings.MAX_WEAVE_REJECT_BOUNCES
    assert attempt_ledger.read("T2-960").get("consumed", 0) == 0, "an infrastructure blocker charges nobody"


def _woven(t2, outcome="applied"):
    (settings.CODER_CHANGES_DIR / f"{t2['id']}.json").write_text(
        json.dumps({"targetFile": "Chan.java", "export": "Chan", "method": "m", "body": "x"}))
    (settings.WEAVE_RESULTS_DIR / f"{t2['id']}.json").write_text(json.dumps(
        {"payload_sha": tdd_stage2.payload_sha(t2["id"]), "outcome": outcome, "reason": "weave rejected"}))


def test_s6_the_green_gate_is_the_only_writer_of_completion_and_charges(engine_world, monkeypatch, tmp_path):
    _t1, t2 = _world(monkeypatch, tmp_path)
    gate = _agent("green-gate", "GreenGate")
    assert gate.wake() == [], "no woven payload yet"
    _woven(t2)
    monkeypatch.setattr(tdd_engine, "_sibling_payloads_pending", lambda task: ["T2-961"])
    assert gate.wake() == [], "one wave of gates once the whole domain is woven"
    monkeypatch.setattr(tdd_engine, "_sibling_payloads_pending", lambda task: [])
    monkeypatch.setattr(dispatchers, "red_phase_dependency_gap", lambda task: [])
    assert gate.wake() == ["T2-960"]
    SAME = "test gate: status=assertion_failure; failed: ChanTest.x expected 1 but was 2"
    monkeypatch.setattr(test_gate, "green_test_result",
                        lambda task: (SAME, {"status": "assertion_failure"}))
    monkeypatch.setattr(tdd_engine, "_blocked_by_peers", lambda *a: False)
    monkeypatch.setattr(tdd_engine, "_unresolvable_missing", lambda *a: [])
    assert gate.run_once(verbose=False) == [("T2-960", "done")]
    red = json.loads((settings.GREEN_VERDICTS_DIR / "T2-960.json").read_text())
    assert red["status"] == "red" and attempt_ledger.read("T2-960")["consumed"] == 1
    assert (settings.QUEUE_DIR / "T2-960-e2e960.json").is_file(), "a red verdict leaves the unit queued"
    assert gate.wake() == [], "red: the coder's turn, not the gate's"
    quarantined = []
    monkeypatch.setattr(tdd_stage2, "quarantine_unit", lambda task, detail: quarantined.append(detail) or True)
    (settings.CODER_CHANGES_DIR / "T2-960.json").write_text(json.dumps(
        {"targetFile": "Chan.java", "export": "Chan", "method": "m", "body": "second"}))
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").write_text(json.dumps(
        {"payload_sha": tdd_stage2.payload_sha("T2-960"), "outcome": "applied"}))
    gate.run_once(verbose=False)
    assert quarantined and "signature identical" in quarantined[0], "the same failure twice ends the unit"
    assert attempt_ledger.read("T2-960")["consumed"] == 2
    monkeypatch.setattr(tdd_stage2, "quarantine_unit", lambda task, detail: True)
    attempt_ledger.clear("T2-960")
    (settings.CODER_CHANGES_DIR / "T2-960.json").write_text(json.dumps(
        {"targetFile": "Chan.java", "export": "Chan", "method": "m", "body": "third"}))
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").write_text(json.dumps(
        {"payload_sha": tdd_stage2.payload_sha("T2-960"), "outcome": "applied"}))
    monkeypatch.setattr(test_gate, "green_test_result", lambda task: (None, {"status": "passed"}))
    outcomes = gate.run_once(verbose=False)
    assert outcomes == [("T2-960", "done")], (outcomes, tdd_stage2.verdict("T2-960"))
    assert (settings.COMPLETE_DIR / "T2-960-e2e960.json").is_file()
    assert not (settings.QUEUE_DIR / "T2-960-e2e960.json").exists() and attempt_ledger.read("T2-960") == {}


def test_s7_a_deferral_waits_for_its_tree_and_an_environment_fault_parks_uncharged(engine_world, monkeypatch, tmp_path):
    _t1, t2 = _world(monkeypatch, tmp_path)
    _woven(t2)
    monkeypatch.setattr(tdd_engine, "_sibling_payloads_pending", lambda task: [])
    monkeypatch.setattr(dispatchers, "red_phase_dependency_gap", lambda task: [])
    gate = _agent("green-gate", "GreenGate")
    monkeypatch.setattr(test_gate, "green_test_result", lambda task: ("peer broke", {"status": "compile_error"}))
    monkeypatch.setattr(tdd_engine, "_unresolvable_missing", lambda *a: [])
    monkeypatch.setattr(tdd_engine, "_reopen_contract_regression_owners", lambda *a: [])
    monkeypatch.setattr(tdd_engine, "_mock_impossible_owner", lambda *a: None)
    monkeypatch.setattr(tdd_engine, "_blocked_by_peers", lambda *a: True)
    assert gate.run_once(verbose=False) == [("T2-960", "done")]
    deferred = json.loads((settings.GREEN_VERDICTS_DIR / "T2-960.json").read_text())
    assert deferred["status"] == "deferred" and attempt_ledger.read("T2-960").get("consumed", 0) == 0
    assert gate.wake() == [], "same tree: settled"
    (tmp_path / "proj" / "src" / "main" / "Peer.java").write_text("class Peer {}\n")
    assert gate.wake() == ["T2-960"], "a peer's weave moved the tree: judge again"
    monkeypatch.setattr(test_gate, "green_test_result", lambda task: ("cannot run", {"status": "not_run", "reason": "no jvm"}))
    assert gate.run_once(verbose=False) == [("T2-960", "parked")]
    assert attempt_ledger.read("T2-960").get("consumed", 0) == 0, "an environment fault is nobody's attempt"


def test_s8_the_coder_session_only_writes_a_payload_and_unchanged_resubmits_are_charged(engine_world, monkeypatch, tmp_path):
    _t1, t2 = _world(monkeypatch, tmp_path)
    monkeypatch.setattr(tdd_stage2, "ast_context_valid", lambda *a, **k: True)
    import copilot_backend
    calls = []

    def fake_invoke_for(args):
        def invoke(task, feedback):
            calls.append(feedback)
            if len(calls) == 1:
                (settings.CODER_CHANGES_DIR / f"{task['id']}.json").write_text(json.dumps(
                    {"targetFile": "Chan.java", "export": "Chan", "method": "m", "body": "v1"}))
            return True, ""
        return invoke
    monkeypatch.setattr(copilot_backend, "invoke_for", fake_invoke_for)
    coder = _agent("agent-coder", "Coder")
    coder.backend = "github"
    outcomes = coder.run_once(verbose=False)
    assert outcomes == [("T2-960", "done")], (outcomes, [json.loads(l) for l in (__import__("_lib").ledger_dir() / "swarm.jsonl").read_text().splitlines()[-3:]])
    assert calls == [None] and lifecycle.read("T2-960")["sessions_billed"] == 1
    assert not (settings.WEAVE_RESULTS_DIR / "T2-960.json").exists(), "the coder never weaves"
    assert coder.wake() == [], "the weaver's turn"
    sha = tdd_stage2.payload_sha("T2-960")
    refused = {"payload_sha": sha, "outcome": "payload_invalid", "reason": "export must be a type name"}
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").write_text(json.dumps({**refused, "weaver_sha": "older"}))
    assert coder.wake() == [], "the weaver changed: it re-judges the same bytes before any coder charge"
    (settings.GREEN_VERDICTS_DIR).mkdir(parents=True, exist_ok=True)
    (settings.GREEN_VERDICTS_DIR / "T2-960.json").write_text(json.dumps({"payload_sha": sha, "status": "red"}))
    tdd_stage2.discard_stale_verdict("T2-960")
    assert tdd_stage2.verdict("T2-960") == {}, "the stale refusal's verdict must not hide the re-weave"
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").write_text(json.dumps(
        {**refused, "weaver_sha": tdd_stage2.weaver_identity()}))
    assert coder.wake() == ["T2-960"]
    assert coder.run_once(verbose=False) == [("T2-960", "done")]
    assert calls[-1] == "export must be a type name", "the weaver's diagnostics ride as feedback"
    ledger = attempt_ledger.read("T2-960")
    assert ledger["consumed"] == 1 and "unchanged payload" in ledger["reason"], ledger
    assert lifecycle.read("T2-960")["sessions_billed"] == 2


def test_s9_the_whole_chain_closes_a_unit_with_no_process_calling_another(engine_world, monkeypatch, tmp_path):
    """extractor -> coder -> weaver -> gate, driven only by run_once ticks over the board."""
    _t1, t2 = _world(monkeypatch, tmp_path, tid="961")
    _stub_extractor(monkeypatch)
    import copilot_backend
    def write_payload(task, feedback):
        (settings.CODER_CHANGES_DIR / f"{task['id']}.json").write_text(json.dumps(
            {"targetFile": "Chan.java", "export": "Chan", "method": "m", "body": "ok"}))
        return True, ""
    monkeypatch.setattr(copilot_backend, "invoke_for", lambda args: write_payload)
    monkeypatch.setattr(dispatchers, "run_code_weaver_dispatcher", lambda task: None)
    monkeypatch.setattr(dispatchers, "red_phase_dependency_gap", lambda task: [])
    monkeypatch.setattr(tdd_engine, "_sibling_payloads_pending", lambda task: [])
    monkeypatch.setattr(test_gate, "green_test_result", lambda task: (None, {"status": "passed"}))
    extractor, coder = _agent("ast-extractor", "AstExtractor"), _agent("agent-coder", "Coder")
    weaver, gate = _agent("code-weaver", "CodeWeaver"), _agent("green-gate", "GreenGate")
    coder.backend = "github"
    assert coder.run_once(verbose=False) == [], "silent until the extractor has produced the contract"
    for watcher in (extractor, coder, weaver, gate):
        outcomes = watcher.run_once(verbose=False)
        assert outcomes and outcomes[0][1] == "done", (watcher.role, outcomes)
    assert (settings.COMPLETE_DIR / "T2-961-e2e960.json").is_file()
    assert all(w.wake() == [] for w in (extractor, coder, weaver, gate)), "the board is quiet"
    events = [json.loads(line) for line in (__import__("_lib").ledger_dir() / "swarm.jsonl").read_text().splitlines()]
    assert {e["role"] for e in events if e["event"] == "tool-run"} >= {
        "tool-ast-extractor", "tool-code-weaver", "tool-green-gate"}


# --- P1: a healthy unit held beside a quarantined sibling must SAY so, and be releasable ---

def _sibling_world(monkeypatch, tmp_path):
    """A healthy T2-963 (its payload woven) held by a quarantined EXHAUSTED sibling T2-964
    whose payload was discarded - the silent-deadlock shape P1 describes."""
    monkeypatch.setenv("SWARM_BOARD_DIR", str(tmp_path / "board"))
    root = tmp_path / "proj"
    (root / "src" / "test").mkdir(parents=True, exist_ok=True)
    (root / "src" / "main").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(workspace, "project_root_for", lambda project: root)
    for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR,
                   settings.RED_PHASE_DIR, settings.CODER_CHANGES_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    proj = "e2e963"
    # healthy unit: queued, its own payload already present (so it is not itself a hold)
    (settings.COMPLETE_DIR / f"T1-963-{proj}.json").write_text(json.dumps(
        {"id": "T1-963", "stage": 1, "project": proj, "path": "src/test/ChanTest.java", "dependsOn": []}))
    (settings.QUEUE_DIR / f"T2-963-{proj}.json").write_text(json.dumps(
        {"id": "T2-963", "stage": 2, "project": proj, "path": "src/main/Chan.java", "dependsOn": ["T1-963"]}))
    (settings.CODER_CHANGES_DIR / "T2-963.json").write_text("{}")
    # the hold: a quarantined, exhausted sibling whose payload was discarded
    (settings.COMPLETE_DIR / f"T1-964-{proj}.json").write_text(json.dumps(
        {"id": "T1-964", "stage": 1, "project": proj, "path": "src/test/SiblingTest.java", "dependsOn": []}))
    (root / "src" / "test" / "SiblingTest.java").write_text("class SiblingTest {}\n")
    (settings.ERROR_DIR / f"T2-964-{proj}.json").write_text(json.dumps(
        {"id": "T2-964", "stage": 2, "project": proj, "path": "src/main/Sibling.java",
         "dependsOn": ["T1-964"], "exhausted": True, "error": "TDD failed after 8 attempts"}))
    (settings.RED_PHASE_DIR / "T1-964.json").write_text(json.dumps(
        {"task_id": "T1-964", "executed": True, "status": "compile_error", "engine_verified": True,
         "test_sha256": "abc", "test_path": "src/test/SiblingTest.java"}))
    return {"id": "T2-963", "project": proj}


def test_a_held_unit_names_its_quarantined_sibling_and_isolate_domain_clears_it(monkeypatch, tmp_path):
    t2 = _sibling_world(monkeypatch, tmp_path)

    # 1. the hold is real, and now it is NAMED (the diagnostic that used to be silent)
    assert tdd_engine._sibling_holds(t2) == [("T2-964", "exhausted")]
    gate = _agent("green-gate", "GreenGate")
    blockers = gate.blockers("T2-963")
    assert any("T2-964" in b and "exhausted" in b for b in blockers), blockers

    # 2. the operator verb is a safe dry-run first: nothing moves
    dry = tdd_stage2.isolate_domain(t2["project"])
    assert any("WOULD-ISOLATE T2-964" in line for line in dry), dry
    assert (tmp_path / "proj" / "src" / "test" / "SiblingTest.java").is_file(), "dry-run must not move the test"

    # 3. --apply isolates the sibling and moves its poisoned test aside (reversible)
    applied = tdd_stage2.isolate_domain(t2["project"], apply=True, note="operator: exhausted")
    assert any("ISOLATED T2-964" in line for line in applied), applied
    assert not (tmp_path / "proj" / "src" / "test" / "SiblingTest.java").exists()
    assert (tmp_path / "proj" / ".isolated" / "SiblingTest.java").is_file()
    rec = json.loads((settings.ERROR_DIR / f"T2-964-{t2['project']}.json").read_text())
    assert rec.get("isolated") is True and rec.get("isolated_test_backup")

    # 4. the healthy unit is no longer held, and green-gate says so with silence (no blocker)
    assert tdd_engine._sibling_holds(t2) == []
    assert gate.blockers("T2-963") == ()
