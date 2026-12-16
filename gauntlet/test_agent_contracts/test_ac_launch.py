"""test_agent_contracts/test_ac_launch.py: LA1-LA4 - ONE session launcher (backends/launch.py).

The watcher (`_lib.Agent._session`) and the drain / planner wave (`copilot_backend`,
`opencode_backend`) used to keep private copies of "build argv, arm a kill ceiling, run, log
an overshoot, post-check". These pins judge the argv that would be exec'd and the ceiling that
would be armed - the CLI itself is stubbed, so they cost nothing."""
import ast
import importlib
from argparse import Namespace

from ._shared import FIXTURE_SLUG, Path, _REPO, settings, shutil  # noqa: F401

WATCHERS = ("domain-boundary-discovery-specialist", "domain-context-mapping-specialist",
            "agent-strategy-architect", "agent-database-architect", "agent-security-architect",
            "agent-performance-architect", "agent-ai-architect", "agent-container",
            "agent-planner-architect")


def _capture(monkeypatch, tmp_path):
    """Stub both CLI runners; returns the dict they record into."""
    import agent_runners
    import copilot_backend
    monkeypatch.setenv("SWARM_BOARD_DIR", str(tmp_path / "board"))
    monkeypatch.setenv("SWARM_SUPERVISOR_MODEL", "acme/sup-model")
    seen = {}

    def _gh(command, timeout, cwd, *a, **k):
        seen["github"] = (list(command), k.get("hard_calls"))
        return (True, "", 0)

    def _oc(command, timeout, cwd, *a, **k):
        seen["opencode"] = list(command)
        return (True, "")

    monkeypatch.setattr(copilot_backend, "run_agent", _gh)
    monkeypatch.setattr(agent_runners, "run_agent", _oc)
    return seen


def _watcher(backend):
    import _lib
    cls = type("LaunchProbe", (_lib.Agent,), {
        "role": "launch-probe", "target_agent": settings.ARCHITECT_PLANNER_AGENT,
        "backend": backend, "brief": lambda s, k: "M", "keys": lambda s: []})
    return cls()


def test_la1_watcher_and_drain_paths_launch_byte_identical_argv_and_ceiling(monkeypatch, tmp_path):
    import copilot_backend
    import opencode_backend
    seen = _capture(monkeypatch, tmp_path)
    message = "LA1-MESSAGE"
    ok, note = _watcher("github")._session(message, FIXTURE_SLUG)
    assert ok, note
    watcher_gh = seen.pop("github")
    drain_args = Namespace(copilot_bin=copilot_backend.DEFAULT_COPILOT_BIN,
                           allow_tool=copilot_backend.DEFAULT_ALLOW_TOOL, timeout=5,
                           no_auto=False)
    copilot_backend.run_planner(drain_args, FIXTURE_SLUG, "Root & Infrastructure", message)
    drain_gh = seen.pop("github")
    assert watcher_gh[0] == drain_gh[0], (watcher_gh[0], drain_gh[0])
    assert watcher_gh[1] == drain_gh[1] == copilot_backend.hard_kill_ceiling(
        settings.call_budget(settings.ARCHITECT_PLANNER_AGENT))
    assert "acme/sup-model" in watcher_gh[0]

    ok, note = _watcher("opencode")._session(message, FIXTURE_SLUG)
    assert ok, note
    watcher_oc = seen.pop("opencode")
    opencode_backend.run_planner(drain_args, FIXTURE_SLUG, "Root & Infrastructure", message)
    assert watcher_oc == seen.pop("opencode")


def test_la2_the_budget_defaults_to_the_registry_and_one_ceiling_policy(monkeypatch, tmp_path):
    import _lib
    import copilot_backend
    import launch
    for name in WATCHERS:
        agent = getattr(importlib.import_module(name),
                        {"domain-boundary-discovery-specialist": "Discovery",
                         "domain-context-mapping-specialist": "Mapping",
                         "agent-strategy-architect": "Strategy",
                         "agent-database-architect": "Database",
                         "agent-security-architect": "Security",
                         "agent-performance-architect": "Performance",
                         "agent-ai-architect": "Ai", "agent-container": "Container",
                         "agent-planner-architect": "Planner"}[name])()
        assert isinstance(agent, _lib.Agent)
        assert agent.max_calls == settings.call_budget(agent.target_agent) is not None, name
    assert launch.kill_ceiling(14) == copilot_backend.hard_kill_ceiling(14)
    assert launch.kill_ceiling(None) is None


