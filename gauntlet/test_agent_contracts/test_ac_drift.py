"""test_agent_contracts/test_ac_drift.py: ratchet pins D1-D9. Parity that holds today must not rot;
gaps that exist today are listed in fixtures/known_gaps.json, which may only shrink."""
import json
import re

from ._shared import _REPO, _fields, ddd, settings
import assembly
import stack_profile

SKILLS = _REPO / ".opencode" / "skills"
GAPS = json.loads((_REPO / "gauntlet" / "fixtures" / "known_gaps.json").read_text(encoding="utf-8"))
SPEC_SCHEMAS = {
    "security": (SKILLS / "architect-practices/security-strategy", "SECURITY_SPEC_KEYS"),
    "performance": (SKILLS / "architect-practices/performance-strategy", "PERFORMANCE_SPEC_KEYS"),
    "ai": (SKILLS / "architect-practices/ai-strategy", "AI_SPEC_KEYS"),
}
VOCAB_HOMES = {
    "AI_UNIT_KINDS": "ai", "AI_CAPABILITY_TOKENS": "ai", "AI_MEASUREMENT_KINDS": "ai",
    "AI_MEMORY_TECHNIQUES": "ai", "PERFORMANCE_UNIT_KINDS": "performance",
    "PERFORMANCE_MEASUREMENT_KINDS": "performance", "SECURITY_UNIT_KINDS": "security",
}
# profile keys the engine reads through stack_profile.* (dotted path)
ENGINE_PROFILE_KEYS = (
    "config_file_tails", "config_trigger_pattern", "handler.surface_pattern", "handler.marker_hint",
    "packaged_schema.cwd_relative_location_pattern", "packaged_schema.packaged_location_hint",
    "packaged_schema.packaged_location_prefix", "packaged_schema.runner_vocabulary_pattern",
    "packaged_schema.script_name_pattern", "publisher_forms", "request_array_types",
    "request_stream_types", "reserved_name_segments", "self_registration_pattern",
    "signal_forms", "substrate_pattern", "type_name_pattern",
)
BUDGET_EXEMPT = ("agent-planner-architect", "agent-strategy-architect")


def _profile_present(profile, dotted):
    return bool(stack_profile.section(profile, *dotted.split(".")))


def _roles():
    return sorted(p.name[:-3] for p in (_REPO / ".opencode" / "agents").glob("*.md"))


