"""test_plan_gates/test_pg_pg_perfai.py: sections test_pg_perf_ai_phases_a, test_pg_perf_ai_phases_b, test_pg_perf_ai_phases_c, test_pg_perf_ai_phases_d, test_pg_perf_ai_phases_e, test_pg_perf_ai_phases_f (source order = the chain; the folder is the module)."""
from ._shared import (
    AIS,
    CLM,
    FULL_FLOOR,
    PFS,
    Path,
    _clm_scaffold,
    _clm_steplog_claim,
    _clm_t,
    _clm_u,
    ai_spec,
    ddd,
    emit,
    json,
    ma_spec,
    perf_spec,
    settings,
    task_queue,
)


def test_pg_perf_ai_phases_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- PG. the performance and AI phases (2026-11-19): two more stack-agnostic spec gates
    #     cloned from the security contract - verbatim keying to phase 1, closed measurement
    #     kinds (the R5 lesson: deterministic or unclaimed), duty closure, leak refusal - and
    #     the AI directive, the mirror of the security waiver with flipped polarity.
    settings.DOMAIN_DIR.mkdir(parents=True, exist_ok=True)
    settings.CONTEXT_MAP_DIR.mkdir(parents=True, exist_ok=True)
    (settings.COMPLETE_DIR / f"execution-strategy-{PFS}.json").write_text(json.dumps({
        "slug": PFS, "language": "Java 21", "modules": [PFS],
        "bounded_contexts": ["Intake"],
        "surfaces": [{"name": "intake write", "kind": "http", "context": "Intake",
                      "operations": ["POST"], "method": "POST", "path": "/x"}],
        "contexts_without_inbound": [],
        "persistence": {"data_model": "telemetry_record (device_key, value)"},
        "observability": FULL_FLOOR, "risks": []}))
    perf_spec()
    bad = perf_spec(); bad["budgets"][0]["measurement"]["kind"] = "latency-p99"
    (settings.COMPLETE_DIR / f"performance-spec-{PFS}.json").write_text(json.dumps(bad))
    check("PG2 a wall-clock measurement is REFUSED naming the closed kind set - the R5 class "
          "prevented at the spec, not discovered at the gate ('p99 under 200ms' flakes in CI)",
          "latency-p99" in str(ddd.validate_performance_spec(PFS))
          and "clock" in str(ddd.validate_performance_spec(PFS)).lower(),
          str(ddd.validate_performance_spec(PFS))[:240])
    bad = perf_spec(); bad["workload"]["entries"][0]["surface"] = "the big intake endpoint"
    bad["workload"]["surfaces_exempt"] = [{"surface": "ghost read"}]
    (settings.COMPLETE_DIR / f"performance-spec-{PFS}.json").write_text(json.dumps(bad))
    reason_pg = str(ddd.validate_performance_spec(PFS))
    check("PG3 paraphrased surface names, an exemption for an undeclared surface, and the covered "
          "surface losing its row are ALL refused - the verbatim join-key law, security's, reused",
          "the big intake endpoint" in reason_pg and "ghost read" in reason_pg
          and "NO workload entry" in reason_pg, reason_pg[:280])
    bad = perf_spec(); bad["duties"] = [d for d in bad["duties"] if d["spec_ref"] != "PI-01"]
    (settings.COMPLETE_DIR / f"performance-spec-{PFS}.json").write_text(json.dumps(bad))
    check("PG4 an invariant with no owning duty is REFUSED (duty closure is one contract, not a "
          "per-section option)", "PI-01" in str(ddd.validate_performance_spec(PFS)),
          str(ddd.validate_performance_spec(PFS))[:180])


