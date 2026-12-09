"""test_agent_contracts/test_ac_registry.py: sections test_profile_headers_parse, test_write_permissions_match_role_contracts, test_mirrors_are_one_profile (source order = the chain; the folder is the module)."""
import re

from ._shared import (
    ROLE_WRITES,
    _REPO,
    _fields,
    _frontmatter,
    _profiles,
    settings,
)


def test_profile_headers_parse(engine_world):
    """entry() refuses to bill a session until settings.agent_profiles_problems()
    is clean - the same judge runs here, so 'the preflight passes' is a tested
    contract, not a hope (the CLI silently SKIPS an unparseable header)."""
    problems = settings.agent_profiles_problems(_REPO)
    engine_world.check("K1 every agent profile in BOTH trees parses with its "
                            "tree's required keys (the launch preflight is green)",
                            problems == [], str(problems)[:300])


def test_write_permissions_match_role_contracts(engine_world):
    """The .opencode permission map is machine-enforced law; this check makes it a
    REGISTERED contract too: deny-default, artifact-scoped, board/queue/witness
    untouched by non-owning roles. An agent with no ROLE_WRITES entry is RED on
    the day it appears - new agents cannot slip past the contract."""
    problems = []
    for tree, agent_id, path in _profiles():
        if tree != ".opencode":
            continue
        contract = ROLE_WRITES.get(agent_id)
        if contract is None:
            problems.append(f"{path.name}: NO permission contract registered - add the "
                            "role to ROLE_WRITES (this red is the design)")
            continue
        fields, _body = _fields(path)
        perm = fields.get("permission") or {}
        edit = perm.get("edit")
        allowed = list(edit) if isinstance(edit, str) else [
            p for p, v in (edit or {}).items() if v == "allow"]
        if isinstance(edit, dict) and (edit.get("*") != "deny"):
            problems.append(f"{agent_id}: edit default is not deny")
        for must in (contract["edit_must_allow"] or []):
            if not any(must in a for a in allowed):
                problems.append(f"{agent_id}: {must!r} not granted in {allowed}")
        for ban in contract["edit_must_deny"]:
            if any(ban in a for a in allowed):
                problems.append(f"{agent_id}: grants {ban!r}, its role must never write it")
        for key in ("webfetch", "websearch"):
            if perm.get(key) == "allow":
                problems.append(f"{agent_id}: {key} allowed (no board role browses)")
        if perm.get("task") == "allow":
            problems.append(f"{agent_id}: task allowed (watchers are peers, not a tree)")
    engine_world.check("K4 every .opencode profile's write grants equal its "
                            "registered role contract (deny-default, artifact-scoped)",
                            not problems, "; ".join(problems)[:420])


def test_mirrors_are_one_profile(engine_world):
    """One agent, two CLIs, ONE system prompt: the .github and .opencode bodies are
    byte-identical by law - switching backends must not change what the model reads."""
    ids = {}
    for tree, agent_id, path in _profiles():
        ids.setdefault(agent_id, {})[tree] = _frontmatter(path)[1]
    problems = []
    for agent_id, bodies in sorted(ids.items()):
        if len(bodies) != 2:
            problems.append(f"{agent_id}: only in {sorted(bodies)}")
        elif bodies[".github"].strip() != bodies[".opencode"].strip():
            problems.append(f"{agent_id}: bodies diverge (one agent, two prompts)")
    engine_world.check("K5 both trees carry EVERY agent with byte-identical bodies",
                            not problems, "; ".join(problems)[:300])


# --------------------------------------------------------------------------- AG1-AG5 (M4)
# `.opencode/agents/*.md` is the ONE authored source; `.github/agents/*.agent.md` is generated
# by tools/render_agents.py, which also renders `Budget <=N` from settings.AGENT_CALL_BUDGETS
# and the stack skills of every architect `permission.skill` list from the installed
# tech-stack/*/stack-profile.json files.