def test_drift_pins(engine_world):
    chk = engine_world.check
    texts = {}
    for name, (home, keys_attr) in SPEC_SCHEMAS.items():
        schema = json.loads((home / "references" / f"{name}-spec.schema.json").read_text(encoding="utf-8"))
        chk(f"D1 {name}-spec.schema.json top-level keys == ddd.{keys_attr}",
            tuple(schema) == tuple(getattr(ddd, keys_attr)), str(list(schema)))
        texts[name] = (json.dumps(schema), (home / "SKILL.md").read_text(encoding="utf-8"))

    mapping = {p: (_REPO / rel).read_text(encoding="utf-8") if (_REPO / rel).is_file() else ""
               for p, rel in ddd.PHASE2_TABLES.items()}
    missing = []
    for attr, home in VOCAB_HOMES.items():
        schema_txt, skill_txt = texts[home]
        for value in getattr(ddd, attr):
            if value not in schema_txt and value not in skill_txt:
                missing.append(f"{attr}:{value}")
    chk("D2 every closed-vocabulary value appears in its spec schema or SKILL.md",
        not missing, str(missing)[:300])

    bad = []
    for label, fn, prefix in (("performance", ddd._performance_capability_tokens, "performance-spec-"),
                              ("security", ddd._security_capability_tokens, "security-spec-")):
        tokens = sorted(fn())
        if not tokens:
            bad.append(f"{label}: no tokens parsed")
        bad += [f"{label}:{t}" for t in tokens if t not in mapping[prefix]]
    chk("D3 capability tokens parse (>=1) and each has a PHASE2_TABLES row", not bad, str(bad)[:300])

    gh, oc = {}, {}
    mismatch = []
    for role in _roles():
        f_oc, _ = _fields(_REPO / ".opencode" / "agents" / f"{role}.md")
        f_gh, _ = _fields(_REPO / ".github" / "agents" / f"{role}.agent.md")
        if f_oc.get("description") != f_gh.get("description"):
            mismatch.append(role)
        edit = (f_oc.get("permission") or {}).get("edit")
        oc[role] = bool(edit == "allow" or (isinstance(edit, dict) and "allow" in edit.values()))
        gh[role] = bool({"edit", "write"} & set(f_gh.get("tools") or []))
    over = sorted(r for r in gh if gh[r] and not oc[r] and r not in GAPS["gh_tool_overgrant"])
    under = sorted(r for r in oc if oc[r] and not gh[r])
    chk("D4 13 role pairs share one description", len(_roles()) == 13 and not mismatch, str(mismatch))
    chk("D4 .opencode edit roles match .github edit/write tools (minus known overgrant)",
        not over and not under, f"over={over} under={under}")

    drift = []
    for role in _roles():
        body = (_REPO / ".opencode" / "agents" / f"{role}.md").read_text(encoding="utf-8")
        m = re.search(r"Budget\s*(?:<=|≤)\s*(\d+)", body)
        if m and role not in BUDGET_EXEMPT and settings.call_budget(role) != int(m.group(1)):
            drift.append(f"{role}: prose {m.group(1)} vs {settings.call_budget(role)}")
    chk("D5 profile 'Budget <=N' matches settings.call_budget", not drift, str(drift))

    profiles = stack_profile._profiles()
    unlisted, stale = [], []
    for name, prof in profiles.items():
        listed = GAPS["profile_absent"].get(name, []) + stack_profile.words(prof, "declared_absent")
        for key in ENGINE_PROFILE_KEYS:
            if not _profile_present(prof, key) and key not in listed:
                unlisted.append(f"{name}.{key}")
        stale += [f"{name}.{k}" for k in listed if _profile_present(prof, k)]
    chk("D6 every engine-read profile key is present or allowlisted", not unlisted, str(unlisted))

    optional = sorted({k for row in assembly.STACKS.values() for k in row})
    a_unlisted, a_stale = [], []
    for stack, row in assembly.STACKS.items():
        listed = GAPS["assembly_absent"].get(stack, [])
        a_unlisted += [f"{stack}.{k}" for k in optional if k not in row and k not in listed]
        a_stale += [f"{stack}.{k}" for k in listed if k in row]
    chk("D7 every assembly.STACKS optional key is present or allowlisted", not a_unlisted, str(a_unlisted))

    refused = []
    for name, prof in profiles.items():
        for tail in stack_profile.words(prof, "config_file_tails"):
            task = {"id": "x", "stage": settings.TDD_STAGE, "path": f"src/{tail}"}
            if _writable_refused(task) and tail not in GAPS["channel_refused_tails"]:
                refused.append(f"{name}:{tail}")
    chk("D8 every config_file_tails entry passes the writable-channel gate or is allowlisted",
        not refused, str(refused))

    all_tails = {t for prof in profiles.values() for t in stack_profile.words(prof, "config_file_tails")}
    c_stale = [t for t in GAPS["channel_refused_tails"]
               if t not in all_tails or not _writable_refused({"id": "x", "stage": settings.TDD_STAGE,
                                                               "path": f"src/{t}"})]
    g_stale = [r for r in GAPS["gh_tool_overgrant"] if not (gh.get(r) and not oc.get(r))]
    chk("D9 ratchet: no known_gaps.json entry is already resolved",
        not (stale or a_stale or c_stale or g_stale),
        f"profile={stale} assembly={a_stale} channel={c_stale} gh={g_stale}")


def _writable_refused(task):
    from task_creation.plan_laws import _structural
    return bool(_structural._writable_channel_errors([task]))