def test_pg_perf_ai_phases_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _check_tokens = ddd._performance_capability_tokens()
    check("PG5c the closed set is PARSED LIVE from the performance-strategy skill (not a second "
          "list to drift): the parser yields a non-empty set, contains the v4 anchor tokens, and "
          "every family word is lowercase-kebab (the 17-name list is NOT restated - restating it "
          "made this a second copy of the vocabulary)",
          bool(_check_tokens)
          and {"bounded-queue", "rate-limit", "pool-limit", "timeout-budget"} <= _check_tokens
          and all(tok.islower() and " " not in tok for tok in _check_tokens),
          str(sorted(_check_tokens))[:220])
    perf_spec()
    _table_text = (Path(__file__).resolve().parents[2]  # carriers live in the REAL repo, not the
          # rebased engine sandbox - same reason _digest_table_rows resolves against the module root
         / ".opencode/skills/tech-stack-architect/spring-performance-architect/"
                    "SKILL.md").read_text()
    _missing = sorted(tok for tok in _check_tokens if tok not in _table_text)
    check("PG5d the ACTIVE stack table keys every closed token in its first column - a skill token "
          "with no row is the gap that sent v4's planner to the closest row (digest gaps list "
          "would fire, but the refusal belongs to the spec, not the plan)",
          not _missing, f"rows missing for {_missing}")
    (settings.COMPLETE_DIR / f"execution-strategy-{AIS}.json").write_text(json.dumps({
        "slug": AIS, "language": "Java 21", "modules": [AIS],
        "bounded_contexts": ["Ask"],
        "surfaces": [{"name": "ask surface", "kind": "http", "context": "Ask",
                      "operations": ["POST"], "method": "POST", "path": "/x"}],
        "persistence": {"data_model": "answer_record (question)"},
        "observability": FULL_FLOOR, "risks": []}))
    (settings.CONTEXT_MAP_DIR / f"context-map-{AIS}.json").write_text(json.dumps(
        {"slug": AIS, "cross_boundary_flows": [{"name": "question to model", "from": "Ask",
                                                "to": "Model"}]}))
    DESC_PG = settings.ROOT / "desc-ais.md"
    DESC_PG.write_text("The service answers operator questions with generated text over its own "
                       "telemetry data. Everything else is ordinary ingestion.\n")
    (settings.DOMAIN_DIR / f"domain-boundary-{AIS}.json").write_text(json.dumps({
        "schema_version": "1.0", "report_type": "domain-slice",
        "metadata": {"generated_at": "2026-11-19T00:00:00-03:00",
                     "agent": "domain-boundary-discovery-specialist",
                     "source_description": str(DESC_PG)},
        "subdomain": {"name": "ais", "type": "core", "capability": "ask", "why_distinct": "x"},
        "ubiquitous_language": [], "bounded_contexts": [], "assumptions": [],
        "ai_directive": {"required": True,
                         "quote": "The service answers operator questions with generated text over "
                                  "its own telemetry data.",
                         "source": "description"}}))
    check("PG7 the AI trigger is honored ONLY on a VERBATIM sentence of the description (the "
          "waiver's witness law, flipped polarity)",
          ddd.ai_required(AIS)[0] is True and "answers operator questions" in ddd.ai_required(AIS)[1]
          and ddd.validate_ai_directives() is None, str(ddd.ai_required(AIS))[:200])
    slice_pg = json.loads((settings.DOMAIN_DIR / f"domain-boundary-{AIS}.json").read_text())
    slice_pg["ai_directive"]["quote"] = "the users obviously wanted chatbots"
    (settings.DOMAIN_DIR / f"domain-boundary-{AIS}.json").write_text(json.dumps(slice_pg))
    check("PG7b a PARAPHRASE is no trigger - required:false-equivalent by force: the phase must "
          "not run on a sentence the user never wrote, and the reason is fatal, not silent",
          ddd.ai_required(AIS)[0] is False
          and ddd.validate_ai_directives() is not None, str(ddd.ai_required(AIS))[:160])
    slice_pg["ai_directive"]["quote"] = ("The service answers operator questions with generated "
                                         "text over its own telemetry data.")
    (settings.DOMAIN_DIR / f"domain-boundary-{AIS}.json").write_text(json.dumps(slice_pg))
    ai_spec()
    bad = ai_spec(); bad["invariants"] = []
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(bad))
    check("PG8b an AI spec without the offline-port invariant is REFUSED: a plan that CAN call "
          "the world from CI will, billing real tokens - the mandatory law, not a suggestion",
          "offline-model-port" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:180])


