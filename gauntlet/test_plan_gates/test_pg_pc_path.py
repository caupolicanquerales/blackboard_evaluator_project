"""test_plan_gates/test_pg_pc_path.py: sections test_pc_task_path_coordinates (source order = the chain; the folder is the module)."""
from ._shared import (
    gtask,
    json,
    settings,
    task_queue,
    workspace,
)


def test_pc_task_path_coordinates(engine_world):
    """PC: the 2026-12-04 coordinate law. Task `path` is PROJECT-relative through ONE
    accessor (workspace.task_path); a repo-spelled copy is normalized by provable
    prefix arithmetic only; emit queues canonically. The live defect: the database
    carrier names the runtime directory in repo spelling, a session copied it into a
    stage-0 record, and every join resolved services/<slug>/services/<slug>/... - a
    file that can never exist, silently blocking the planner's migration gate forever.
    This section EXECUTES the seam (emit + reload), never greps it."""
    W = engine_world
    check = W.check
    slug = "pcx"
    root = workspace.project_root_for(slug)
    rel = "src/main/resources/db/migration/V1__pin.sql"
    (root / "src" / "main" / "resources" / "db" / "migration").mkdir(parents=True,
                                                                     exist_ok=True)
    (root / rel).write_text("-- expand-only\n", encoding="utf-8")
    repo = f"{settings.PROJECTS_SUBDIR}/{slug}/{rel}"
    check("PC1 the canonical project-relative coordinate resolves and exists",
          workspace.task_path(slug, rel) == root / rel and workspace.task_path(slug, rel).is_file())
    check("PC2 a repo-spelled copy normalizes to the SAME file through the accessor - "
          "never the doubled prefix that hung the live planner",
          workspace.task_path(slug, repo) == workspace.task_path(slug, rel))
    check("PC3 a LOOKALIKE opening (same first segment, different project) is NOT "
          "stripped: the normalization is arithmetic on the project's own directory, "
          "never a string heuristic",
          workspace.task_path(slug, f"{settings.PROJECTS_SUBDIR}/other/V9.sql")
          == root / f"{settings.PROJECTS_SUBDIR}/other/V9.sql")
    check("PC4 a foreign absolute spelling is left alone (never re-rooted by guessing)",
          str(workspace.task_path(slug, "/etc/hosts")) == "/etc/hosts")
    # the emit seam: a draft record spelled repo-style must QUEUE project-relative
    scaf = gtask("T0-760", "Scaffold", 0, project=slug, path="pom.xml",
                 intent="Generate the pcx project root")
    scaf["layer"] = "root"
    scaf["export"] = task_queue.SCAFFOLD_EXPORT
    (root / "pom.xml").write_text("<project/>\n", encoding="utf-8")
    d1 = settings.ROOT / "blackboard" / "draft-pcx-s.json"
    d1.write_text(json.dumps([scaf]), encoding="utf-8")
    check("PC5 scaffold seed record emits (world precondition)",
          task_queue.emit_tasks([str(d1)]) is None)
    db = gtask("T0-761", "V1__pin.sql", 0, deps=("T0-760",), project=slug, path=repo,
               intent="Expand-only migration script for the pinned table (task path)")
    db["layer"] = "root"
    d2 = settings.ROOT / "blackboard" / "draft-pcx-d.json"
    d2.write_text(json.dumps([db]), encoding="utf-8")
    r = task_queue.emit_tasks([str(d2)])
    check("PC6 the stage-0 emit seam accepts the record", r is None, str(r)[:180])
    rec = task_queue.load_index().get("T0-761") or {}
    check("PC7 the QUEUED record carries the canonical coordinate - the double prefix "
          "is impossible for any join downstream to meet",
          rec.get("path") == rel, str(rec.get("path")))
