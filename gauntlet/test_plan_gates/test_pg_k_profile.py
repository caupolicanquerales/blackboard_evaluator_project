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
        for d in (settings.COMPLETE_DIR, settings.DOMAIN_DIR, settings.CONTEXT_MAP_DIR,
                  settings.QUEUE_DIR, settings.ERROR_DIR):
            d.mkdir(parents=True, exist_ok=True)
        for slug in ("profj", "profc", "profpy"):
            (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(
                json.dumps({"slug": slug,
                            "tech_stack": {"language": {"profj": "Java 21",
                                                       "profc": "Cobol-85",
                                                       "profpy": "Python 3.12"}[slug]}}),
                encoding="utf-8")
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

        # ---- K7: the config-scheduling trigger is profile words too - the stack's own
        #      holder annotation fires (b) on the profiled twin, nothing fires on the
        #      unprofiled one (the word "externalized config" alone is universal English).
        bind_j = _errs("profj", "T2-810",
                       "bind the datasource bounds through @ConfigurationProperties at boot",
                       "Bind")
        bind_c = _errs("profc", "T2-811",
                       "bind the datasource bounds through @ConfigurationProperties at boot",
                       "Bind")
        check("K7 a plan naming the stack's configuration holder must schedule the "
              "configuration document - refused when the PLANNED stack's profile declares "
              "that spelling, silent when it does not (the trigger vocabulary left the "
              "engine regex with the profile migration)",
              "operational configuration" in bind_j
              and "operational configuration" not in bind_c,
              f"java=({bind_j[:110]}) cobol=({bind_c[:110]})")

        # ---- K8: the registration guard for the UNION reader. A profile that forgets
        #      config_file_tails would make rules (b)/(b2)/(r) SILENTLY dormant for its
        #      stack - the one degradation the union design cannot self-detect. It fails
        #      here, the day the profile lands, and every declared tail is recognized
        #      END TO END through the real reader.
        probs = stack_profile.profiles_problems()
        from task_signals import _path_is_config_artifact
        tails_ok = all(_path_is_config_artifact("src/main/resources/x/" + t)
                       for prof in stack_profile._profiles().values()
                       for t in stack_profile.words(prof, "config_file_tails"))
        check("K8 every installed profile declares the required keys (languages + "
              "config_file_tails), claims no language twice, and every declared tail is "
              "recognized by the union reader - a filesystem-fact law cannot go dormant "
              "because a profile was shy (the alternative, a Python 'universal fallback', "
              "would be the central default this refactor exists to delete)",
              not probs and tails_ok and len(stack_profile._profiles()) >= 3,
              f"problems={probs[:3]} tails_ok={tails_ok}")

        # ---- K9: publisher/signal classification reads the PLANNED stack's forms; the
        #      undeclared stack keeps the legacy set (no drift for boards without a
        #      skill). Adding Rust's impl Stream or Go's (bool, error) is a profile
        #      entry from here on, never an engine edit.
        ret = "AsyncGenerator[Event]"
        py_hit = tasks_mod._returns_publisher(ret, "profpy")   # python profile declares it
        ja_hit = tasks_mod._returns_publisher(ret, "profj")    # java profile does not
        legacy = tasks_mod._returns_publisher(ret)             # unprofiled: legacy union
        sig_py = tasks_mod._returns_signal("bool", "profpy")   # python signal
        sig_ja = tasks_mod._returns_signal("bool", "profj")    # java spells boolean
        sig_le = tasks_mod._returns_signal("bool")             # legacy fallback
        check("K9 _returns_publisher/_returns_signal consult the planned stack's declared "
              "forms (the same return is a publisher for the python plan and not for the "
              "java one; 'bool' is a signal for python, 'boolean' for java), while an "
              "undeclared stack keeps the legacy set byte-for-byte - the last central "
              "list is now a fallback by DECLARATION, and the PUBLISHER_FORMS exemption "
              "expires when the compact unit schema carries the shape fields directly",
              py_hit and not ja_hit and legacy and sig_py and not sig_ja and sig_le,
              f"py={py_hit} ja={ja_hit} legacy={legacy} sig={sig_py}/{sig_ja}/{sig_le}")

        # ---- K4: the reintroduction guard (G5's sweep doctrine on the law surface).
        banned = ("flyway", "liquibase", "webflux", "@controller", "@restcontroller",
                  "requestmappinghandlermapping", "classpath:", "alembic", "typeorm",
                  "V\\d+__", "V*__*.sql", "schema-locations", "version_locations",
                  "script_location", "sql.init", "@configurationproperties",
                  "application.yml", "application.yaml", "application.properties",
                  "config.ts", "settings.py", "@injectable", "@component",
                  "testcontainers", "flux<boolean>", "mono<boolean>", "module provider",
                  "@service", "@value(", "configmodule", "basesettings",
                  "flux<", "observable<")
        # DECLARED, EXPIRING exemption (stage 3): the publisher/signal classification hub
        # (PUBLISHER_FORMS / SIGNAL_FORMS in task_identity) feeds the drain's frozen-pair
        # type checks at a depth that needs the structured-signature redesign first.
        # Naming the residue keeps the guard honest: it may only SHRINK at stage 3, and
        # every other file, and every other word, stays fully guarded.
        exempt = {("task_identity.py", w) for w in
                  ("flux<", "observable<", "flux<boolean>", "mono<boolean>",
                   "publisher<", "readablestream", "asyncgenerator", "asynciterable")}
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
                    if word in low and (py.name, word) not in exempt:
                        offenders.append(f"{py.name}:{no} {word}")
        check("K4 no plan-law module carries stack vocabulary at all: the runner words, "
              "packaged form, handler markers and script naming live ONLY in tech-stack "
              "skill profiles (a re-introduced literal fails the suite the day it appears; "
              "the toolchain-axis tables stacks.py owns by its own contract are exempt)",
              not offenders, offenders[:6])
        # ---- K11/K12: the verdict RECORDING law (2026-12-09 live): both the per-refusal
        #      echo and the final park reason filtered for lines STARTING "ERR" - a rule
        #      whose message phrases differently vanished from the operator's record (the
        #      park read "...--replan ai-chat-agent - " with the verdict cut). The shape
        #      of an error line belongs to its rule; the record must carry whatever lines
        #      stand, and the park must keep them.
        import plan_flow as _pf
        from argparse import Namespace as _NS
        from contextlib import redirect_stdout as _ro
        from io import StringIO as _SI

        class _ShapelessBackend:
            """writes a claim-clean draft, so the flow reaches the patched batch emit."""
            def run_planner(self, args, slug, context, message):
                path = task_queue.draft_path(slug, context)
                path.parent.mkdir(parents=True, exist_ok=True)
                tid = task_queue.next_task_id(2)
                path.write_text(json.dumps([{
                    "id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": [], "path": f"src/main/java/s/{context[:3]}{tid}.java",
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain", "feature": None,
                    "export": f"Shapeless{tid}", "project": slug,
                    "intent": f"Shapeless{tid} answers through the tabled methods only.",
                    "ast_hints": {"package": "com.s", "implements": [], "dependencies": [],
                                   "methods": [{"signature": "go()", "returns": "void"}],
                                   "meters": [], "routes": [], "config": []}}]),
                    encoding="utf-8")
                return True, ""

            def run_planner_repair(self, args, slug, message):
                return True, ""
        # K11 runs a real wave for the fixture domain: seed its lawful plan inputs the
        # same way the PLW wave module does (world board copies, wiped at module end).
        _src = SEC_REPO / "gauntlet" / "fixtures"
        for d in (settings.COMPLETE_DIR, settings.DOMAIN_DIR, settings.CONTEXT_MAP_DIR,
                  settings.QUEUE_DIR):
            d.mkdir(parents=True, exist_ok=True)
        for f in _src.glob("*-ai-chat-agent.json"):
            dst = (settings.COMPLETE_DIR if f.stem.startswith(
                ("execution-strategy", "security-spec", "performance-spec", "ai-spec"))
                else settings.DOMAIN_DIR if f.stem.startswith("domain-boundary")
                else settings.CONTEXT_MAP_DIR)
            shutil.copy(f, dst / f.name)
        for q in sorted(_src.glob("T0-*-ai-chat-agent.json")):
            shutil.copy(q, settings.QUEUE_DIR)
        _emit_backup = task_queue.emit_draft_batch
        _shapeless = ("ai-chat-agent: surface 'X query': AZ-99 is enforced by units "
                      "downstream but the entry unit neither pins it nor depends on it - "
                      "the guard is on no path (SHAPELESS-MARKER)")
        task_queue.emit_draft_batch = lambda slug, ctxs: _shapeless
        try:
            _buf = _SI()
            with _ro(_buf):
                ok_wave, why_wave = _pf._plan_domain_tasks(
                    _NS(replan=False, parallel=1), _ShapelessBackend(), "ai-chat-agent")
            echo = _buf.getvalue()
            check("K11 a refusal whose rule phrases WITHOUT the ERR prefix still reaches "
                  "BOTH the per-refusal echo and the final verdict text (routing may not "
                  "know its shape, but the record must carry it)",
                  "SHAPELESS-MARKER" in str(why_wave) and "SHAPELESS-MARKER" in echo,
                  f"reason=({str(why_wave)[:120]}) echo_has={('SHAPELESS-MARKER' in echo)}")
        finally:
            task_queue.emit_draft_batch = _emit_backup
        # K12: the park record must retain the verdict tail it was handed.
        import _lib
        long_reason = "the batch still refuses after 2 round(s); relaunch - " + \
                      ("ERR [T2-802]: guard unwired " * 40) + "PARKTAIL-MARKER"
        _lib.park("kprobe-role", "kprobe-key", {"f": "1"}, long_reason)
        _pk = _lib.parks_dir() / "kprobe-role.kprobe-key.json"
        _stored = json.loads(_pk.read_text(encoding="utf-8"))
        _pk.unlink(missing_ok=True)
        check("K12 the park record carries the full verdict it was given (the old 600-char "
              "cap cut the ERR tail the operator had to read; the cap now exceeds the "
              "flow's own [:5]-line composition, so no verdict line can be lost to it)",
              "PARKTAIL-MARKER" in _stored.get("reason", ""),
              f"stored_len={len(_stored.get('reason',''))} tail={'PARKTAIL-MARKER' in _stored.get('reason','')}")
    finally:
        workspace.restore_project_root(root_prev)
        for f in seeded:
            f.unlink(missing_ok=True)
        shutil.rmtree(scratch, ignore_errors=True)
        for slug in ("profj", "profc", "profpy"):
            (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").unlink(missing_ok=True)


def test_k_language_resolution_and_profile_schema(engine_world):
    import contextlib
    import io
    import importlib

    import attempt_ledger
    import ddd
    from task_creation.plan_laws import _structural

    check = engine_world.check
    stack_profile = importlib.import_module("stack_profile")

    # ---- K15: the G 2.1 language table. resolved -> canonical; None = warns, never refuses.
    table = {"Java 21": "java", "java21": "java", "Java/Kotlin": "java", "Kotlin": None,
             "Node.js 22": "typescript", "NodeJS": "typescript", "TypeScript 5": "typescript",
             "Python 3.12": "python", "python3": "python", "C#": None, "Go 1.22": None}
    got = {k: (stack_profile.resolve(k)[1] or None) for k in table}
    check("K15 the 11-row language table resolves as specified (versions, '.js', '/' lists, "
          "aliases); kotlin / c# / go resolve to no profile",
          got == table and all(bool(stack_profile.for_text(k)) == (v is not None)
                               for k, v in table.items()), str(got))

    # ---- K16/K17: profiles_problems catches a missing key and an uncompilable regex.
    real = stack_profile._profiles
    installed = real()

    def mutated(edit):
        copy = json.loads(json.dumps(installed))
        edit(copy["python-fastapi"])
        return lambda: copy

    try:
        stack_profile._profiles = mutated(lambda p: p.pop("writable_hint", None))
        missing = stack_profile.profiles_problems()
        stack_profile._profiles = mutated(lambda p: (p.pop("writable_hint", None),
                                                     p.setdefault("declared_absent", []).append("writable_hint")))
        declared = stack_profile.profiles_problems()
        stack_profile._profiles = mutated(lambda p: p.__setitem__("substrate_pattern", "(["))
        broken = stack_profile.profiles_problems()
    finally:
        stack_profile._profiles = real
    check("K16 profiles_problems is empty for the installed tree, flags a READ_KEYS key that is "
          "neither present nor in declared_absent, and accepts it once declared",
          stack_profile.profiles_problems() == []
          and any("writable_hint" in m for m in missing) and not declared,
          f"missing={missing} declared={declared}")
    check("K17 profiles_problems flags a regex key that does not compile",
          any("substrate_pattern" in m and "compile" in m for m in broken), str(broken))

    # ---- K18: every config_file_tails entry (and writable suffix) passes the gate.
    refused = []
    for name, prof in installed.items():
        for tail in stack_profile.words(prof, "config_file_tails"):
            for task in (
                    {"id": "x", "stage": settings.TDD_STAGE, "path": f"src/{tail}"},
                    {"id": "x", "stage": settings.TDD_STAGE, "path": f"src/{tail}",
                     "project": "k18-" + name}):
                if _structural._writable_channel_errors([task]):
                    refused.append(f"{name}:{tail}")
    check("K18 every config_file_tails entry of every profile passes _writable_channel_errors",
          not refused and bool(_structural._writable_channel_errors(
              [{"id": "x", "stage": settings.TDD_STAGE, "path": "src/template.mustache"}])),
          str(refused))

    # ---- K19/K20: seeded strategies for the database-family and the warning.
    slugs = {"k19j": "Java 21", "k19p": "Python 3.12", "k20c": "Cobol-85"}
    settings.COMPLETE_DIR.mkdir(parents=True, exist_ok=True)
    try:
        for slug, lang in slugs.items():
            (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(
                json.dumps({"slug": slug, "tech_stack": {"language": lang}}), encoding="utf-8")
        alembic = "src/alembic/versions/add_users.py"
        t_py = dict(gtask("T0-901", "AddUsers", 0, project="k19p", path=alembic), layer="root")
        t_j = dict(gtask("T0-902", "AddUsers", 0, project="k19j", path=alembic), layer="root")
        t_fly = dict(gtask("T0-903", "AddUsers", 0, project="k19j",
                           path="src/main/resources/db/migration/x.sql"), layer="root")
        check("K19 is_database_task reads profile.migration_dir_segments: alembic/versions/*.py "
              "is a database task for Python and not for Java; Java keeps its migration folder",
              tasks_mod.is_database_task(t_py) is True and tasks_mod.is_database_task(t_j) is False
              and tasks_mod.is_database_task(t_fly) is True,
              f"py={tasks_mod.is_database_task(t_py)} java={tasks_mod.is_database_task(t_j)} "
              f"flyway={tasks_mod.is_database_task(t_fly)}")

        def validate(slug):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                result = ddd.validate_strategy(slug)
            return out.getvalue(), result

        out_c, res_c = validate("k20c")
        out_j, _res_j = validate("k19j")
        ledger = attempt_ledger.read("strategy-k20c")
        check("K20 an unresolved declared language emits [warn ] + a `warned` ledger event "
              "without refusing (STRICT_STACK_RESOLUTION False); a resolved one stays silent",
              settings.STRICT_STACK_RESOLUTION is False and "[warn ]" in out_c
              and ledger.get("event") == "warned" and "resolves to no tech-stack" not in str(res_c)
              and "[warn ]" not in out_j and not attempt_ledger.read("strategy-k19j"),
              f"out={out_c[:100]!r} ledger={ledger} res={str(res_c)[:80]}")
    finally:
        for slug in slugs:
            (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").unlink(missing_ok=True)
            attempt_ledger.clear(f"strategy-{slug}")