def test_pg_perf_ai_phases_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    bad = ai_spec(); bad["capabilities"][0]["surface_or_flow"] = "the chat thing"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(bad))
    check("PG8d a capability keyed to no declared surface and no context-map flow is REFUSED - "
          "floating AI behavior is invented behavior", "the chat thing" in
          str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:200])
    ai_spec()
    # PG14: the multi-agent trio (operator review 2026-11-19): topology, termination, human
    # custody, role bindings - and the spec_ref restriction the schema's "SAME closed token"
    # clause demanded (AR-/AA- rows carry no capability; a duty citing them was undefined law).
    check("PG14 a lawful multi-agent spec passes: handoff over declared roles, its termination "
          "invariant, an approval bound to a guard, duties on rule rows only",
          ma_spec() is not None and ddd.validate_ai_spec(AIS) is None,
          str(ddd.validate_ai_spec(AIS))[:240])
    _ma = ma_spec()
    _ma["duties"][0]["spec_ref"] = "AR-01"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14b a duty citing a MODEL ROLE is REFUSED - 'the SAME closed token as the rule it "
          "discharges' is undefined for a row without a capability (the schema bug of the "
          "review): roles are context, cited inside obligations, never discharged",
          "AR-01" in str(ddd.validate_ai_spec(AIS))
          and "not a dischargeable rule" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:200])
    _ma = ma_spec()
    _ma["duties"][1]["spec_ref"] = "AA-01"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14c a duty citing an ASSUMPTION is refused by the same law",
          "AA-01" in str(ddd.validate_ai_spec(AIS))
          and "not a dischargeable rule" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:160])
    _ma = ma_spec()
    _ma["invariants"] = [i for i in _ma["invariants"] if i["capability"] != "loop-budget-cap"]
    _ma["duties"] = [d for d in _ma["duties"] if d["capability"] != "loop-budget-cap"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14d the TOPOLOGY TERMINATION law: an agent-handoff capability with no "
          "loop-budget-cap invariant is REFUSED - each call valid and small while the LOOP "
          "spins forever, the AI class of the unbounded queue no per-unit gate could see",
          "spin forever" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:200])


def test_pg_perf_ai_phases_d(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _ma = ma_spec()
    _ma["capabilities"] = [c for c in _ma["capabilities"] if c["capability"] != "tool-call-guard"]
    _ma["duties"] = [d for d in _ma["duties"] if d["capability"] != "tool-call-guard"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14e a human-approval-gate with no tool-call-guard is REFUSED - an approval gate "
          "around nothing is ceremony; the gate must guard the high-impact tool",
          "ceremony" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:180])
    _ma = ma_spec()
    _ma["capabilities"][2]["roles"] = ["AR-99"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14f a role binding to an undeclared agent is REFUSED - every agent in the "
          "topology must be an agent in the plan (a model_roles row)",
          "AR-99" in str(ddd.validate_ai_spec(AIS))
          and "model_roles" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:180])
    _ma = ma_spec()
    _ma["invariants"][-1]["roles"] = ["AR-77"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14g the same binding law covers the INVARIANT rows: a loop-budget-cap naming an "
          "agent the plan never declared is refused - the cycle it caps involves a ghost "
          "(roles bind on capability AND invariant rows, schema 2026-11-19 alignment)",
          "AR-77" in str(ddd.validate_ai_spec(AIS))
          and "model_roles" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:180])
    _ma = ma_spec()
    _ma["capabilities"].append(
        {"id": "AC-09", "surface_or_flow": "ask surface",
         "requirement": "the answer streams incremental chunks then a terminal completion",
         "capability": "incremental-progress-stream", "roles": ["AR-01", "AR-02"],
         "measurement": {"kind": "stub-call-count",
                         "assertion": "N chunk events precede the terminal completion event"}})
    _ma["duties"].append(
        {"spec_ref": "AC-09", "obligation": "the port emits chunk events then completion",
         "capability": "incremental-progress-stream", "unit_kind": "stream-delivery"})
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG15 the DELIVERY-SHAPE token passes the whole gate: closed vocabulary, deterministic "
          "measurement, role binding, duty on a rule row - the spec can now tell phase 2 "
          "stream-vs-hold without naming any transport",
          ddd.validate_ai_spec(AIS) is None, str(ddd.validate_ai_spec(AIS))[:240])
    _ma["capabilities"][-1]["requirement"] = ("the handler returns SSE events for the answer "
                                              "chunks")
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG16 naming the TRANSPORT in the spec is REFUSED: SSE/websocket/gRPC belong to the "
          "mapping tier - the spec states the shape (events then completion), phase 2 picks the "
          "protocol of the concrete surface (an internal consumer may not be HTTP at all)",
          "SSE" in str(ddd.validate_ai_spec(AIS)) and "TRANSPORT" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:200])
    ai_spec()
    # PG17-PG19: memory tier & technique laws (2026-11-19 operator review): the tier is decided
    # by triggers, three of them machine-checked; the technique is required with any memory.
    _ma = ma_spec()
    del _ma["model_roles"][0]["memory_technique"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG17 a session/durable role with NO memory_technique is REFUSED - a tier without a "
          "compaction/retrieval rule leaves context-budget-cap unpaired (what is truncated?) and "
          "phase 2 naming a store from memory; statefulness is half a decision",
          "memory_technique" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:220])


