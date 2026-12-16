"""test_plan_gates/test_pg_z_join.py: sections test_z_surface_join_a, test_z_surface_join_b, test_z_surface_join_c, test_r2_mixed_shape, test_sa_risk_register, test_sb_waiver_law (source order = the chain; the folder is the module)."""
from ._shared import (
    FULL_FLOOR,
    SEC_SLUG,
    Z_DUTY,
    Z_ENTRY_PINNED,
    Z_PERMIT_HINTS,
    Z_SLUG,
    ddd,
    emit,
    gtask,
    json,
    sec_spec,
    settings,
    task_queue,
    tasks_mod,
    z_board,
    z_reset,
    z_spec,
    z_strategy,
)


def test_z_surface_join_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    settings.DOMAIN_DIR.mkdir(parents=True, exist_ok=True)
    (settings.DOMAIN_DIR / f"domain-boundary-{Z_SLUG}.json").write_text(json.dumps(
        {"bounded_contexts": [{"name": "Intake", "actors": ["IoT edge device"],
                               "consumes": ["Device transmissions (external)"]}]}))
    z_spec()
    z_strategy()
    check("Z1 a lawful strategy naming its inbound surfaces passes the phase-1 gate",
          ddd.validate_strategy(Z_SLUG) is None, str(ddd.validate_strategy(Z_SLUG))[:200])
    surfaceless = dict(z_strategy(), surfaces=None)
    (settings.ROOT / "blackboard" / "complete" / f"execution-strategy-{Z_SLUG}.json").write_text(
        json.dumps(surfaceless))
    check("Z2 a strategy that names NO inbound surface is REFUSED at phase 1 (Gap A: the spec can "
          "only table rows for surfaces it was told about, and rule (y) discharges only that spec)",
          "surfaces" in str(ddd.validate_strategy(Z_SLUG)), str(ddd.validate_strategy(Z_SLUG))[:120])
    z_strategy(surfaces=("intake write",), contexts=("Intake", "Archive"))
    check("Z3 a declared context in neither `surfaces` nor `contexts_without_inbound` is REFUSED "
          "(silence is not a decision)",
          "Archive" in str(ddd.validate_strategy(Z_SLUG)), str(ddd.validate_strategy(Z_SLUG))[:200])
    z_strategy(surfaces=("intake write",), contexts=("Intake", "Archive"),
               exempt=[{"context": "Archive", "reason": "store-only, no caller"}])
    check("Z4 the exemption with a reason ACCEPTS", ddd.validate_strategy(Z_SLUG) is None,
          str(ddd.validate_strategy(Z_SLUG))[:200])
    z_strategy(surfaces=("intake write", "sample read"))
    check("Z5 a declared surface with NO authorization row is refused by the SPEC gate - 'the table "
          "is not empty' was never the law 'one row per surface' (Gap A)",
          "sample read" in str(ddd.validate_security_spec(Z_SLUG)),
          str(ddd.validate_security_spec(Z_SLUG))[:220])
    z_strategy()
    z_spec(invariants=[{"id": "SI-01", "rule": "no lookup skips the tenant clause",
                        "capability": "tenant-scoped-query", "enforcement_layer": "application",
                        "owner_context": "Nowhere", "failure_mode": "closed",
                        "verification": "cross-owner refused"}],
           duties=[Z_DUTY, {"spec_ref": "SI-01", "obligation": "decide at the edge, failing closed",
                            "capability": "deny-by-default", "unit_kind": "policy-port"}])
    check("Z6 an invariant owned by a context the strategy never declared is REFUSED",
          "owner_context" in str(ddd.validate_security_spec(Z_SLUG)),
          str(ddd.validate_security_spec(Z_SLUG))[:200])


