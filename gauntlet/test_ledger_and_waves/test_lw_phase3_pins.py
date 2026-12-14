"""test_ledger_and_waves/test_lw_phase3_pins.py: Phase 3 regression pins for the tool watchers.

Five laws, each of which a future edit could break silently:
  1. a tool watcher has zero LLM imports and zero LLM calls;
  2. identical input hashes are skipped deterministically (no second tool run);
  3. a tool fault charges the coder nothing;
  4. the coder is silent without a CURRENT ast-context;
  5. every typed errorCode of the weaver (and the extractor) has a routing row."""
import ast
import importlib
import json
import re

from ._shared import _REPO, settings

import attempt_ledger
import dispatchers
import lifecycle
import tdd_engine
import tdd_stage2
import test_gate

from .test_lw_stage2_watchers import _agent, _stub_extractor, _woven, _world

TOOL_WATCHERS = ("ast-extractor.py", "code-weaver.py", "green-gate.py", "_tool_agent.py")
LLM_MODULES = {"copilot_backend", "opencode_backend", "launch", "prompts", "agent_runners", "session_audit",
               "_stage_agent"}
LLM_NAMES = {"invoke_for", "invoke_agent", "run_pass", "launch", "build_task_message", "run_planner"}


# ---------------------------------------------------------------- 1. no LLM in a tool watcher
def test_p1_tool_watchers_import_and_call_no_model(engine_world):
    for name in TOOL_WATCHERS:
        tree = ast.parse((_REPO / "watchers" / name).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert not imported & LLM_MODULES, (name, imported & LLM_MODULES)
        called = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                  for n in ast.walk(tree) if isinstance(n, ast.Call)}
        assert not called & LLM_NAMES, (name, called & LLM_NAMES)
    for module, cls in (("ast-extractor", "AstExtractor"), ("code-weaver", "CodeWeaver"), ("green-gate", "GreenGate")):
        agent = _agent(module, cls)
        assert agent.target_agent is None and agent.resolved_backend() == "tool", module
        assert agent.launch_profile().startswith("tool:"), agent.launch_profile()


# ---------------------------------------------------------------- 2. identical inputs are skipped
def test_p2_identical_input_hashes_are_never_rerun(engine_world, monkeypatch, tmp_path):
    _t1, t2 = _world(monkeypatch, tmp_path, tid="960")
    ran = _stub_extractor(monkeypatch)
    extractor = _agent("ast-extractor", "AstExtractor")
    for _ in range(3):
        extractor.run_once(verbose=False)
    assert ran == ["T1-960"], "extractor: one run for one input hash"
    weaves = []
    monkeypatch.setattr(dispatchers, "run_code_weaver_dispatcher", lambda task: weaves.append(task["id"]))
    _woven(t2, outcome="applied")
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").unlink()
    weaver = _agent("code-weaver", "CodeWeaver")
    for _ in range(3):
        weaver.run_once(verbose=False)
    assert weaves == ["T2-960"], "weaver: one run per (payload sha, tree)"
    tests = []
    monkeypatch.setattr(tdd_engine, "_sibling_payloads_pending", lambda task: [])
    monkeypatch.setattr(dispatchers, "red_phase_dependency_gap", lambda task: [])
    monkeypatch.setattr(test_gate, "green_test_result", lambda task: tests.append(1) or ("boom", {"status": "assertion_failure"}))
    monkeypatch.setattr(tdd_engine, "_blocked_by_peers", lambda *a: False)
    monkeypatch.setattr(tdd_engine, "_unresolvable_missing", lambda *a: [])
    gate = _agent("green-gate", "GreenGate")
    for _ in range(3):
        gate.run_once(verbose=False)
    assert len(tests) == 1, "gate: one frozen-test run per (payload sha, tree)"
    assert lifecycle.tool_block("T9-1", "weaver", "x") is None
    for _ in range(1 + settings.MAX_TOOL_RERUNS):
        lifecycle.tool_record("T9-1", "weaver", "x", ok=False)
    assert lifecycle.tool_block("T9-1", "weaver", "x"), "a deterministic failure is not rerun on the same bytes"