def clm_perf_seed():
    """The claim-channel plan the PG9/PG10 pair judges: strategy + performance spec on
    the board, the stage-2 unit carrying its step-log claim, and the queue cleared. Both
    halves of the section seed from here (2026-12-03), so _f judges the ACCEPT because the
    claim was spelled - not because _e happened to run first."""
    ai_spec()
    # PG9/PG10: the claim channel - performance duties must be claimed at emit, (y1)-form.
    (settings.COMPLETE_DIR / f"execution-strategy-{CLM}.json").write_text(json.dumps({
        "slug": CLM, "language": "Java 21", "modules": [CLM], "bounded_contexts": ["C"],
        "surfaces": [{"name": "c write", "kind": "http", "context": "C", "operations": ["POST"], "method": "POST", "path": "/x"}],
        "persistence": {"data_model": "c_row (id)"},
        "observability": FULL_FLOOR, "risks": []}))
    (settings.COMPLETE_DIR / f"performance-spec-{CLM}.json").write_text(json.dumps({
        "schema_version": "1.0", "report_type": "performance-spec", "slug": CLM,
        "metadata": {"agent": "agent-performance-architect"},
        "assumptions": [],
        "workload": {"entries": [{"id": "WB-01", "surface": "c write", "driver": "bursty",
                                  "data": ["c_row"]}], "surfaces_exempt": []},
        "budgets": [{"id": "PB-07", "target": "in-flight", "limit": "bounded",
                     "capability": "rate-limit",
                     "measurement": {"kind": "status-code", "assertion": "429 under saturation"}}],
        "invariants": [], "duties": [
            {"spec_ref": "PB-07", "obligation": "admit up to the bound, refuse above",
             "capability": "rate-limit", "unit_kind": "admission-control"}],
        "risks": [], "open_questions": []}))
    _clm_scaffold["layer"] = "root"
    _clm_scaffold["export"] = task_queue.SCAFFOLD_EXPORT
    _clm_u["observability"] = {"step_logs": _clm_steplog_claim}
    for _f in list(settings.QUEUE_DIR.glob("T?-68*-clm.json")) + \
            list(settings.ERROR_DIR.glob("T?-68*-clm.json")):
        _f.unlink()


