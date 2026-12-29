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


def _python_builder():
    folder = _REPO / ".opencode" / "skills" / "code-weaver-dispatcher" / "builders"
    sys.path.insert(0, str(folder))
    try:
        spec = importlib.util.spec_from_file_location("python_weaver_under_test",
                                                      folder / "python_weaver.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.BUILDER
    finally:
        sys.path.remove(str(folder))


def test_tr4c_python_ast_dispatch_reaches_native_extractor(engine_world, tmp_path, monkeypatch):
    root = tmp_path / "board-root"
    project = tmp_path / "project"
    (root / "blackboard" / "queue").mkdir(parents=True)
    (root / "blackboard" / "red-phase").mkdir(parents=True)
    (project / "src" / "app").mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname='demo'\n")
    (project / "src" / "app" / "service.py").write_text(
        "class Service:\n"
        "    async def create(self, name: str) -> str:\n"
        "        return name\n"
    )
    tester = {
        "id": "T1-901", "stage": 1, "project": "demo",
        "path": "tests/test_service.py", "export": "ServiceTest",
    }
    producer = {
        "id": "T2-901", "stage": 2, "project": "demo", "dependsOn": ["T1-901"],
        "path": "src/app/service.py", "export": "app.service.Service",
        "ast_hints": {"methods": [{"signature": "create(name: str)"}]},
    }
    (root / "blackboard" / "queue" / "T1-901-demo.json").write_text(json.dumps(tester))
    (root / "blackboard" / "queue" / "T2-901-demo.json").write_text(json.dumps(producer))
    (root / "blackboard" / "red-phase" / "T1-901.json").write_text(json.dumps(
        {"executed": True, "status": "assertion_failure"}))
    tool = _REPO / "ast_tools" / "ast_extractor_python"
    monkeypatch.setenv("AST_PYTHON_TOOL_ROOT", str(tool))
    script = _REPO / ".opencode" / "skills" / "ast-dispatcher" / "ast-dispatcher.py"
    run = subprocess.run(
        [sys.executable, str(script), "--root", str(root),
         "--project-root", str(project), "--task-id", "T1-901"],
        capture_output=True, text=True, timeout=120,
    )
    assert run.returncode == 0, (run.stdout, run.stderr)
    summary = json.loads(run.stdout)
    assert summary["language"] == "python"
    assert "context_file" in summary, summary
    assert "ast_tools/ast_extractor_python/.venv" in summary.get("command", [])[0]
    saved = json.loads(Path(summary["context_file"]).read_text())
    context = saved["context"]
    assert context["class"] == "app.service.Service"
    assert context["method"] == "create(name: str)"
    assert context["overloads"][0]["modifiers"] == "async"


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


def test_tr3b_the_python_builder_reads_the_cli_json(engine_world):
    builder = _python_builder()
    out = ('{"status":"error","changed":false,"errorCode":"PAYLOAD_INVALID",'
           '"diagnostics":["bad"],"category":"payload"}\n')
    parsed = builder.interpret(out, 3)
    assert parsed["errorCode"] == "PAYLOAD_INVALID"
    assert parsed["category"] == "payload"
    assert builder.ok_exit_codes == (0, 2)


def test_tr4b_python_dispatch_reaches_ast_weaver_python(engine_world, tmp_path):
    root = tmp_path / "board-root"
    project = tmp_path / "project"
    (root / "blackboard" / "coder-changes").mkdir(parents=True)
    project.mkdir()
    (project / "pyproject.toml").write_text("[project]\nname='demo'\n")
    (project / "model.py").write_text("class Item:\n    value: int = 1\n")
    payload = {
        "targetFile": "model.py",
        "export": "Item",
        "language": "python",
        "operations": [{"op": "PATCH", "text": "value: int = 2"}],
    }
    (root / "blackboard" / "coder-changes" / "T2-900.json").write_text(
        json.dumps(payload))
    tool = _REPO / "ast_weaver_tools" / "ast_weaver_python"
    old = os.environ.get("WEAVER_PYTHON_TOOL_ROOT")
    os.environ["WEAVER_PYTHON_TOOL_ROOT"] = str(tool)
    try:
        script = (_REPO / ".opencode" / "skills" / "code-weaver-dispatcher"
                  / "code-weaver-dispatcher.py")
        run = subprocess.run(
            [sys.executable, str(script), "--root", str(root),
             "--project-root", str(project), "--task-id", "T2-900"],
            capture_output=True, text=True, timeout=120,
        )
    finally:
        if old is None:
            os.environ.pop("WEAVER_PYTHON_TOOL_ROOT", None)
        else:
            os.environ["WEAVER_PYTHON_TOOL_ROOT"] = old
    assert run.returncode == 0, (run.stdout, run.stderr)
    summary = json.loads(run.stdout)
    assert summary["language"] == "python"
    assert summary["weave"]["status"] == "applied"
    assert "value: int = 2" in (project / "model.py").read_text()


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


def test_tr_document_artifact_applies_verbatim(engine_world):
    """A profile-declared configuration artifact carries a document, not a source
    structure: the payload body must apply verbatim and record a normal applied weave.
    Routing a document through the source splicer demands a payload shape no lawful
    coder can emit - the unit livelocks while the gate charges it for the mismatch."""
    import tempfile
    script = _REPO / ".opencode" / "skills" / "code-weaver-dispatcher" / "code-weaver-dispatcher.py"
    with tempfile.TemporaryDirectory(prefix="gauntlet-doc-") as td:
        tmp = Path(td)
        (tmp / "blackboard" / "coder-changes").mkdir(parents=True)
        (tmp / "proj" / "src" / "main" / "resources").mkdir(parents=True)
        payload = {"id": "T2-711", "targetFile": "src/main/resources/application.yml",
                   "export": "RuntimeConfiguration", "method": "runtime", "language": "java",
                   "body": "spring:\n  profiles:\n    activation:\n      default:\n        root-logging: info\n"}
        (tmp / "blackboard" / "coder-changes" / "T2-711.json").write_text(json.dumps(payload))
        base = [sys.executable, str(script), "--root", str(tmp), "--project-root", str(tmp / "proj")]
        run = subprocess.run(base + ["--task-id", "T2-711", "--document-artifact"],
                             capture_output=True, text=True, timeout=120)
        assert run.returncode == 0, (run.stdout[-300:], run.stderr[-300:])
        written = (tmp / "proj" / "src/main/resources/application.yml").read_text()
        assert written.startswith("spring:") and "root-logging: info" in written
        res = json.loads((tmp / "blackboard" / "weave-results" / "T2-711.json").read_text())
        assert res["status"] == "ok" and res.get("executed"), res
        assert (res.get("weave") or {}).get("mode") == "document"
        # mutation: the same document WITHOUT the declared fact is not source-spliceable -
        # the weaver tier must not report a phantom applied (the gate may only see the
        # frozen test's verdict, never a silent success)
        (tmp / "blackboard" / "coder-changes" / "T2-712.json").write_text(json.dumps(
            {**payload, "id": "T2-712"}))
        run2 = subprocess.run(base + ["--task-id", "T2-712"],
                              capture_output=True, text=True, timeout=180)
        res2_path = tmp / "blackboard" / "weave-results" / "T2-712.json"
        res2 = json.loads(res2_path.read_text()) if res2_path.is_file() else {}
        assert not (run2.returncode == 0 and res2.get("status") == "ok"), (
            "a document reached the source weaver and came back applied - the livelock's "
            "other face: a green verdict over bytes no tool claims to have written")


def test_tr_unimplemented_weaver_is_an_unsupported_stack(engine_world, tmp_path):
    """A detected stack without an executable weaver parks the drain with its own verdict."""
    script = _REPO / ".opencode" / "skills" / "code-weaver-dispatcher" / "code-weaver-dispatcher.py"
    (tmp_path / "blackboard" / "coder-changes").mkdir(parents=True)
    (tmp_path / "proj").mkdir()
    (tmp_path / "proj" / "go.mod").write_text("module x\n")
    (tmp_path / "blackboard" / "coder-changes" / "T2-720.json").write_text(json.dumps(
        {"id": "T2-720", "targetFile": "box.go", "export": "Box", "method": "open",
         "language": "go", "body": "return"}))
    run = subprocess.run([sys.executable, str(script), "--root", str(tmp_path), "--project-root",
                          str(tmp_path / "proj"), "--task-id", "T2-720"],
                         capture_output=True, text=True, timeout=120)
    route = dispatchers._route_weave_failure(run.stdout, "")
    assert route.startswith(dispatchers.TOOL_BLOCKER) and "stack_unsupported" in route, route


def test_tr_engine_states_documentness_from_the_record_path(engine_world):
    """The engine passes the flag ONLY for a target the profile declares a configuration
    artifact (data-driven); a source path must never take the document branch, and a
    config-declared path must never reach a source splicer."""
    import tempfile
    captured = []
    orig_dispatch = dispatchers._dispatch
    orig_pr = dispatchers.workspace.project_root_for

    def fake(command, timeout, span_name, task_id, failure_reason, env=None):
        captured.append(list(command))
        return 0, json.dumps({"status": "ok", "weave": {"outcome": "applied"}}), None
    with tempfile.TemporaryDirectory(prefix="gauntlet-flag-") as td:
        tmp = Path(td)
        (tmp / "resources").mkdir()
        (tmp / "java").mkdir(parents=True)
        settings.CODER_CHANGES_DIR.mkdir(parents=True, exist_ok=True)
        for tid, rel in (("T2-713", "src/main/resources/application.yml"),
                         ("T2-714", "src/main/java/com/x/Thing.java")):
            (settings.CODER_CHANGES_DIR / f"{tid}.json").write_text(json.dumps(
                {"id": tid, "targetFile": rel, "export": "E", "method": "m",
                 "language": "java", "body": "x"}))
        try:
            dispatchers._dispatch = fake
            dispatchers.workspace.project_root_for = lambda slug: tmp
            dispatchers._run_code_weaver_dispatcher(
                {"id": "T2-713", "project": "fw", "path": "src/main/resources/application.yml"})
            dispatchers._run_code_weaver_dispatcher(
                {"id": "T2-714", "project": "fw", "path": "src/main/java/com/x/Thing.java"})
        finally:
            dispatchers._dispatch = orig_dispatch
            dispatchers.workspace.project_root_for = orig_pr
    assert len(captured) == 2, captured
    assert "--document-artifact" in captured[0], "the config-artifact target lost its flag"
    assert "--document-artifact" not in captured[1], "a source target took the document branch"