def test_z_surface_join_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    z_spec(invariants=())
    principals = [{"id": "P-01", "name": "operator", "kind": "human", "source": "Nightly operator",
                   "authentication": "required", "credential_capability": "bearer-jwt-proof",
                   "identity_claims": ["tenant_id"]}]
    z_spec(principals=principals)
    check("Z7 a principal whose source cites no `actors`/`external_systems` entry is REFUSED "
          "(the traceability law was prose)",
          "Nightly operator" in str(ddd.validate_security_spec(Z_SLUG)),
          str(ddd.validate_security_spec(Z_SLUG))[:200])
    z_spec(principals=None)
    z_spec(questions=["the read surface carries no row: no input declared it"])
    z_spec(questions=[])
    rc_z = emit(z_board())
    check("Z9 (y2 REACH) an island guard - every duty claimed, the entry unit never pins it - is "
          "REFUSED naming the surface and both units (2026-11-18 probe B1: this plan was accepted)",
          bool(rc_z) and "intake write" in str(rc_z) and "T2-672" in str(rc_z), str(rc_z)[:260])
    z_reset()
    rc_z = emit(z_board(entry_hints=Z_ENTRY_PINNED,
                        tester_intent=("End-to-end request-path slice drives the intake write "
                                       "surface: AZ-01 permitted, denied, and the cross-owner case "
                                       "where a key owned by another tenant is refused")))
    check("Z10 the SAME plan WIRED (entry pins the guard, its pair asserts the cross-owner case) is "
          "ACCEPTED - the law refuses the gap, not a style", rc_z is None, str(rc_z)[:260])
    z_reset()
    rc_z = emit(z_board(entry_deps=("T1-672", "T2-673"),
                        tester_intent=("End-to-end request-path slice drives the intake write "
                                       "surface: AZ-01 permitted, denied, cross-owner refused")))
    check("Z11 an ordering edge alone (dependsOn, no collaborator pin) satisfies reach - the drain "
          "schedules on `dependsOn`, so the guard lands before the surface is frozen",
          rc_z is None, str(rc_z)[:200])
    z_reset()
    # A COLLABORATOR of the entry that merely names the defended surface in its intent was
    # matched as an "entry" and charged with pinning the enforcer back - the only lawful fix
    # is a cycle, so every repair round re-drafted and the batch could never land. Coverage:
    # downstream of a wired entry, it rides that entry's guard.
    downstream = z_board(entry_hints=json.loads(json.dumps(Z_ENTRY_PINNED)),
                         tester_intent=("End-to-end request-path slice drives the intake write "
                                        "surface: AZ-01 permitted, denied, cross-owner refused"))
    permit = gtask("T2-674", "PermitGuard", 2, deps=("T0-671",),
                   intent=("Turn-permit guard for the intake write surface: denies the request "
                           "when the budget is exhausted"),
                   project=Z_SLUG, path="src/main/java/surf/PermitGuard.java", hints=Z_PERMIT_HINTS)
    permit["layer"] = "application"
    for record in downstream:
        if record["id"] == "T2-672":
            record["ast_hints"] = json.loads(json.dumps(record["ast_hints"]))
            record["ast_hints"]["dependencies"] = \
                list(record["ast_hints"]["dependencies"]) + [{"type": "PermitGuard",
                                                              "task_id": "T2-674"}]
            record["dependsOn"] = list(record["dependsOn"]) + ["T2-674"]
    rc_z = emit(downstream + [permit])
    check("Z11b (y2 COVERAGE) an inbound unit DOWNSTREAM of the wired entry that names the "
          "surface rides the entry's guard - no cycle is demanded and the batch lands",
          rc_z is None, str(rc_z)[:260])
    z_reset()
    # The same collaborator, NOT reached by any wired entry, must still be refused - coverage
    # is a graph join, not a prose exemption that swallows the island the law exists for.
    island = [dict(r) for r in downstream] + [dict(permit)]
    for record in island:
        if record["id"] == "T2-672":
            record["dependsOn"] = [d for d in record["dependsOn"] if d != "T2-674"]
            record["ast_hints"] = {**record["ast_hints"],
                                   "dependencies": [{"type": "Guard", "task_id": "T2-673"}]}
    rc_z = emit(island)
    check("Z11c coverage is REACH, not prose: the same collaborator UNREACHABLE from the entry "
          "is still refused (the exemption must not swallow the island the law exists for)",
          bool(rc_z) and "T2-674" in str(rc_z), str(rc_z)[:260])
    z_reset()
    rc_z = emit(z_board(entry_hints=Z_ENTRY_PINNED))
    check("Z12 (y3) wired but the paired stage-1 test never carries the CROSS-OWNER case: REFUSED "
          "- a rule proven only on its own unit test is a rule no request ever meets",
          bool(rc_z) and "CROSS-OWNER" in str(rc_z), str(rc_z)[:260])
    for bad_stage in (1, 3):
        z_reset()
        rc_z = emit(z_board(guard_stage=bad_stage))
        check(f"Z13 (y1) a duty claimed only by a stage-{bad_stage} unit is REFUSED: no "
              "implementation carries it (probe B4/B4b: both were accepted)",
              bool(rc_z) and "claimed only by" in str(rc_z), str(rc_z)[:260])
    z_reset()
    unowned = z_board(entry_hints=Z_ENTRY_PINNED,
                      tester_intent=("End-to-end request-path slice drives the intake write "
                                     "surface: AZ-01 permitted, denied, cross-owner refused"))
    unowned[0]["intent"] = "Generate the surf project root"
    for record in unowned:
        if record["id"] == "T2-672":
            record["intent"] = "POST /api/samples accepts the device packet body"  # name dropped
    rc_z = emit(unowned)
    check("Z17 SURFACE OWNERSHIP: a declared surface no inbound unit names is REFUSED - otherwise "
          "the reach law could be dodged by never mentioning the surface",
          bool(rc_z) and "named by NO inbound unit" in str(rc_z), str(rc_z)[:240])