def test_pg_perf_ai_phases_e(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _ma = ma_spec()
    _ma["model_roles"][1]["memory_technique"] = "sliding-window"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG17b a STATELESS role declaring a technique is refused the other way - none has no "
          "memory to manage (an envelope-complete worker states no technique)",
          "statelessness declares no memory" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:180])
    _ma = ma_spec()
    _ma["model_roles"][0]["statefulness"] = "session"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG18 the approval trigger, machine-enforced: a `human-approval-gate` bound to a "
          "session-state role is REFUSED - an awaiting_approval that resumes through an inbound "
          "surface cannot live in a process that may restart or rebalance (in-memory approval is "
          "a workflow that silently forgets it was waiting)",
          "durable by law" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:220])
    _ma = ma_spec()
    _ma["model_roles"][0]["memory_technique"] = "semantic-episodic"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG19a semantic-episodic WITHOUT a retrieval-scope-guard capability is REFUSED - "
          "embedded recall reaches across sessions by design; unscoped it reaches across tenants "
          "(a disclosure with good recall)",
          "retrieval-scope-guard" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:200])
    _ma = ma_spec()
    _ma["model_roles"][0]["data_classes"] = ["chat_history"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG19b durable memory whose data classes match no concept in the strategy's "
          "`persistence.data_model` is REFUSED with the open_questions route named - durable "
          "without a persisted concept is the shared-blackboard/audit trigger decided twice and "
          "stored nowhere",
          "chat_history" in str(ddd.validate_ai_spec(AIS)) and "open_questions" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:240])
    _ma = ma_spec()
    _ma["model_roles"][0]["memory_technique"] = "semantic-episodic"
    _ma["capabilities"].append(
        {"id": "AC-09", "surface_or_flow": "ask surface",
         "requirement": "semantic recall is tenant-scoped before hydration",
         "capability": "retrieval-scope-guard", "roles": ["AR-01"],
         "measurement": {"kind": "deterministic-count",
                         "assertion": "a foreign-scope query returns nothing"}})
    _ma["duties"].append(
        {"spec_ref": "AC-09", "obligation": "the store re-checks permits before hydrating recall",
         "capability": "retrieval-scope-guard", "unit_kind": "retrieval-adapter"})
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG19c the lawful semantic memory ACCEPTS: durable role + semantic-episodic + "
          "retrieval-scope-guard capability + a duty on the rule row - all four memory laws "
           "satisfied at once",
          ddd.validate_ai_spec(AIS) is None, str(ddd.validate_ai_spec(AIS))[:220])
    ai_spec()
    clm_perf_seed()
    for _f in list(settings.QUEUE_DIR.glob("T?-68*-clm.json")):
        _f.unlink()
    rc_pg = emit([_clm_scaffold, _clm_t, _clm_u])
    check("PG9 emit REFUSES a plan whose stage-2 units never claim the performance duty "
          "(spec_ref + capability verbatim, the (y1) claim form reused): an advisory spec is "
          "the C-gap story repeating for load rules",
          bool(rc_pg) and "PB-07" in str(rc_pg) and "rate-limit" in str(rc_pg)
          and "claimed by no stage-2 unit" in str(rc_pg), str(rc_pg)[:280])


def test_pg_perf_ai_phases_f(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    clm_perf_seed()
    _clm_u["intent"] = ("the guard admits the flow: PB-07 rate-limit, saturation answers "
                        "the declared status")
    _clm_t["intent"] = "asserts PB-07 rate-limit refuses above the bound"
    for _f in list(settings.QUEUE_DIR.glob("T?-68*-clm.json")) + \
            list(settings.ERROR_DIR.glob("T?-68*-clm.json")):
        _f.unlink()
    rc_pg = emit([_clm_scaffold, _clm_t, _clm_u])
    check("PG10 the SAME plan ACCEPTS once the pair is spelled inside the enforcing stage-2 "
          "unit - the gate refuses the gap, not a style (and the claim line carries --replan "
          "as the operator remedy for a spec that arrived late)",
          rc_pg is None, str(rc_pg)[:280])
    check("PG11 planning_claim_gaps reads the LIVE board with the same reading the emit gate "
          "applied: the claimed duty clears (the resume branch's question is discharge, "
          "not parseability)",
          task_queue.planning_claim_gaps(CLM) == []
          and (settings.QUEUE_DIR / "T2-682-clm.json").is_file(),
          str(task_queue.planning_claim_gaps(CLM))[:200])
