"""test_plan_gates/test_pg_law_fp.py: LF1-LF2 - the raw-byte law fingerprint and what a moved
law does to kept drafts (free re-validation, repair ladder re-opened, zero billing)."""
import json

from ._shared import settings, task_queue


def test_lf_law_fingerprint(engine_world, tmp_path, monkeypatch):
    import law_fingerprint as lf
    import plan_drafts

    root = tmp_path / "repo"
    (root / "witness" / "ddd").mkdir(parents=True)
    (root / "witness" / "task_contract").mkdir()
    (root / "witness" / "task_creation").mkdir()
    gate = root / "witness" / "ddd" / "gate.py"
    gate.write_text('"""law: a docstring states a rule."""\nX = 1\n')
    (root / "witness" / "stack_profile.py").write_text("P = 1\n")
    (root / "witness" / "spec_contracts.py").write_text("S = 1\n")
    prof = root / ".opencode" / "skills" / "tech-stack" / "s" / "stack-profile.json"
    voc = root / ".opencode" / "skills" / "architect-practices" / "k" / "references" / "vocab.json"
    skill = root / ".opencode" / "skills" / "architect-practices" / "k" / "SKILL.md"
    for f, text in ((prof, "{}"), (voc, '{"w": ["a"]}'), (skill, "prose")):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    monkeypatch.setattr(lf, "ROOT", root)
    monkeypatch.setattr(lf, "WITNESS", root / "witness")

    base = lf.law_fp("planner")
    check = engine_world.check
    seen = {base}
    moved = []
    for f, new in ((gate, '"""law: a docstring states a DIFFERENT rule."""\nX = 1\n'),
                   (voc, '{"w": ["a", "b"]}'), (prof, '{"k": 1}')):
        old = f.read_text()
        f.write_text(new)
        moved.append(lf.law_fp("planner") not in seen)
        seen.add(lf.law_fp("planner"))
        f.write_text(old)
    gate.write_text(gate.read_text().replace("X = 1", "X = 1   "))   # trailing whitespace
    ws_stable = lf.law_fp("planner") == base
    skill.write_text("prose edited")
    skill_stable = lf.law_fp("planner") == base
    check("LF1 a raw-byte change in a gate docstring, vocab.json or stack-profile.json bumps "
          "law_fp; trailing whitespace and SKILL.md prose do not",
          all(moved) and ws_stable and skill_stable, (moved, ws_stable, skill_stable))

    # LF2: an exhausted sidecar under an OLD law resets to unjudged and its ladder re-opens
    slug = "lfslug"
    task_queue.clear_drafts(slug)
    (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(json.dumps({"slug": slug}))
    draft = task_queue.draft_path(slug, "Alpha")
    draft.parent.mkdir(parents=True, exist_ok=True)   # clear_drafts may have removed the channel
    draft.write_text(json.dumps([{"id": "T2-951", "project": slug}]))
    task_queue.stamp_draft_meta(slug, "Alpha", clean=False, state="rejected")
    meta = task_queue.draft_meta_path(slug, "Alpha")
    data = json.loads(meta.read_text())
    data["attempts"] = plan_drafts.MAX_REDRAFTS
    meta.write_text(json.dumps(data))
    exhausted = task_queue.draft_state(slug, "Alpha")
    data["law"] = "an-older-law-fp"
    meta.write_text(json.dumps(data))
    reset = task_queue.draft_state(slug, "Alpha")
    task_queue.stamp_draft_meta(slug, "Alpha", clean=False, state="rejected")
    rejected_again = task_queue.draft_state(slug, "Alpha")
    task_queue.clear_drafts(slug)
    (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").unlink()
    check("LF2 an exhausted sidecar resets to unjudged when law_fp moves (free re-validation), "
          "and a refusal under the new law starts a fresh, bounded ladder (rejected, not exhausted)",
          exhausted == "exhausted" and reset == "unjudged" and rejected_again == "rejected",
          (exhausted, reset, rejected_again))
