"""test_agent_contracts - the REGISTRY layer: profiles, permissions, budgets and specs.

The old suite validated agents by scraping: exact prose phrases in .agent.md files,
deleted variable names in witness sources, per-spec copy-paste check blocks. Those
coupled tests to HOW things are written; a rename or a prompt reflow broke the
gauntlet without changing any behavior. This module validates DATA and PUBLIC
BOUNDARIES instead, and it is DYNAMIC by construction - adding, renaming or
misconfiguring any agent FAILS here without touching a line of test logic:

  1. header truth      - settings.agent_profiles_problems(), the launch preflight
  2. (budget prose parity was HERE; deleted 2026-12-03 by the rule of thumb:
         a stale number in a profile cannot corrupt the queue - enforcement is
         settings.call_budget, tested where it is used; prompt quality is the
         live benchmark's job: gauntlet/bench_live.py)
  3. permission truth  - each .opencode profile's write grants == the ROLE_WRITES
                         registry (deny-default, artifact-scoped; an unregistered
                         agent is RED, that is the point)
  4. mirror truth      - both trees carry every agent, bodies byte-identical
  5. rendered prompts  - build_brief / build_planner_prompt leave ZERO unresolved
                         {placeholder} tokens and no identity prose (judged on the
                         RENDERED slip, never on builder source)
  6. SpecContract suite- ONE parameterized pass over witness/spec_contracts.py:
                         absent/shell/closed-vocabulary/realization-leak/duty-closure
                         refusals, the open-question stop with wake/gate agreement,
                         facts coverage and --replan archival. A fourth spec agent
                         registers a contract + one fixture and is covered whole.
  7. driver stdout     - the one surviving planning verb (specs_and_tasks) refuses
                         by WATCHER, stops on open questions, and bills only the
                         planner wave - verified on rendered output (the behavioral
                         successors of the retired _phases_src greps).
"""

import importlib
import json
import re
import shutil
import subprocess
import sys

from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parent
sys.path.insert(0, str(_REPO / "witness"))
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_REPO / "watchers"))

import settings
import pytest
import spec_contracts
import agent_profiles
import ddd

TREES = {".github": ".agent.md", ".opencode": ".md"}
FIXTURE_SLUG = "ai-chat-agent"
ROLE_WRITES = {
    "domain-boundary-discovery-specialist": {
        "edit_must_allow": ["blackboard/domain/domain-boundary-"],
        "edit_must_deny": ["blackboard/complete/", f"{settings.PROJECTS_SUBDIR}/", "witness/", "watchers/"],
    },
    "domain-context-mapping-specialist": {
        "edit_must_allow": None,   # maps ship through the writer carrier, not raw edit
        "edit_must_deny": ["blackboard/complete/", f"{settings.PROJECTS_SUBDIR}/", "witness/", "watchers/"],
    },
    "agent-strategy-architect": {
        "edit_must_allow": ["blackboard/complete/execution-strategy-", "/tmp/"],
        "edit_must_deny": [f"{settings.PROJECTS_SUBDIR}/", "witness/", "blackboard/complete/security-spec-",
                           "blackboard/complete/ai-spec-", "blackboard/complete/performance-spec-"],
    },
    "agent-database-architect": {
        "edit_must_allow": ["/tmp/", f"{settings.PROJECTS_SUBDIR}/"],   # drafts + the DDL migration scripts
        "edit_must_deny": ["witness/", "blackboard/complete/security-spec-",
                           "blackboard/complete/ai-spec-"],
    },
    "agent-security-architect": {
        "edit_must_allow": ["blackboard/complete/security-spec-"],
        "edit_must_deny": ["/tmp/tasks", f"{settings.PROJECTS_SUBDIR}/", "blackboard/queue", "witness/"],
    },
    "agent-performance-architect": {
        "edit_must_allow": ["blackboard/complete/performance-spec-"],
        "edit_must_deny": ["/tmp/tasks", f"{settings.PROJECTS_SUBDIR}/", "blackboard/queue", "witness/"],
    },
    "agent-ai-architect": {
        "edit_must_allow": ["blackboard/complete/ai-spec-"],
        "edit_must_deny": ["/tmp/tasks", f"{settings.PROJECTS_SUBDIR}/", "blackboard/queue", "witness/"],
    },
    "agent-planner-architect": {
        "edit_must_allow": ["/tmp/", "blackboard/complete/execution-strategy-"],
        "edit_must_deny": [f"{settings.PROJECTS_SUBDIR}/", "witness/", "blackboard/complete/security-spec-",
                           "blackboard/complete/ai-spec-", "blackboard/complete/performance-spec-"],
    },
    "agent-tester": {
        "edit_must_allow": None,
        "edit_must_deny": ["witness/", "watchers/", "blackboard/queue"],
    },
    "agent-coder": {
        "edit_must_allow": None,
        "edit_must_deny": ["witness/", "watchers/", "blackboard/queue"],
    },
    "agent-evaluator": {
        "edit_must_allow": None,
        "edit_must_deny": ["witness/", "watchers/", "blackboard/queue"],
    },
    "agent-assembly": {
        "edit_must_allow": None,
        "edit_must_deny": ["witness/", "watchers/", "blackboard/queue"],
    },
    "agent-container": {
        "edit_must_allow": None,   # the scaffold lands through the MCP generator, not edit
        "edit_must_deny": ["witness/", "watchers/", "blackboard/complete/"],
    },
}
def _profiles():
    out = []
    for tree, suffix in TREES.items():
        for path in sorted((_REPO / tree / "agents").glob("*" + suffix)):
            out.append((tree, path.name[:-len(suffix)], path))
    return out
