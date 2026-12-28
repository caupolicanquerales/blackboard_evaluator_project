"""test_plan_gates/test_pg_pl_flow.py: the task-GENERATION flow, three load-bearing joins.

A planning wave starves when a defect class hides behind another (one line per record
per round exhausts the bounded repair ladder before a multiply-defective record is ever
clean), and it re-bills round after round when the parallel-sibling anchor names a
product no drafting session could know. Three pins hold the flow together: the record
validator reports EVERY problem in one message (the batch judge's own law); the engine
binds an anchor whose named context has a single product (uniqueness is not a guess)
and refuses the ambiguous case WITH the candidate contracts, so the repair chooses a
product rather than a spelling; and the session context file carries the cross-boundary
flows - the one artifact that states, in the description's own vocabulary, what each
sibling provides. Judged on public boundaries only: validate()'s message, the binder's
returns, and the bytes of the generated context file."""
from ._shared import (Z_SLUG, ddd, gtask, prompts, settings, tasks_mod,
                      z_reset, z_strategy)

import json

import plan_wiring
from plan_drafts import draft_path


def test_pl_validate_reports_every_problem_of_the_record_at_once(engine_world):
    """Three independent defects, ONE message: no class may hide behind the first."""
    rec = gtask("T2-950", "Product", 2, project=Z_SLUG)
    rec["path"] = ""
    rec["export"] = ""
    rec["intent"] = ""
    reason = tasks_mod.validate(rec, {}, planning=True)
    text = str(reason)
    assert text.count("must be a non-empty string") == 3, text
    for marker in ("path must be a non-empty string", "export must be a non-empty string",
                   "intent must be a non-empty string"):
        assert marker in text, (marker, text)
    # the lawful case is unchanged: one clean record answers None
    clean = gtask("T2-951", "Product", 2, project=Z_SLUG)
    clean["ast_hints"] = {"package": "p.intake", "implements": [], "dependencies": [],
                          "methods": [{"signature": "Product()", "returns": "Product"}]}
    assert tasks_mod.validate(clean, {}, planning=True) is None


def test_pl_anchor_unique_product_binds_and_ambiguity_refuses_blaming_the_producer(engine_world):
    """Uniqueness binds; an unbound anchor is refused naming the PRODUCING ids (so the routed
    repair opens the file that can create the product) - without the old candidate-contract
    dump, because the brief now dictates the authoritative provider->product names to both
    sides, so a missing product is an OWNERSHIP gap, not a name to choose from a list."""
    def _side(*exports):
        return [dict(gtask(f"T2-{960 + i}", exp, 2, project=Z_SLUG),
                     ast_hints={"package": "p.side", "implements": [], "dependencies": [],
                                "methods": [{"signature": f"{exp}()",
                                             "returns": "Flux<String>"}]})
                for i, exp in enumerate(exports)]

    def _consumer(name, ctx):
        return [dict(gtask("T1-952", "ConsumerTest", 1, project=Z_SLUG),
                     ast_hints={"package": "p.intake", "implements": [], "methods": [],
                                "dependencies": [{"type": name, "context": ctx}]})]

    # (a) the named context holds ONE product -> the anchor binds whatever spelling
    p = draft_path(Z_SLUG, "Side")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(_side("OnlyProduct")), encoding="utf-8")
    c = draft_path(Z_SLUG, "Intake")
    c.write_text(json.dumps(_consumer("SomeOtherName", "Side")), encoding="utf-8")
    problems, notes = plan_wiring.resolve_sibling_anchors(Z_SLUG, ["Side", "Intake"])
    assert problems == [], problems
    assert any("only product" in n for n in notes), notes
    bound = json.loads(c.read_text(encoding="utf-8"))[0]["ast_hints"]["dependencies"][0]
    assert bound.get("task_id") and not bound.get("context"), bound

    # (b) two products, a spelling no one exports -> refused; the pointer names the PRODUCING
    # ids so the routed repair lands on the file that can create the product. The candidate-
    # contract dump (built to recover a guessed name) is gone - the brief dictates the names.
    p.write_text(json.dumps(_side("Alpha", "Beta")), encoding="utf-8")
    c.write_text(json.dumps(_consumer("Nonexistent", "Side")), encoding="utf-8")
    problems, _ = plan_wiring.resolve_sibling_anchors(Z_SLUG, ["Side", "Intake"])
    assert problems and "Nonexistent" in problems[0], problems
    assert "T2-960" in problems[0] and "T2-961" in problems[0], problems[0]
    assert "Alpha, Beta" in problems[0], problems[0]
    assert "candidates with their contracts" not in problems[0], problems[0]
    # the refusal blames BOTH drafts, so the routed repair opens the producer's file too: a
    # pointer naming only the consumer sends the line to bytes that cannot answer it, the
    # bucket exhausts on a no-op round, and the batch parks on a defect neither side owns.
    import task_queue as _tq
    buckets, scope = _tq.route_refusals(problems[0], Z_SLUG, ["Side", "Intake"])
    assert list(buckets) == ["domain"], buckets
    assert set(scope.get("domain") or []) == {"Side", "Intake"}, scope
    for f in (p, c):
        f.unlink(missing_ok=True)


