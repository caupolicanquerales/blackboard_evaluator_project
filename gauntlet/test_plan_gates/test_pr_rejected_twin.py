"""test_plan_gates/test_pr_rejected_twin.py: a REJECTED batch record is not the board.

The batch is pre-indexed before staging (cross-file id resolution during the per-record
validates). After staging, the joins still see every batch record on purpose - joined
defects of the same record must co-report in ONE verdict, that is the emit's contract.
But one law conflated "present in the batch view" with "delivered on the board": a twin
held only by a record the batch itself refused then reads as frozen board state, and the
verdict demands that a sibling "match the table its twin carries on the board" about a
record the same verdict refuses - an instruction no draft can lawfully answer, billing
one repair round per chain.

  - the refused record is blamed ONLY by its own pointer, and staged consumers of it are
    not punished for its refusal (the batch dies on the producer's line either way);
  - the mutation INSIDE the same flow: answer the record's own refusal - every line about
    it disappears with it (joins close on real bytes, not on hand-invented pins);
  - the teeth stay: a twin genuinely delivered on the board keeps its disagreement refusal;
  - a verdict that forces an edit discloses the dependent per-record law its own remedy
    would trip (projection, not judgment: the enforcement stays in one place) - and only
    for records whose own words make that law conditional.
"""
import json

from ._shared import emit, gtask, settings

PKG = "com.pr"


def _hints(**extra):
    base = {"package": PKG, "implements": [], "dependencies": [],
            "methods": [{"signature": "run()", "returns": "void"}],
            "meters": [], "routes": [], "config": []}
    base.update(extra)
    return base


def _twin_batch(fixed):
    """One unit as a stage-1/stage-2 twin pair plus a staged consumer pinning the code
    side. `fixed` spells the semantics notes the code record's null-rejecting intent
    demands: their absence is the record-level refusal that must NOT turn the sibling
    into a phantom board artifact, and its presence must close every related line."""
    methods = [{"signature": "String widget()", "returns": "String"}]
    if fixed:
        methods = [{"signature": "String widget()", "returns": "String",
                    "semantics": "never null: the producing unit ships an empty-widget "
                                 "constant as the initial-state encoding"}]
    t1 = gtask("T1-791", "Widget", 1, hints=_hints(methods=[]))
    t2 = gtask("T2-791", "Widget", 2, deps=("T1-791",), hints=_hints(methods=methods),
               intent="Return the widget; the accessor is non-null on every path")
    t2["pairs"] = "T1-791"
    consumer = gtask("T2-792", "User", 2, deps=("T1-791",), hints=_hints(
        dependencies=[{"task_id": "T2-791", "type": "Widget"}]))
    consumer["dependsOn"] = ["T2-791", "T1-791"]
    return [t1, t2, consumer]


def test_pr_a_refused_batch_record_is_never_delivered(engine_world):
    reason = emit(_twin_batch(fixed=False)) or ""
    own = [l for l in reason.splitlines() if "T2-791" in l]
    assert own, "the refused record lost its own pointer"
    assert any("semantics" in l for l in own), "the record-level refusal vanished"
    assert not any("carries on the board" in l or "unit twin" in l for l in own), (
        "a batch-refused record read as a DELIVERED twin again - the phantom-round "
        "family: a session is told to match a table the same emit refuses")
    joined = [l for l in reason.splitlines() if "T2-792" in l]
    assert not any("references no task" in l or "not resolvable" in l for l in joined), (
        "the staged consumer was punished for the producer's refusal - the batch dies "
        "on the producer's own line either way; joined defects co-report, cascades "
        "do not")


def test_pr_answering_the_records_own_refusal_closes_the_join(engine_world):
    reason = emit(_twin_batch(fixed=True)) or ""
    lines = [l for l in reason.splitlines() if "T2-791" in l or "T2-792" in l]
    assert not any("references no task" in l for l in lines), (
        "the producer join did not close when the record became accepted - consumers "
        "were punished for a refusal the batch itself resolved")
    assert not any("carries on the board" in l for l in lines), (
        "a twin pair staged in the SAME batch is being judged as half-delivered - "
        "z4's mirror must own table equality there, not a repair session")


def test_pr_a_delivered_twin_conflict_keeps_its_teeth(engine_world):
    delivered = gtask("T2-793", "Shipped", 2, deps=("T1-793",),
                      hints=_hints(methods=[{"signature": "String shipped()",
                                             "returns": "String",
                                             "semantics": "non-null constant default"}]))
    delivered["pairs"] = "T1-793"
    settings.COMPLETE_DIR.mkdir(parents=True, exist_ok=True)
    board_file = settings.COMPLETE_DIR / "T2-793-pr.json"
    board_file.write_text(json.dumps(delivered), encoding="utf-8")
    try:
        t1 = gtask("T1-793", "Shipped", 1, hints=_hints(
            methods=[{"signature": "String other()", "returns": "String"}]))
        reason = emit([t1]) or ""
        assert any("T2-793" in l and "carries on the board" in l
                   for l in reason.splitlines()), (
            "the z4 delivered-twin refusal lost its teeth against a GENUINE frozen "
            "conflict - the join must survive the phantom-family deletion")
    finally:
        board_file.unlink(missing_ok=True)


def _chain_batch(nullable):
    """One producer with an empty method table, pinned by a staged consumer.
    `nullable` spells the producer's intent so the SAME unit's own words make the
    semantics law a CONDITIONAL obligation of the collaborator fix."""
    intent = ("Serve the gear; the accessor is non-null on every path" if nullable
              else "Serve the gear to the caller")
    producer = gtask("T2-801", "Gear", 2, hints=_hints(methods=[]), intent=intent)
    consumer = gtask("T2-802", "Rig", 2, hints=_hints(
        dependencies=[{"task_id": "T2-801", "type": "Gear"}]))
    consumer["dependsOn"] = ["T2-801"]
    return [producer, consumer]


def test_pr_the_collaborator_verdict_discloses_the_dependent_law(engine_world):
    """The spell-the-surface fix writes method entries; for a null-rejecting unit the
    per-record law then demands a `semantics` note on every entry - a SECOND refusal of
    the SAME edit, one more billed round per chain. The verdict that forces the edit must
    disclose the conditional obligation, and must stay silent for units whose intent does
    not reject null (an over-taught line is the same round spent on the wrong side)."""
    reason = emit(_chain_batch(nullable=True)) or ""
    coll = [l for l in reason.splitlines() if "pinned as a collaborator" in l]
    assert coll, "the collaborator-surface join stopped refusing an empty table"
    assert any("semantics" in l for l in coll), (
        "the collaborator verdict no longer discloses the conditional semantics "
        "obligation - the chain-refusal family is back: two rounds for one edit")
    reason_plain = emit(_chain_batch(nullable=False)) or ""
    coll_plain = [l for l in reason_plain.splitlines() if "pinned as a collaborator" in l]
    assert coll_plain and not any("semantics" in l for l in coll_plain), (
        "the disclosure fired on a unit whose intent does not reject null - the verdict "
        "must project the LAW, not recite every law")
