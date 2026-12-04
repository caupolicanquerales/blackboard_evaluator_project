"""test_ledger_and_waves/test_lw_review.py: sections test_wave_review_once_then_quarantine (source order = the chain; the folder is the module)."""
from ._shared import (
    _REPO,
    json,
)


# --- LAW: the wave-review gate is ONE bounded outcome pass -------------------
def test_wave_review_once_then_quarantine(engine_world):
    """After a converged, green wave, ONE outcome gate reads the board against what
    the plan and the seed PROMISED (never against a style). An unseen finding is
    routed once through the remedy the finding itself names (replan_domain: watchers
    re-fire by predicate); the SAME finding surviving its replan quarantines to a
    single error/ record; every sighting after that is silence. No permanent
    inspector, no loop - the gate provably cannot re-trigger the plan a second time."""
    W = engine_world
    check = W.check
    s = W.settings
    import wave_review
    slug = "wrq"
    seed = s.SEED_DIR / "wrq_description.md"
    seed.parent.mkdir(parents=True, exist_ok=True)
    seed.write_text("# Seed\nThe service exports reports.\n\n## Acceptance\n"
                    "- the `ghost-widget-42` artifact ships and answers GET /ghost\n"
                    "- the queue drain closes within the declared bound\n", encoding="utf-8")
    # lawful strategy, patched to cite THIS seed
    src = _REPO / "gauntlet" / "fixtures" / "execution-strategy-ai-chat-agent.json"
    strat = json.loads(src.read_text(encoding="utf-8"))
    strat["slug"] = slug
    strat.setdefault("metadata", {})["source_description"] = str(seed)
    strat_path = s.COMPLETE_DIR / f"execution-strategy-{slug}.json"
    strat_path.parent.mkdir(parents=True, exist_ok=True)
    strat_path.write_text(json.dumps(strat), encoding="utf-8")

    findings = wave_review.review_domain(slug)
    check("RV0 review grades OUTCOMES: an acceptance name no artifact carries is a "
          "finding; a style the plan declares is never one",
          any("ghost-widget-42" in f for f in findings)
          and not any("layer" in f for f in findings), str(findings)[:220])

    replanned, quarantined = wave_review.route_findings(slug)
    sigs = {wave_review.signature(f) for f in findings}
    ok1 = set(replanned) == sigs and not quarantined and not strat_path.exists()
    # the replanned wave delivered: strategy back on the board, gap unchanged
    strat_path.write_text(json.dumps(strat), encoding="utf-8")
    replanned2, quarantined2 = wave_review.route_findings(slug)
    err_files = list(s.ERROR_DIR.glob(f"review-*-{slug}.json")) if s.ERROR_DIR.is_dir() else []
    ok2 = not replanned2 and set(quarantined2) == sigs \
        and len(err_files) == len(sigs) and strat_path.exists()
    # third sighting: silence - never re-routed, never re-replanned, never re-quarantined
    replanned3, quarantined3 = wave_review.route_findings(slug)
    err_files3 = list(s.ERROR_DIR.glob(f"review-*-{slug}.json")) if s.ERROR_DIR.is_dir() else []
    ok3 = not replanned3 and not quarantined3 and len(err_files3) == len(sigs)
    # green board: the gate vacates (a seed without an Acceptance section opts out)
    seed.write_text("# Seed\nNo acceptance section here.\n", encoding="utf-8")
    quiet = wave_review.review_domain(slug)
    check("RV1 an unseen finding is routed EXACTLY ONCE via the remedy its own law "
          "names (replan archives the plan; watchers re-fire by predicate)", ok1,
          f"{replanned} {quarantined}")
    check("RV2 a finding surviving its replan QUARANTINES once - one error/ record, "
          "the delivered plan untouched", ok2, f"{replanned2} {quarantined2} {err_files}")
    check("RV3 and then it is SILENT forever: bounded without an inspector loop", ok3,
          f"{replanned3} {quarantined3} {len(err_files3)}")
    check("RV4 no acceptance section, no verdicts: the seed owns its criteria (opt-out "
          "is lawful) and the gate vacates", quiet == [], str(quiet)[:200])
    strat_path.unlink(missing_ok=True)
    seed.unlink(missing_ok=True)
    for f in list((s.BLACKBOARD / "review").glob(f"{slug}.json")) + list(
            (s.ERROR_DIR / "").glob(f"review-*-{slug}.json") if s.ERROR_DIR.is_dir() else []):
        f.unlink(missing_ok=True)