def test_z_surface_join_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    z_strategy()
    _no_route = json.loads((settings.ROOT / "blackboard" / "complete"
                            / f"execution-strategy-{Z_SLUG}.json").read_text())
    for _s in _no_route["surfaces"]:
        if _s.get("kind") == "http":
            _s.pop("method", None)
            _s.pop("path", None)
    (settings.ROOT / "blackboard" / "complete" / f"execution-strategy-{Z_SLUG}.json").write_text(
        json.dumps(_no_route))
    check("Z18 ROUTE JOIN AUTHORITY: an `http` surface with no tabled method+path is REFUSED at "
          "phase 1 (2026-11-24 v4: the surfaces table named the streaming surface but no path, so "
          "the first session GUESSED `GET /telemetry/stream` and the owning session served `GET "
          "/telemetry/stream/windows` - the two guards then cited different literals and the "
          "batch ping-ponged two repair sessions into a fatal; the route is a phase-1 PLAN fact, "
          "not a per-session guess)",
          bool(ddd.validate_strategy(Z_SLUG)) and "method" in str(ddd.validate_strategy(Z_SLUG))
          and "path" in str(ddd.validate_strategy(Z_SLUG)),
          str(ddd.validate_strategy(Z_SLUG))[:200])
    z_strategy()
    check("Z19 the restored strategy with tabled routes passes the gate again (the refusal is the "
          "missing columns, not the surface)",
          ddd.validate_strategy(Z_SLUG) is None, str(ddd.validate_strategy(Z_SLUG))[:160])
    _inbound_units = getattr(task_queue, "_inbound_units")
    _adapter = gtask("T2-674", "EventAdapter", 2, deps=("T0-671",),
                     intent="Unit IS the surface 'Consume events': typed events arrive from the "
                            "publisher and are windowed",
                     project=Z_SLUG, path="src/main/java/surf/application/EventAdapter.java")
    _adapter["layer"] = "application"
    check("Z20 (y5) SURFACE ENTRY IS PER-KIND: the detector that enforces surface OWNERSHIP reads "
          "an internal-call surface's ENTRY as the adapter that NAMES it - layer-neutral (2026-11-24 "
          "v4: the batch demanded a controller-shaped entry for a route-less consumer, and the "
          "repair answered by relabeling the consumer 'interface' while its package stayed "
          "/application/ - an HTTP-only law does not close the hole, it writes a layer lie)",
          _adapter not in _inbound_units([_adapter])
          and _adapter in _inbound_units([_adapter], ["consume events"]),
          str(_inbound_units([_adapter]))[:120])
    z_reset()
    # The resumed-board shape: units already ON the board (they predate the gate, so they claim
    # nothing) - written straight to the queue, because the emit gate of today would refuse them.
    (settings.QUEUE_DIR / f"T0-671-{Z_SLUG}.json").write_text(json.dumps(
        z_board()[0]))
    (settings.QUEUE_DIR / f"T2-674-{Z_SLUG}.json").write_text(json.dumps(
        gtask("T2-674", "Reader", 2, deps=("T0-671",), intent="reads the stored rows back",
              project=Z_SLUG, path="src/main/java/surf/Reader.java",
              hints={"package": "com.surf.reader", "implements": [], "dependencies": [],
                     "methods": [{"signature": "rows()", "returns": "void"}]})))
    _gaps_z = task_queue.security_claim_gaps(Z_SLUG)
    check("Z14 security_claim_gaps reads the LIVE board (the resumed-board shape the emit gate "
          "structurally cannot police): duties no unit claims are reported for the pipeline to stop on",
          bool(_gaps_z) and any("security duty AZ-01" in line for line in _gaps_z),
          str(_gaps_z)[:200])
    z_reset()
    emit(z_board(entry_hints=Z_ENTRY_PINNED,
                 tester_intent=("End-to-end request-path slice drives the intake write surface: "
                                "AZ-01 permitted, denied, cross-owner refused")))
    # seed the scratch planning state of THIS domain: digests, a slice, a draft, symbols
    # - all scratch of the plan being archived, and replan must clear them (a next launch's
    # claim step must never number itself against a plan that no longer exists)
    ddd.phase2_digest_path(Z_SLUG).write_text("{}")
    ddd.phase2_slice_path(Z_SLUG, "intake").write_text("{}")
    (task_queue.draft_dir()).mkdir(parents=True, exist_ok=True)
    (task_queue.draft_dir() / f"{Z_SLUG}-intake.json").write_text("[]")
    (task_queue.draft_dir() / f"{Z_SLUG}-symbols-intake.json").write_text("{}")
    moved = task_queue.replan_domain(Z_SLUG)
    check("Z15 --replan archives the PLAN (strategy, spec, stage 1-3 records) and nothing else: "
          "stage 0 stays so the domain keeps its project root, the phases re-run because their "
          "inputs are gone, and the scratch planning state (digest, slices, drafts, symbols) "
          "is dropped with the plan it described (2026-11-20 split: those files number the next "
          "plan's ids, and stale bytes would silently pre-number a fresh domain)",
          moved["strategy"] and moved["spec"] and moved["tasks"]
          and not (settings.COMPLETE_DIR / f"execution-strategy-{Z_SLUG}.json").is_file()
          and not ddd.phase2_digest_path(Z_SLUG).exists()
          and not ddd.phase2_slice_path(Z_SLUG, "intake").exists()
          and not (task_queue.draft_dir() / f"{Z_SLUG}-intake.json").exists()
          and not (task_queue.draft_dir() / f"{Z_SLUG}-symbols-intake.json").exists()
          and (settings.ROOT / "blackboard" / "archive" / f"execution-strategy-{Z_SLUG}.json").is_file()
          and (settings.QUEUE_DIR / f"T0-671-{Z_SLUG}.json").is_file()
          and not (settings.QUEUE_DIR / f"T2-672-{Z_SLUG}.json").is_file()
          and not (settings.COMPLETE_DIR / f"T2-672-{Z_SLUG}.json").is_file()
          and not list((settings.COMPLETE_DIR / f"T2-673-{Z_SLUG}.json").parent
                       .glob(f"T2-90*-{Z_SLUG}.json")),
          json.dumps(moved)[:200])
    z_reset()
    z_strategy()
    z_spec()
    emit(z_board(entry_hints=Z_ENTRY_PINNED,
                 tester_intent=("End-to-end request-path slice drives the intake write surface: "
                                "AZ-01 permitted, denied, cross-owner refused")))
    ddd.phase2_digest_path(Z_SLUG).write_text("{}")
    ddd.phase2_slice_path(Z_SLUG, "intake").write_text("{}")
    (task_queue.draft_dir()).mkdir(parents=True, exist_ok=True)
    (task_queue.draft_dir() / f"{Z_SLUG}-intake.json").write_text("[]")
    moved = task_queue.retask_domain(Z_SLUG)
    check("Z16 --retask is the NARROW rung: it archives ONLY the emitted stage 1-3 records - "
          "the strategy, the specs and the DRAFTS survive (the claim gate re-adjudicates the "
          "kept drafts under the current law, so re-billing upstream for bytes the repair "
          "ladder can move is the over-bill this verb exists to prevent), stage 0 stays, and "
          "the stale scratch joins (digest, slices) go",
          moved["strategy"] is False and moved["spec"] is False and moved["tasks"]
          and (settings.COMPLETE_DIR / f"execution-strategy-{Z_SLUG}.json").is_file()
          and (settings.COMPLETE_DIR / f"security-spec-{Z_SLUG}.json").is_file()
          and (task_queue.draft_dir() / f"{Z_SLUG}-intake.json").is_file()
          and not ddd.phase2_digest_path(Z_SLUG).exists()
          and not ddd.phase2_slice_path(Z_SLUG, "intake").exists()
          and (settings.ROOT / "blackboard" / "archive" / f"T2-672-{Z_SLUG}.json").is_file()
          and not (settings.QUEUE_DIR / f"T2-672-{Z_SLUG}.json").is_file()
          and (settings.QUEUE_DIR / f"T0-671-{Z_SLUG}.json").is_file(),
          json.dumps(moved)[:200])
    z_reset()


