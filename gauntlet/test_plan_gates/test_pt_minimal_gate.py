"""test_plan_gates/test_pt_minimal_gate.py: task generation refuses only what would break
the queue - record schema, unique ids and the dependency graph. Shape is never judged."""
import json

import settings
import task_queue
from gauntlet_lib import gtask

SLUG = "gateslug"


def _emit(tmp_path, records):
    draft = tmp_path / "batch.json"
    draft.write_text(json.dumps(records), encoding="utf-8")
    return task_queue.emit_tasks([str(draft)])


def _unit(tid, stage, deps=(), export="Widget"):
    return gtask(tid, export, stage, deps=deps, project=SLUG,
                 hints={"package": "com.demo", "implements": [], "dependencies": [],
                        "methods": []},
                 intent="Rejects null input. Uses /never/tabled/route and ghost.meter.")


def _queued(tid):
    return list(settings.QUEUE_DIR.glob(f"{tid}-*.json"))


def test_pt_an_unexpected_task_shape_is_emitted(engine_world, tmp_path):
    lone = _unit("T2-951", 2)
    lone["ast_hints"]["dependencies"] = [{"type": "Nowhere", "context": "Ghost"}]
    lone["invented_field"] = {"anything": True}
    try:
        assert _emit(tmp_path, [lone]) is None
        assert _queued("T2-951")
    finally:
        for path in _queued("T2-951"):
            path.unlink()


def test_pt_schema_ids_and_graph_still_refuse(engine_world, tmp_path):
    missing_key = _unit("T2-961", 2)
    del missing_key["export"]
    escaping = _unit("T2-962", 2, export="Escape")
    escaping["path"] = "../outside.java"
    cases = [
        ([missing_key], "schema mismatch"),
        ([escaping], "inside the project"),
        ([_unit("T2-963", 2), _unit("T2-963", 2, export="Other")], "already exists"),
        ([_unit("T2-964", 2, deps=("T1-999",))], "not resolvable"),
        ([_unit("T2-965", 2, deps=("T2-966",)),
          _unit("T2-966", 2, deps=("T2-965",), export="Other")], "cycle"),
    ]
    for records, expected in cases:
        reason = _emit(tmp_path, records)
        assert reason and expected in reason, (expected, reason)
    assert not list(settings.QUEUE_DIR.glob("T2-96*.json"))