def test_la3_no_watcher_states_a_literal_max_calls():
    offenders = []
    for path in sorted((_REPO / "watchers").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            targets = (node.targets if isinstance(node, ast.Assign)
                       else [node.target] if isinstance(node, ast.AnnAssign) else [])
            for target in targets:
                if (isinstance(target, ast.Name) and target.id == "max_calls"
                        and isinstance(getattr(node, "value", None), ast.Constant)
                        and isinstance(node.value.value, int)):
                    offenders.append(f"{path.relative_to(_REPO)}:{node.lineno}")
    assert not offenders, offenders


def test_la4_one_run_phase_one_draft_reason_and_a_missing_profile_refuses_before_billing(
        monkeypatch, tmp_path):
    import launch
    import task_queue
    defs = {"_run_phase": [], "_draft_reason": [], "draft_reason": []}
    for path in sorted((_REPO / "witness").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name in defs:
                defs[node.name].append(str(path.relative_to(_REPO)))
    assert defs == {"_run_phase": [], "_draft_reason": [],
                    "draft_reason": ["witness/task_creation/plan_drafts.py"]}, defs

    seen = _capture(monkeypatch, tmp_path)
    ok, reason = launch.launch("no-such-agent", "M", "github", 5)
    assert not ok and "no profile at" in reason and not seen
    ok, reason = launch.launch(settings.SECURITY_AGENT, "M", "gitlab", 5)
    assert not ok and "unknown backend" in reason and not seen

    monkeypatch.setattr(settings, "TMP_BASE", tmp_path / "scratch")
    (tmp_path / "scratch" / "tasks").mkdir(parents=True)
    assert "no draft file" in task_queue.draft_reason("lasl", "Root")
    draft = task_queue.draft_path("lasl", "Root")
    draft.write_text('[{"id": "T1-001"}]', encoding="utf-8")
    assert task_queue.draft_reason("lasl", "Root") is None
    draft.write_text('{"id": "T1-001"}', encoding="utf-8")
    assert "not a JSON array" in task_queue.draft_reason("lasl", "Root")


def test_la5_an_explicit_denied_model_refuses_before_billing(monkeypatch, tmp_path):
    """An empty override is the NORMAL path (the agent inherits the operator's chat-selected
    model) and must NEVER be vetoed; only an explicit --model matching the deny list refuses,
    with ZERO runner calls."""
    import launch
    for key in ("SWARM_MODEL", "SWARM_SUPERVISOR_MODEL", "SWARM_MODEL_DENY"):
        monkeypatch.delenv(key, raising=False)
    seen = _capture(monkeypatch, tmp_path)
    # empty override: accepted, and NO --model flag reaches the argv (chat model inherited)
    ok, reason = launch.launch("agent-coder", "M", "github", 5)
    assert ok and reason == "" and seen and "--model" not in seen["github"][0]
    seen.clear()
    # explicit denied value: refused before any runner is called
    monkeypatch.setenv("SWARM_MODEL", "acme/claude-sonnet-9")
    ok, reason = launch.launch("agent-coder", "M", "github", 5)
    assert not ok and "denied token" in reason and not seen
    # explicit allowed value: billed WITH the flag
    monkeypatch.setenv("SWARM_MODEL", "acme/claude-haiku-5.5")
    ok, _ = launch.launch("agent-coder", "M", "github", 5)
    assert ok and "--model" in seen["github"][0]
    seen.clear()
    # widened deny list catches another family; clearing it (empty) vetoes nothing
    monkeypatch.setenv("SWARM_MODEL_DENY", "sonnet,opus")
    monkeypatch.setenv("SWARM_MODEL", "acme/opus-x")
    ok, reason = launch.launch("agent-coder", "M", "github", 5)
    assert not ok and "denied token" in reason and not seen
    monkeypatch.setenv("SWARM_MODEL_DENY", "")
    ok, _ = launch.launch("agent-coder", "M", "github", 5)
    assert ok and "--model" in seen["github"][0]
