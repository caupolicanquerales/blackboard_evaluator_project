"""test_plan_gates/test_pg_y_refusals.py: sections test_y_refusal_classes_a, test_y_refusal_classes_b, test_y_refusal_classes_c (source order = the chain; the folder is the module)."""
from ._shared import (
    emit,
    gtask,
    json,
    pipeline,
    settings,
    xu_hints,
    z_hints,
)


def flr_seed():
    """The (u)-layer strategy the Y3 refusals read, plus the stage-2 unit that claims its
    step logs. Every half of the Y chain seeds from here (2026-12-03), so a red Y3b means
    the floor moved - not that section Y3a never ran."""
    (settings.COMPLETE_DIR / "execution-strategy-flr.json").write_text(json.dumps(
        {"slug": "flr", "observability": {
            "correlation_key": "cid",
            "step_logs": ["order accepted", "stock reserved", "shipment broadcast downstream"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "orders.accepted", "type": "counter", "tags": ["outcome"]},
                        {"name": "stock.reserved", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    unit = dict(gtask("T2-966", "com.f.Service", 2, project="flr",
                      hints={"package": "com.mech", "implements": [], "dependencies": [],
                             "methods": [{"signature": "ingest(P p)", "returns": "void"}]}))
    unit["observability"] = {"step_logs": ["order accepted", "stock reserved",
                                           "shipment broadcast downstream"]}
    return unit


def test_y_refusal_classes_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- Y. the three refusal classes born from the 2026-11-16 EVENING inspection
    #    (PART III G2/G3/G4). Each Y-refusal reproduces, from plan records alone, one of
    #    the three residuals the third drain shipped GREEN - the same probe over the real
    #    v9 board names all four findings; these pins lock the machine cores.
    # Y1/Y1b: (s) a deduped chain over a CORRECTING history must state the value axis.
    ax_front_hints = dict(xu_hints, routes=[{"method": "POST", "path": "/api/ingest",
                                             "duty": "serves"}])
    y1_units = [
        gtask("T1-960", "com.x.CorStore", 1, project="ax",
              path="src/test/java/x/CorStoreTest.java",
              intent="assert the store dedups redelivered samples", hints=xu_hints),
        gtask("T2-960", "com.x.CorStore", 2, deps=("T1-960",), project="ax",
              path="src/main/java/x/CorStore.java",
              intent="append-only revision store; corrections append a new revision; dedup by "
                     "the natural identity (device, metric, t_device); nextRevision per delivery",
              hints=xu_hints),
        gtask("T1-961", "com.x.CorFront", 1, project="ax",
              path="src/test/java/x/CorFrontTest.java",
              intent="assert the POST handler", hints=ax_front_hints),
        gtask("T2-961", "com.x.CorFront", 2, deps=("T1-961", "T2-960"), project="ax",
              path="src/main/java/x/CorFront.java",
              intent="@PostMapping /api/ingest request body handling", hints=ax_front_hints),
        gtask("T1-962", "com.x.CorSlice", 1, project="ax",
              path="src/test/java/x/CorSliceTest.java",
              intent="end-to-end request-path slice for the ingress chain", hints=xu_hints),
        gtask("T2-962", "com.x.CorSliceSupport", 2, deps=("T1-962",), project="ax",
              path="src/main/java/x/CorSliceSupport.java",
              intent="test support for the integration slice", hints=xu_hints),
    ]
    rc_y = emit(y1_units)
    check("Y1 (s) a deduped chain whose history SPEAKS of corrections is REFUSED while no "
          "contract states the value axis (PART III G2: UNIQUE(device,metric,t_device) "
          "reclassified every value-correction as a duplicate no-op, suite green)",
          bool(rc_y) and "VALUE-AXIS" in str(rc_y), str(rc_y)[:250])
    y1_fixed = [dict(u) for u in y1_units]
    y1_fixed[1]["intent"] = (
        "append-only revision store; corrections append a new revision; dedup by the natural "
        "identity (device, metric, t_device) - the identity EXCLUDES the value, so a "
        "retry-vs-correction discriminator is required: the payload comparison duty rewrites "
        "a same-identity new-value resend as a revision append and never as a no-op; nextRevision "
        "per delivery")
    rc_y = emit(y1_fixed)
    check("Y1b the chain ACCEPTS once the receiving store contract states the VALUE-AXIS "
          "decision beside the identity (excluded + payload-comparison discriminator)",
          rc_y is None, str(rc_y)[:250])
    # Y1c/Y1d (2026-12-03 live board): the axis was DECIDED as "same key + different content
    # = conflict refused" and the law refused it anyway, because it enumerated only no-op and
    # revision. Refusal is the strongest of the three postures - nothing is dropped silently -
    # so it satisfies (s); the new branch stays narrow enough that plain input validation
    # still does not.
    # Y1c/Y1d (2026-12-03 live board): the axis was DECIDED as "same key + different content
    # = conflict refused" and rule (s) refused it anyway, because the pattern enumerated only
    # no-op and revision. Widened - and the widening is tested where it lives: on the pattern
    # itself, deterministically, not through a chain-closing emit whose corpus depends on which
    # records the board happens to hold. Y1/Y1b above still cover the law end to end.
    from task_rules import VALUE_AXIS_RE as _VA
    _y1_conflict_text = ("dedup by (sessionId, messageId); a resend of the same key with the "
                         "same payload is a no-op returning the stored record, and the same key "
                         "with a different payload is refused as a 409 conflict")
    _y1_validation_text = ("dedup by the natural identity (device, metric, t_device); a "
                           "malformed payload is rejected before insert")
    _y1_silence_text = ("append-only revision store; corrections append a new revision; dedup "
                        "by the natural identity (device, metric, t_device)")
    check("Y1c rule (s) accepts REFUSAL as an axis decision: the same key + a different "
          "payload + an explicit conflict/refusal in one segment satisfies the law, because a "
          "declined write cannot hide a dropped correction (the live board had decided exactly "
          "this and was refused for it)",
          bool(_VA.search(_y1_conflict_text)))
    check("Y1d and the branch stays narrow: plain input validation ('a malformed payload is "
          "rejected') never pairs a SAME key with a DIFFERENT payload, so it does NOT satisfy "
          "(s) - and neither does the unadorned corrections text; the widening cannot become a "
          "free pass",
          not _VA.search(_y1_validation_text) and not _VA.search(_y1_silence_text))

    # Y2/Y2b/Y2c: (t) a strategy-promised mechanism needs a scheduled, UNNEGATED install duty.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-mech.json").write_text(json.dumps(
        {"slug": "mech", "observability": {
            "correlation_key": "requestId carried in the async context and propagated to log "
                               "lines via context-propagation",
            "step_logs": ["packet received"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "packets.received", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    mech_hints = {"package": "com.mech", "implements": [], "dependencies": [],
                  "methods": [{"signature": "ingest(P p)", "returns": "void"}]}
    mech_claimer = dict(gtask("T2-963", "com.mech.Ingress", 2, project="mech", hints=mech_hints))
    mech_claimer["observability"] = {"step_logs": ["packet received"]}
    rc_y = emit([mech_claimer])
    check("Y2 (t) a strategy promising correlation 'via <mechanism>' with NO unit scheduling "
          "the install duty is REFUSED (PART III G3: promise and plan disagreed, every gate "
          "green because nothing compares a promise to a duty)",
          bool(rc_y) and "INSTALLS the mechanism" in str(rc_y), str(rc_y)[:250])
    mech_wiring = gtask("T2-964", "com.mech.Wiring", 2, project="mech",
                        intent="wiring unit: add the context-propagation dependency and enable "
                               "automatic context-propagation at boot", hints=mech_hints)
    rc_y = emit([mech_claimer, mech_wiring])
    check("Y2b the batch ACCEPTS once a unit declares the install duty with the strategy's own "
          "mechanism token", rc_y is None, str(rc_y)[:250])
    mech_negated = gtask("T2-965", "com.mech.Manual", 2, project="mech",
                         intent="correlation via manual argument passing: no context-propagation "
                                "library is used, log lines carry the key only when hand-passed",
                         hints=mech_hints)
    for _f in settings.QUEUE_DIR.glob("*-mech.json"):
        _f.unlink()  # the claim/duty layers read the whole board: clear Y2b's accepted tasks
    mech_claimer2 = dict(mech_claimer, id="T2-970")
    rc_y = emit([mech_claimer2, mech_negated])
    check("Y2c a NEGATED mention of the mechanism is the divergence, not the duty (the exact "
          "'no context-propagation library is used' sentence the v9 plan tabled)",
          bool(rc_y) and "INSTALLS the mechanism" in str(rc_y), str(rc_y)[:250])
    # Y2d-Y2f (2026-12-03 bench_live): (t) was a WALL, not a gate. The strategy architect
    # mints the scaffold task before the planner writes any stage-2 unit, so the promise was
    # judged against an empty duty set - unsatisfiable at that moment, and the watcher burned
    # three attempts re-emitting a record the gate could never accept. Separately the token
    # kept the connective that followed the mechanism ('Reactor Context and'), which a plan
    # naming the library correctly could never satisfy.
    for _f in settings.QUEUE_DIR.glob("*-mech.json"):
        _f.unlink()
    _mech_scaffold = gtask("T0-976", "Scaffold976", 0, project="mech", path="pom.xml",
                           intent="Generate the mech root")
    rc_y = emit([_mech_scaffold])
    check("Y2d a stage-0-only batch is NOT refused for a promise no stage-2 unit can answer "
          "yet (the scaffold must be mintable, or the plan phase deadlocks at its own first "
          "record)", "INSTALLS the mechanism" not in str(rc_y), str(rc_y)[:250])
    rc_y = emit([dict(mech_claimer, id="T2-977")])
    check("Y2e the SAME promise refuses once a stage-2 unit joins without the install duty "
          "(the law is deferred by one batch, never disabled)",
          bool(rc_y) and "INSTALLS the mechanism" in str(rc_y), str(rc_y)[:250])
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-mecht.json").write_text(
        json.dumps({"slug": "mecht", "observability": {
            "correlation_key": "traceId propagated via Reactor Context and micrometer "
                               "context-propagation",
            "step_logs": ["packet received"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "packets.received", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    _mecht_hints = {"package": "com.mecht", "implements": [], "dependencies": [],
                    "methods": [{"signature": "ingest(P p)", "returns": "void"}]}
    _mecht_duty = gtask("T2-978", "com.mecht.Wiring", 2, project="mecht",
                        intent="wiring unit: add the Reactor Context dependency and enable the "
                               "micrometer bridge at boot", hints=_mecht_hints)
    rc_y = emit([_mecht_duty])
    check("Y2f the extracted token is the MECHANISM, not the connective that followed it: a "
          "duty naming 'Reactor Context' satisfies a strategy promising 'via Reactor Context "
          "and micrometer context-propagation' (the live refusal demanded the literal words "
          "'Reactor Context and', which no honest plan can schedule)",
          "INSTALLS the mechanism" not in str(rc_y), str(rc_y)[:260])
    # Y3/Y3b/Y3c: (u) layer 1 - every promised boundary crossing is counted or exempted.
    flr_task = flr_seed()
    rc_y = emit([flr_task])
    check("Y3 (u) a strategy step log with no metric pairing ('shipment broadcast downstream') "
          "is REFUSED (PART III G4: the broadcast/windowed boundaries were logged, never counted "
          "- the floor looked complete because it only checked claims of what it promised)",
          bool(rc_y) and "broadcast" in str(rc_y) and "nobody" in str(rc_y), str(rc_y)[:250])


def test_y_refusal_classes_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    flr_task = flr_seed()          # self-seeded: this section ran only after _a before
    flr_fixed = json.loads((settings.ROOT / "blackboard" / "complete"
                            / "execution-strategy-flr.json").read_text())
    flr_fixed["observability"]["metrics"].append(
        {"name": "shipments.broadcast", "type": "counter", "tags": []})
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flr.json").write_text(
        json.dumps(flr_fixed))
    rc_y = emit([flr_task])
    check("Y3b the floor ACCEPTS once a counter pairs with every promised step "
          "(name-token overlap: shipments.broadcast <-> 'shipment broadcast downstream')",
          rc_y is None, str(rc_y)[:250])
    flr_exempt = json.loads((settings.ROOT / "blackboard" / "complete"
                             / "execution-strategy-flr.json").read_text())
    del flr_exempt["observability"]["metrics"][-1]
    flr_exempt["observability"]["uncounted_steps"] = [
        {"step": "shipment broadcast downstream", "reason": "bounded by the replay sink's own "
         "waterfall metric owned by the platform exporter"}]
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flr.json").write_text(
        json.dumps(flr_exempt))
    for _f in settings.QUEUE_DIR.glob("*-flr.json"):
        _f.unlink()  # clear Y3b's accepted task so its claims do not double with Y3c's
    flr_task2 = dict(flr_task, id="T2-971")
    rc_y = emit([flr_task2])
    check("Y3c an explicit `uncounted_steps` entry with its reason exempts the step "
          "(the honest posture becomes a recorded decision, not a silent hole)",
          rc_y is None, str(rc_y)[:250])
    # Y4/Y4b/Y4c: (u) layer 2 - no contracted failure outcome is unmetered.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flm.json").write_text(json.dumps(
        {"slug": "flm", "observability": {
            "correlation_key": "cid",
            "step_logs": ["event enqueued"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "events.enqueued", "type": "counter", "tags": ["outcome"]}],
            "export": {"logs": "structured file sink"}}}))
    flm_hints = {"package": "com.flm", "implements": [], "dependencies": [],
                 "methods": [{"signature": "publish(E e)", "returns": "boolean",
                              "semantics": "TRUE=event enqueued; FALSE=event dropped after "
                                           "the FAILED audit (the subscriber keeps running)"}]}
    flm_task = dict(gtask("T2-967", "com.flm.Publisher", 2, project="flm", hints=flm_hints))
    flm_task["observability"] = {"step_logs": ["event enqueued"]}
    rc_y = emit([flm_task])
    check("Y4 (u) a tabled FALSE='dropped after the FAILED audit' signal with no counting "
          "meter is REFUSED (PART III G4: audited-but-uncounted failures - the losing pipeline "
          "that reports a healthy dashboard)",
          bool(rc_y) and "uncounted" in str(rc_y), str(rc_y)[:250])
    flm_metered = json.loads((settings.ROOT / "blackboard" / "complete"
                              / "execution-strategy-flm.json").read_text())
    flm_metered["observability"]["metrics"].append(
        {"name": "events.dropped", "type": "counter", "tags": ["stage"]})
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flm.json").write_text(
        json.dumps(flm_metered))
    rc_y = emit([flm_task])
    check("Y4b the plan ACCEPTS once the floor carries the paired drop counter "
          "(telemetry.pipeline.dropped{stage}'s abstract shape: events.dropped{stage})",
          rc_y is None, str(rc_y)[:250])
    flm_posture = json.loads((settings.ROOT / "blackboard" / "complete"
                              / "execution-strategy-flm.json").read_text())
    del flm_posture["observability"]["metrics"][-1]
    flm_posture["observability"]["uncounted_failures"] = (
        "per-event drops continue to be audit-only: accepted posture, the audit table is the "
        "operator surface, reason recorded with the owner sign-off")
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flm.json").write_text(
        json.dumps(flm_posture))
    for _f in settings.QUEUE_DIR.glob("*-flm.json"):
        _f.unlink()  # clear Y4b's accepted task before the posture variant re-emits
    flm_posture_task = dict(flm_task, id="T2-972")
    rc_y = emit([flm_posture_task])
    check("Y4c a declared `uncounted_failures` posture ACCEPTS - the silence becomes a "
          "decision on the board", rc_y is None, str(rc_y)[:250])
    # Z1/Z1b/Z1c: (w) a stage-1 test task owns a TEST file. 2026-11-17 drain: the architect
    # emitted EVERY tester task with the paired production unit's path; the tester - bound to
    # "ONE unit test at task `path`" / "Only `path` writable" - wrote @Test classes into
    # src/main/java, where JUnit/AssertJ/Mockito/reactor-test are invisible to the main
    # classpath; the import-closure guard killed the drain at the first red close-out.
    z_t1 = gtask("T1-983", "Ping", 1, project="zw", path="src/main/java/z/Ping.java",
                 hints=z_hints)
    z_t2 = gtask("T2-983", "Ping", 2, deps=("T1-983",), project="zw",
                 path="src/main/java/z/Ping.java", hints=z_hints)
    rc_z = emit([z_t1, z_t2])
    check("Z1 (w) a stage-1 test task whose path IS the paired unit's production file is "
          "REFUSED at emit (one file cannot hold the frozen test and the woven unit)",
          bool(rc_z) and "stage-1 test path" in str(rc_z), str(rc_z)[:250])


def test_y_refusal_classes_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    z_test = gtask("T1-984", "Ping", 1, project="zw", path="src/test/java/z/PingTest.java",
                   hints=z_hints)
    z_impl = gtask("T2-984", "Ping", 2, deps=("T1-984",), project="zw",
                   path="src/main/java/z/Ping.java", hints=z_hints)
    rc_z = emit([z_test, z_impl])
    check("Z1b the pair ACCEPTS once the test task owns its own test artifact (the "
          "src/test/java convention every previous drain used)",
          rc_z is None, str(rc_z)[:250])
    z_owner = gtask("T2-985", "Ping", 2, project="zx", path="src/main/java/z/Ping.java",
                    hints=z_hints)
    z_leech = gtask("T1-985", "Pong", 1, project="zx", path="src/main/java/z/Ping.java",
                    hints=z_hints)
    for _f in settings.QUEUE_DIR.glob("*-zx.json"):
        _f.unlink()  # the pair of ids below reuses them; start the foreign-path case clean
    rc_z = emit([z_owner, z_leech])
    check("Z1c the rule is board-wide, not pair-local: a test task aimed at ANOTHER unit's "
          "production file is REFUSED too (foreign-file tests are the same poison)",
          bool(rc_z) and "T1-985" in str(rc_z), str(rc_z)[:250])
    # Z2/Z2b/Z2c: (x) a mapped inbound handler must name a registration its framework can
    # execute (2026-11-17 drain: the controller intent pinned "no scanning-registration
    # annotation: registered only by the wiring factory" - WebFlux's isHandler accepts only
    # @Controller classes (bytecode-verified), so the bean existed, boot was green and every
    # request answered 404; only the e2e slice caught it).
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-z2.json").write_text(json.dumps(
        {"slug": "z2", "tech_stack": {"language": "Java 21"}, "observability": {
            "correlation_key": "cid",
            "step_logs": ["probe accepted"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "probes.accepted", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    z2_hints = {"package": "com.z2", "implements": [], "dependencies": [],
                "methods": [{"signature": "accept(P p)", "returns": "void"}]}
    z2_serve_hints = dict(z2_hints, routes=[{"method": "POST", "path": "/api/v1/probe",
                                             "duty": "serves"}])
    z2_uses_hints = dict(z2_hints, routes=[{"method": "POST", "path": "/api/v1/probe",
                                            "duty": "uses"}])
    z2_tester = gtask("T1-988", "ProbeController", 1, project="z2",
                      path="src/test/java/z2/ProbeControllerTest.java", hints=z2_serve_hints)
    z2_slice = gtask("T1-989", "EntrySlice", 1, project="z2",
                     path="src/test/java/z2/EntrySliceTest.java",
                     hints=z2_uses_hints,
                     intent="end-to-end request-path slice driving POST /api/v1/probe and "
                            "asserting the durable row")
    z2_pojo = dict(gtask("T2-988", "ProbeController", 2, deps=("T1-988",), project="z2",
                         hints=z2_serve_hints,
                         intent="POST /api/v1/probe endpoint handler. Declared via class-level "
                                "@RequestMapping with @ResponseBody methods and no scanning-"
                                "registration annotation: it is registered only by the wiring factory."),
                   layer="interface")
    z2_pojo["observability"] = {"step_logs": ["probe accepted"]}
    rc_z = emit([z2_tester, z2_slice, z2_pojo])
    check("Z2 (x) an inbound HANDLER unit forbidding the stack's marker while crediting the "
          "factory alone is REFUSED (the green boot answering 404 on its own endpoint)",
          bool(rc_z) and "404" in str(rc_z), str(rc_z)[:250])
    z2_marked = dict(z2_pojo,
                     intent="POST /api/v1/probe endpoint handler. Class-level @Controller + "
                            "@RequestMapping with @ResponseBody methods: it self-registers "
                            "through the marker (WebFlux maps only annotated classes); the "
                            "wiring unit supplies its collaborators and never re-produces it.")
    rc_z = emit([z2_tester, z2_slice, z2_marked])
    check("Z2b the batch ACCEPTS once the handler names its marker registration",
          rc_z is None, str(rc_z)[:250])
    z2f_tester = gtask("T1-992", "RequestAdmissionFilter", 1, project="z2",
                       path="src/test/java/z2/RequestAdmissionFilterTest.java", hints=z2_hints)
    z2_filter = gtask("T2-990", "RequestAdmissionFilter", 2, deps=("T1-992",), project="z2",
                      hints=z2_hints,
                      intent="WebFilter adopting the inbound request header into the Reactor "
                             "Context. No stereotype: it is registered only by the wiring "
                             "factory as a filter bean.")
    rc_z = emit([z2f_tester, z2_filter])
    check("Z2c the rule exempts NON-handler components: a factory-built WebFilter never needs "
          "the handler marker - refusing it would be the (r)-style gate-vs-gate trap",
          rc_z is None, str(rc_z)[:250])
