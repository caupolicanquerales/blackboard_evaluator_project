"""test_plan_gates/test_pg_k_profile.py: the K section - stack profiles as the data home
of plan-law vocabulary.

The law owns the SHAPE (packaged schema must be pointed at its packaged form; an
inbound handler cannot forbid its own marker); the tech-stack skill owns the WORDS.
These checks pin BOTH ends of every migrated rule - the profile stack still refuses,
and a stack with no profile is SILENT by declaration (the data proves the engine no
longer carries a private default) - plus the static guard that keeps the words OUT of
the Python (same sweep doctrine as G5: a literal re-introduced here fails the suite
the day it appears, not the day a live board pays for it)."""
from ._shared import (
    SEC_REPO,
    gtask,
    json,
    settings,
    task_queue,
    tasks_mod,
)


def test_k_stack_profile_kernel(engine_world):
    import importlib
    import shutil
    import workspace

    W = engine_world
    check = W.check
    stack_profile = importlib.import_module("stack_profile")
    task_rules = importlib.import_module("task_rules")

    # ---- the two seeded worlds: identical unlawful bytes, different PLANNED stacks.
    root_prev = workspace.snapshot_project_root()
    scratch = W.ROOT / "kprofile"
    shutil.rmtree(scratch, ignore_errors=True)
    seeded = []
    try:
        for slug in ("profj", "profc"):
            (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(
                json.dumps({"slug": slug,
                            "tech_stack": {"language": "Java 21" if slug == "profj"
                                           else "Cobol-85"}}), encoding="utf-8")
            # seed through the REAL join (the world pins project_root_for; a private
            # scratch path the accessor never consults would make both cases silent and
            # the check would assert nothing at all - the K9 lesson, applied)
            mig = workspace.project_root_for(slug) / "src" / "main" / "resources" / "db" / "migrations"
            mig.mkdir(parents=True, exist_ok=True)
            f = mig / "V9__twin_table.sql"
            f.write_text("-- k fixture\n", encoding="utf-8")
            seeded.append(f)

        def unit(slug, tid, intent, export, path=None):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": [], "path": path or f"src/main/java/x/{export}.java",
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain", "feature": None,
                    "export": export, "project": slug, "intent": intent,
                    "ast_hints": {"package": "com.k", "implements": [], "dependencies": [],
                                   "methods": [{"signature": "go()", "returns": "void"}],
                                   "meters": [], "routes": [], "config": []}}

        cfg_intent = ("runtime configuration: spring.flyway.locations "
                      "filesystem:db/migrations read at boot")
        handler_intent = ("the inbound controller for POST /api/orders; no "
                          "scanning-registration annotation: it is registered only by the "
                          "wiring factory")

        def _errs(slug, tid, intent, export, path=None):
            u = unit(slug, tid, intent, export, path)
            return " | ".join(task_rules.plan_consistency([u], {tid: u}))

        # ---- K1: rule (r) fires on the profiled stack, SILENT on the unprofiled one.
        j_err = _errs("profj", "T2-801", cfg_intent, "application",
                      path="src/main/resources/application.yml")
        c_err = _errs("profc", "T2-802", cfg_intent, "application",
                      path="src/main/resources/application.yml")
        check("K1 the packaged-schema law is profile data: identical bytes refuse on the "
              "stack whose profile names the runner words and the packaged form, and stay "
              "SILENT on a stack with no profile - the refusal (and the silence) come from "
              "the skill file, never from a Python default",
              "CWD-relative" in j_err and "CWD-relative" not in c_err,
              f"java=({j_err[:120]}) cobol=({c_err[:120]})")

        # ---- K2: rule (x) fires via the profile's handler words; the unprofiled twin is
        #      silent (before the migration this was `!= 'java': continue` - a hardcoded
        #      gate in the law's body).
        h_j = _errs("profj", "T2-803", handler_intent, "OrdersController")
        h_c = _errs("profc", "T2-804", handler_intent, "OrdersController")
        check("K2 the handler-marker law refuses on the profiled stack and skips by "
              "DECLARED ABSENCE elsewhere - and the engine message quotes the profile's "
              "hint, not a framework name",
              "FORBIDS the stack's handler marker" in h_j and "handler marker" not in h_c
              and "WebFlux" not in h_j,
              f"java=({h_j[:140]}) cobol=({h_c[:120]})")

        # ---- K3: the is_database_task name-trigger is the profile's script naming.
        t_j = dict(gtask("T0-805", "V9Twin", 0, project="profj",
                         path="src/main/resources/db/ship/V9__twin.sql"), layer="root")
        t_c = dict(gtask("T0-806", "V9Twin", 0, project="profc",
                         path="src/main/resources/db/ship/V9__twin.sql"), layer="root")
        # NO 'migrations' segment -> only the profile's NAME pattern can recognise it
        check("K3 database-task recognition by script NAME is the profile's pattern: the "
              "versioned twin path is a database task for the stack that names V-scripts "
              "and not for the stack that declares none (word/structural triggers stay "
              "universal and unaffected)",
              tasks_mod.is_database_task(t_j) is True
              and tasks_mod.is_database_task(t_c) is False,
              f"profj={tasks_mod.is_database_task(t_j)} profc={tasks_mod.is_database_task(t_c)}")

        # ---- K5: the derived-graph cycle check (audit blocker, kernel integrity). The
        #      live shape: mutual pins became a dependsOn cycle through wiring AFTER
        #      per-record validation - the drain deadlocks and no gate saw it.
        def _rec(tid, deps):
            return {"id": tid, "project": "cycp", "stage": 2, "dependsOn": list(deps),
                    "path": f"src/main/java/c/{tid}.java", "kind": "code",
                    "layer": "domain", "targetAgent": "agent-coder", "intent": "unit " + tid,
                    "ast_hints": {"package": "com.c", "implements": [], "dependencies": [],
                                   "methods": [{"signature": "go()", "returns": "void"}]}}
        a, b = _rec("T2-970", ["T2-971"]), _rec("T2-971", ["T2-970"])
        cyc = " | ".join(task_rules.plan_consistency([a, b], {}))
        lin = " | ".join(task_rules.plan_consistency(
            [_rec("T2-972", ["T2-973"]), _rec("T2-973", [])], {}))
        check("K5 a dependsOn cycle in the DERIVED batch graph is refused at the batch with "
              "the exact chain and the break-one-direction remedy (pins become dependsOn "
              "mechanically, so per-record validation structurally cannot see it - the "
              "2026-12-09 audit deadlock class), while the acyclic twin passes the check",
              "dependency cycle" in cyc and "T2-970" in cyc and "T2-971" in cyc
              and "dependency cycle" not in lin,
              f"cyc=({cyc[:120]}) lin=({lin[:100]})")

        # ---- K6: prose meter claims join the structured table (z1's twin). The live
        #      dodge: move the off-plan claim out of ast_hints.meters (which z1 reads)
        #      into the intent (which nothing read) - the contract then promises a
        #      counter no unit registers.
        from plan_laws import _shared_literal_errors as _sle
        ghost = unit("kmet1", "T2-974",
                     "the updater counts chat.ghost.meter tagged outcome per write",
                     "GhostClaimer")
        ghost_errs = " | ".join(_sle([ghost], {ghost["id"]: ghost}))
        registered = dict(ghost)
        registered["ast_hints"] = dict(ghost["ast_hints"],
                                       meters=[{"name": "chat.ghost.meter", "duty": "owns"}])
        reg_errs = " | ".join(_sle([registered], {registered["id"]: registered}))
        check("K6 an intent that says a unit COUNTS a dotted meter name must match the "
              "structured table: prose-only claims are refused as promises no contract owns "
              "(the repair dodge closed), and the same sentence passes once one unit "
              "registers the name with duty 'owns'",
              "prose promise" in ghost_errs and "chat.ghost.meter" in ghost_errs
              and "prose promise" not in reg_errs,
              f"ghost=({ghost_errs[:130]}) reg=({reg_errs[:130]})")

        # ---- K4: the reintroduction guard (G5's sweep doctrine on the law surface).
        banned = ("flyway", "liquibase", "webflux", "@controller", "@restcontroller",
                  "requestmappinghandlermapping", "classpath:", "alembic", "typeorm",
                  "V\\d+__", "V*__*.sql", "schema-locations", "version_locations",
                  "script_location", "sql.init")
        offenders = []
        scan = sorted((SEC_REPO / "witness" / "task_contract").glob("*.py")) \
            + sorted((SEC_REPO / "witness" / "task_creation" / "plan_laws").glob("*.py")) \
            + [SEC_REPO / "witness" / "task_creation" / "plan_wiring.py"]
        for py in scan:
            if not py.is_file():
                continue
            for no, line in enumerate(py.read_text(encoding="utf-8").splitlines(), 1):
                low = line.lower()
                for word in banned:
                    if word in low:
                        offenders.append(f"{py.name}:{no} {word}")
        check("K4 no plan-law module carries stack vocabulary at all: the runner words, "
              "packaged form, handler markers and script naming live ONLY in tech-stack "
              "skill profiles (a re-introduced literal fails the suite the day it appears; "
              "the toolchain-axis tables stacks.py owns by its own contract are exempt)",
              not offenders, offenders[:6])
    finally:
        workspace.restore_project_root(root_prev)
        for f in seeded:
            f.unlink(missing_ok=True)
        shutil.rmtree(scratch, ignore_errors=True)
        for slug in ("profj", "profc"):
            (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").unlink(missing_ok=True)
