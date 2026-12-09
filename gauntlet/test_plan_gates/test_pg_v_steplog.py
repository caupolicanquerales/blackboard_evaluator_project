"""test_plan_gates/test_pg_v_steplog.py: sections test_v_step_log_claims_a, test_v_step_log_claims_b, test_v_step_log_claims_c, test_v_step_log_claims_d (source order = the chain; the folder is the module)."""
from ._shared import (
    FULL_FLOOR,
    attempt_ledger,
    ddd,
    emit,
    gtask,
    json,
    plan_obligations,
    plan_wave,
    settings,
    sl_hints,
    task,
)


def test_v_step_log_claims_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- V. strategy step-log CLAIM coverage (2026-11-13: 5 planned, 0 owned, 0 logged,
    #    every gate green - vocabulary overlap proves nothing, a claim field can) ---------
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-sl.json").write_text(json.dumps(
        {"slug": "sl", "observability": {
            "correlation_key": "requestId",
            "step_logs": ["order accepted (outcome)", "stock reserved"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp",
                                              "correlationId"],
                            "port": "AuditTrail.record(AuditEntry)"},
            "metrics": [{"name": "orders.accepted", "type": "counter", "tags": ["outcome"]},
                        {"name": "stock.reserved", "type": "counter", "tags": []}],
            "export": {"logs": "structured ecs file sink", "metrics": "scrape endpoint",
                       "dependency_rule": "boot passes with the collector absent"}}}))
    sl_task = gtask("T2-790", "Orders", 2, project="sl", hints=sl_hints)
    rc_v = emit([sl_task])
    check("V1 a strategy promising step logs with ZERO claiming units is REJECTED at emit",
          bool(rc_v) and "claimed by NO stage-2 unit" in str(rc_v), str(rc_v))
    own_a = dict(gtask("T2-791", "Orders2", 2, project="sl", hints=sl_hints))
    own_a["observability"] = {"step_logs": ["Order Accepted (outcome)"]}   # normalized match
    own_b = dict(gtask("T2-792", "Stock2", 2, project="sl", hints=sl_hints))
    own_b["observability"] = {"step_logs": ["stock reserved"]}
    rc_v = emit([own_a, own_b])
    check("V2 full verbatim coverage (case/space-normalized) ACCEPTS the batch",
          rc_v is None and (settings.QUEUE_DIR / "T2-791-sl.json").is_file(), str(rc_v))
    own_c = dict(gtask("T2-793", "Ghost2", 2, project="sl", hints=sl_hints,
                       deps=("T2-791",)))
    own_c["observability"] = {"step_logs": ["ghost logged"]}
    rc_v = emit([own_c])
    check("V3 claiming a step log the strategy never planned is REJECTED",
          bool(rc_v) and "never planned" in str(rc_v), str(rc_v))
    dup_a = dict(gtask("T2-794", "DupA", 2, project="sl", hints=sl_hints))
    dup_a["observability"] = {"step_logs": ["order accepted (outcome)"]}
    dup_b = dict(gtask("T2-795", "DupB", 2, project="sl", hints=sl_hints))
    dup_b["observability"] = {"step_logs": ["order accepted (outcome)"]}
    rc_v = emit([dup_a, dup_b])
    check("V4 a double-claimed step log names both rivals and is REJECTED",
          bool(rc_v) and "exactly" in str(rc_v) and "one owner" in str(rc_v), str(rc_v))
    no_obs = gtask("T2-796", "Plain", 2, project="legacy", hints=sl_hints)
    check("V5 projects WITHOUT a promised step-log surface skip the rule (legacy-safe)",
          emit([no_obs]) is None)
    # V6 (live 2026-11-16 09:50): phase 1 emits the stage-0 scaffold task BEFORE any
    # decomposition exists. With claims demanded there, T0 is unemittable by construction -
    # the architect burned 19 calls (budget 12) and the run died [fatal] no scaffold task.
    # The floor check must STILL fire on a stage-0-only emit; only the claim layer waits.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-phase.json").write_text(
        json.dumps({"slug": "phase", "observability": FULL_FLOOR}))
    t0_phase = gtask("T0-801", "Scaffold", 0, project="phase")
    t0_phase["layer"] = "root"
    rc_v = emit([t0_phase])
    check("V6 a stage-0-only emit with ZERO stage-2 tasks on the board is ACCEPTED "
          "(phase-order hole: claims demanded before decomposition can exist killed the run)",
          rc_v is None and (settings.QUEUE_DIR / "T0-801-phase.json").is_file(), str(rc_v))


