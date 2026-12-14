"""test_ledger_and_waves/test_lw_tool_routing.py: Phase 1 - tool outcomes are routed by TYPED fields.

Weave failures by `WeaveResult.errorCode/category` (not prose), tool faults by the dispatcher's
`fault` (not substrings), tool timeouts that actually kill the process group, and the resolved
backend reaching the session launch."""
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from argparse import Namespace
from pathlib import Path

from ._shared import _REPO, settings

import dispatchers

JAR = _REPO / "ast_weaver_tools" / "ast_weaver_java" / "target" / "ast_weaver_java-0.0.1-SNAPSHOT.jar"


def _summary(error_code=None, category=None, diagnostics=(), fault=None, reason=""):
    weave = {"status": "error", "errorCode": error_code, "category": category,
             "diagnostics": list(diagnostics)} if error_code else None
    return json.dumps({"status": "error", "fault": fault, "reason": reason, "weave": weave})


def _java_builder():
    folder = _REPO / ".opencode" / "skills" / "code-weaver-dispatcher" / "builders"
    sys.path.insert(0, str(folder))
    try:
        spec = importlib.util.spec_from_file_location("java_weaver_under_test", folder / "java_weaver.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.BUILDER
    finally:
        sys.path.remove(str(folder))


def test_tr1_weave_failures_are_routed_by_error_code_not_prose(engine_world):
    route = dispatchers._route_weave_failure
    assert route(_summary("PAYLOAD_INVALID", "payload", ["Invalid payload: x"]), "").startswith(dispatchers.WEAVE_REJECT)
    assert route(_summary("GATE_FAILED", "payload", ["line 3: ';' expected"]), "").startswith(dispatchers.WEAVE_REJECT)
    semantic = route(_summary("GATE_FAILED", "semantic", ["semantic: line 4: cannot find symbol"]), "")
    assert not semantic.startswith((dispatchers.WEAVE_REJECT, dispatchers.TOOL_BLOCKER)), "charged like any attempt"
    assert "cannot find symbol" in semantic
    for code, category in (("TARGET_UNPARSEABLE", "target"), ("IO_ERROR", "environment"),
                           ("GATE_FAILED", "environment"), ("USAGE_ERROR", "environment"),
                           ("INTERNAL_ERROR", "internal")):
        assert route(_summary(code, category, ["x"]), "").startswith(dispatchers.TOOL_BLOCKER), code
    # the old prose heuristic would have bounced this to the coder: "does not parse" is the TARGET's fault
    prose = route(_summary("TARGET_UNPARSEABLE", "target", ["Existing target file does not parse: A.java"]), "")
    assert prose.startswith(dispatchers.TOOL_BLOCKER)
    for fault in ("tool_missing", "tool_timeout", "no_builder", "builder_crash"):
        assert route(_summary(fault=fault, reason="jar missing"), "").startswith(dispatchers.TOOL_BLOCKER), fault


def test_tr2_untyped_weavers_keep_the_legacy_markers(engine_world):
    route = dispatchers._route_weave_failure
    bad = json.dumps({"status": "error", "stdout": "", "stderr": "payload does not parse as yaml"})
    assert route(bad, "").startswith(dispatchers.WEAVE_REJECT)
    plain = json.dumps({"status": "error", "stdout": "", "stderr": "disk quota exceeded"})
    assert not route(plain, "disk quota exceeded").startswith(
        (dispatchers.WEAVE_REJECT, dispatchers.TOOL_BLOCKER))


def test_tr3_the_java_builder_reads_the_jar_json(engine_world):
    builder = _java_builder()
    out = ('some log line\n{"status":"error","changed":false,"errorCode":"PAYLOAD_INVALID",'
           '"diagnostics":["bad"],"targetFile":null,"warnings":[],"category":"payload"}\n')
    parsed = builder.interpret(out, 3)
    assert parsed["errorCode"] == "PAYLOAD_INVALID" and parsed["category"] == "payload"
    assert builder.interpret("no json at all", 1) is None


def test_tr4_the_real_jar_contract_routes_end_to_end(engine_world, tmp_path):
    if not JAR.is_file() or shutil.which("java") is None:
        return
    builder = _java_builder()
    root = tmp_path / "root"
    root.mkdir()
    (root / "Broken.java").write_text("public class Broken { void x( { }")

    def run(payload):
        changes = tmp_path / "p.json"
        changes.write_text(json.dumps(payload))
        done = subprocess.run(["java", "-jar", str(JAR), "--root", str(root), "--changes-json", str(changes)],
                              capture_output=True, text=True, timeout=60)
        return json.dumps({"status": "error", "weave": builder.interpret(done.stdout, done.returncode)})

    base = {"targetFile": "Broken.java", "export": "Broken", "method": "run", "signature": "run()",
            "returns": "void", "body": "return;"}
    unparsable_target = dispatchers._route_weave_failure(run(base), "")
    assert unparsable_target.startswith(dispatchers.TOOL_BLOCKER) and "TARGET_UNPARSEABLE" in unparsable_target
    invalid = dispatchers._route_weave_failure(run({**base, "language": "go"}), "")
    assert invalid.startswith(dispatchers.WEAVE_REJECT) and "PAYLOAD_INVALID" in invalid


def test_tr5_a_timeout_kills_the_whole_process_group(engine_world, tmp_path):
    pidfile = tmp_path / "child.pid"
    script = ("import subprocess, sys, time\n"
              f"child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
              f"open({str(pidfile)!r}, 'w').write(str(child.pid))\n"
              "time.sleep(60)\n")
    started = time.time()
    code, note, _ = dispatchers._dispatch([sys.executable, "-c", script], 2, "test.span", "T9-999",
                                          lambda exit_code, text: "failed")
    assert code is None and note.startswith("timeout after") and time.time() - started < 15
    assert dispatchers._unrunnable_fault(note) == "tool_timeout"
    pid = int(pidfile.read_text())
    time.sleep(0.5)
    try:
        os.kill(pid, 0)
    except OSError:
        return
    raise AssertionError("the dispatcher's child JVM-equivalent survived the timeout")


def test_tr6_tool_budgets_are_two_minutes_and_nested_inside_the_kill(engine_world):
    assert settings.AST_DISPATCH_TIMEOUT == 120 and settings.WEAVER_DISPATCH_TIMEOUT == 120
    assert dispatchers._tool_budget(120) < 120 and dispatchers._tool_budget(5) == 10


def test_tr7_an_ast_dispatcher_fault_is_typed_and_not_charged_to_the_input(engine_world, monkeypatch, tmp_path):
    import lifecycle
    monkeypatch.setenv("SWARM_BOARD_DIR", str(tmp_path / "board"))
    script = tmp_path / "fake_ast.py"
    script.write_text("import json\nprint(json.dumps({'status': 'unsupported', 'fault': 'tool_missing',"
                      " 'reason': 'no JAR under tool root'}))\n")
    monkeypatch.setattr(settings, "AST_DISPATCHER", script)
    import workspace
    monkeypatch.setattr(workspace, "project_root_for", lambda project: tmp_path)
    task = {"id": "T1-950", "project": "p", "path": "src/x/AT.java"}
    for _ in range(3):
        assert dispatchers.run_ast_dispatcher(task) is True      # `unsupported` is an outcome, not a failure
        assert dispatchers.LAST_AST_FAULT["T1-950"] == "tool_missing"
    assert lifecycle.read("T1-950")["tool_failures"] == {}, "an infrastructure fault never burns the input"
    grants = (_REPO / "witness" / "tdd_engine" / "_grants.py").read_text()
    assert '"could not run"' not in grants and '"--tool-root"' not in grants, "substring fault checks are gone"


def test_tr8_the_resolved_backend_reaches_the_launch(engine_world, monkeypatch):
    import copilot_backend
    import launch
    import prompts
    seen = []
    monkeypatch.setattr(launch, "launch", lambda agent, message, backend, *a, **k: seen.append(backend) or (True, ""))
    monkeypatch.setattr(prompts, "build_task_message", lambda task, feedback=None: "m")
    task = {"targetAgent": "agent-coder"}
    copilot_backend.invoke_agent(task, Namespace(timeout=1, backend="opencode"))
    copilot_backend.invoke_agent(task, Namespace(timeout=1))
    assert seen == ["opencode", "github"]
    coder = getattr(importlib.import_module("agent-coder"), "Coder")()
    assert coder._args("T2-1", "opencode").backend == "opencode"
    assert coder._args("T2-1", "github").backend == "github"
