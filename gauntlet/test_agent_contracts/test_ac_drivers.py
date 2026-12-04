"""test_agent_contracts/test_ac_drivers.py: sections test_driver_refusals_name_the_watcher_that_can_fix_them, test_board_cli_hosts_the_writer_verbs_only, test_mapping_table_registry_resolves, test_schemas_validate_the_board_artifacts, test_session_command_is_the_cli_contract (source order = the chain; the folder is the module)."""
from ._shared import (
    CONTRACTS,
    FIXTURE_SLUG,
    Path,
    _REPO,
    _driver_out,
    _profiles,
    agent_profiles,
    ddd,
    json,
    re,
    settings,
    shutil,
    spec_contracts,
    subprocess,
    sys,
)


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