def test_v_step_log_claims_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    rc_v = emit([gtask("T2-802", "Unclean", 2, project="phase", hints=sl_hints)])
    check("V6b the first stage-2 emit arms the claim gate: an unclaimed step log is REJECTED",
          bool(rc_v) and "claimed by NO stage-2 unit" in str(rc_v), str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-nofloor.json").write_text(
        json.dumps({"slug": "nofloor", "bounded_contexts": ["x"]}))
    t0_nofloor = gtask("T0-803", "ScaffoldB", 0, project="nofloor")
    t0_nofloor["layer"] = "root"
    rc_v = emit([t0_nofloor])
    check("V6c the FLOOR layer is not weakened: a stage-0 emit whose strategy on disk has "
          "no observability object is still REJECTED (the agent CAN fix that in-session)",
          bool(rc_v) and "NO `observability` object" in str(rc_v), str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-resume.json").write_text(
        json.dumps({"slug": "resume", "observability": FULL_FLOOR}))
    _gap_a = plan_obligations.strategy_phase_gaps(["resume"])
    t0_ok = gtask("T0-805", "Scaffold", 0, project="resume")
    t0_ok["layer"] = "root"
    emit([t0_ok])
    _gap_b = plan_obligations.strategy_phase_gaps(["resume"])
    check("V9 a strategy on disk with NO scaffold task reads as an OPEN phase-1 gap (the "
          "resume state after V6's incident no longer silently skips then dies [fatal])",
          _gap_a == ["resume"] and _gap_b == [], f"{_gap_a} {_gap_b}")
    # V10+ (live 2026-11-16 10:15): the plan pinned the driver package `...intake.interface`
    # - a Java reserved word. The weaver can never render it, the frozen test can never
    # compile: 3 units + 3 evaluators quarantined, ~6 coder sessions spent on an
    # unfixable contract. Reserved segments must die at EMIT, in the planned language.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-kw.json").write_text(json.dumps(
        {"slug": "kw", "tech_stack": {"language": "Java 21"},
         "observability": FULL_FLOOR}))
    kw_hints = {"package": "com.demo.kw.interface", "implements": [], "dependencies": [],
                "methods": [{"signature": "go()", "returns": "void"}]}
    kw_bad = gtask("T2-810", "com.demo.kw.interface.Resp", 2, project="kw", hints=kw_hints)
    kw_bad["path"] = "src/main/java/com/demo/kw/interface/Resp.java"
    kw_bad["observability"] = {"step_logs": ["packet received (IngressPacket)"]}
    rc_v = emit([kw_bad])
    check("V10 a stage-2 task whose package segment is reserved in the PLANNED language "
          "(Java `interface`) is REFUSED at emit naming the field and the word",
          bool(rc_v) and "reserved words" in str(rc_v) and "interface" in str(rc_v), str(rc_v))
    kw_ok = json.loads(json.dumps(kw_bad))
    kw_ok["id"] = "T2-811"
    kw_ok["ast_hints"]["package"] = "com.demo.kw.api"
    kw_ok["export"] = "com.demo.kw.api.Resp"
    kw_ok["path"] = "src/main/java/com/demo/kw/api/Resp.java"
    rc_v = emit([kw_ok])
    check("V10b the renamed segment (api) is ACCEPTED - the gate refuses only the collision",
          rc_v is None, str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-py.json").write_text(json.dumps(
        {"slug": "py", "tech_stack": {"language": "Python 3.12"},
         "observability": {**FULL_FLOOR, "step_logs": ["x done"]}}))
    py_bad = gtask("T2-812", "app.src.lambda.handler", 2, project="py", hints={
        "package": "app.src.lambda", "implements": [], "dependencies": [],
        "methods": [{"signature": "go()", "returns": "None"}]})
    py_bad["path"] = "src/app/src/lambda/handler.py"
    py_bad["observability"] = {"step_logs": ["x done"]}
    rc_v = emit([py_bad])
    check("V11 the gate follows the strategy's language: `lambda` is reserved in Python "
          "and refused there, and PATH segments are checked too",
          bool(rc_v) and "lambda" in str(rc_v), str(rc_v))


