"""test_plan_gates/test_pg_g.py: sections test_g_api_contract_table, test_g11_emit_refusals (source order = the chain; the folder is the module)."""
from ._shared import (
    draft,
    emit,
    gtask,
    json,
    settings,
    task,
    task_queue,
    tasks_mod,
)


def test_g_api_contract_table(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    PROVIDER_HINTS = {"package": "com.demo.cfg", "implements": [], "dependencies": [],
                      "methods": [{"signature": "window()", "returns": "Duration"}]}
    provider = dict(task(tid="T2-704", export="Cfg", deps=()), ast_hints=PROVIDER_HINTS)
    (providers := settings.ROOT / "blackboard" / "draft-g0.json").write_text(json.dumps([provider]))
    check("G0 provider lands", task_queue.emit_tasks([str(providers)]) is None)
    HINTS = {"package": "com.demo.ledger", "implements": ["UseCase"],
             "dependencies": [{"type": "Cfg", "task_id": "T2-704"}],
             "methods": [{"signature": "record(SampleEvent e)", "returns": "Mono<Receipt>"}]}
    full2 = dict(task(tid="T2-700", export="Service", deps=()), ast_hints=HINTS)
    check("G1 complete contract table accepted at planning",
          tasks_mod.validate(full2, {}, planning=True) is None,
          str(tasks_mod.validate(full2, {}, planning=True)))
    check("G2 stage-2 task without the table refused at planning",
          "ast_hints" in str(tasks_mod.validate(task(tid="T2-701", export="Svc2", deps=()),
                                                {}, planning=True)))
    check("G3 resume mode still loads the legacy 11-key task",
          tasks_mod.validate(task(tid="T2-702", export="Svc3", deps=()), {}, planning=False) is None)
    no_surf = dict(full2); no_surf["ast_hints"] = {**HINTS, "methods": []}
    check("G4 implements-without-methods refused (single API truth)",
          "methods" in str(tasks_mod.validate(no_surf, {}, planning=True)))
    unpinned = dict(full2); unpinned["ast_hints"] = {**HINTS, "dependencies": ["Cfg"]}
    check("G5 unpinned collaborator refused",
          "dependencies" in str(tasks_mod.validate(unpinned, {}, planning=True)))
    draft.write_text(json.dumps([full2]))
    rc_g = task_queue.emit_tasks([str(draft)])
    check("G6 end-to-end emit accepts the compliant task",
          rc_g is None and (settings.QUEUE_DIR / "T2-700-p.json").is_file(), str(rc_g))
    bare = dict(task(tid="T2-703", export="Svc4", deps=()))
    draft.write_text(json.dumps([bare]))
    rc_g2 = task_queue.emit_tasks([str(draft)])
    check("G7 emit refuses the prose-only plan (the seed-002 shape)",
          bool(rc_g2) and "ast_hints" in str(rc_g2)
          and not (settings.QUEUE_DIR / "T2-703-p.json").is_file(), str(rc_g2))
    # cross-task: a pinned producer MUST spell its surface (the TelemetryProperties case)
    empty_provider = dict(task(tid="T2-705", export="Props", deps=()),
                          ast_hints={"package": "com.demo.cfg", "implements": [],
                                     "dependencies": [], "methods": []})
    consumer = dict(task(tid="T2-706", export="User", deps=("T2-705",)),
                    ast_hints={"package": "com.demo.app", "implements": [],
                               "dependencies": [{"type": "Props", "task_id": "T2-705"}],
                               "methods": [{"signature": "run()", "returns": "void"}]})
    draft.write_text(json.dumps([empty_provider, consumer]))
    rc_x = task_queue.emit_tasks([str(draft)])
    check("G8 pinned producer with empty methods refuses the whole batch",
          bool(rc_x) and "T2-705" in str(rc_x) and "methods is empty" in str(rc_x), str(rc_x))
    fixed_provider = dict(empty_provider)
    fixed_provider["ast_hints"] = {**fixed_provider["ast_hints"],
                                   "methods": [{"signature": "windowSeconds()", "returns": "long"}]}
    draft.write_text(json.dumps([fixed_provider, consumer]))
    rc_ok = task_queue.emit_tasks([str(draft)])
    check("G9 batch lands once the producer spells its surface",
          rc_ok is None and (settings.QUEUE_DIR / "T2-705-p.json").is_file(), str(rc_ok))
    dangling = dict(task(tid="T2-707", export="Later", deps=()),
                    ast_hints={"package": "com.demo.app", "implements": [],
                               "dependencies": [{"type": "Ghost", "task_id": "T2-899"}],
                               "methods": [{"signature": "go()", "returns": "void"}]})
    draft.write_text(json.dumps([dangling]))
    rc_d = task_queue.emit_tasks([str(draft)])
    check("G10 dangling collaborator pin refused at emit",
          bool(rc_d) and "T2-899" in str(rc_d), str(rc_d))


def test_g11_emit_refusals(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    global hints
    def encoding_pair(pid, param_type, test_intent):
        hints = {"package": "com.demo.ing", "implements": [], "dependencies": [],
                 "methods": [{"signature": f"receive({param_type} body)", "returns": "void"}]}
        # the (c) encoding law is profile-driven since 2026-12-09: the fixture declares
        # the planned stack (same minimal lawful shape as X6) so Flux</List< are shaped.
        (settings.COMPLETE_DIR / f"execution-strategy-{pid}.json").write_text(json.dumps(
            {"slug": pid, "tech_stack": {"language": "Java 21"},
             "observability": {"correlation_key": "traceId", "step_logs": ["rcv applied"],
                               "audit_trail": "audit record",
                               "metrics": [{"name": "rcv.applied", "tags": ["outcome"],
                                            "counts": "rcv applied"}],
                               "export": "meter registry"}}), encoding="utf-8")
        t1 = gtask(f"T1-{pid}", "ReceiverTest", 1,
                   path=f"src/test/java/ing/ReceiverTest.java", intent=test_intent,
                   project=pid, hints=hints)
        t2 = gtask(f"T2-{pid}", "Receiver", 2, deps=(f"T1-{pid}",), project=pid, hints=hints)
        t2["observability"] = {"step_logs": ["rcv applied"]}
        return [t1, t2]
    rc = emit(encoding_pair("740", "Flux<EventDto>", "POSTs a JSON array of DTOs, expects 202"))
    check("G11 Flux request parameter vs 'JSON array' test intent REJECTED at emit (D2)",
          bool(rc) and "streamed" in str(rc), str(rc))
    rc = emit(encoding_pair("741", "Flux<EventDto>", "sends streamed JSON documents, one per line"))
    check("G12 aligned pair accepted: Flux + streamed-document wording",
          rc is None and (settings.QUEUE_DIR / f"T2-741-741.json").is_file(), str(rc))
    rc = emit(encoding_pair("742", "List<EventDto>", "POSTs a single JSON array of DTOs"))
    check("G13 aligned pair accepted: List + array wording",
          rc is None, str(rc))
    rc = emit(encoding_pair("743", "List<EventDto>", "POSTs streamed JSON documents"))
    check("G14 List request parameter vs streamed-documents intent REJECTED",
          bool(rc) and "streamed documents" in str(rc), str(rc))
    HINT_NO_METHODS = {"package": "com.demo.cfg", "implements": [], "dependencies": [],
                       "methods": [{"signature": "reorderWindow()", "returns": "Duration"}]}
    # (b)'s trigger vocabulary lives in the stack profile now (config_trigger_pattern) -
    # the cfgp fixture declares its planned stack, the same fact the real board carries.
    (settings.COMPLETE_DIR / "execution-strategy-cfgp.json").write_text(json.dumps(
        {"slug": "cfgp", "tech_stack": {"language": "Java 21"},
         "observability": {"correlation_key": "traceId", "step_logs": ["cfg applied"],
                           "audit_trail": "audit record",
                           "metrics": [{"name": "cfg.applied", "tags": ["outcome"],
                                        "counts": "cfg applied"}],
                           "export": "meter registry"}}), encoding="utf-8")
    cfg_only = gtask("T2-744", "IngestService", 2, project="cfgp", hints=HINT_NO_METHODS,
                     intent="bind operational values through @ConfigurationProperties")
    cfg_only["observability"] = {"step_logs": ["cfg applied"]}
    rc = emit([cfg_only])
    check("G15 config-duty without a config unit REJECTED (the holder spelling comes from "
          "the stack profile, the duty law from the engine)",
          bool(rc) and "runtime configuration document" in str(rc), str(rc)[:200])
    cfg_ok = [dict(cfg_only),
              gtask("T2-745", "application", 2, project="cfgp", hints=HINT_NO_METHODS,
                    path="src/main/resources/application.yml",
                    intent="runtime configuration: reorder-window=60s and metric bounds exactly as "
                           "the seed states them (literal values live here, nowhere else)")]
    # the floor step has exactly ONE owner (the claim law): cfg_only carries it already
    draft2 = settings.ROOT / "blackboard" / "draft-g15.json"
    draft2.write_text(json.dumps(cfg_ok))
    rc = task_queue.emit_tasks([str(draft2)])
    check("G16 same plan accepted once the config unit is scheduled with the literals",
          rc is None and (settings.QUEUE_DIR / "T2-745-cfgp.json").is_file(), str(rc))
    orphan_file = gtask("T2-746", "Writer", 2, project="ownp",
                        hints=dict(HINT_NO_METHODS, files=["application.yml"]),
                        intent="store events and provide the retention entries")
    rc = emit([orphan_file])
    check("G17 a typed `ast_hints.files` artifact no task path owns is REJECTED (M5: the intent "
          "prose is no longer scraped for file names)",
          bool(rc) and "no task path owns" in str(rc), str(rc))
    # G17b the OWNING side of the same join (2026-12-09 live burn): an intent that names
    # an artifact the queue ALREADY owns must pass even when the authored spell differs in
    # case. The join lowercased the owned paths but compared the raw token - every lawful
    # Flyway V-name refused "no task path owns it" while the real owner sat in the queue,
    # and each repair round billed to dodge the phantom. The owner is a stage-0 record
    # (the .sql channel the board's path law reserves for bootstrap exports).
    _case_owner = dict(gtask("T0-750", "V4CreateRunningSummaries", 0, project="casep",
                             path="src/main/resources/db/migration/V4__create_running_summaries.sql",
                             intent="schema migration V4 creating the running summaries table"),
                       layer="root")
    check("G17b-pre the stage-0 owner of the uppercase artifact lands (the join's index side)",
          emit([_case_owner]) is None and (settings.QUEUE_DIR / "T0-750-casep.json").is_file())
    _case_ref = gtask("T2-751", "Summaries", 2, deps=("T0-750",), project="casep",
                      hints=HINT_NO_METHODS,
                      intent="write summaries into the table defined by "
                             "db/migration/V4__create_running_summaries.sql")
    rc = emit([_case_ref])
    check("G17b intent naming an OWNED file artifact in its authored CASE (uppercase V-migration) "
          "accepted - the join normalizes BOTH sides alike; the unowned refusal (G17) still fires",
          rc is None, str(rc))
    sample_hints = {"package": "com.demo.dom", "implements": [], "dependencies": [],
                    "methods": [{"signature": "TelemetrySample(String deviceId, String status)",
                                 "returns": ""}]}
    null_plain = gtask("T2-747", "TelemetrySample", 2, project="nullp", hints=sample_hints,
                       intent="value object; compact constructor rejects blank deviceId and null status")
    rc = tasks_mod.validate(null_plain, {}, planning=True)
    check("G18 null-rejecting intent without semantics notes REJECTED (D1)",
          bool(rc) and "semantics" in str(rc), str(rc))
    null_marked = dict(null_plain)
    null_marked["ast_hints"] = {**sample_hints, "methods": [
        {**sample_hints["methods"][0],
         "semantics": "status is never null: pre-validation state is TelemetryStatus.UNVALIDATED, "
                      "the constant this unit ships"}]}
    check("G19 same contract accepted once semantics name the initial state",
          tasks_mod.validate(null_marked, {}, planning=True) is None,
          str(tasks_mod.validate(null_marked, {}, planning=True)))
    check("G20 methods entries stay shape-checked: unknown keys refused",
          "signature" in str(tasks_mod.validate_ast_hints(
              {**sample_hints, "methods": [{"signature": "go()", "returns": "void", "note": "x"}]})))
