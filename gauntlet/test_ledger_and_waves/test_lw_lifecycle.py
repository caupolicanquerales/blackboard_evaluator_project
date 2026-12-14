"""test_ledger_and_waves/test_lw_lifecycle.py: Phase 0 loop & budget safety.

The cross-stage lifecycle ledger (`witness/lifecycle.py`) and every path that used to loop
without a number: reopens, restores, tool reruns, informed grants, stage-4 re-emission, and the
park facts of the stage watchers. Each test runs on its own temp board."""
import importlib

from ._shared import json, settings, task, tdd_engine

import lifecycle
import task_queue


def _board(monkeypatch, tmp_path):
    monkeypatch.setenv("SWARM_BOARD_DIR", str(tmp_path / "board"))
    for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def _put(folder, tid, **extra):
    rec = task(tid=tid, export=f"E{tid.replace('-', '')}", **extra)
    (folder / f"{tid}-p.json").write_text(json.dumps(rec), encoding="utf-8")
    return rec


def test_lc1_session_cap_is_terminal_and_the_override_is_explicit(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    for _ in range(settings.MAX_SESSIONS_PER_TASK):
        assert lifecycle.session_block("T2-701") is None
        lifecycle.record_session("T2-701")
    reason = lifecycle.session_block("T2-701")
    assert reason and reason.startswith(lifecycle.EXHAUSTED_PREFIX) and lifecycle.is_exhausted("T2-701")
    lifecycle.apply_override("T2-701")
    assert lifecycle.session_block("T2-701") is None, "the override grants a fresh full budget"


def test_lc2_an_exhausted_session_raise_is_quarantined_without_another_attempt(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    calls = []

    def invoke(feedback):
        calls.append(feedback)
        raise tdd_engine.ExhaustedTask("8 billed sessions reached the per-task cap")
    unit = task(tid="T4-702", stage=4)
    ok, reason = tdd_engine.execute_with_tdd(unit, invoke, lambda: (True, ""))
    assert ok is False and reason.startswith("exhausted:") and len(calls) == 1
    assert lifecycle.is_exhausted("T4-702")
    task_queue.send_to_error(settings.QUEUE_DIR / "T4-702-p.json", reason, unit)
    assert json.loads((settings.ERROR_DIR / "T4-702-p.json").read_text())["exhausted"] is True


def test_lc3_reopen_is_a_bounded_request_the_owner_consumes(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    assert task_queue.request_reopen("T2-710", "T2-711") == "absent"
    for cycle in range(settings.MAX_REOPENS):
        _put(settings.COMPLETE_DIR, "T2-710")
        assert task_queue.request_reopen("T2-710", "T2-711", "regression") == "filed"
        assert task_queue.request_reopen("T2-710", "T2-712") == "pending", "no double count"
        assert (settings.COMPLETE_DIR / "T2-710-p.json").is_file(), "a gate never moves another role's unit"
        assert task_queue.apply_reopen_requests(3) == [], "another stage's watcher leaves it alone"
        assert task_queue.apply_reopen_requests(2) == ["T2-710"]
        assert (settings.QUEUE_DIR / "T2-710-p.json").is_file()
        (settings.QUEUE_DIR / "T2-710-p.json").replace(settings.COMPLETE_DIR / "T2-710-p.json")
    assert task_queue.request_reopen("T2-710", "T2-711") == "refused"
    assert lifecycle.read("T2-710")["reopens"] == settings.MAX_REOPENS
    regression = {"status": "compile_error", "blamed_files": ["E.java"]}
    _put(settings.COMPLETE_DIR, "T2-713", path="src/main/java/x/E.java")
    for _ in range(settings.MAX_REOPENS):
        assert task_queue.request_reopen("T2-713", "x") == "filed"
        task_queue.apply_reopen_requests(2)
        (settings.QUEUE_DIR / "T2-713-p.json").replace(settings.COMPLETE_DIR / "T2-713-p.json")
    try:
        tdd_engine._reopen_contract_regression(regression, task(tid="T2-714"))
    except tdd_engine.ExhaustedTask as spent:
        assert "T2-713" in str(spent)
    else:
        raise AssertionError("the requester must answer once every owner's reopen budget is spent")


def test_lc4_restores_are_metered_and_an_exhausted_task_needs_the_override(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    for n in range(settings.MAX_RESTORES):
        _put(settings.ERROR_DIR, "T2-720", error="boom")
        assert task_queue.retry_error_tasks(["T2-720"]) == ["T2-720"]
        (settings.QUEUE_DIR / "T2-720-p.json").unlink()
    _put(settings.ERROR_DIR, "T2-720", error="boom")
    assert task_queue.retry_error_tasks(["T2-720"]) == [], "MAX_RESTORES spent"
    assert task_queue.retry_error_tasks(["T2-720"], override_budget=True) == ["T2-720"]
    assert lifecycle.read("T2-720")["overrides"] == 1
    (settings.QUEUE_DIR / "T2-720-p.json").unlink()
    lifecycle.mark_exhausted("T2-721", "per-task cap")
    _put(settings.ERROR_DIR, "T2-721", error="exhausted: per-task cap", exhausted=True)
    assert task_queue.retry_error_tasks(["T2-721"]) == []
    assert task_queue.retry_error_tasks(["T2-721"], override_budget=True) == ["T2-721"]
    assert "exhausted" not in json.loads((settings.QUEUE_DIR / "T2-721-p.json").read_text())
    _put(settings.ERROR_DIR, "T2-722", error="dependsOn T2-720 not resolvable")
    assert task_queue.retry_error_tasks(["T2-722"]) == ["T2-722"], "uncharged cascades are exempt"


def test_lc5_a_deterministic_tool_is_not_rerun_on_the_same_failing_bytes(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    assert lifecycle.tool_block("T2-730", "weaver", "abc") is None
    for _ in range(1 + settings.MAX_TOOL_RERUNS):
        lifecycle.tool_record("T2-730", "weaver", "abc", ok=False)
    assert "MAX_TOOL_RERUNS" in lifecycle.tool_block("T2-730", "weaver", "abc")
    assert lifecycle.tool_block("T2-730", "weaver", "other-bytes") is None
    lifecycle.tool_record("T2-730", "weaver", "abc", ok=True)
    assert lifecycle.tool_block("T2-730", "weaver", "abc") is None, "a success clears the count"


def test_lc6_a_quarantined_stage_4_task_is_not_re_emitted(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    _put(settings.ERROR_DIR, "T4-001", stage=4, error="boot failed")
    reserved = {tid for tid in task_queue.load_index(include_error=True) if tid.startswith("T4-")}
    assert "T4-001" in reserved and task_queue.next_task_id(4) not in reserved, "an id owned by error/ is never reused"
    import assembly
    import workspace
    root = tmp_path / "root"
    (root / settings.PROJECTS_SUBDIR / "svc").mkdir(parents=True)
    monkeypatch.setattr(workspace, "get_project_root", lambda: root)
    monkeypatch.setattr(assembly, "detect", lambda service: (_ for _ in ()).throw(
        AssertionError("a domain whose T4 sits in error/ must not be scheduled again")))
    _put(settings.COMPLETE_DIR, "T2-731", project="svc")
    (settings.ERROR_DIR / "T4-001-p.json").write_text(
        json.dumps(task(tid="T4-001", stage=4, project="svc", error="boot failed")), encoding="utf-8")
    assembly.ensure_tasks(report=lambda *_a, **_k: None)
    assert not list(settings.QUEUE_DIR.glob("T4-*.json"))


def test_lc7_park_facts_move_with_the_artifacts_a_deferred_coder_waits_on(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    coder = getattr(importlib.import_module("agent-coder"), "Coder")()
    _put(settings.QUEUE_DIR, "T2-740", deps=())
    before = coder.facts("T2-740")
    assert before["artifacts"] == coder.facts("T2-740")["artifacts"], "stable when nothing moved"
    settings.CODER_CHANGES_DIR.mkdir(parents=True, exist_ok=True)
    (settings.CODER_CHANGES_DIR / "T2-741.json").write_text("{}", encoding="utf-8")
    after_payload = coder.facts("T2-740")
    assert after_payload["artifacts"] != before["artifacts"] and after_payload["board"] == before["board"]
    (settings.AST_CONTEXT_DIR / "T1-741.json").write_text("{}", encoding="utf-8")
    (settings.WEAVE_RESULTS_DIR / "T2-741.json").write_text("{}", encoding="utf-8")
    final = coder.facts("T2-740")["artifacts"]
    assert final != after_payload["artifacts"]
    settings.GREEN_VERDICTS_DIR.mkdir(parents=True, exist_ok=True)
    (settings.GREEN_VERDICTS_DIR / "T2-741.json").write_text("{}", encoding="utf-8")
    assert coder.facts("T2-740")["artifacts"] != final