def test_v_step_log_claims_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    py_ok = gtask("T2-813", "app.src.core.handler", 2, project="py", hints={
        "package": "app.src.core", "implements": [], "dependencies": [],
        "methods": [{"signature": "go()", "returns": "None"}]})
    py_ok["path"] = "src/app/src/core/handler.py"
    py_ok["observability"] = {"step_logs": ["x done"]}
    rc_v = emit([py_ok])
    check("V11b a legal Python path/package pair is ACCEPTED", rc_v is None, str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-ctx.json").write_text(json.dumps(
        {"slug": "ctx", "tech_stack": {"language": "Java 21"},
         "observability": {**FULL_FLOOR, "step_logs": ["x done"]}}))
    ctx_task = gtask("T2-814", "com.demo.ctx.record.Handler", 2, project="ctx", hints={
        "package": "com.demo.ctx.record", "implements": [], "dependencies": [],
        "methods": [{"signature": "go()", "returns": "void"}]})
    ctx_task["path"] = "src/main/java/com/demo/ctx/record/Handler.java"
    ctx_task["observability"] = {"step_logs": ["x done"]}
    rc_v = emit([ctx_task])
    check("V12 CONTEXTUAL Java identifiers stay legal (record/var/yield are NOT reserved "
          "words - over-refusing a valid plan is the same defect wearing the other uniform)",
          rc_v is None, str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-nolang.json").write_text(
        json.dumps({"slug": "nolang", "observability": {**FULL_FLOOR,
                                                        "step_logs": ["x done"]}}))
    nl_task = gtask("T2-815", "com.demo.nl.interface.X", 2, project="nolang", hints={
        "package": "com.demo.nl.interface", "implements": [], "dependencies": [],
        "methods": [{"signature": "go()", "returns": "void"}]})
    nl_task["path"] = "src/main/java/com/demo/nl/interface/X.java"
    nl_task["observability"] = {"step_logs": ["x done"]}
    rc_v = emit([nl_task])
    check("V12b a strategy with no language (legacy, unknown stack) SKIPS the gate",
          rc_v is None, str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-bare.json").write_text(
        json.dumps({"slug": "bare", "bounded_contexts": ["x"]}))
    rc_v = emit([gtask("T2-798", "Bare1", 2, project="bare", hints=sl_hints)])
    check("V7 THE FLOOR IS UNCONDITIONAL: a strategy with no observability object at all is "
          "REJECTED at task emit - the old skip was the loophole one layer deeper",
          bool(rc_v) and "NO `observability` object" in str(rc_v), str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-half.json").write_text(json.dumps(
        {"slug": "half", "observability": {"correlation_key": "cid",
                                           "step_logs": ["x done"],
                                           "audit_trail": {"port": "Audit.record(A)"}}}))
    rc_v = emit([gtask("T2-799", "Half1", 2, project="half", hints=sl_hints)])
    check("V8 a half floor is rejected naming the missing surfaces - all five are mandatory",
          bool(rc_v) and "floor surfaces" in str(rc_v) and "metrics" in str(rc_v), str(rc_v))
    # V9 (2026-11-20 live board): agent-strategy-architect writes step_logs as the
    # per-context MAPPING {context: [logs]}; the claim gate read lists only and answered
    # CLEAN while FOUR distribution logs (event.consumed, window.buffered, window.broadcast,
    # window.overflow) had zero owners - the 2026-11-13 5-planned-0-owned class re-born in a
    # new spelling. The gate must flatten BOTH shapes before demanding coverage.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-sl.json").write_text(json.dumps(
        {"slug": "sl", "observability": {
            "correlation_key": "requestId",
            "step_logs": {"Legacy": ["order accepted (outcome)", "stock reserved"],
                          "Ingest": ["packet.received"],
                          "Stream": ["window.broadcast"]},
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"],
                            "port": "AuditTrail.record(AuditEntry)"},
            "metrics": [{"name": "orders.accepted", "type": "counter", "tags": ["outcome"]},
                        {"name": "stock.reserved", "type": "counter", "tags": []},
                        {"name": "packet.received", "type": "counter", "tags": []},
                        {"name": "window.broadcast", "type": "counter", "tags": []}],
            "export": {"logs": "structured ecs file sink", "metrics": "scrape endpoint",
                       "dependency_rule": "boot passes with the collector absent"}}}))
    v9_a = dict(gtask("T2-798", "Half", 2, project="sl", hints=sl_hints))
    v9_a["observability"] = {"step_logs": ["packet.received"]}
    rc_v = emit([v9_a])
    check("V9 a dict-shaped step-log floor is FLATTENED by the claim gate: half coverage of a "
          "per-context mapping is refused naming the exact unowned entry (the list-only reader "
          "skipped the whole law on the live board - 4 logs unowned, gate CLEAN, V1's promise "
          "broken by shape, not by will)",
          bool(rc_v) and "window.broadcast" in str(rc_v) and "claimed by NO stage-2 unit" in str(rc_v),
          str(rc_v)[:260])


