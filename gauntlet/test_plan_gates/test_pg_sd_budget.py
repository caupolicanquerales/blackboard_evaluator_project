"""test_plan_gates/test_pg_sd_budget.py: sections test_sd_token_budget_a, test_sd_token_budget_b (source order = the chain; the folder is the module)."""
from ._shared import (
    SEC_REPO,
    _te_export,
    json,
    settings,
    shutil,
    task_queue,
    tasks_mod,
    tdd_engine,
    test_gate,
)


def test_sd_token_budget_a(engine_world, monkeypatch):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- SD. the plan phase is a token budget: the batch shape and the intent wall (2026-11-18 audit).
    def sd_hints(pkg, methods=None, deps=None):
        return {"package": pkg, "implements": [], "dependencies": deps or [],
                "methods": methods or [{"signature": "go()", "returns": "void",
                                        "semantics": "true ran, false did not"}]}
    def sd_task(tid, stage, intent, export, deps=(), hints=None, path=None):
        rec = {"id": tid, "targetAgent": settings.STAGE_AGENTS[stage], "stage": stage,
               "dependsOn": list(deps), "path": path or f"src/main/java/m/{export}.java",
               "kind": settings.STAGE_KINDS[stage][0], "layer": "domain", "feature": None,
               "export": export, "intent": intent, "project": "mult"}
        if hints is not None:
            rec["ast_hints"] = hints
        return rec
    def sd_emit(*batches):
        """One --emit call over SEVERAL draft files, exactly as the per-context shape emits."""
        for folder in (settings.QUEUE_DIR, settings.ERROR_DIR):
            for stale in folder.glob("*-mult.json"):
                stale.unlink()
        files = []
        for position, batch in enumerate(batches, start=1):
            file = settings.ROOT / f"sd-draft-{position}.json"
            file.write_text(json.dumps(batch))
            files.append(str(file))
        return task_queue.emit_tasks(files)
    CONTEXT_A = [sd_task("T2-720", 2, "owns the writer", "Writer", hints=sd_hints("com.m.a"))]
    CONTEXT_B = [sd_task("T2-721", 2, "pins the writer across the file boundary", "Sender",
                         hints=sd_hints("com.m.b", deps=[{"type": "Writer", "task_id": "T2-720"}]))]
    rc_sd = sd_emit(CONTEXT_A, CONTEXT_B)
    check("SD1 per-context files still arrive as ONE batch: a pin whose producer lives in the other "
          "file resolves (the cross-context checks see the whole plan), so splitting the draft does not "
          "split the validation",
          rc_sd is None and (settings.QUEUE_DIR / "T2-720-mult.json").is_file()
          and (settings.QUEUE_DIR / "T2-721-mult.json").is_file(), str(rc_sd)[:220])
    rc_sd = sd_emit(CONTEXT_A, CONTEXT_A)
    check("SD1b one shared id space across the files: a duplicate in a sibling draft is refused, not "
          "silently queued twice",
          bool(rc_sd) and "already exists" in str(rc_sd), str(rc_sd)[:200])
    for folder in (settings.QUEUE_DIR, settings.ERROR_DIR):
        for stale in folder.glob("*-mult.json"):
            stale.unlink()
    long_intent = " ".join(f"word{i}" for i in range(181))
    short_intent = " ".join(f"word{i}" for i in range(180))
    wall = sd_task("T2-722", 2, long_intent, "Verbose", hints=sd_hints("com.m.c"))
    check("SD2 the intent wall bites at PLANNING (23,585 tokens of plan, 52% of them prose; the "
          "biggest single output turn on record 40,442 tokens) - and only at planning: a resumed board "
          "with an old long intent stays readable, the same phase-order discipline as every other "
          "planning-only rule",
          "intent runs to 181 words" in str(tasks_mod.validate(wall, {}, planning=True))
          and tasks_mod.validate(wall, {}, planning=False) is None
          and tasks_mod.validate(sd_task("T2-723", 2, short_intent, "JustUnder",
                                         hints=sd_hints("com.m.d")), {}, planning=True) is None,
          str(tasks_mod.validate(wall, {}, planning=True))[:120])
    _manifest_task = {"id": "T0-799", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
                      "dependsOn": [], "path": "pom.xml", "kind": "bootstrap", "layer": "root",
                      "feature": None, "export": "build-manifest",
                      "intent": "Move the verified pom.xml in place: add the security starter and "
                                "spring-security-test test-scoped; the parent owns versions.",
                      "project": "mult"}
    _bad_manifest = dict(_manifest_task, dependsOn=["T0-798"])
    check("SD7m the manifest record law is enforced at emit: a build-manifest task with its own "
          "dependsOn edge is refused (the engine queues the manifest; a session scheduling it "
          "re-opens the duplicate-family hole)",
          bool(tasks_mod.validate(_bad_manifest, {}, planning=True)),
          str(tasks_mod.validate(_bad_manifest, {}, planning=True))[:200])
    _sd_manifest = {"id": "T0-900", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
                    "dependsOn": [], "path": "pom.xml", "kind": "bootstrap", "layer": "root",
                    "feature": None, "export": "build-manifest", "intent": "move the verified pom",
                    "project": "mult"}
    (settings.QUEUE_DIR / "T0-900-mult.json").write_text(json.dumps(_sd_manifest))
    _sd_pending_manifest = tdd_engine._manifest_duty_pending("mult")
    (settings.QUEUE_DIR / "T0-900-mult.json").unlink()
    _sd_source = dict(_sd_manifest, path="src/main/java/m/Writer.java")
    (settings.QUEUE_DIR / "T0-900-mult.json").write_text(json.dumps(_sd_source))
    _sd_pending_source = tdd_engine._manifest_duty_pending("mult")
    (settings.QUEUE_DIR / "T0-900-mult.json").unlink()
    check("SD12m the manifest-duty deferral is a filesystem FACT: pending while the build-file "
          "record is queued, cleared when its path is a source file; a SCAFFOLD export on the "
          "same path is never a manifest duty (the skip-resume guard that billed zero sessions "
          "for an unbuilt manifest keys on exactly this predicate)",
          _sd_pending_manifest and not _sd_pending_source
          and tdd_engine._build_manifest_duty(_sd_manifest)
          and not tdd_engine._build_manifest_duty(
              dict(_sd_manifest, export=task_queue.SCAFFOLD_EXPORT)),
          f"manifest={_sd_pending_manifest} source={_sd_pending_source}")
    _orig_ext = test_gate.external_type_index
    _mp1 = test_gate.external_type_index = lambda root: {"DatabaseClient": ["org.springframework.r2dbc.core.DatabaseClient"]}
    monkeypatch.setattr(test_gate, 'external_type_index', _mp1)
    _hole_task = {"id": "T2-037", "project": "holeproj",
                  "path": "src/test/java/x/SliceTestSupport.java"}
    _hallucinated = {"verdict_version": 2, "status": "compile_error",
                     "missing_symbols": ["Parameters"], "member_demands": [],
                     "package_symbol_demands": [{"symbol": "Parameters",
                                                 "package": "org.springframework.r2dbc.core"}],
                     "blamed_files": ["R2dbcTelemetryRecordRepository.java"]}
    _unknown_pkg = {"verdict_version": 2, "status": "compile_error",
                    "missing_symbols": ["Ghost"], "member_demands": [],
                    "package_symbol_demands": [{"symbol": "Ghost", "package": "com.nosuch.pkg"}],
                    "blamed_files": ["A.java"]}
    _holes_hallucinated = tdd_engine._unresolvable_missing(_hallucinated, _hole_task)
    _holes_unknown = tdd_engine._unresolvable_missing(_unknown_pkg, _hole_task)
    _mp2 = test_gate.external_type_index = _orig_ext
    monkeypatch.setattr(test_gate, 'external_type_index', _mp2)
    check("SD8 a class located INSIDE an existing classpath package is a payload defect of the "
          "importing unit, never a scheduling hole (2026-11-18 live: a coder wrote import "
          "org.springframework.r2dbc.core.Parameters; javac located the symbol in a RESOLVABLE "
          "package - no task can export classes into someone else's library - yet the classifier "
          "aborted a healthy domain at task 8 of ~110 telling the operator to run closure.py; "
          "with the symbol discarded the established all-foreign-blame rule defers the bystander "
          "and charges the guilty unit's own gate), while a package the classpath never provides "
          "stays a possible hole, conservatively",
          _holes_hallucinated == [] and _holes_unknown == ["Ghost"])
    _sd12_task = {"id": "T2-019", "stage": 2, "project": "multk", "targetAgent": "agent-coder",
                  "kind": "code", "layer": "infrastructure", "feature": None,
                  "path": "src/main/java/x/R2dbcTelemetryRecordRepository.java",
                  "export": "com.x.R2dbcTelemetryRecordRepository", "dependsOn": [],
                  "intent": "append-only store adapter"}
    _sd12_peer = {"id": "T2-780", "stage": 2, "project": "multk", "targetAgent": "agent-coder",
                  "kind": "code", "layer": "application", "feature": None,
                  "path": "src/main/java/x/IngestPacketUseCase.java",
                  "export": "com.x.IngestPacketUseCase", "dependsOn": [], "intent": "the caller"}
    (settings.QUEUE_DIR / "T2-780-multk.json").write_text(json.dumps(_sd12_peer))
    (settings.QUEUE_DIR / "T2-019-multk.json").write_text(json.dumps(_sd12_task))
    _ext11 = test_gate.external_type_index
    _mp3 = test_gate.external_type_index = lambda root: {"DatabaseClient": ["org.springframework.r2dbc.core.DatabaseClient"]}
    monkeypatch.setattr(test_gate, 'external_type_index', _mp3)
    _sd12_result = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                    "missing_symbols": ["Parameters", "LATE"], "bean_demands": [],
                    "problem_kinds": [{"file": "R2dbcTelemetryRecordRepository.java", "line": 13,
                                       "kind": "missing-symbol"},
                                      {"file": "IngestPacketUseCase.java", "line": 84,
                                       "kind": "missing-symbol"}],
                    "blamed_files": ["R2dbcTelemetryRecordRepository.java",
                                     "IngestPacketUseCase.java"],
                    "package_symbol_demands": [{"symbol": "Parameters",
                                                "package": "org.springframework.r2dbc.core"}],
                    "member_demands": [{"member": "LATE", "owner": "ValidationStatus",
                                        "kind": "variable"}],
                    "excerpt": ["[ERROR] /x/R2dbcTelemetryRecordRepository.java:[13,38] cannot find symbol"]}
    _sd12_charged = tdd_engine._blocked_by_peers(_sd12_result, _sd12_task)
    _sd12_control = json.loads(json.dumps(_sd12_result))
    _sd12_control["package_symbol_demands"][0]["package"] = "com.nosuch.library"
    _sd12_control["missing_symbols"] = ["Ghost"]
    _sd12_deferred = tdd_engine._blocked_by_peers(_sd12_control, _sd12_task)
    _mp4 = test_gate.external_type_index = _ext11
    monkeypatch.setattr(test_gate, 'external_type_index', _mp4)
    for _stale in (settings.QUEUE_DIR / "T2-780-multk.json", settings.QUEUE_DIR / "T2-019-multk.json"):
        _stale.unlink()
    check("SD12 the own-file import of a class that an EXISTING library package does not provide "
          "is charged to the file's owner even while a peer's blamed file keeps the cascade rule "
          "true (2026-11-18 live: Parameters at line 13 of R2dbcTelemetryRecordRepository.java - "
          "T2-019's own file - was starved by the ANY-foreign defer because IngestPacketUseCase "
          "belonged to T2-017; consumed stayed 0 and the domain stuck forever on 75 blocked); a "
          "package the classpath never provides does not prove a hallucinated import and keeps the "
          "classic defer",
          _sd12_charged is False and _sd12_deferred is True)


