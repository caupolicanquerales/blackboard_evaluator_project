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


def test_pl_anchor_unique_product_binds_and_ambiguity_refuses_with_contracts(engine_world):
    """Uniqueness binds; ambiguity is refused carrying each candidate's contract."""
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

    # (b) two products, a spelling no one exports -> refused, contracts named
    p.write_text(json.dumps(_side("Alpha", "Beta")), encoding="utf-8")
    c.write_text(json.dumps(_consumer("Nonexistent", "Side")), encoding="utf-8")
    problems, _ = plan_wiring.resolve_sibling_anchors(Z_SLUG, ["Side", "Intake"])
    assert problems and "Nonexistent" in problems[0], problems
    assert "Alpha" in problems[0] and "Beta" in problems[0], problems[0]
    assert "Flux<String>" in problems[0] and "Alpha -> Flux<String>" in problems[0], problems[0]
    for f in (p, c):
        f.unlink(missing_ok=True)


def test_pl_context_file_carries_the_cross_boundary_flows(engine_world):
    """The flows section is the naming source the anchor law points at."""
    z_strategy()
    map_path = settings.CONTEXT_MAP_DIR / f"context-map-{Z_SLUG}.json"
    map_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(json.dumps({"cross_boundary_flows": [
        {"business_process": "answer the call of the billing watcher",
         "contexts_involved": ["Intake", "Side"],
         "consistency_expectation": "immediate",
         "notes": "Side provides the ledger verdict to Intake."}]}), encoding="utf-8")
    try:
        path = prompts.write_planner_context(
            Z_SLUG, "Intake", str(ddd.strategy_slice_path(Z_SLUG, "Intake")),
            str(ddd.phase2_slice_path(Z_SLUG, "Intake")), None)
        text = open(path, encoding="utf-8").read()
        assert "SECTION: CROSS-BOUNDARY FLOWS" in text, text[:400]
        assert "answer the call of the billing watcher" in text, text[:400]
        assert "the ledger verdict" in text
    finally:
        map_path.unlink(missing_ok=True)
        z_reset()