def test_v_step_log_claims_d(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    v9_b = dict(gtask("T2-799", "Rest", 2, project="sl", hints=sl_hints))
    v9_b["observability"] = {"step_logs": ["packet.received", "window.broadcast"]}
    rc_v = emit([v9_b])
    check("V9b the SAME dict floor ACCEPTS once every entry has exactly one owner across both "
          "spellings (the legacy list entries' old claims on the board still count - coverage "
          "is over the whole board, not the batch)",
          rc_v is None, str(rc_v)[:220])
    # V10 (2026-11-20 root fix): the floor SHAPE law belongs at the strategy WRITE BOUNDARY -
    # a step_logs spelling no consumer can flatten must die in phase 1's post-check, not in a
    # downstream reader's silence (V9's silent skip was an ambiguous contract at the source).
    _v10_strat = settings.COMPLETE_DIR / "execution-strategy-shp.json"
    _v10_base = {"slug": "shp", "language": "Java 21", "bounded_contexts": ["A"],
                 "surfaces": [{"name": "in a", "kind": "http", "context": "A",
                               "operations": ["post"], "traced_from": "v10", "method": "POST", "path": "/x"}],
                 "contexts_without_inbound": [], "modules": [], "layers": [], "build_order": [],
                 "risks": [], "module_layout": {"base_package": "com.x", "packages": [],
                                                "integration": []},
                 "persistence": {"drivers": [], "data_model": [], "queries": [],
                                 "migration_plan": [], "backup_recovery": "",
                                 "open_questions": []}}
    _v10_floor = {"correlation_key": "cid", "audit_trail": {"record_fields": ["actor"]},
                  "metrics": [], "export": {}}
    _v10_strat.write_text(json.dumps(dict(
        _v10_base, observability=dict(_v10_floor, step_logs="packet received"))),
        encoding="utf-8")
    _v10_bad = ddd.validate_strategy("shp") or ""
    _v10_strat.write_text(json.dumps(dict(
        _v10_base, observability=dict(_v10_floor, step_logs={"A": ["packet received"]}))),
        encoding="utf-8")
    _v10_map = ddd.validate_strategy("shp")
    _v10_strat.write_text(json.dumps(dict(
        _v10_base, observability=dict(_v10_floor, step_logs=["packet received"]))),
        encoding="utf-8")
    _v10_list = ddd.validate_strategy("shp")
    _v10_strat.write_text(json.dumps(dict(
        _v10_base, observability=dict(_v10_floor, step_logs={"A": "packet received"}))),
        encoding="utf-8")
    _v10_nested = ddd.validate_strategy("shp") or ""
    _v10_strat.unlink()
    check("V10 the floor-shape law fires at the STRATEGY GATE: a step_logs spelled as a bare "
          "string, or a context mapped to a string, is refused at phase 1's post-check - while "
          "the two lawful shapes (flat list, {context: [logs]} of lists) pass: ambiguity dies "
          "where the file is still the only thing being written (root cause of V9's silent skip)",
          "step_logs" in _v10_bad and "shape" in _v10_bad
          and _v10_map is None and _v10_list is None
          and "step_logs[" in _v10_nested,
          f"bad={_v10_bad[:90]} nested={_v10_nested[:110]}")
    base_h = task(tid="T2-797", export="Hashing", deps=())
    h0 = attempt_ledger.contract_hash(base_h)
    h1 = attempt_ledger.contract_hash({**base_h, "observability": None})
    h2 = attempt_ledger.contract_hash({**base_h, "observability": {"step_logs": ["x"]}})
    check("U4 attempt-ledger continuity: an absent claim hashes IDENTICALLY to the pre-field "
          "contract (no budget reset on resumed boards); a real claim moves the contract",
          h0 == h1 and h2 != h0, f"{h0[:8]} {h1[:8]} {h2[:8]}")
