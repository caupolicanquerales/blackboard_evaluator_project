"""test_plan_gates/test_pg_ty_bind.py: the y3 ENGINE BINDING.

When a whole plan ships without the typed cross-owner row, every enforcement pair bounces
a billed repair round at the batch, each round can expose the class the previous one
masked, and the wave starves its emit without queueing a task. The law's remedy is fully
specified in its own refusal text - `{ref, case: cross-owner}` onto the paired tester -
so applying it is bookkeeping, not judgment, and plan_wiring.bind_cross_owner_test_rows
does it at zero sessions. The law stays the single judge: `security_cross_owner_seeds`
reports the SAME gaps the ERR lines would, the bind writes them onto both stages of the
unit number (the taught T1/T2 table identity), and the emit that refused before accepts
after. Judged on public boundaries only: the bind's notes, the draft file bytes, emit's
verdict, and idempotence of a second pass."""
from ._shared import (Z_ENTRY_PINNED, Z_SLUG, ddd, emit, settings, task_queue,
                      z_board, z_reset, z_spec, z_strategy)

import json

import plan_wiring
from plan_drafts import draft_path
from plan_laws import security_cross_owner_seeds


def _z_world():
    settings.DOMAIN_DIR.mkdir(parents=True, exist_ok=True)
    (settings.DOMAIN_DIR / f"domain-boundary-{Z_SLUG}.json").write_text(json.dumps(
        {"bounded_contexts": [{"name": "Intake", "actors": ["IoT edge device"],
                               "consumes": ["Device transmissions (external)"]}]}))
    z_spec(invariants=())
    z_spec(principals=None)
    z_spec(questions=[])
    z_strategy()
    z_reset()


def test_ty_bind_seed_targets_are_exactly_the_laws_own_y3_gaps(engine_world):
    """One detection, one remedy: the seed list equals the refusal the batch writes."""
    _z_world()
    batch = z_board(entry_hints=Z_ENTRY_PINNED)
    reason = emit(batch)
    assert reason and "CROSS-OWNER" in str(reason) and "test_rows" in str(reason)
    seeds = security_cross_owner_seeds(batch, task_queue.load_index())
    assert seeds == [("T1-672", "AZ-01")], seeds
    z_reset()


def test_ty_bind_seeds_the_pair_and_the_batch_lands(engine_world):
    """The bind writes the law's remedy into the draft file on BOTH stages of the unit
    number, and the emit that refused the identical batch now passes with zero sessions."""
    _z_world()
    batch = z_board(entry_hints=Z_ENTRY_PINNED)
    path = draft_path(Z_SLUG, "Intake")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(batch), encoding="utf-8")
    try:
        notes = plan_wiring.bind_cross_owner_test_rows(
            Z_SLUG, ["Intake"], task_queue.load_index())
        assert {n.split(" +=")[0] for n in notes} == {"T1-672", "T2-672"}, notes
        written = json.loads(path.read_text(encoding="utf-8"))
        for tid in ("T1-672", "T2-672"):
            rec = next(r for r in written if r.get("id") == tid)
            assert rec["ast_hints"]["test_rows"] == [{"ref": "AZ-01", "case": "cross-owner"}], tid
        # idempotent: the second pass adds nothing (no churn, no re-write)
        assert plan_wiring.bind_cross_owner_test_rows(
            Z_SLUG, ["Intake"], task_queue.load_index()) == []
        # the law sees no gap left, and the batch emits
        assert security_cross_owner_seeds(written, task_queue.load_index()) == []
        assert emit(written) is None
    finally:
        path.unlink(missing_ok=True)
        z_reset()
