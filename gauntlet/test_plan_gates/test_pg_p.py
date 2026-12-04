"""test_plan_gates/test_pg_p.py: sections test_p_shape_refusal (source order = the chain; the folder is the module)."""
from ._shared import (
    draft,
    gtask,
    json,
    settings,
    task,
    task_queue,
    tasks_mod,
)


def test_p_shape_refusal(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- P. prose-vs-table SHAPE refusal (inspection 2026-11-13 F2: the T2-014 pair) ----
    UTILITY_TABLE = {"package": "com.demo.obs", "implements": [], "dependencies": [],
                     "methods": [{"signature": "String contextKey()", "returns": "String"},
                                 {"signature": "String headerName()", "returns": "String"}]}
    utility = dict(task(tid="T2-760", export="CorrelationContext", deps=(),
                        intent="Final utility class holding the correlation key contract. "
                               "Private constructor."),
                   ast_hints=UTILITY_TABLE)
    rc_p = tasks_mod.validate(utility, {}, planning=True)
    check("G21 prose pins a private constructor while the table binds instance members "
          "REJECTED at planning (seed-002 F2 impossible pair)", bool(rc_p) and "UNCONSTRUCTIBLE" in rc_p,
          str(rc_p))
    utility_static = dict(utility)
    utility_static["ast_hints"] = {**UTILITY_TABLE, "methods": [
        {"signature": "static String contextKey()", "returns": "String"},
        {"signature": "static String headerName()", "returns": "String"}]}
    check("G22 the same utility prose accepted once the table binds statics (coherent shape)",
          tasks_mod.validate(utility_static, {}, planning=True) is None,
          str(tasks_mod.validate(utility_static, {}, planning=True)))
    # cross-unit half: consumer prose in static form vs producer's instance table
    draft_p = settings.ROOT / "blackboard" / "draft-p.json"
    # SELF-SEEDED producer (2026-12-03): this section used to borrow T2-704 from the G0
    # section's queue record, so `pytest -k test_p_shape_refusal` refused on an
    # unresolvable dependsOn instead of judging the shape law it exists to judge.
    _p_provider = gtask("T2-770", "Cfg", 2, project="p",
                        intent="Configuration holder exposing the correlation window to "
                               "injected callers.",
                        hints={"package": "com.demo.cfg", "implements": [], "dependencies": [],
                               "methods": [{"signature": "window()", "returns": "Duration"}]})
    _p_prov_draft = settings.ROOT / "blackboard" / "draft-p0.json"
    _p_prov_draft.write_text(json.dumps([_p_provider]))
    _p_seed = task_queue.emit_tasks([str(_p_prov_draft)])
    check("G20 the producer this section pins lands on its own board (a section must run "
          "alone, not only in module order)", _p_seed is None, str(_p_seed)[:200])
    cons_bad = gtask("T2-763", "Reader", 2, project="p", deps=("T2-770",),
                     intent="reads the value via Cfg.window() at boot",
                     hints={"package": "com.demo.read", "implements": [],
                            "dependencies": [{"type": "Cfg", "task_id": "T2-770"}],
                            "methods": [{"signature": "read()", "returns": "int"}]})
    draft_p.write_text(json.dumps([cons_bad]))
    rc_p2 = task_queue.emit_tasks([str(draft_p)])
    check("G23 consumer prose calling a pinned producer's INSTANCE member in static form "
          "REJECTED at emit (the F2 call-shape drift)",
          bool(rc_p2) and "STATIC form" in str(rc_p2), str(rc_p2))
    cons_ok = gtask("T2-764", "Reader2", 2, project="p", deps=("T2-770",),
                    intent="reads the value from the injected cfg's window() at boot",
                    hints={"package": "com.demo.read", "implements": [],
                           "dependencies": [{"type": "Cfg", "task_id": "T2-770"}],
                           "methods": [{"signature": "read()", "returns": "int"}]})
    draft_p.write_text(json.dumps([cons_ok]))
    check("G24 same pair accepted when the prose names the injected instance call",
          task_queue.emit_tasks([str(draft_p)]) is None, str(rc_p2))