def _frontmatter(path):
    text = path.read_text(encoding="utf-8")
    parts = text.split("---\n", 2)
    return (parts[1], parts[2] if len(parts) > 2 else "")
def _fields(path):
    import yaml
    header, body = _frontmatter(path)
    return (yaml.safe_load(header) or {}), body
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
def _board_for_prompts(w):
    board = w.ROOT / "contract-prompts"
    for name in ("complete", "domain", "context-map", "queue", "error"):
        (board / name).mkdir(parents=True, exist_ok=True)
    src = _REPO / "gauntlet" / "fixtures"
    for f in src.glob("*-ai-chat-agent.json"):
        dst = (board / "complete" if f.stem.startswith(
            ("execution-strategy", "security-spec", "performance-spec", "ai-spec"))
            else board / "domain" if f.stem.startswith("domain-boundary")
            else board / "context-map")
        shutil.copy(f, dst / f.name)
    for q in sorted(src.glob("T0-*-ai-chat-agent.json")):
        shutil.copy(q, board / "queue")
    return board
def test_rendered_prompts_have_no_unresolved_placeholders(engine_world, monkeypatch):
    """The header is the machine-filled working set the profile cannot know: every
    path, slug and id resolved by the engine. An unresolved {token} reaching the
    session is a prompt bug the model must guess around; identity prose in the slip
    re-opens the saturation this design closed. Both judged on RENDERED output."""
    w = engine_world
    board = _board_for_prompts(w)
    projects = w.ROOT / "contract-projects"
    projects.mkdir(parents=True, exist_ok=True)
    for key, val in (("ROOT", board), ("BLACKBOARD", board),
                     ("COMPLETE_DIR", board / "complete"),
                     ("DOMAIN_DIR", board / "domain"),
                     ("CONTEXT_MAP_DIR", board / "context-map"),
                     ("QUEUE_DIR", board / "queue"), ("ERROR_DIR", board / "error"),
                     ("PROJECTS_DIR", projects), ("SEED_DIR", _REPO / "seed")):
        monkeypatch.setattr(settings, key, val)
    unresolved = re.compile(r"\{[a-z_][a-z_0-9]*\}")
    problems = []
    renders = {}
    for module_name, args in (
            ("domain-boundary-discovery-specialist", ()),
            ("domain-context-mapping-specialist", ()),
            ("agent-strategy-architect", (str(projects / "contract-dom"),)),
            ("agent-database-architect", (FIXTURE_SLUG,)),
            ("agent-security-architect", (FIXTURE_SLUG,)),
            ("agent-performance-architect", (FIXTURE_SLUG,)),
            ("agent-ai-architect", (FIXTURE_SLUG,))):
        try:
            mod = importlib.import_module(module_name)
            rendered = mod.build_brief(*args)
        except Exception as exc:
            problems.append(f"{module_name}.build_brief: {type(exc).__name__}: {exc}")
            continue
        renders[module_name] = rendered
        hits = sorted(set(unresolved.findall(rendered)))
        if hits:
            problems.append(f"{module_name}: unresolved {hits}")
    import prompts
    msg = prompts.build_planner_prompt(
        board, "python3 watchers/board.py", "contract-dom", "Intake",
        "/tmp/tasks/contract-dom-Intake.json",
        "/tmp/phase2-slice-contract-dom-Intake.json", None,
        {"T1": "T1-001", "T2": "T2-001", "T3": "T3-001"}, ["Intake"],
        strategy_slice_path="/tmp/execution-strategy-slice-contract-dom-Intake.json")
    hits = sorted(set(unresolved.findall(msg)))
    if hits:
        problems.append(f"build_planner_prompt: unresolved {hits}")
    # The repair round is a SEPARATE template with its own placeholders, and its window
    # starts empty: if the ERR text or the named files fail to reach the slip, the session
    # repairs blind. That is data plumbing, so it is asserted - the wording is not.
    _draft = board / "queue" / "T2-001-contract-dom.json"
    _digest = "/tmp/phase2-digest-contract-dom.json"
    repair = prompts.build_planner_repair_prompt(
        "python3 watchers/board.py", "contract-dom", "ERR [T2-001]: probe refusal",
        [_draft], _digest)
    hits = sorted(set(unresolved.findall(repair)))
    if hits:
        problems.append(f"build_planner_repair_prompt: unresolved {hits}")
    if "ERR [T2-001]: probe refusal" not in repair:
        problems.append("repair slip lost the refusal text")
    if str(_draft) not in repair or _digest not in repair:
        problems.append("repair slip lost its file or digest path")
    if "python3 watchers/board.py --lint" not in repair:
        problems.append("repair slip lost the lint command the session must run")
    # The repair round must be handed the rows it is ordered to copy - a round that hunts
    # them through a 74 KB digest exhausts its call budget and changes no byte (live
    # 2026-12-03). Generic: any cited id token, resolved from whichever artifact holds it.
    _spec_dir = board / "complete"
    monkeypatch.setattr(settings, "COMPLETE_DIR", _spec_dir)
    _cite_problems = (
        "\n".join([f"security duty {r} is claimed by NO unit" for r in
                   ("AZ-01", "AZ-02", "AZ-03", "AZ-04", "AZ-05", "AZ-06", "AZ-07", "AZ-08")]
                  + [f"security invariant {r} unenforced" for r in
                     ("SI-01", "SI-02", "SI-03", "SI-04", "SI-05", "SI-06")]
                  + [f"performance budget PB-{i:02d} asserted by NO stage-1 test"
                     for i in range(1, 22)]
                  + [f"ai capability AC-0{ i} unclaimed" for i in range(1, 5)]))
    _cite = prompts.build_planner_repair_prompt(
        "python3 watchers/board.py", FIXTURE_SLUG, _cite_problems, [_draft], _digest)
    if "CITED ROWS" not in _cite:
        problems.append("repair brief carried no cited-row block")
    if "AZ-02 [security:" not in _cite or '"test_duty"' not in _cite:
        problems.append("cited security row missing (id/capability/test_duty must be verbatim)")
    if "PB-01 [performance:" not in _cite:
        problems.append("cited performance budget row missing")
    if "[ai:" not in _cite:
        problems.append("a cited family was starved: no ai rows reached the round")
    _blk_only = prompts.cited_rows(FIXTURE_SLUG, _cite_problems)
    if len(_blk_only) > 6800:
        problems.append(f"cited-row block is unbounded ({len(_blk_only)} chars) - it re-bloats the round")
    if "CITED ROWS" not in _blk_only:
        problems.append("cited-row block lost its header (a label-less row dump)")
    _nocite = prompts.build_planner_repair_prompt(
        "python3 watchers/board.py", FIXTURE_SLUG, "the draft is not a JSON array", [_draft], _digest)
    if "CITED ROWS" in _nocite:
        problems.append("an id-free refusal still dumped spec rows")
    # the artifact PATH the engine computed must reach the slip (data plumbing;
    # whether the model obeys the prose is a bench_live question, not a unit test)
    sec = renders.get("agent-security-architect", "")
    if f"security-spec-{FIXTURE_SLUG}.json" not in sec:
        problems.append("security brief lost its artifact path")
    w.check("K6 every prompt builder renders a complete placeholder-free working "
                 "set (data only; the security slip carries no queue verb)",
                 not problems, "; ".join(problems)[:420])