def test_pl_a_caller_refusal_keeps_the_batch_off_the_queue(engine_world):
    """An unbound anchor found before the emit must write nothing: a refusal reported after
    the queue was written leaves tasks on a board the planner then calls refused."""
    import task_queue
    z_reset()
    z_strategy()
    before = set(task_queue.load_index())
    path = draft_path(Z_SLUG, "Side")
    path.parent.mkdir(parents=True, exist_ok=True)
    record = dict(gtask("T2-970", "Product", 2, project=Z_SLUG),
                  ast_hints={"package": "x", "implements": [], "dependencies": [],
                             "methods": [{"signature": "String name()", "returns": "String"}]})
    record["observability"] = {"step_logs": ["packet received (IngressPacket)"]}
    path.write_text(json.dumps([record]), encoding="utf-8")
    anchor = "ERR [T2-970]: pins 'Missing' in context 'Side', which exports no such unit."
    try:
        refused = task_queue.emit_draft_batch(Z_SLUG, ["Side"], [anchor])
        assert anchor in refused, refused
        assert set(task_queue.load_index()) == before
        # control: without the caller's line the same batch is lawful and lands
        reason = task_queue.emit_draft_batch(Z_SLUG, ["Side"])
        assert reason is None, reason
        assert "T2-970" in task_queue.load_index()
    finally:
        path.unlink(missing_ok=True)
        z_reset()


def test_pl_context_file_states_the_authoritative_boundary_products(engine_world):
    """The flows section is the naming source the anchor law points at. The map's provider ->
    product relationships (the authoritative contract) must reach BOTH sides so they spell one
    product one way; the narrative flows ride below as process context, never the vocabulary."""
    z_strategy()
    map_path = settings.CONTEXT_MAP_DIR / f"context-map-{Z_SLUG}.json"
    map_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(json.dumps({
        "context_map": [{
            "upstream": "Side", "downstream": "Intake",
            "relationship": "Customer-supplier", "direction": "Side -> Intake",
            "exchanged_information": "the verdict Intake reads before accepting",
            "products": ["LedgerVerdict"]}],
        "cross_boundary_flows": [
            {"business_process": "answer the call of the billing watcher",
             "contexts_involved": ["Intake", "Side"],
             "consistency_expectation": "immediate",
             "notes": "Side provides the ledger verdict to Intake."}]}), encoding="utf-8")
    try:
        # the CONSUMER sees the provider's STRUCTURED identifier, to anchor verbatim
        consumer = prompts.write_planner_context(
            Z_SLUG, "Intake", str(ddd.strategy_slice_path(Z_SLUG, "Intake")),
            str(ddd.phase2_slice_path(Z_SLUG, "Intake")), None)
        ctext = open(consumer, encoding="utf-8").read()
        assert "SECTION: CROSS-BOUNDARY FLOWS" in ctext, ctext[:400]
        assert "PUBLISHES" in ctext and "[LedgerVerdict]" in ctext, ctext[:500]
        # the PROVIDER is told the same identifier it must schedule a unit for
        provider = prompts.write_planner_context(
            Z_SLUG, "Side", str(ddd.strategy_slice_path(Z_SLUG, "Side")),
            str(ddd.phase2_slice_path(Z_SLUG, "Side")), None)
        ptext = open(provider, encoding="utf-8").read()
        assert "you PUBLISH" in ptext and "[LedgerVerdict]" in ptext, ptext[:500]
        # one authoritative identifier reaches BOTH sides; the narrative still rides as context
        assert ctext.count("LedgerVerdict") >= 1 and ptext.count("LedgerVerdict") >= 1
        assert "answer the call of the billing watcher" in ctext
        # and boundary_products reads the SAME identifiers off the board (not a per-role copy)
        assert ddd.boundary_products(Z_SLUG) == {"Side": ["LedgerVerdict"]}
    finally:
        map_path.unlink(missing_ok=True)
        z_reset()


def test_pl_stack_skill_bundle_is_deduplicated_losslessly(engine_world):
    """A stack skill's coder/tester-tier sections would ride the planning transcript for nothing:
    the `# Worked draft example` is delivered separately (the prompt's {worked_example}) and any
    section a skill marks `{planner-skip}` is read only by a later tier. `_without_planner_skip_sections`
    drops BOTH from the BUNDLE only, keeps every untagged heading, and a skill with no marker is
    bundled byte-for-byte (zero regression). The skill FILE itself never grows."""
    skill = (settings.ROOT / ".opencode" / "skills" / "tech-stack" / "java-springboot3" / "SKILL.md")
    if not skill.is_file():
        return
    text = skill.read_text(encoding="utf-8")
    stripped = prompts._without_planner_skip_sections(text)
    check("PL-stack: the bundle drops ONLY the worked-example section (delivered separately), other "
          "planner headings survive, the heading name is engine-convention not stack-vocabulary",
          "# Worked draft example" not in stripped
          and len(stripped) < len(text)
          and "# Record keys" in stripped and "# Stack facts" in stripped
          and "# Worked draft example" in text)          # the skill FILE itself is untouched
    # lossless for a skill without any heading to drop: returned byte-for-byte
    check("PL-stack: a skill with no worked-example heading and no marker is bundled whole (no regression)",
          prompts._without_planner_skip_sections("# Only\ncontent\n") == "# Only\ncontent\n")
    # the marker lever: a {planner-skip} section and its body drop, the NEXT untagged section stays
    sample = "# Keep\na\n# Run it {planner-skip}\nb\n## sub\nstill dropped\n# KeepToo\nc\n"
    out = prompts._without_planner_skip_sections(sample)
    check("PL-stack: a {planner-skip} heading drops its section (incl. ## sub) and nothing else; "
          "untagged sections before and after survive",
          "# Run it" not in out and "still dropped" not in out and "b" not in out
          and "# Keep" in out and "# KeepToo" in out and "a" in out and "c" in out)

