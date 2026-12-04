"""test_agent_contracts/test_ac_prompts.py: sections test_rendered_prompts_have_no_unresolved_placeholders (source order = the chain; the folder is the module)."""
from ._shared import (
    FIXTURE_SLUG,
    _REPO,
    _board_for_prompts,
    importlib,
    re,
    settings,
)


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