def _renderer():
    import importlib.util
    spec = importlib.util.spec_from_file_location("render_carriers",
                                                  _REPO / "tools" / "render_carriers.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _legacy_tokens(skill):
    """The retired prose scrapers, kept ONLY here as the parity oracle until M5."""
    base = SKILLS / "architect-practices" / f"{skill}-strategy"
    text = (base / "SKILL.md").read_text(encoding="utf-8")
    tokens = set()
    if skill == "performance":
        match = re.search(r"A budget bounds one thing:(.*?)Each names its token", text, re.S)
        for group in re.findall(r"\(([^)]*)\)", match.group(1)):
            tokens.update(p.strip() for p in group.split(",") if p.strip())
    elif skill == "security":
        span = text[text.find("Capability tokens: lowercase kebab"):]
        span = span[:span.find("\n#")] if "\n#" in span else span
        for line in span.splitlines():
            if line.startswith("|"):
                tokens.update(g for g in re.findall(r"`([^`]+)`", line)
                              if ddd.SECURITY_CAPABILITY_RE.match(g))
    else:
        for line in text.splitlines():
            row = re.match(r"\| `([a-z-]+)` \|", line)
            if row:
                tokens.add(row.group(1))
    return tokens


def test_vocab_single_source_pins(engine_world):
    import ast
    import subprocess
    import sys
    import vocab_loader

    chk = engine_world.check
    render = _renderer()

    done = subprocess.run([sys.executable, str(_REPO / "tools" / "render_carriers.py"), "--check"],
                          capture_output=True, text=True)
    chk("D10 tools/render_carriers.py --check exits 0 (every carrier == vocab.json)",
        done.returncode == 0, (done.stdout + done.stderr)[-300:])

    parity = {}
    for skill in ("security", "performance", "ai"):
        legacy = _legacy_tokens(skill)
        parity[skill] = sorted(legacy ^ set(vocab_loader.get(skill, "capability_tokens")))
    chk("D11 vocab.json capability_tokens == the legacy prose-scraper output, per skill",
        not any(parity.values()), str(parity))

    tree = ast.parse((_REPO / "witness" / "ddd" / "_vocab.py").read_text(encoding="utf-8"))
    guarded = set(VOCAB_HOMES) | {"AI_STATEFULNESS", "SECURITY_LAYER_WORDS", "SECURITY_SPEC_KEYS",
                                  "PERFORMANCE_SPEC_KEYS", "AI_SPEC_KEYS", "PHASE2_TABLES"}
    plumbing = {"security", "performance", "ai", "unit_kinds", "measurement_kinds",
                "capability_tokens", "statefulness", "memory_techniques", "layer_words",
                "spec_keys", "mapping_table"}
    hardcoded, seen = [], set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id in guarded:
            seen.add(node.targets[0].id)
            literal = [n.value for n in ast.walk(node.value)
                       if isinstance(n, ast.Constant) and isinstance(n.value, str)
                       and n.value not in plumbing and not n.value.endswith("-spec-")]
            if literal or any(isinstance(n, (ast.Tuple, ast.List, ast.Set))
                              for n in ast.walk(node.value)):
                hardcoded.append(node.targets[0].id)
    chk("D12 ddd/_vocab.py holds zero hardcoded vocabulary literals (all loaded from vocab.json)",
        not hardcoded and seen == guarded, f"hardcoded={hardcoded} missing={sorted(guarded - seen)}")

    real = render.load_vocab

    def trimmed(skill):
        data = json.loads(json.dumps(real(skill)))
        data["capability_tokens"] = data["capability_tokens"][1:]
        data["unit_kinds"] = data["unit_kinds"][1:]
        return data

    render.load_vocab = trimmed
    try:
        schema_text = render.schema_path("ai").read_text(encoding="utf-8")
        skill_text = (SKILLS / "architect-practices/ai-strategy/SKILL.md").read_text(encoding="utf-8")
        agent_text = (_REPO / ".opencode/agents/agent-ai-architect.md").read_text(encoding="utf-8")
        schema_drift = render.render_schema("ai", schema_text) != schema_text
        agent_drift = render.render_markdown(agent_text) != agent_text
        skill_drift = render.render_markdown(skill_text) != skill_text
    finally:
        render.load_vocab = real
    legacy_ai = _legacy_tokens("ai")
    chk("D13 deleting a token from vocab.json fails the carrier check (schema, agent profile, "
        "SKILL) and the legacy parity",
        schema_drift and agent_drift and skill_drift
        and sorted(legacy_ai ^ set(vocab_loader.get("ai", "capability_tokens")[1:])),
        f"schema={schema_drift} agent={agent_drift} skill={skill_drift}")

    loud = []
    for probe in (lambda: vocab_loader.get("ai", "no_such_key"),
                  lambda: vocab_loader.load("no_such_skill")):
        try:
            probe()
            loud.append("silent")
        except (KeyError, FileNotFoundError):
            pass
    sec_text = (SKILLS / "architect-practices/security-strategy/SKILL.md").read_text(encoding="utf-8")
    table_missing = [k for k in ddd.SECURITY_UNIT_KINDS if f"| `{k}` |" not in sec_text]
    chk("D14 vocab_loader fails loud on a missing key/skill and security SKILL.md tables "
        "every SECURITY_UNIT_KINDS value",
        not loud and not table_missing, f"loud={loud} table_missing={table_missing}")