# ---------------------------------------------------------------- 3. tool faults charge the coder nothing
def test_p3_tool_faults_never_charge_the_coder(engine_world, monkeypatch, tmp_path):
    _t1, t2 = _world(monkeypatch, tmp_path, tid="960")
    _stub_extractor(monkeypatch, ok=False, fault="tool_missing")
    extractor = _agent("ast-extractor", "AstExtractor")
    extractor.run_once(verbose=False)
    extractor.run_once(verbose=False)
    _woven(t2, outcome="applied")
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").unlink()
    monkeypatch.setattr(dispatchers, "run_code_weaver_dispatcher", lambda task: dispatchers.TOOL_BLOCKER + " jar missing")
    _agent("code-weaver", "CodeWeaver").run_once(verbose=False)
    (settings.WEAVE_RESULTS_DIR / "T2-960.json").write_text(json.dumps(
        {"payload_sha": tdd_stage2.payload_sha("T2-960"), "outcome": "applied"}))
    monkeypatch.setattr(tdd_engine, "_sibling_payloads_pending", lambda task: [])
    monkeypatch.setattr(dispatchers, "red_phase_dependency_gap", lambda task: [])
    monkeypatch.setattr(test_gate, "green_test_result", lambda task: ("no jvm", {"status": "not_run", "reason": "no jvm"}))
    _agent("green-gate", "GreenGate").run_once(verbose=False)
    state = lifecycle.read("T2-960")
    assert attempt_ledger.read("T2-960").get("consumed", 0) == 0, attempt_ledger.read("T2-960")
    assert state["charged"] == 0 and state["sessions_billed"] == 0 and state["state"] == "active", state
    assert (settings.QUEUE_DIR / "T2-960-e2e960.json").is_file(), "the unit stays queued, not quarantined"


# ---------------------------------------------------------------- 4. the coder needs a CURRENT contract
def test_p4_the_coder_is_silent_without_a_current_ast_context(engine_world, monkeypatch, tmp_path):
    t1, _t2 = _world(monkeypatch, tmp_path, tid="960")
    coder = _agent("agent-coder", "Coder")
    assert coder.wake() == [], "missing contract"
    _stub_extractor(monkeypatch)
    _agent("ast-extractor", "AstExtractor").run_once(verbose=False)
    assert coder.wake() == ["T2-960"], "current contract"
    (tmp_path / "proj" / "src" / "test" / "ChanTest.java").write_text("class ChanTest { /* moved */ }\n")
    assert coder.wake() == [], "stale contract (the test moved): the extractor owes a refresh first"
    context = settings.AST_CONTEXT_DIR / "T1-960.json"
    context.write_text(json.dumps({"status": "ok", "context": {}}))
    assert coder.wake() == [], "a contract with no inputs_sha is never current"


# ---------------------------------------------------------------- 5. exhaustive errorCode routing
WEAVER_ROUTING = {"PAYLOAD_INVALID": {None: "reject"}, "TARGET_UNPARSEABLE": {None: "blocker"},
                  "IO_ERROR": {None: "blocker"}, "USAGE_ERROR": {None: "blocker"},
                  "INTERNAL_ERROR": {None: "blocker"},
                  "GATE_FAILED": {"payload": "reject", "semantic": "charge", "environment": "blocker"}}
EXTRACTOR_ROUTING = {"USAGE_ERROR": "usage", "TARGET_NOT_FOUND": "contract-fallback",
                     "METHOD_NOT_FOUND": "contract-fallback", "SOURCE_UNPARSEABLE": "contract-fallback",
                     "IO_ERROR": "contract-fallback", "INTERNAL_ERROR": "contract-fallback"}


def _enum_names(path):
    body = path.read_text(encoding="utf-8")
    start = body.index("{")
    body = body[start:body.index(";", start)]
    return set(re.findall(r"\b([A-Z][A-Z_]+)\(\d+\)", body))


def test_p5_every_weaver_error_code_has_a_routing_row(engine_world):
    weaver_codes = _enum_names(_REPO / "ast_weaver_tools/ast_weaver_java/src/main/java/com/capo/ast_weaver_java/"
                                     "services/weave/ErrorCode.java")
    assert weaver_codes == set(WEAVER_ROUTING), (
        f"a new/removed weaver errorCode needs a routing decision: {weaver_codes ^ set(WEAVER_ROUTING)}")
    kinds = {"reject": dispatchers.WEAVE_REJECT, "blocker": dispatchers.TOOL_BLOCKER}
    for code, rows in WEAVER_ROUTING.items():
        for category, expected in rows.items():
            summary = json.dumps({"status": "error", "weave": {"errorCode": code, "category": category or "x",
                                                                "diagnostics": ["d"]}})
            routed = dispatchers._route_weave_failure(summary, "")
            if expected == "charge":
                assert not routed.startswith(tuple(kinds.values())), (code, category, routed)
            else:
                assert routed.startswith(kinds[expected]), (code, category, routed)
    extractor_codes = _enum_names(_REPO / "ast_tools/ast_extrator_java/src/main/java/com/capo/ast_extractor/ErrorCode.java")
    assert extractor_codes == set(EXTRACTOR_ROUTING), extractor_codes ^ set(EXTRACTOR_ROUTING)
