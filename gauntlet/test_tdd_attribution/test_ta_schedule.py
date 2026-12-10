"""test_tdd_attribution/test_ta_schedule.py: sections test_t_assembly_schedule, test_u_double_defect (source order = the chain; the folder is the module)."""
from ._shared import (
    assembly,
    json,
    drain_report,
    settings,
    task,
    task_queue,
    tdd_engine,
    workspace,
)


def test_t_assembly_schedule(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    sched = ROOT / "sched"
    tree = sched / settings.PROJECTS_SUBDIR / "demo2"
    (tree / "src" / "main" / "java" / "com" / "a").mkdir(parents=True)
    (tree / "src" / "test" / "java" / "com" / "a").mkdir(parents=True)
    (tree / "pom.xml").write_text("<project/>")
    (tree / "src" / "test" / "java" / "com" / "a" / "AppTests.java").write_text(
        "package com.a;\n@SpringBootTest\nclass AppTests {\n  void entryRoundTrip() { WebTestClient client = null; client = null; }\n}\n")
    (tree / "src" / "main" / "java" / "com" / "a" / "App.java").write_text(
        "package com.a;\n@SpringBootApplication\npublic class App {\n"
        "  public static void main(String[] a) {}\n}\n")
    _orig_root = workspace.get_project_root
    workspace.get_project_root = lambda: sched
    upstream = settings.QUEUE_DIR / "T3-790-demo2.json"
    upstream.write_text(json.dumps(dict(task(tid="T3-790", export="Svc", deps=(), stage=3,
                                             project="demo2"))))
    try:
        lines_asm = []
        assembly.ensure_tasks(report=lines_asm.append)
        queued4 = sorted(f.name for f in settings.QUEUE_DIR.glob("T4-*.json")
                         if f.stem.endswith("-demo2"))
        check("T1 assembly is queued once the scaffold EXISTS (late-schedule, not launch-time)",
              len(queued4) == 1 and "demo2" in queued4[0], str(queued4) + " " + str(lines_asm))
        assembly.ensure_tasks(report=lines_asm.append)
        check("T2 re-scheduling stays idempotent (no duplicate boot tasks)",
              len([f for f in settings.QUEUE_DIR.glob("T4-*.json")
                   if f.stem.endswith("-demo2")]) == 1)
        asm = json.loads((settings.QUEUE_DIR / queued4[0]).read_text())
        check("T1b the boot task depends on every upstream unit of its domain (no drain orders "
              "stages in watcher mode)", asm["dependsOn"] == ["T3-790"], str(asm["dependsOn"]))
        upstream.unlink()
        (settings.QUEUE_DIR / queued4[0]).unlink()  # leave no assembly task on this board
    finally:
        workspace.get_project_root = _orig_root
    # terminal tree report, board-driven:
    st2 = dict(task(tid="T2-780", export="SvcX", deps=()))
    (ROOT / "blackboard" / "complete" / "T2-780-p.json").write_text(json.dumps(st2))
    report = drain_report.terminal_tree_report(gate=lambda rec: (True, ""))
    check("T3 a domain with no completed boot is reported NEVER BOOTED (silent-exit shape died)",
          any(line.startswith("[tree   ] p:") and "NEVER BOOTED" in line for line in report),
          str(report))
    (ROOT / "blackboard" / "complete" / "T4-781-p.json").write_text(
        json.dumps(dict(task(tid="T4-781", export="App", deps=(), stage=4,
                            targetAgent="agent-assembly", path="src/main/java/x/App.java"))))
    report = drain_report.terminal_tree_report(gate=lambda rec: (False, "dangling import"))
    check("T4 completed-but-red boot surfaces as RED DELIVERED TREE via the real gate",
          any("DELIVERED TREE IS BROKEN" in line for line in report), str(report))
    report = drain_report.terminal_tree_report(gate=lambda rec: (True, ""))
    check("T5 green boot gate yields the GREEN tree line",
          any(line.startswith("[tree   ] p:") and "GREEN - the delivered tree" in line
              for line in report), str(report))


def test_u_double_defect(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- U. the 13:51 double-defect: path-guard over assembly moves + zombie records ---
    moved = dict(task(tid="T4-785", export="App", deps=(), stage=4, targetAgent="agent-assembly",
                      kind="assembly", layer="root",
                      path="src/main/java/com/x/gone/TelemetryApp.java"))
    check("U1 assembly is judged ONLY by its boot gate: a legitimate composition-root move "
          "no longer quarantines as 'was not created' (13:51 false-positive)",
          tdd_engine._missing_artifact_problem(moved, True) is None,
          str(tdd_engine._missing_artifact_problem(moved, True)))
    late_tester = dict(task(tid="T1-786", export="GhostTest", deps=(), stage=1,
                           targetAgent="agent-tester", path="src/test/java/x/AbsentTest.java"))
    check("U2 the same guard still refuses a tester that never wrote its file",
          "not created" in str(tdd_engine._missing_artifact_problem(late_tester, True)),
          str(tdd_engine._missing_artifact_problem(late_tester, True)))
    zombie = ROOT / "blackboard" / "error" / "T4-787-p.json"
    zombie.write_text(json.dumps(dict(moved, id="T4-787")))
    draft_u = ROOT / "blackboard" / "draft-u.json"
    draft_u.write_text(json.dumps([dict(moved, id="T4-787")]))
    check("U3 re-emitting an id SUPERSEDES its zombie quarantine record (one id, one record)",
          task_queue.emit_tasks([str(draft_u)]) is None and not zombie.exists()
          and (settings.QUEUE_DIR / "T4-787-p.json").is_file(),
          f"zombie={zombie.exists()}")