def test_sd_token_budget_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _sd13_root = SEC_REPO / "gauntlet" / ".sd13-fork-corruption"
    _sd13_reports = _sd13_root / "target" / "surefire-reports"
    _sd13_reports.mkdir(parents=True, exist_ok=True)
    _sd13_dump = _sd13_reports / "2026-11-18T17-11-37_934-jvmRun1.dumpstream"
    _sd13_dump.write_text("# Created at 2026-11-18T17:11:39.227\nTruncated class file\n")
    _sd13_detected = test_gate._fork_boot_corruption(_sd13_root)
    _sd13_dump.unlink()
    _sd13_clean = test_gate._fork_boot_corruption(_sd13_root)
    # (2026-11-25 review fix) the SAME wound in the other stacks: a Gradle fork crash
    # reports under build/test-results, and a killed tsc build leaves a TRUNCATED
    # .tsbuildinfo that poisons every later run before any test exists
    (_sd13_root / "build" / "test-results").mkdir(parents=True)
    _sd13_gradle = _sd13_root / "build" / "test-results" / "attach-jvmRun1.dumpstream"
    _sd13_gradle.write_text("Error while running fork\n")
    _sd13_gradle_detected = test_gate._fork_boot_corruption(_sd13_root)
    _sd13_gradle.unlink()
    _sd13_tsinfo = _sd13_root / "tsconfig.tsbuildinfo"
    _sd13_tsinfo.write_text("{\"program\": {\"half-wri")
    _sd13_tsc_detected = test_gate._fork_boot_corruption(_sd13_root)
    _sd13_healed = test_gate.heal_interrupted_build(_sd13_root)
    _sd13_after_heal = test_gate._fork_boot_corruption(_sd13_root)
    shutil.rmtree(_sd13_root, ignore_errors=True)
    check("SD13 the engine recognizes a FORK BOOT death on corrupted build output as a tooling "
          "wound, not a verdict (2026-11-18 live: an operator SIGTERM during an mvn build left a "
          "truncated .class; every forked JVM then died before running a single test - status=error, "
          "tests=0 - and the wave/memo/ledger machinery laundered that empty verdict into a tree-wide "
          "fact, charging units and closing 'informed' replays on a failure nobody's code caused): "
          "the detector reads the surefire dumpstreams and distinguishes wound from clean; "
          "the SAME wound via Gradle's build/test-results dumps or a truncated TypeScript "
          "incremental cache is recognized too, and heal_interrupted_build deletes every "
          "regenerable output that exists (2026-11-25 review fix - the recovery was "
          "Maven-only, a SIGTERM inside a gradle/tsc build became a phantom board-wide "
          "defect)",
          _sd13_detected and not _sd13_clean
          and _sd13_gradle_detected and _sd13_tsc_detected
          and "tsconfig.tsbuildinfo" in _sd13_healed and not _sd13_after_heal)
    _sd14_err = settings.ERROR_DIR / "T2-791-multipoison.json"
    _sd14_err.write_text(json.dumps({"id": "T2-791", "error": "test gate: ... [WOVEN-CLEAN: payload "
                                     "compiles and the suite completes with it in the tree]"}))
    _sd14_behavioral = tdd_engine._source_is_proven_poison("T2-791")
    _sd14_err.write_text(json.dumps({"id": "T2-791", "error": "dependsOn T2-790 not resolvable"}))
    _sd14_cascade = tdd_engine._source_is_proven_poison("T2-791")
    _sd14_err.write_text(json.dumps({"id": "T2-791", "error": "test gate: status=compile_error; ..."}))
    _sd14_real_poison = tdd_engine._source_is_proven_poison("T2-791")
    _sd14_err.unlink()
    check("SD14 a cascade-quarantined dependent keeps its woven payload unless the BLOCKER's "
          "own evidence proves tree-breaking poison: a WOVEN-CLEAN behavioral failure and a "
          "scheduling-cascade line are NOT poison, a real compile break is (2026-11-18: every "
          "revert of a cascade victim re-poisoned the compile - one quarantine became forty "
          "blocked units; judged on the function's verdicts, not on source greps of the caller)",
          not _sd14_behavioral and not _sd14_cascade and _sd14_real_poison,
          f"behavioral={_sd14_behavioral} cascade={_sd14_cascade} real={_sd14_real_poison}")
    check("SD9 the demand-owner grammar covers every javac spelling of the surface (nested "
          "OUTER.Inner, package-qualified, simple) - the exact owner!=export comparison charged "
          "nobody for a constant demanded on TelemetryEvent.Type and 75 units deferred on each "
          "other in a two-node deferral cycle (caller defers: symbol miss = cascade; callee "
          "defers: all blamed files foreign), while a package never on the classpath is still "
          "nobody's type",
          tdd_engine._owner_matches_export("TelemetryEvent.Type", _te_export)
          and tdd_engine._owner_matches_export("com.x.TelemetryEvent.Type", _te_export)
          and tdd_engine._owner_matches_export("com.x.TelemetryEvent", _te_export)
          and tdd_engine._owner_matches_export("TelemetryEvent", _te_export)
          and not tdd_engine._owner_matches_export("OtherEvent.Type", _te_export)
          and not tdd_engine._owner_matches_export("com.other.Helper", _te_export))
    _sd9_peer = {"id": "T2-777", "targetAgent": "agent-coder", "stage": 2, "dependsOn": [],
                 "path": "src/main/java/x/Caller.java", "kind": "code", "layer": "domain",
                 "feature": None, "export": "com.x.Caller", "intent": "calls the enum constant",
                 "project": "mult9"}
    _sd9_self = {"id": "T2-778", "targetAgent": "agent-coder", "stage": 2, "dependsOn": [],
                 "path": "src/main/java/x/Color.java", "kind": "code", "layer": "domain",
                 "feature": None, "export": "com.x.Color", "intent": "the enum itself",
                 "project": "mult9"}
    (settings.QUEUE_DIR / "T2-777-mult9.json").write_text(json.dumps(_sd9_peer))
    _sd9_result = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                   "missing_symbols": ["LATE"],
                   "member_demands": [{"owner": "com.x.Color", "kind": "variable", "member": "LATE"}],
                   "problem_kinds": [], "bean_demands": [],
                   "blamed_files": ["Caller.java"],
                   "excerpt": ["[ERROR] /x/Caller.java:[7,99] cannot find symbol"]}
    _sd9_method = json.loads(json.dumps(_sd9_result))
    _sd9_method["member_demands"][0]["kind"] = "method"
    _sd9_blocked_const = tdd_engine._blocked_by_peers(_sd9_result, _sd9_self)
    _sd9_blocked_method = tdd_engine._blocked_by_peers(_sd9_method, _sd9_self)
    (settings.QUEUE_DIR / "T2-777-mult9.json").unlink()
    check("SD9 a javac-proven MEMBER (variable/property) demanded on this unit's own exported "
          "type is charged to the type's owner even when every blamed file is a peer's call site "
          "(the constant cannot be repaired at the caller - deferring the owner while the caller "
          "also defers is the cycle that blocked all 75 units live 2026-11-18), while a METHOD "
          "demand keeps the seed-002 rule (its spelling is proven only by the callers' own-file "
          "attempts, so the callee still waits)",
          _sd9_blocked_const is False and _sd9_blocked_method is True)