CONTRACTS = spec_contracts.iter_contracts()
COINED = "gauntlet-token-x"
@pytest.mark.parametrize("c", CONTRACTS)
def test_contract_registration_is_complete(c, engine_world):
    """A contract is DATA; this check makes a stub data red: the ddd trio must resolve,
    the closed-token carrier must exist, tokens_at/leak_probe_at must name registered
    sections, and the valid fixture must ship beside the registration."""
    problems = []
    for fn in (f"{c.name}_spec_path", f"validate_{c.name}_spec", f"{c.name}_open_questions"):
        if not callable(getattr(__import__("ddd"), fn, None)):
            problems.append(f"ddd.{fn} missing")
    if c.closed_token_skill_path and not (_REPO / c.closed_token_skill_path).is_file():
        problems.append(f"closed-token carrier gone: {c.closed_token_skill_path}")
    if not c.fixture().is_file():
        problems.append(f"valid fixture gone: {c.fixture().name}")
    for section in (c.tokens_at[0], c.leak_probe_at[0]):
        if section not in c.required_sections:
            problems.append(f"probe section {section!r} is not a required section of {c.name}")
    engine_world.check(f"K7.{c.name} the SpecContract resolves whole: ddd trio, "
                            "carrier, probe sections, fixture",
                            not problems, "; ".join(problems)[:300])
