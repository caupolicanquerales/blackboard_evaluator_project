"""test_agent_contracts/test_ac_registry.py: sections test_profile_headers_parse, test_write_permissions_match_role_contracts, test_mirrors_are_one_profile (source order = the chain; the folder is the module)."""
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
