"""test_plan_gates/test_pg_sf_literals.py: sections test_sf_shared_literals_a, test_sf_shared_literals_b, test_sf_shared_literals_c, test_z5z6_properties_guard, test_sf17_value_seed (source order = the chain; the folder is the module)."""
from ._shared import (
    CFG_SLUG,
    VOC_CONS_OK,
    VOC_FACADE_OK,
    VOC_SCAFFOLD,
    VOC_SLUG,
    cfg_reset,
    cfg_scaffold,
    emit,
    gtask,
    guard_hints,
    json,
    settings,
    task_queue,
    voc_pair,
    voc_reset,
)


def test_sf_shared_literals_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- SF. rule (z): shared literals are tabled, not prose (2026-11-19, the R1/R2 roots).
    #     R1 froze the metrics facade's delivered spelling against the consumer test's planned
    #     spelling - both artifacts were frozen law, the coder between them died 3/3. R2 froze a
    #     controller test posting a route no contract served. The two `ast_hints` fields plus this
    #     gate are the repair; every case below is the live shape, kept stack-neutral.
    (settings.COMPLETE_DIR / f"execution-strategy-{VOC_SLUG}.json").write_text(json.dumps({
        "slug": VOC_SLUG, "language": "Java 21", "modules": [VOC_SLUG],
        "layers": ["domain", "application"], "build_order": ["domain"],
        "bounded_contexts": ["Voc"],
        "surfaces": [{"name": "voc ingest", "kind": "http", "context": "Voc",
                      "operations": ["POST"], "method": "POST", "path": "/x"}],
        "contexts_without_inbound": [],
        "persistence": {"data_model": "voc_row (id, value)"},
        "observability": {"correlation_key": "cid", "step_logs": ["voc accepted"],
                          "audit_trail": {"port": "Audit.record(A)"},
                          "metrics": [{"name": "voc.accepted", "type": "counter", "tags": []}],
                          "export": {"logs": "structured file sink"}}}))
    VOC_SCAFFOLD["layer"] = "root"
    VOC_SCAFFOLD["export"] = task_queue.SCAFFOLD_EXPORT
    # R1 exact shape: the facade registers one spelling, the plan/floor/consumer use another.
    facade_drift = json.loads(json.dumps(VOC_FACADE_OK))
    facade_drift["meters"] = [{"name": "voc.validation.failed", "duty": "owns"}]
    cons_floor = json.loads(json.dumps(VOC_CONS_OK))
    cons_floor["meters"] = [{"name": "voc.samples.validation_failed", "duty": "uses"}]
    voc_reset()
    rc_sf = emit(voc_pair(641, facade_drift, cons_floor))
    check("SF1 the R1 pair is REFUSED at emit: a meter 'uses' no unit owns, naming the closest "
          "tabled spelling and the off-plan owned name (2026-11-18 live: both spellings became "
          "frozen law and the coder between them died 3/3)",
          bool(rc_sf) and "voc.samples.validation_failed" in str(rc_sf)
          and "OWNED by none" in str(rc_sf) and "closest tabled spelling" in str(rc_sf)
          and "voc.validation.failed" in str(rc_sf) and "never planned it" in str(rc_sf),
          str(rc_sf)[:300])
    voc_reset()
    rc_sf = emit(voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK))
    check("SF2 the same plan with ONE verbatim spelling (facade owns, consumer uses, twins "
          "mirror, floor claimed) is ACCEPTED - the law refuses the drift, not the vocabulary",
          rc_sf is None, str(rc_sf)[:300])
    facade2 = json.loads(json.dumps(VOC_FACADE_OK))
    own_two = voc_pair(651, VOC_FACADE_OK, VOC_CONS_OK)
    for record in own_two:
        if record["id"] == "T2-652":
            other = json.loads(json.dumps(VOC_FACADE_OK))
            record["ast_hints"] = other
            record["path"] = "src/main/java/voc/Second.java"
            record["export"] = "Second"
    voc_reset()
    rc_sf = emit(own_two)
    check("SF3 a meter OWNED by two units is REFUSED - rule (l)'s one owner is now machine-checkable "
          "(the double registration the plan could hide in prose)",
          bool(rc_sf) and "OWNED by units" in str(rc_sf), str(rc_sf)[:220])
    (settings.COMPLETE_DIR / f"execution-strategy-{VOC_SLUG}.json").write_text(json.dumps({
        "slug": VOC_SLUG, "observability": {
            "correlation_key": "cid", "step_logs": ["voc accepted"],
            "audit_trail": {"port": "Audit.record(A)"},
            "metrics": [{"name": "voc.accepted", "type": "counter", "tags": []},
                        {"name": "voc.rejected", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    voc_reset()
    rc_sf = emit(voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK))
    check("SF4 a floor meter NO unit owns is REFUSED once the whole domain carries the fields - "
          "completeness, the half rule (u)'s fuzzy pairing could not see verbatim",
          bool(rc_sf) and "voc.rejected" in str(rc_sf) and "tables it" in str(rc_sf),
          str(rc_sf)[:260])
    # R2 exact shape: the test posts a route no table serves, while the unit's prose spells it.
    cons_r2 = json.loads(json.dumps(VOC_CONS_OK))
    r2_batch = voc_pair(641, VOC_FACADE_OK, cons_r2)
    for record in r2_batch:
        if record["id"] == "T1-642":
            record["intent"] = "posts /voc/packets and expects 202"
    (settings.COMPLETE_DIR / f"execution-strategy-{VOC_SLUG}.json").write_text(json.dumps({
        "slug": VOC_SLUG, "observability": {
            "correlation_key": "cid", "step_logs": ["voc accepted"],
            "audit_trail": {"port": "Audit.record(A)"},
            "metrics": [{"name": "voc.accepted", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    voc_reset()
    rc_sf = emit(r2_batch)
    check("SF5 the R2 pair is REFUSED: a staged unit spells a route ('/voc/packets') its own table "
          "does not carry - the frozen test of 2026-11-18 posted a URI no contract served and the "
          "deny-by-default chain answered 500 for every one of its six cases",
          bool(rc_sf) and "/voc/packets" in str(rc_sf) and "ast_hints.routes does not carry it"
          in str(rc_sf), str(rc_sf)[:260])
    guard_batch = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK) + [
        gtask("T1-643", "GuardTest", 1, deps=("T0-640",), project=VOC_SLUG,
              path="src/test/java/voc/Guard1203Test.java",
              intent="the guard admits POST /voc/ingest callers, denies the rest",
              hints=guard_hints),
        gtask("T2-643", "Guard", 2, deps=("T1-643",), project=VOC_SLUG,
              intent="the guard admits POST /voc/ingest callers, denies the rest",
              hints=guard_hints)]
    voc_reset()
    rc_sf = emit(guard_batch)
    check("SF6 a guard citing the served (method, path) VERBATIM with duty 'uses' ACCEPTS - the "
          "citation is the join, not a second claim of the route", rc_sf is None, str(rc_sf)[:260])


def test_sf_shared_literals_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    unserved = json.loads(json.dumps(guard_hints))
    unserved["routes"] = [{"method": "POST", "path": "/voc/gone", "duty": "uses"}]
    guard_batch2 = voc_pair(645, VOC_FACADE_OK, VOC_CONS_OK)
    guard_batch2[-2]["ast_hints"] = unserved
    guard_batch2[-1]["ast_hints"] = unserved
    guard_batch2[-2]["intent"] = "the guard admits POST /voc/gone callers, denies the rest"
    guard_batch2[-1]["intent"] = "the guard admits POST /voc/gone callers, denies the rest"
    voc_reset()
    rc_sf = emit(guard_batch2)
    check("SF6b a cited route SERVED by no unit is REFUSED naming the route (the (y2) reach "
          "doctrine, generalized to every request-path literal)",
          bool(rc_sf) and "/voc/gone" in str(rc_sf) and "SERVED by none" in str(rc_sf),
          str(rc_sf)[:260])
    double = json.loads(json.dumps(VOC_CONS_OK))
    pair = voc_pair(651, VOC_FACADE_OK, VOC_CONS_OK)
    second = gtask("T2-653", "SecondIn", 2, deps=("T2-1221", "T2-652"), project=VOC_SLUG,
                   intent="answers POST /voc/ingest with summary counts", hints=double)
    second_t = gtask("T1-653", "SecondInTest", 1, deps=("T0-640",), project=VOC_SLUG,
                     path="src/test/java/voc/Second1231Test.java",
                     intent="answers POST /voc/ingest with summary counts", hints=double)
    voc_reset()
    rc_sf = emit(pair + [second_t, second])
    check("SF7 a route `serves`ed by TWO units is REFUSED - two handlers, one path, is the same "
          "double-ownership class SF3 refuses for meters",
          bool(rc_sf) and "/voc/ingest" in str(rc_sf) and "serves`ed by units" in str(rc_sf),
          str(rc_sf)[:260])
    twin_bad = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK)
    for record in twin_bad:
        if record["id"] == "T1-642":
            record["ast_hints"] = json.loads(json.dumps(VOC_CONS_OK))
            record["ast_hints"]["routes"] = [{"method": "POST", "path": "/voc/ingest",
                                              "duty": "uses"}]
    voc_reset()
    rc_sf = emit(twin_bad)
    _sf8_twin = json.loads((settings.QUEUE_DIR / "T1-642-voc.json").read_text())
    check("SF8 the test/code twins of one unit carrying DIFFERENT tables is HEALED, not "
          "refused (2026-11-25 wire tier): the CODE side owns the interface and the engine "
          "mirrors its table onto the test twin before the joins read it - the carriers "
          "promised 'z4 by construction' since the compact form shipped, a BOARD-object "
          "draft kept two typed copies, and the v5 run paid a full repair round for a drift "
          "it manufactured itself; the emitted T1 now carries the code-side table byte-"
          "identical, the pair freeze class cannot recur at any tier (seed-002 regen)",
          rc_sf is None and _sf8_twin["ast_hints"] == twin_bad[4]["ast_hints"],
          str(rc_sf)[:220])
    board_twin = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK)
    late = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK)
    late = [r for r in late if str(r.get("id")) != "T1-642"]
    for record in late:
        if record["id"] == "T2-642":
            record["ast_hints"] = json.loads(json.dumps(VOC_CONS_OK))
            record["ast_hints"]["meters"] = [{"name": "voc.accepted", "duty": "owns"}]
    voc_reset()
    (settings.COMPLETE_DIR / "T1-642-voc.json").write_text(json.dumps(
        gtask("T1-642", "UseCaseTest", 1, deps=("T0-640",), project=VOC_SLUG,
              path="src/test/java/voc/UseCase642Test.java",
              intent="asserts the recorded facts", hints=VOC_CONS_OK)))
    rc_sf = emit(late)
    check("SF9 a staged task contradicting the table its twin ALREADY carries on the board is "
          "REFUSED naming the delivered twin and --replan (a regen may add the vocabulary keys, "
          "never re-spell the shared ones)",
          bool(rc_sf) and "T1-642" in str(rc_sf) and "--replan" in str(rc_sf), str(rc_sf)[:260])
    (settings.COMPLETE_DIR / "T1-642-voc.json").unlink()
    prose_safe = json.loads(json.dumps(VOC_CONS_OK))
    safe_batch = voc_pair(641, VOC_FACADE_OK, prose_safe,
                          cons_intent=("answers POST /voc/ingest; consumes application/json and "
                                       "produces text/event-stream; reads ${DB_URL} from the "
                                       "environment"))
    voc_reset()
    rc_sf = emit(safe_batch)
    check("SF10 the route scan does NOT fire on media types, env placeholders or relative paths "
          "(over-refusing a lawful plan is the same defect wearing the other uniform)",
          rc_sf is None, str(rc_sf)[:260])
    bad_duty = json.loads(json.dumps(VOC_CONS_OK))
    bad_duty["meters"] = [{"name": "voc.accepted", "duty": "records"}]
    voc_reset()
    rc_sf = emit(voc_pair(641, VOC_FACADE_OK, bad_duty))
    check("SF11 an off-schema vocabulary duty is refused at SHAPE time ('records' is not a duty: "
          "the enums are the closed set)",
          bool(rc_sf) and "duty in ['owns', 'uses']" in str(rc_sf), str(rc_sf)[:200])


def test_sf_shared_literals_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    prose_meter = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK)
    for record in prose_meter:
        if record["id"] in ("T1-641", "T2-641"):
            record["ast_hints"] = json.loads(json.dumps(VOC_FACADE_OK))
            record["ast_hints"]["meters"] = []
    voc_reset()
    rc_sf = emit(prose_meter)
    check("SF12 a unit whose COLLABORATOR table was emptied while consumers still cite the meter "
          "is caught by the ownership half, not by silence: 'uses' with an empty owner list is "
          "'OWNED by none' (the D15 regen could launder a name only while prose was the join)",
          bool(rc_sf) and "OWNED by none" in str(rc_sf), str(rc_sf)[:260])
    # SF19/SF20: THE WRITABLE CHANNEL (2026-11-19 operator review - the prompt-contract trap:
    #     a stage-2 unit whose path is a template file has no writer on this board - the weaver
    #     splices source, the text route serves configuration documents, and no agent authors
    #     .st/.txt; the plan must move the artifact into a type or a config document).
    WCH = "wch"
    def wch_units(path):
        s = gtask("T0-655", "Scaffold", 0, project=WCH, path="pom.xml", intent="Generate the wch root")
        s["layer"] = "root"
        s["export"] = task_queue.SCAFFOLD_EXPORT
        h = {"package": "com.wch.p", "implements": [], "dependencies": [],
             "methods": [{"signature": "system()", "returns": "String"}]}
        t1 = gtask("T1-656", "PromptContractTest", 1, deps=("T0-655",), project=WCH,
                   path="src/test/java/wch/PromptContractTest.java", hints=h,
                   intent="asserts the five contract members")
        t2 = gtask("T2-656", "PromptContract", 2, deps=("T1-656",), project=WCH, hints=h,
                   path=path, intent="the versioned prompt contract: role, placeholders, "
                                      "output-schema ref, refusal text")
        t2["layer"] = "application"
        return [s, t1, t2]
    for _f in list(settings.QUEUE_DIR.glob("T?-65*-wch.json")) + list(settings.ERROR_DIR.glob("T?-65*-wch.json")):
        _f.unlink()
    rc_sf = emit(wch_units("src/main/resources/prompts/system.st"))
    check("SF19 a stage-2 unit planned onto a template file is REFUSED at emit - no writer on "
          "this board authors .st/.txt/.md, so the duty would deadlock at its first red gate "
          "(the D4 class: a duty with no lawful channel)",
          bool(rc_sf) and "system.st" in str(rc_sf)
          and "no agent of this board authors template or text files" in str(rc_sf),
          str(rc_sf)[:220])
    for _f in list(settings.QUEUE_DIR.glob("T?-65*-wch.json")) + list(settings.ERROR_DIR.glob("T?-65*-wch.json")):
        _f.unlink()
    rc_sf = emit(wch_units("src/main/java/com/wch/p/PromptContract.java"))
    check("SF20 the SAME unit ACCEPTS as a source type (the Java-home remedy named by the "
          "refusal) - the contract becomes tabled members the tester asserts and the weaver "
          "lands", rc_sf is None, str(rc_sf)[:220])
    for _f in list(settings.QUEUE_DIR.glob("T?-65*-wch.json")):
        _f.unlink()
    voc_reset()


def test_z5z6_properties_guard(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- z5: property paths are shared literals (R4), and z6: a guard's products are
    #     visible to the surface it guards (R3). Both joins ride _shared_literal_errors.
    CFG_BIND = {"package": "com.cfg.creds", "implements": [], "dependencies": [],
                "methods": [],
                "config": [{"path": "demo.creds", "kind": "list",
                            "fields": ["id", "secret-hash", "scope"]}]}
    CFG_WRITE_BAD = {"package": "com.cfg", "implements": [], "dependencies": [], "methods": [],
                     "config": [{"path": "demo.creds.secret-hash", "kind": "value"}]}
    CFG_WRITE_OK = {"package": "com.cfg", "implements": [], "dependencies": [], "methods": [],
                    "config": [{"path": "demo.creds", "kind": "list",
                                "fields": ["id", "secretHash", "scope"]}]}
    def cfg_units(num, write_hints):
        """binder family `num` + config-writer family `num+1` (twins share tables)."""
        bind_t = gtask(f"T1-{num}", "Creds", 1, deps=("T0-631",), project=CFG_SLUG,
                       path=f"src/test/java/cfg/Creds{num}Test.java", hints=CFG_BIND,
                       intent="the credential list binds demo.creds entries (id, secret-hash, scope)")
        bind = gtask(f"T2-{num}", "Creds", 2, deps=(f"T1-{num}",), project=CFG_SLUG,
                     hints=CFG_BIND,
                     intent="the credential list binds demo.creds entries (id, secret-hash, scope)")
        bind["layer"] = "application"
        bind_t["layer"] = "application"
        w_t = gtask(f"T1-{num + 1}", "AppYml", 1, deps=("T0-631",), project=CFG_SLUG,
                    path=f"src/test/java/cfg/AppYml{num + 1}Test.java", hints=write_hints,
                    intent="the loader binds the seeded credential entries")
        w = gtask(f"T2-{num + 1}", "AppYml", 2, deps=(f"T1-{num + 1}",), project=CFG_SLUG,
                  path="src/main/resources/application.yml", hints=write_hints,
                  intent="runtime config application.yml seeds the credential entries "
                         "for every profile the plan names")
        w["layer"] = "shared"
        w_t["layer"] = "shared"
        w["export"] = "application.yml"
        return [cfg_scaffold(), bind_t, bind, w_t, w]
    cfg_reset()
    rc_sf = emit(cfg_units(632, CFG_WRITE_BAD))
    check("SF13 the R4 pair is REFUSED: the record tables `demo.creds` as a LIST while the config "
          "contract seeds a dotted child `demo.creds.secret-hash` - no binder reads a scalar child "
          "of a list and no writer can satisfy both (2026-11-19 live: devices list vs "
          "devices.secret-hash, the credential store booted empty forever)",
          bool(rc_sf) and "demo.creds.secret-hash" in str(rc_sf) and "tabled as a LIST" in str(rc_sf),
          str(rc_sf)[:260])
    cfg_reset()
    rc_sf = emit(cfg_units(632, CFG_WRITE_OK))
    check("SF14 the citation pair ACCEPTS across relaxed-binding spellings (the writer's camel "
          "field `secretHash` IS the binder's kebab `secret-hash` - the canonical form is the "
          "runtime's own), one path, one kind, one field set",
          rc_sf is None, str(rc_sf)[:260])
    cfg_reset()
    rc_sf = emit(cfg_units(632, {"package": "com.cfg", "implements": [], "dependencies": [],
                                 "methods": []}))
    _sf15_written = json.loads((settings.QUEUE_DIR / "T2-633-cfg.json").read_text())
    check("SF15 coverage is a WIRE, not a refusal and not a typing job (2026-11-25 PHASE "
          "1.5): a configuration-artifact unit that carries no table while the board tables "
          "paths receives EVERY binder entry VERBATIM at the batch - kind and element fields "
          "included - so the shape stays owned by the record that binds it and the document "
          "unit still answers for the full surface (the old empty-table refusal taught "
          "sessions to copy; the wire makes the copy deterministic and frees the lint to "
          "judge completeness)",
          rc_sf is None
          and [str(e.get("path")) for e in _sf15_written["ast_hints"]["config"]] == ["demo.creds"]
          and _sf15_written["ast_hints"]["config"][0].get("kind") == "list", str(rc_sf)[:260])


def test_sf17_value_seed(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- SF17: the value-seed backfill must land on the HOST side only (2026-12-02 live
    #     seed-003: wire_config_coverage kept the FIRST binder's entry object in `seeded`, so a
    #     second binder's spelled value mutated T2-029 in place while its twin T1-029 kept the
    #     empty slot - the batch refused a pair the session had drafted IDENTICAL, the bucket
    #     went exhausted fighting an engine-made mismatch, and the host table itself silently
    #     kept the empty seed the spell was supposed to fill).
    _sf17 = [cfg_scaffold()]
    for _num, _val in ((634, ""), (635, "10")):
        _hints = {"package": "com.cfg.rate", "implements": [], "dependencies": [], "methods": [],
                  "config": [{"path": "demo.rate", "kind": "value", "value": _val}]}
        _t = gtask(f"T1-{_num}", f"Rate{_num}", 1, deps=("T0-631",), project=CFG_SLUG,
                   path=f"src/test/java/cfg/Rate{_num}Test.java", hints=_hints,
                   intent=f"binds demo.rate and reads the request limit of family {_num}")
        _c = gtask(f"T2-{_num}", f"Rate{_num}", 2, deps=(f"T1-{_num}",), project=CFG_SLUG,
                   hints=_hints, path=f"src/main/java/com/cfg/rate/Rate{_num}.java",
                   intent=f"binds demo.rate and reads the request limit of family {_num}")
        _t["layer"] = "application"
        _c["layer"] = "application"
        _sf17 += [_t, _c]
    _wt17 = gtask("T1-636", "AppYml", 1, deps=("T0-631",), project=CFG_SLUG,
                  path="src/test/java/cfg/AppYml636Test.java",
                  hints={"package": "com.cfg", "implements": [], "dependencies": [], "methods": []},
                  intent="the loader binds the seeded rate default")
    _w17 = gtask("T2-636", "AppYml", 2, deps=("T1-636",), project=CFG_SLUG,
                 path="src/main/resources/application.yml",
                 hints={"package": "com.cfg", "implements": [], "dependencies": [], "methods": []},
                 intent="runtime config application.yml seeds the rate default for every profile")
    _w17["layer"] = "shared"
    _wt17["layer"] = "shared"
    _w17["export"] = "application.yml"
    cfg_reset()
    rc_sf = emit(_sf17 + [_wt17, _w17])
    _sf17_host = json.loads((settings.QUEUE_DIR / "T2-636-cfg.json").read_text())
    _sf17_b1 = json.loads((settings.QUEUE_DIR / "T1-634-cfg.json").read_text())
    _sf17_b2 = json.loads((settings.QUEUE_DIR / "T2-634-cfg.json").read_text())
    check("SF17 a spelled value fills the empty seed on every HOST copy (unit and pair twin) and "
          "mutates NO binder record: the first binder's pair stays one table, the host receives "
          "the value, the batch emits - the engine must never manufacture the z4 divergence it "
          "then refuses",
          rc_sf is None
          and [e for e in _sf17_host["ast_hints"]["config"] if e.get("path") == "demo.rate"][0]
          .get("value") == "10"
          and _sf17_b1["ast_hints"]["config"] == _sf17_b2["ast_hints"]["config"]
          and _sf17_b2["ast_hints"]["config"][0].get("value", "") == "",
          str(rc_sf)[:260])
    cfg_reset()
    CHN_SLUG = "chn"
    def chn_batch(entry_extra_deps, guard_methods, guard_deps):
        s = gtask("T0-678", "Scaffold", 0, project=CHN_SLUG, path="pom.xml",
                  intent="Generate the chn project root")
        s["layer"] = "root"
        s["export"] = task_queue.SCAFFOLD_EXPORT
        mgr_h = {"package": "com.chn.auth", "implements": [], "dependencies": [],
                 "methods": [{"signature": "authenticate(String id, String secret)",
                              "returns": "Mono<String>"}]}
        guard_h = {"package": "com.chn.sec", "implements": [], "dependencies": guard_deps,
                   "methods": guard_methods,
                   "routes": [{"method": "POST", "path": "/chn/ing", "duty": "uses"}]}
        entry_deps = ["T1-677"] + [str(d["task_id"]) for d in entry_extra_deps]
        entry_h = {"package": "com.chn.app", "implements": [], "dependencies": entry_extra_deps,
                   "methods": [{"signature": "run()", "returns": "void"}],
                   "routes": [{"method": "POST", "path": "/chn/ing", "duty": "serves"}]}
        units = [s,
                 gtask("T1-675", "ManagerBeanTest", 1, deps=("T0-678",), project=CHN_SLUG,
                       path="src/test/java/chn/ManagerBeanTest.java", hints=mgr_h,
                       intent="asserts the credential check answers both branches"),
                 gtask("T2-675", "ManagerBean", 2, deps=("T1-675",), project=CHN_SLUG,
                       hints=mgr_h, intent="authenticates per-device credentials, admits or denies"),
                 gtask("T1-676", "GuardCfgTest", 1, deps=("T0-678",), project=CHN_SLUG,
                       path="src/test/java/chn/GuardCfgTest.java", hints=guard_h,
                       intent="the chain admits POST /chn/ing scoped callers and denies the rest"),
                 gtask("T2-676", "GuardCfg", 2, deps=("T1-676", "T2-675"), project=CHN_SLUG,
                       hints=guard_h,
                       intent="the chain configuration builds the guard for POST /chn/ing"),
                 gtask("T1-677", "IngressTest", 1, deps=("T0-678",), project=CHN_SLUG,
                       path="src/test/java/chn/IngressTest.java", hints=entry_h,
                       intent="the ingress adapter answers POST /chn/ing"),
                 ]
        entry = gtask("T2-677", "Ingress", 2, deps=tuple(entry_deps), project=CHN_SLUG,
                      hints=entry_h, intent="the ingress adapter answers POST /chn/ing")
        return units + [entry]
    CHAIN_METHODS = [{"signature": "chain(Httpish http, ManagerBean manager)",
                      "returns": "ChainHandle"}]
    CHAIN_DEPS = [{"type": "ManagerBean", "task_id": "T2-675"}]
    def chn_reset():
        for folder in (settings.QUEUE_DIR, settings.ERROR_DIR, settings.COMPLETE_DIR):
            for stale in folder.glob(f"T[0-9]-67[5-9]-{CHN_SLUG}.json"):
                stale.unlink()
    chn_reset()
    rc_sf = emit(chn_batch([{"type": "GuardCfg", "task_id": "T2-676"}],
                           CHAIN_METHODS, CHAIN_DEPS))
    _sf16 = json.loads((settings.QUEUE_DIR / f"T2-677-{CHN_SLUG}.json").read_text())
    check("SF16 the R3 shape is CLOSED BY THE ENGINE at the batch (2026-11-25 bottleneck pass: "
          "z6's transitive pin closure is graph arithmetic - sessions drifted it and paid a "
          "repair family for it; the manifest wire SP10 proved the pattern): the surface that "
          "pins its guard but not the guard's own concrete product gets the missing "
          "{type, task_id} collaborator AND the dependsOn edge written into the EMITTED record "
          "- the batch no longer refuses what Python can complete, and _shared_literal_errors "
          "keeps the join as the assertion behind the wire (rule (z6) as wiring, not typing)",
          rc_sf is None
          and {"type": "ManagerBean", "task_id": "T2-675"}
              in _sf16["ast_hints"]["dependencies"]
          and "T2-675" in _sf16["dependsOn"]
          and {"type": "ManagerBean", "task_id": "T2-675"} in json.loads(
              (settings.QUEUE_DIR / f"T1-677-{CHN_SLUG}.json").read_text()
          )["ast_hints"]["dependencies"],
          str(rc_sf)[:300])
    chn_reset()
    rc_sf = emit(chn_batch([{"type": "GuardCfg", "task_id": "T2-676"},
                            {"type": "ManagerBean", "task_id": "T2-675"}],
                           CHAIN_METHODS, CHAIN_DEPS))
    check("SF17 the same plan ACCEPTS once the surface also pins the guard's product - the pin is "
          "the contract that lets the tester double what the container must build (the live "
          "T2-025 pattern, generalized)", rc_sf is None, str(rc_sf)[:300])
    chn_reset()
    rc_sf = emit(chn_batch([{"type": "GuardCfg", "task_id": "T2-676"}],
                           [{"signature": "chain(Httpish http)", "returns": "ChainHandle"}], []))
    check("SF18 the law does not fire on framework-only parameters: no PROJECT product is named, "
          "nothing more to pin - over-refusing a lawful plan is the same defect wearing the "
          "other uniform", rc_sf is None, str(rc_sf)[:300])
    chn_reset()