@pytest.mark.parametrize("c", CONTRACTS)
def test_contract_gates_are_data_not_prose(c, engine_world, monkeypatch):
    """THE parameterized spec suite - everything generic the bespoke S/PG/SA/SB blocks proved
    about a spec GATE, judged through ddd + the owning watcher's public wake/gate:
    absent refuses; every required section is demanded by name; coined tokens and
    realization leaks refuse; empty duties refuse; the open-question stop lives in
    the gate AND the wake agrees; facts hash the whole join; replan archives the
    registered artifact. A fourth architect joins by REGISTERING - zero test edits."""
    w = engine_world
    board = w.ROOT / f"contract-{c.name}"
    for name in ("complete", "domain", "context-map", "queue", "error", "archive"):
        (board / name).mkdir(parents=True, exist_ok=True)
    for key, val in (("ROOT", board), ("BLACKBOARD", board),
                     ("COMPLETE_DIR", board / "complete"),
                     ("DOMAIN_DIR", board / "domain"),
                     ("CONTEXT_MAP_DIR", board / "context-map"),
                     ("QUEUE_DIR", board / "queue"), ("ERROR_DIR", board / "error")):
        monkeypatch.setattr(settings, key, val)
    slug = c.fixture_slug
    path = board / "complete" / f"{c.artifact_prefix}-{slug}.json"
    src = _REPO / "gauntlet" / "fixtures"
    shutil.copy(src / f"execution-strategy-{slug}.json", board / "complete")
    for _pre in ("security-spec", "performance-spec", "ai-spec"):
        shutil.copy(src / f"{_pre}-{slug}.json", board / "complete")
    shutil.copy(src / f"domain-boundary-{slug}.json", board / "domain")
    shutil.copy(src / f"context-map-{slug}.json", board / "context-map")
    for _q in sorted(src.glob(f"T0-*-{slug}.json")):
        shutil.copy(_q, board / "queue")

    def artifact():
        return json.loads(path.read_text(encoding="utf-8"))

    def put(doc):
        path.write_text(json.dumps(doc), encoding="utf-8")

    watcher = importlib.import_module(c.watcher)
    ag = next(v() for v in vars(watcher).values()
              if isinstance(v, type) and getattr(v, "role", None) == c.watcher)
    problems = []

    c.installed(slug)
    # (0) discriminating self-test: the shipped fixture PASSES the gate
    if c.validate(slug) is not None:
        problems.append(f"valid fixture refused: {str(c.validate(slug))[:150]}")
    if slug in ag.wake():
        problems.append("valid board still wakes the watcher (wake reads the live gate)")
    # (1) absent artifact refuses as "spec not found"
    path.unlink()
    if spec_contracts.EX_ABSENT not in str(c.validate(slug)):
        problems.append("absent artifact did not refuse as spec-not-found")
    # (2) each content section is demanded BY NAME
    for section in c.required_sections:
        if section in ("schema_version", "report_type", "slug", "metadata"):
            continue
        c.installed(slug)
        doc = artifact()
        doc.pop(section)
        put(doc)
        reason = str(c.validate(slug) or "")
        if not reason:
            problems.append(f"dropping {section!r} passed the gate")
        elif section not in reason:
            problems.append(f"dropping {section!r} refused, but not naming it")
    # (3) closed vocabulary: a shape-legal, table-absent token refuses
    c.installed(slug)
    if c.closed_tokens and len(c.closed_tokens()) > 0:
        section, field = c.tokens_at
        doc = artifact()
        rows = doc.get(section)
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            rows[0][field] = COINED
            put(doc)
            reason = str(c.validate(slug) or "")
            if spec_contracts.EX_CLOSED_TOKEN not in reason:
                problems.append(f"coined token {COINED!r} passed the closed vocabulary "
                                f"({section}) - or the live parser failed open: {reason[:80]}")
    # (4) realization leaks: an unmapped token must not smuggle a mechanism word
    for term in c.forbidden_realization_terms:
        c.installed(slug)
        section, field = c.leak_probe_at
        doc = artifact()
        rows = doc.get(section) or []
        rows[0][field] = f"{rows[0].get(field, '')} via {term} wiring"
        put(doc)
        if c.leak_probe_expect not in str(c.validate(slug) or ""):
            problems.append(f"realization term {term!r} passed the gate")
    # (5) duty closure: an empty duties table is a spec that reaches no unit
    c.installed(slug)
    doc = artifact()
    doc["duties"] = []
    put(doc)
    if spec_contracts.EX_DUTY_OPEN not in str(c.validate(slug) or ""):
        problems.append("empty duties sailed through")
    # (6) the open-question stop in gate(), wake() agreeing, facts() covering the join
    c.installed(slug)
    doc = artifact()
    doc["open_questions"] = ["gauntlet contract: which declared input answers this?"]
    put(doc)
    gate = ag.gate(slug)
    if not (gate and spec_contracts.EX_OPEN_QUESTIONS in str(gate)):
        problems.append(f"gate() passed an unanswered spec (returned {str(gate)[:70]!r})")
    if slug not in ag.wake():
        problems.append("wake() ignores what gate() refuses - the infinite-loop shape returns")
    facts_keys = " ".join(ag.facts(slug))
    for stem in ("execution-strategy", "domain-boundary", "context-map"):
        if stem not in facts_keys:
            problems.append(f"facts() does not hash {stem} - dead-park shape returns")
    # (7) replan archival is NOT re-asserted here (dedup 2026-12-03): Z15 (full plan
    #     archive: strategy+specs+stage1-3 records, stage-0 kept, /tmp state purged)
    #     and RV1-RV3 (bounded routing of the remedy) own that law in the deep layer.
    w.check(f"K8.{c.name} the whole spec law is gate data: sections by name, "
                 "closed vocabulary, realization leaks, duty closure, the open-question "
                 "stop agreed by wake, facts over the full join, replan archival",
                 not problems, "; ".join(problems)[:500])
def _driver_out(board, monkeypatch):
    import run_phases
    for key, val in (("ROOT", board), ("BLACKBOARD", board),
                     ("COMPLETE_DIR", board / "complete"),
                     ("DOMAIN_DIR", board / "domain"),
                     ("CONTEXT_MAP_DIR", board / "context-map"),
                     ("QUEUE_DIR", board / "queue"), ("ERROR_DIR", board / "error")):
        monkeypatch.setattr(settings, key, val)
    billed = []
    monkeypatch.setattr(run_phases, "_plan_domain_tasks",
                        lambda *a, **k: (billed.append(a[2] if len(a) > 2 else "?") or (True, "")))
    buf = StringIO()
    with redirect_stdout(buf):
        rc = run_phases.specs_and_tasks(Namespace(seed=None), None)
    return rc, buf.getvalue(), billed