def _render_agents():
    import importlib
    import sys
    tools = str(_REPO / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return importlib.import_module("render_agents")


def test_ag1_render_check_exits_zero():
    import subprocess
    import sys
    run = subprocess.run([sys.executable, str(_REPO / "tools" / "render_agents.py"), "--check"],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_ag2_rendered_budgets_match_the_registry():
    import re
    seen = 0
    for tree, suffix in ((".opencode", ".md"), (".github", ".agent.md")):
        for path in sorted((_REPO / tree / "agents").glob(f"*{suffix}")):
            agent_id = path.name[:-len(suffix)]
            for number in re.findall(r"Budget <=(\d+)<!-- budget -->", path.read_text(encoding="utf-8")):
                assert settings.AGENT_CALL_BUDGETS.get(agent_id) == int(number), (path, number)
                seen += 1
    assert seen >= 10, seen
    # every agent with a registered budget and a stated `Budget <=` line carries the marker
    for path in sorted((_REPO / ".opencode" / "agents").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"Budget <=\d+(?!\d|<!-- budget -->)", text), f"{path.name}: unmarked budget"


def test_ag3_architect_skill_allow_lists_match_the_installed_stack_profiles():
    import json
    renderer = _render_agents()
    installed = {json.loads(p.read_text(encoding="utf-8"))["skill"]
                 for p in (_REPO / ".opencode" / "skills" / "tech-stack").glob("*/stack-profile.json")}
    assert installed and installed == set(renderer.installed_stack_skills())
    for agent in ("agent-strategy-architect", "agent-planner-architect", "agent-database-architect"):
        text = (_REPO / ".opencode" / "agents" / f"{agent}.md").read_text(encoding="utf-8")
        block = renderer.STACK_BLOCK_RE.search(text)
        assert block, f"{agent}: no stack-skills block"
        listed = set(re.findall(r"^\s*([\w-]+): allow$", block.group("body"), re.M))
        assert listed == installed, (agent, listed, installed)


def test_ag4_github_profiles_are_generated_from_the_sources():
    renderer = _render_agents()
    wanted = renderer.plan()
    for src in sorted((_REPO / ".opencode" / "agents").glob("*.md")):
        gh = _REPO / ".github" / "agents" / f"{src.stem}.agent.md"
        assert gh.read_text(encoding="utf-8") == wanted[gh], gh
        source_head = src.read_text(encoding="utf-8")
        assert re.search(r"^name: \S", gh.read_text(encoding="utf-8"), re.M)
        tools = re.search(r"^x-github-tools:\s*(.*)$", source_head, re.M).group(1)
        assert re.search(rf"^tools:\s*{re.escape(tools)}$", gh.read_text(encoding="utf-8"), re.M), gh
    from agent_profiles import mirror_drift
    assert mirror_drift(_REPO) == {}


def test_ag5_check_detects_drift_and_write_repairs_it(tmp_path, monkeypatch):
    renderer = _render_agents()
    src, out = tmp_path / "src", tmp_path / "out"
    src.mkdir()
    out.mkdir()
    (src / "agent-security-architect.md").write_text(
        "---\ndescription: d\ndisplay_name: Sec\nx-github-tools: [\"read\"]\npermission:\n  read: allow\n---\n"
        "# Role\nBudget <=99<!-- budget --> stale\n", encoding="utf-8")
    monkeypatch.setattr(renderer, "SRC", src)
    monkeypatch.setattr(renderer, "OUT", out)
    assert renderer.main(["--check"]) == 1                      # no mirror yet, stale budget
    assert renderer.main(["--write"]) == 0 and renderer.main(["--check"]) == 0
    text = (out / "agent-security-architect.agent.md").read_text(encoding="utf-8")
    assert f"Budget <={settings.AGENT_CALL_BUDGETS['agent-security-architect']}" in text
    assert text.startswith('---\nname: Sec\ndescription: d\ntools: ["read"]\n---\n')
    (out / "agent-security-architect.agent.md").write_text("tampered", encoding="utf-8")
    assert renderer.main(["--check"]) == 1