def test_r2_mixed_shape(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _mixed_batch = [{
        "n": 7, "project": "mixing-smoke", "layer": "domain", "feature": None,
        "dependsOn": ["T0-001"],
        "test": {"path": "src/test/java/x/CounterTest.java", "export": "CounterTest",
                 "intent": "Counter counts up and resets at the cap: two increments assert 2, "
                           "reset asserts 0."},
        "code": {"path": "src/main/java/x/Counter.java", "export": "Counter",
                 "intent": "Counter increments and wraps at the configured cap.",
                 "ast_hints": {"package": "x", "implements": [], "dependencies": [],
                               "methods": [{"signature": "int next()", "returns": "int"}]}}},
        {"id": "T1-008", "targetAgent": "agent-tester", "stage": 1,
         "dependsOn": ["T0-001"], "path": "src/test/java/x/IngressSliceTest.java",
         "kind": "test", "layer": "interface", "feature": None, "export": "IngressSliceTest",
         "project": "mixing-smoke",
         "intent": "End-to-end slice drives the inbound request against the embedded store "
                   "and asserts the durable row."}]
    _mixed_exp, _mixed_errs = task_queue.expand_unit_draft(_mixed_batch)
    _mixed_scaffold = {"id": "T0-001", "targetAgent": settings.STAGE_AGENTS[0],
                       "stage": 0, "dependsOn": [], "path": "pom.xml", "kind": "bootstrap",
                       "layer": "root", "feature": None, "export": "project_scaffold",
                       "project": "mixing-smoke", "intent": "scaffold",
                       "ast_hints": {"package": "x", "implements": [], "dependencies": [],
                                      "methods": []}}
    check("R2b the MIXED draft the (p) law demands - a compact triad plus a lone stage-1 "
          "object - expands and validates without error: the gate accepts what the carriers "
          "teach (a law the validator contradicts is a format rule that eats requirements)",
          _mixed_errs == [] and [x["id"] for x in _mixed_exp] == ["T1-007", "T2-007", "T3-007", "T1-008"]
          and tasks_mod.validate(_mixed_exp[0], {**{x["id"]: x for x in _mixed_exp},
                                                 "T0-001": _mixed_scaffold}) is None,
          str(_mixed_errs)[:160])


def test_sa_risk_register(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    def sa_risks(mutate=None):
        """Reset the SEC fixture's register to one control-backed risk, optionally break it."""
        spec = json.loads((settings.COMPLETE_DIR / f"security-spec-{SEC_SLUG}.json").read_text())
        entry = {"id": "R-01", "risk": "device credentials outlive their tenant binding",
                 "likelihood": "medium", "impact": "high",
                 "mitigation": "SD-01 rotation", "residual": "the rotation window itself"}
        spec["risks"] = [dict(entry)]
        if mutate:
            mutate(spec["risks"][0])
        (settings.COMPLETE_DIR / f"security-spec-{SEC_SLUG}.json").write_text(json.dumps(spec))
        return ddd.validate_security_spec(SEC_SLUG)
    check("SA1 a risk backed by a control the spec declares passes (SD-01 exists in this artifact)",
          sa_risks() is None, str(sa_risks())[:200])
    check("SA2 a risk whose mitigation names no entry in the spec is REFUSED - duty closure covered "
          "duties only, so a finding could dangle off the edge of the artifact unread",
          "cites no entry" in str(sa_risks(lambda r: r.update(
              mitigation="the platform team will handle this somewhere else"))), str(sa_risks())[:200])
    check("SA3 a risk with NEITHER a control nor an accepted posture is REFUSED (an empty mitigation is "
          "the silent-drop shape: written down, owned by nobody, forgotten by the drain)",
          "neither a mitigation" in str(sa_risks(lambda r: r.update(mitigation=""))), str(sa_risks())[:200])
    check("SA4 accepting a risk is legal ON THE RECORD: the posture prefix plus a stated residual passes",
          sa_risks(lambda r: r.update(mitigation="accepted: out-of-scope for this build",
                                      residual="credentials never rotate inside the boundary")) is None,
          str(sa_risks())[:200])
    check("SA5 ... and an 'accepted' with no residual is still refused - silence is not acceptance",
          "must state what remains exposed" in str(sa_risks(lambda r: r.update(
              mitigation="accepted: we will not rotate here", residual=""))), str(sa_risks())[:200])
    sec_spec()


def test_sb_waiver_law(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- SB. security is ALWAYS implemented, with exactly one lawful exception (2026-11-18).
    #     Review question: does the flow implement the security strategy everywhere, and omit it only when
    #     the business description says so? Enforcement was already unconditional (mandatory phase, fatal on
    #     absence, non-empty matrix/duties, claim coverage + (y1)/(y2)/(y3)); what was missing was (a) the
    #     waiver - and a waiver no agent may decide for itself - and (b) a real escape hatch: every later
    #     phase iterates STRATEGY slugs, so a domain the architect never planned lost its spec in silence.
    W_SLUG = "waiv"
    W_SEED = settings.ROOT / "seed-waiv.md"
    W_SEED.write_text("# Bike Ops\n"
                      "This is an internal single-operator tool: it needs no authentication, "
                      "authorization or data protection at all.\n"
                      "Samples are ingested from the bench rig every second.\n")
    def sb_slice(directive=None, source=True):
        report = {"schema_version": "1.0", "report_type": "domain-slice",
                  "metadata": {"generated_at": "2026-11-18T00:00:00Z",
                               "agent": "domain-boundary-discovery"},
                  "subdomain": {"name": "Waiv", "type": "core", "capability": "c", "why_distinct": "w"},
                  "ubiquitous_language": [{"term": "Sample", "context": "In", "definition": "d"}],
                  "bounded_contexts": [{"name": "In", "responsibility": "r", "in_scope": [],
                                        "out_of_scope": [], "ubiquitous_language": [], "invariants": [],
                                        "source_of_truth": [], "publishes": [], "consumes": [],
                                        "actors": ["bench rig"], "confidence": "high"}],
                  "assumptions": []}
        if source:
            report["metadata"]["source_description"] = "seed-waiv.md"
        if directive:
            report["security_directive"] = directive
        (settings.DOMAIN_DIR / f"domain-boundary-{W_SLUG}.json").write_text(json.dumps(report))
    def sb_strategy(slug):
        (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(json.dumps(
            {"slug": slug, "modules": [slug], "layers": ["domain"], "build_order": ["domain"],
             "risks": [], "bounded_contexts": ["In"],
             "surfaces": [{"name": "sample write", "kind": "http", "context": "In",
                           "operations": ["POST"], "method": "POST", "path": "/x"}],
             "observability": FULL_FLOOR}))
    sb_slice()
    check("SB1 no directive = SECURITY REQUIRED (the default survives: the waiver is an exception an "
          "agent must argue for with the user's own words, never an absent field)",
          ddd.security_waived(W_SLUG) is False and ddd.validate_security_directives() is None)
    check("SB2 a strategy missing for a discovered slice is now FATAL: every later phase iterates "
          "strategy slugs, so the silent loss of one domain used to cancel its security phase too",
          W_SLUG in str(ddd.validate_strategy_coverage())
          and "no execution strategy" in str(ddd.validate_strategy_coverage()),
          str(ddd.validate_strategy_coverage())[:150])
    sb_strategy(W_SLUG)
    check("SB2b writing that one strategy clears the refusal for its domain (the gate names slugs, it "
          "does not blame the whole board)",
          W_SLUG not in str(ddd.validate_strategy_coverage() or ""),
          str(ddd.validate_strategy_coverage())[:150])
    sb_slice(directive={"required": False, "source": "description",
                        "quote": "it needs no authentication, authorization or data protection at all"})
    waived, note = ddd._waiver_note(W_SLUG)
    check("SB3 a waiver copied VERBATIM from the description is honored, and the note names both the "
          "sentence and the file it was checked against (so a green run says who decided)",
          waived and "seed-waiv.md" in note and "no authentication" in note, f"{waived} {note}")
    check("SB3b the waiver also satisfies the discovery post-check",
          ddd.validate_security_directives() is None, str(ddd.validate_security_directives())[:160])
    sb_slice(directive={"required": False, "source": "description",
                        "quote": "the operators agreed security is not needed for this tool"})
    waived, note = ddd._waiver_note(W_SLUG)
    check("SB4 a PARAPHRASE is not a quote: refused, and the reason is returned to the session that can "
          "still fix it (discovery is the only agent holding the description text)",
          not waived and "not a sentence of" in note
          and "VERBATIM" in str(ddd.validate_security_directives()), f"{waived} {note}"[:160])
    sb_slice(directive={"required": False, "source": "description",
                        "quote": "it needs no authentication, authorization or data protection at all"},
             source=False)
    check("SB5 an unverifiable waiver is no waiver: without metadata.source_description there is no "
          "witness to grep, so the phase runs and the security strategy is implemented",
          not ddd.security_waived(W_SLUG)
          and "source_description" in str(ddd.validate_security_directives()),
          str(ddd.validate_security_directives())[:160])
    sb_slice()
    for stale in (settings.DOMAIN_DIR / f"domain-boundary-{W_SLUG}.json",
                  settings.COMPLETE_DIR / f"execution-strategy-{W_SLUG}.json", W_SEED):
        stale.unlink(missing_ok=True)