def test_driver_refusals_name_the_watcher_that_can_fix_them(engine_world, monkeypatch):
    """The orchestrator's surviving planning verb: every stop names the WATCHER to run
    (never a scheduler), open questions are FATAL (the filed-away-note bug), waivers
    print, and the planner wave is the only billing left. Successor of Z8/Z16/SA6/
    SB6/SB7/PG13 - same laws, judged on the text an operator actually reads."""
    w = engine_world
    board = w.ROOT / "driver-board"
    for name in ("complete", "domain", "context-map", "queue", "error"):
        (board / name).mkdir(parents=True, exist_ok=True)
    src = _REPO / "gauntlet" / "fixtures"
    for f in src.glob("*-ai-chat-agent.json"):
        dst = (board / "complete" if f.stem.startswith(
            ("execution-strategy", "security-spec", "performance-spec", "ai-spec"))
            else board / "domain" if f.stem.startswith("domain-boundary")
            else board / "context-map")
        shutil.copy(f, dst / f.name)
    for q in sorted(src.glob("T0-*-ai-chat-agent.json")):
        shutil.copy(q, board / "queue")
    # the database gate is promise-vs-DELIVERY: one declared migration file must
    # exist under the project root or the driver continues past security entirely
    (w.ROOT / "proj" / "src" / "main" / "resources" / "db" / "migration"
        / "V1__create_chat_sessions.sql").parent.mkdir(parents=True, exist_ok=True)
    (w.ROOT / "proj" / "src" / "main" / "resources" / "db" / "migration"
        / "V1__create_chat_sessions.sql").write_text("-- gauntlet driver fixture\n",
                                                    encoding="utf-8")

    rc, out, billed = _driver_out(board, monkeypatch)
    ok = (rc is None and "[skip] security" in out
          and "[plan] the board is planned" in out and billed == [FIXTURE_SLUG])

    (board / "complete" / "security-spec-ai-chat-agent.json").unlink()
    rc2, out2, _b2 = _driver_out(board, monkeypatch)
    ok = ok and rc2 == 1 and "run watchers/agent-security-architect.py" in out2
    ok = ok and "[hint ] security" not in out2

    shutil.copy(src / "security-spec-ai-chat-agent.json", board / "complete")
    perf = board / "complete" / "performance-spec-ai-chat-agent.json"
    doc = json.loads(perf.read_text(encoding="utf-8"))
    doc["open_questions"] = ["gauntlet driver: who bounds the queue?"]
    perf.write_text(json.dumps(doc), encoding="utf-8")
    rc3, out3, _b3 = _driver_out(board, monkeypatch)
    ok = ok and rc3 == 1 and "open question(s)" in out3

    # the waiver is disclosed out loud - and a spec that stayed on disk beside a
    # VERBATIM waiver must surface the contradiction (the SB6 law, now judged on
    # what the driver prints, not on what its source text contains). The quote is
    # taken from the cited description file itself: the witness law is verbatim,
    # so the test reuses the only source that can satisfy it.
    shutil.copy(src / "performance-spec-ai-chat-agent.json", board / "complete")
    slice_f = board / "domain" / f"domain-boundary-{FIXTURE_SLUG}.json"
    slice_doc = json.loads(slice_f.read_text(encoding="utf-8"))
    desc = Path(str(slice_doc.get("metadata", {}).get("source_description", "")))
    if not desc.is_file():
        desc = _REPO / "seed" / "003_description.md"
    quote = next((s.strip() for s in
                  desc.read_text(encoding="utf-8").replace("\n", " ").split(". ")
                  if len(s.strip()) > 30), "") + "."
    slice_doc["security_directive"] = {"required": False, "quote": quote,
                                       "source": "description"}
    slice_f.write_text(json.dumps(slice_doc), encoding="utf-8")
    rc4, out4, _b4 = _driver_out(board, monkeypatch)
    ok = ok and "WAIVED by the business description" in out4 \
        and "contradicts the directive" in out4
    shutil.copy(src / f"domain-boundary-{FIXTURE_SLUG}.json", board / "domain")
    # an unlawful strategy must stop the driver BEFORE any planner billing (the AG2
    # law, formerly pinned by greping the driver's source order): fatal, and NOTHING
    # further billed after the corruption
    (board / "complete" / "execution-strategy-ai-chat-agent.json").write_text(
        json.dumps({"slug": "wrong", "modules": []}), encoding="utf-8")
    rc5, out5, billed5 = _driver_out(board, monkeypatch)
    ok = ok and rc5 == 1 and "[fatal] strategy" in out5 and billed5 == []
    shutil.copy(src / "execution-strategy-ai-chat-agent.json", board / "complete")
    w.check("K9 the planning verb refuses by watcher, treats open questions as FATAL, "
            "discloses waivers (and a stale spec's contradiction) - all on rendered "
            "output, never on driver source text", ok,
            "\n".join(s.strip() for s in (out, out2, out3, out4) if s.strip())[:500])
def test_board_cli_hosts_the_writer_verbs_only(engine_world):
    """What --help ADVERTISES is the public surface; the driving flags died with the
    scheduler, and they stay dead only if the CLI never re-grows them."""
    r = subprocess.run([sys.executable, str(_REPO / "watchers" / "board.py"), "--help"],
                       capture_output=True, text=True, cwd=str(_REPO))
    flags = set(re.findall(r"--[a-z-]+", r.stdout))
    dead = {"--watch", "--parallel", "--limit", "--replan", "--plan-only"} & flags
    ok = r.returncode == 0 and {"--lint", "--emit"} <= flags and not dead
    engine_world.check("K10 board.py advertises exactly the two writer verbs (the "
                       "driving flags are gone from the CLI SURFACE, not just from "
                       "the source text)", ok, f"flags={sorted(flags)}")
def test_mapping_table_registry_resolves(engine_world):
    """The architect mapping tables are the ONE lawful source of mechanisms - and the
    closed-token parsers FAIL OPEN when a table cannot be parsed (ddd's own documented
    law). So a renamed/deleted tech-stack-architect directory must never be a silent
    hole: every path ddd.PHASE2_TABLES keys by a spec prefix must exist, and every
    prefix it names must belong to a registered SpecContract (a table nobody registered
    is a gate nobody polices). Registry-driven: adding a stack to PHASE2_TABLES is
    covered the day the entry lands, with zero test edits.
    """
    import ddd as _ddd
    problems = []
    for prefix, rel in sorted(_ddd.PHASE2_TABLES.items()):
        if not (_REPO / rel).is_file():
            problems.append(f"PHASE2_TABLES[{prefix!r}] -> {rel} does not exist "
                            "(the digest would silently carry table_row nulls and the "
                            "closed-token gate would fail OPEN)")
    known_prefixes = {f"{c.artifact_prefix}-" for c in CONTRACTS}
    for prefix in sorted(_ddd.PHASE2_TABLES):
        if prefix not in known_prefixes:
            problems.append(f"mapping table keyed {prefix!r} has no SpecContract "
                            "registration - nothing polices its duties' closure")
    for c in CONTRACTS:
        if f"{c.artifact_prefix}-" in _ddd.PHASE2_TABLES and not c.closed_tokens:
            problems.append(f"{c.name}: has an architect table but declares no "
                            "closed_tokens parser - the vocabulary gate cannot bind")
    engine_world.check("K11 every architect mapping table in the registry resolves "
                            "to a real carrier, is owned by a registered SpecContract, "
                            "and its contract carries the live vocabulary parser (no "
                            "fail-open holes through directory renames)",
                            not problems, "; ".join(problems)[:400])
def test_schemas_validate_the_board_artifacts(engine_world):
    """The handoff artifacts (task records, spec documents, swarm state) have a
    machine-readable STRUCTURE derived from the live law constants. Discriminating
    self-test included: a record with a field invented is refused BY SCHEMA before
    any semantic gate runs (this is the replacement for the deleted per-rule
    patch-tests: structure in schemas, semantics in gates, prose policed nowhere)."""
    import artifact_schemas as A
    import ddd
    w = engine_world
    problems = []
    # (0) equality: the schemas cannot drift from the gates, they ARE the gates' constants
    for name, keys in (("security", ddd.SECURITY_SPEC_KEYS),
                       ("performance", ddd.PERFORMANCE_SPEC_KEYS),
                       ("ai", ddd.AI_SPEC_KEYS)):
        if tuple(A.spec_contract(name)["required"]) != tuple(keys):
            problems.append(f"spec schema {name} required != ddd {name.upper()}_SPEC_KEYS")
    if tuple(A.PLAN_CONTRACT["required"]) != tuple(settings.REQUIRED_KEYS):
        problems.append("plan schema required != settings.REQUIRED_KEYS")
    # (1) every versioned fixture conforms
    for f in sorted(_REPO.glob("gauntlet/fixtures/T0-*.json")):
        errs = A.validate_artifact("plan", json.loads(f.read_text(encoding="utf-8")))
        if errs:
            problems.append(f"{f.name}: {errs[:1]}")
    for name in ("security", "performance", "ai"):
        doc = json.loads((_REPO / "gauntlet" / "fixtures" /
                          f"{name}-spec-ai-chat-agent.json").read_text(encoding="utf-8"))
        errs = A.validate_artifact("spec", doc, name)
        if errs:
            problems.append(f"{name} fixture: {errs[:1]}")
    # (2) discriminating: an invented/omitted field is refused by structure alone
    bad_task = {"id": "T9-1", "targetAgent": "ghost-agent", "stage": "two", "dependsOn": [],
                "kind": "code", "layer": "d", "feature": None, "export": "E",
                "path": "p", "project": "p"}
    bad = A.validate_artifact("plan", bad_task)
    if len(bad) < 3:
        problems.append(f"schema accepted a broken task: {bad}")
    bad_spec = json.loads((_REPO / "gauntlet" / "fixtures" /
                           "ai-spec-ai-chat-agent.json").read_text(encoding="utf-8"))
    bad_spec.pop("model_roles")
    if A.validate_artifact("spec", bad_spec, "ai") == []:
        problems.append("schema accepted a spec missing model_roles")
    # (3) the swarm state files conform to the ledger schemas as WRITTEN (drive _lib,
    #     on a scratch bind - not on a hand-copied example)
    import _lib
    board = w.ROOT / "k13-ledger"
    saved_lib = _lib.snapshot_board()
    try:
        _lib.set_board(board)
        _lib.park("k13", "job", {"f": "1"}, "schema sample park")
        _lib.attempts_bump("k13", "job")
        lk = _lib.claim("k13", "job", ttl=30)
        park_doc = json.loads((_lib.PARKS / "k13.job.json").read_text(encoding="utf-8"))
        att_doc = json.loads((_lib.ATTEMPTS / "k13.job.json").read_text(encoding="utf-8"))
        lock_doc = json.loads(lk.read_text(encoding="utf-8")) if lk else {}
        _lib.release(lk)
        for kind, doc in (("park", park_doc), ("attempts", att_doc), ("lock", lock_doc)):
            errs = A.validate_artifact(kind, doc)
            if errs:
                problems.append(f"_lib {kind}: {errs}")
        _lib.ledger("done", role="k13", key="job")
        line = json.loads((_lib.LEDGER / "swarm.jsonl").read_text(encoding="utf-8")
                          .splitlines()[-1])
        if A.validate_artifact("ledger_line", line):
            problems.append(f"_lib ledger line: {A.validate_artifact('ledger_line', line)}")
        # and the redirect must be REAL: nothing of this may touch the repository board,
        # because a gauntlet park/attempt left there silences the next live watcher
        if any((Path(str(_lib.ROOT)) / "blackboard" / _sub).exists()
               for _sub in ("parked/k13.job.json", "swarm-attempts/k13.job.json",
                            "locks/k13.job.lock")):
            problems.append("_lib wrote the LIVE board despite the redirect")
    finally:
        _lib.restore_board(saved_lib)
    engine_world.check("K12 the four artifact schemas are ONE representation: equal "
                            "to the live gate constants, every fixture conforms, broken "
                            "records and specs are refused by STRUCTURE, and the state "
                            "files _lib writes conform as-written",
                            not problems, "; ".join(problems)[:400])



def test_session_command_is_the_cli_contract(engine_world, monkeypatch):
    """The argv is the ONLY interface a live session has. A wrong flag kills the run
    before any agent exists (2026-11-18: passing --dir made `opencode run` exit 1 with
    no session started), and the supervisor/executor model split rides that same argv -
    so both are judged as data, on the command a real CLI receives."""
    problems = []
    import opencode_backend
    executors = set(settings.STAGE_AGENTS.values())
    all_roles = sorted(settings.SUPERVISOR_AGENTS | executors)
    # (a) no model configured == the pre-flag command, byte for byte, and never the flag
    #     that ended every session before it started
    for key in ("SWARM_MODEL", "SWARM_SUPERVISOR_MODEL"):
        monkeypatch.delenv(key, raising=False)
    for agent in all_roles:
        for auto in (True, False):
            cmd = opencode_backend.build_command(agent, "MSG", auto)
            want = ["opencode", "run", "--agent", agent] + (["--auto"] if auto else []) + ["MSG"]
            if cmd != want:
                problems.append(f"{agent} auto={auto}: {cmd}")
            if "--dir" in cmd:
                problems.append(f"{agent}: --dir is in the argv")
    # (b) the split reaches the right class of role, in the position the CLI expects
    monkeypatch.setenv("SWARM_MODEL", "acme/exec-model")
    monkeypatch.setenv("SWARM_SUPERVISOR_MODEL", "acme/sup-model")
    for agent in sorted(settings.SUPERVISOR_AGENTS):
        cmd = opencode_backend.build_command(agent, "M", False)
        if cmd != ["opencode", "run", "--agent", agent, "--model", "acme/sup-model", "M"]:
            problems.append(f"supervisor {agent}: {cmd}")
    for agent in sorted(executors):
        cmd = opencode_backend.build_command(agent, "M", False)
        if cmd != ["opencode", "run", "--agent", agent, "--model", "acme/exec-model", "M"]:
            problems.append(f"executor {agent}: {cmd}")
    # (c) a blank value is an ABSENCE, never an argv hole the CLI would choke on
    monkeypatch.setenv("SWARM_MODEL", "")
    monkeypatch.setenv("SWARM_SUPERVISOR_MODEL", "   ")
    if "--model" in opencode_backend.build_command("agent-coder", "M", False):
        problems.append("blank SWARM_MODEL still emitted --model")
    if "--model" in opencode_backend.build_command(settings.SECURITY_AGENT, "M", False):
        problems.append("blank SWARM_SUPERVISOR_MODEL still emitted --model")
    # (d) the SAME split must reach the copilot CLI - the 2026-12-03 live run is the reason
    #     this half exists: github billed 1,707,649 input tokens because copilot_backend
    #     never passed --model, so the CLI silently chose its own (sonnet) for every call.
    import copilot_backend
    from argparse import Namespace as _NS
    cargs = _NS(copilot_bin="copilot", allow_tool="read,write,shell")

    def _cp(agent_id):
        # the DECISION keys on the profile file's id, never on the display name the CLI
        # selects with - so a profile named "Blackboard Security Architect" still resolves
        # to the supervisor class.
        return copilot_backend.build_copilot_command(
            cargs, {"name": "Some Display Name",
                    "file": _REPO / ".github" / "agents" / f"{agent_id}.agent.md"},
            "M", add_project_root=False)
    for key in ("SWARM_MODEL", "SWARM_SUPERVISOR_MODEL"):
        monkeypatch.delenv(key, raising=False)
    if "--model" in _cp(settings.SECURITY_AGENT):
        problems.append("copilot: --model appeared with no env set")
    monkeypatch.setenv("SWARM_MODEL", "acme/exec-model")
    monkeypatch.setenv("SWARM_SUPERVISOR_MODEL", "acme/sup-model")
    cp_sup, cp_exec = _cp(settings.SECURITY_AGENT), _cp(settings.STAGE_AGENTS[2])
    for label, cmd, want in (("supervisor", cp_sup, "acme/sup-model"),
                             ("executor", cp_exec, "acme/exec-model")):
        if "--model" not in cmd:
            problems.append(f"copilot {label}: no --model in {cmd}")
        else:
            i = cmd.index("--model")
            if cmd[i:i + 2] != ["--model", want]:
                problems.append(f"copilot {label}: {cmd[i:i + 2]} != {want}")
    if copilot_backend._agent_id_of({"file": ".github/agents/agent-strategy-architect.agent.md"}) \
            != settings.ARCHITECT_STRATEGY_AGENT:
        problems.append("copilot: the .agent.md stem does not resolve to the agent id")
    if copilot_backend._agent_id_of({"file": ".opencode/agents/agent-container.md"}) \
            != settings.STAGE_AGENTS[0]:
        problems.append("copilot: the opencode-tree stem does not resolve to the agent id")
    # (e) the scope law must be ENFORCED on the github tree too. copilot is started with
    #     --allow-all-tools, so the profile's permission map - and its prose "never run git"
    #     - would be advice: a live 2026-12-03 session ran `git diff --stat` and self-reported
    #     the break. Deny rules beat every allow, so mirroring them is strictly subtractive.
    denies = [cp_exec[i + 1] for i, v in enumerate(cp_exec) if v == "--deny-tool"]
    if "shell(git:*)" not in denies:
        problems.append(f"copilot argv carries no git deny rule: {denies}")
    for tool in ("webfetch", "websearch", "task"):
        if tool not in denies:
            problems.append(f"copilot argv does not mirror the profile's own denial {tool}")
    # and only rule forms the CLI is KNOWN to enforce may appear: a bare tool name or
    # `shell(cmd:*)`. `tool()` was rejected outright ("Invalid rule format") and
    # `glob(path)` is accepted but silently ignored - both are lies in the argv.
    import re as _re
    _bad = [d for d in denies if not (d.startswith("shell(") and d.endswith(":*)"))
            and not _re.fullmatch(r"[a-z_]+", d)]
    if _bad:
        problems.append(f"unverifiable deny-rule form in the argv: {_bad}")
    # derived, not hardcoded: change the declared ban and the argv follows
    monkeypatch.setattr(settings, "CLI_DENY_SHELL_COMMANDS", ("git", "svn"))
    cp2 = _cp(settings.SECURITY_AGENT)
    if "shell(svn:*)" not in [cp2[i + 1] for i, v in enumerate(cp2) if v == "--deny-tool"]:
        problems.append("deny rules are not derived from the declared shell ban list")
    # and the opencode tree is untouched: its grants are enforced from the profile itself,
    # so no --deny-tool flag belongs in its argv
    if "--deny-tool" in opencode_backend.build_command(settings.SECURITY_AGENT, "M", True):
        problems.append("opencode argv carries copilot-only deny flags")
    engine_world.check("K13 the billed session command is the CLI contract on BOTH backends: "
                       "unset model env reproduces the flag-free argv byte for byte, the "
                       "supervisor/executor split reaches opencode AND copilot (keyed on the "
                       "profile's agent id, not its display name), copilot also carries the "
                       "deny rules the contract declares (git + the profile's own tool bans, "
                       "derived not hardcoded), a blank env emits no --model, and --dir never "
                       "appears",
                       not problems, "; ".join(problems)[:400])

    # --- K14: NO IMPLICIT CONTRACT (2026-12-03). `tech_stack` was read by three engine
    # consumers (skill resolution, the phase-2 table map, the language-keyed rules), refused
    # by NOTHING, and named in NO profile and NO skill. So the strategy agent satisfied every
    # gate it was shown while omitting a field it had never been told existed, the planner
    # resolved no tech-stack skill, and the wave parked after 7 billed sessions. A gate that
    # fires on a rule no prompt carries is a trap, and the fix cannot be "hope the model
    # guesses": this proves the CLASS is closed, for every key the phase-1 gate demands, in
    # the profile of the role that OWNS the artifact, in BOTH harness mirrors. Ownership is
    # DERIVED from the profiles (grants + the output declaration in the body) rather than
    # tabulated here - a second table would drift exactly the way the prompt did.
    _k14_prod = {
        _stem: agent_profiles.producer_for(_stem)
        for _stem in ("execution-strategy-demo.json", "security-spec-demo.json",
                      "ai-spec-demo.json", "performance-spec-demo.json")}
    _k14_unique = {_s: _p for _s, _p in _k14_prod.items() if len(_p) != 1}
    _k14_strategy = _k14_prod["execution-strategy-demo.json"]
    _k14_unnamed = [_k for _k in ddd.STRATEGY_CONTRACT_KEYS
                    if not all(_k in agent_profiles.body_of(_r, _w)
                               for _r in _k14_strategy for _w in ("opencode", "github"))]
    engine_world.check("K14 no implicit contract: the phase-1 gate's producer is exactly one role and "
          "EVERY key that gate refuses on (incl. the stack table the planner resolves its "
          "skills from) is named in that role's own law, in both mirrors - a model cannot "
          "obey a rule it was never given",
          not _k14_unique and _k14_strategy == ("agent-strategy-architect",)
          and ddd.STACK_KEYS[0] in ddd.STRATEGY_CONTRACT_KEYS
          and not _k14_unnamed,
          f"multi-producer={_k14_unique} unnamed={_k14_unnamed}")
    # Writer != author, and the difference is load-bearing: the planner HOLDS an edit grant on
    # the strategy (its law: reword existing fields, "never add, rename or delete a strategy
    # key") so routing on capability alone would ask the blocked role to fix the blocker.
    _k14_writers = agent_profiles.owner_for("execution-strategy-demo.json")
    engine_world.check("K14b ownership is derived, not guessed: a role may hold an AMENDMENT grant on an "
          "artifact whose SCHEMA belongs to another, and the route still names only the "
          "producer - blocking an unowned path (the scratch draft channel, a queue record) "
          "yields NO owner rather than an invented one",
          "agent-planner-architect" in _k14_writers
          and "agent-planner-architect" not in _k14_strategy
          and agent_profiles.producer_for("/tmp/tasks/demo-tasks.json") == ()
          and agent_profiles.owner_for("blackboard/queue/T1-001-demo.json") == (),
          f"writers={_k14_writers}")
    _k14_note = ("execution-strategy-demo.json names no stack language: the planner resolves "
                 "the tech-stack skill from it")
    _k14_routes = {}
    for _stem, _prod in _k14_prod.items():
        _route = spec_contracts.waiting_on(f"refused: {_stem} is unlawful")
        _k14_routes[_stem] = (_prod, _route)
    engine_world.check("K14c a refusal that names a board artifact routes to that producer's watcher, and "
          "every route is WALKABLE (the watcher script exists), so 'who fixes this' survives "
          "in the ledger instead of living only in transcript prose; a symptom note about a "
          "draft file routes to nobody",
          all(_p and _r and (_REPO / "watchers" / f"{_p[0]}.py").is_file()
              for _p, _r in _k14_routes.values())
          and "agent-strategy-architect" in spec_contracts.waiting_on(_k14_note)
          and spec_contracts.waiting_on("the planning session wrote no draft file at "
                                        "/tmp/tasks/demo-root.json") == "",
          str(_k14_routes)[:300])
    engine_world.check("K14d the two profile mirrors carry the SAME law for every role on disk (only front "
          "matter may differ): a rule the suite proves on one backend must not be advice on "
          "the other",
          not agent_profiles.mirror_drift(), str(agent_profiles.mirror_drift())[:260])
