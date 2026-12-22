"""test_plan_gates/test_pg_x_substrate.py: sections test_x_substrate_gates_a, test_x_substrate_gates_b, test_x_substrate_gates_c, test_x_substrate_gates_d (source order = the chain; the folder is the module)."""
from ._shared import (
    drop_strategy,
    put_strategy,
    SEC_REPO,
    assembly,
    contextlib,
    emit,
    gtask,
    io,
    json,
    plan_obligations,
    plan_wave,
    settings,
    tdd_engine,
    test_gate,
    workspace,
    xs,
    xs_tree,
    xu_hints,
)


def test_x_substrate_gates_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- X. the REAL-SUBSTRATE / REQUEST-PATH / IDEMPOTENCY plan gates (a mocked
    #    DatabaseClient can hide an unpopulated NOT NULL PK while tests and a
    #    contextLoads boot stay green).
    x_mockonly_t1 = gtask("T1-941", "com.x.AuditMock", 1, project="xu",
                          path="src/test/java/x/AuditMockTest.java",
                          intent="Test the audit adapter with a mocked database client.",
                          hints=xu_hints)
    x_mockonly_t2 = gtask("T2-941", "com.x.AuditMock", 2, deps=("T1-941",), project="xu",
                          path="src/main/java/x/AuditMock.java",
                          intent="INSERT INTO audit_trail (actor, action) VALUES ...",
                          hints=xu_hints)
    rc_x = emit([x_mockonly_t1, x_mockonly_t2])
    check("X1 an SQL-executing unit whose paired test intent lacks a real-substrate demand "
          "is REFUSED (the N1 class: mocked client proves shape, never schema fit)",
          bool(rc_x) and "REAL-SUBSTRATE" in str(rc_x), str(rc_x)[:200])
    x_real_t1 = gtask("T1-942", "com.x.AuditReal", 1, project="xu",
                      path="src/test/java/x/AuditRealTest.java",
                      intent="Execute the actual migration DDL against the embedded "
                             "substitute database and assert the durable row.", hints=xu_hints)
    x_real_t2 = gtask("T2-942", "com.x.AuditReal", 2, deps=("T1-942",), project="xu",
                      path="src/main/java/x/AuditReal.java",
                      intent="INSERT INTO audit_trail (actor, action) VALUES ...",
                      hints=xu_hints)
    rc_x = emit([x_real_t1, x_real_t2])
    check("X1b the same unit ACCEPTS once the paired test intent demands the real-substrate "
          "run against actual migration DDL", rc_x is None, str(rc_x)[:200])
    xv_t1 = gtask("T1-943", "com.x.Ping", 1, project="xv", path="src/test/java/x/PingTest.java",
                  intent="assert the controller delegates", hints=xu_hints)
    xv_t2 = gtask("T2-943", "com.x.Ping", 2, deps=("T1-943",), project="xv",
                  path="src/main/java/x/Ping.java",
                  intent="@PostMapping /api/ping request body handling", hints=xu_hints)
    rc_x = emit([xv_t1, xv_t2])
    check("X2 a plan with an inbound HTTP adapter but no end-to-end request-path slice is "
          "REFUSED (contextLoads + new-built unit tests never make the pieces AGREE)",
          bool(rc_x) and "request-path slice" in str(rc_x), str(rc_x)[:200])
    xw_front_hints = dict(xu_hints, routes=[{"method": "POST", "path": "/api/pong", "duty": "serves"}])
    xv_t1b = gtask("T1-944", "com.x.Pong", 1, project="xw", path="src/test/java/x/PongTest.java",
                   intent="assert the controller delegates", hints=xw_front_hints)
    xv_t2b = gtask("T2-944", "com.x.Pong", 2, deps=("T1-944",), project="xw",
                   path="src/main/java/x/Pong.java",
                   intent="@PostMapping /api/pong request body handling", hints=xw_front_hints)
    xv_e2e = gtask("T1-945", "com.x.EntrySliceTest", 1, project="xw",
                   path="src/test/java/x/EntrySliceTest.java",
                   intent="end-to-end request-path slice: drive the entry, assert durable rows",
                   hints=xu_hints)
    xv_e2e2 = gtask("T2-945", "com.x.EntrySliceSupport", 2, deps=("T1-945",), project="xw",
                    path="src/main/java/x/EntrySliceSupport.java",
                    intent="test support for the integration slice", hints=xu_hints)
    rc_x = emit([xv_t1b, xv_t2b, xv_e2e, xv_e2e2])
    check("X2b the same plan ACCEPTS once one integration-slice task is scheduled",
          rc_x is None, str(rc_x)[:200])
    xw2_chain_t1 = gtask("T1-946", "com.x.Ingest", 1, project="xx",
                         path="src/test/java/x/IngestTest.java",
                         intent="assert the store appends", hints=xu_hints)
    xw2_chain_t2 = gtask("T2-946", "com.x.Ingest", 2, deps=("T1-946",), project="xx",
                         path="src/main/java/x/Ingest.java",
                         intent="append-only revision store: nextRevision per delivery",
                         hints=xu_hints)
    xx_front_hints = dict(xu_hints, routes=[{"method": "POST", "path": "/api/ingest", "duty": "serves"}])
    xw2_in_t1 = gtask("T1-947", "com.x.Front", 1, project="xx",
                      path="src/test/java/x/FrontTest.java",
                      intent="assert the POST handler", hints=xx_front_hints)
    xw2_in_t2 = gtask("T2-947", "com.x.Front", 2, deps=("T1-947", "T2-946"), project="xx",
                      path="src/main/java/x/Front.java",
                      intent="@PostMapping /api/ingest request body, server-minted id",
                      hints=xx_front_hints)
    xw2_e2e = gtask("T1-948", "com.x.ChainSliceTest", 1, project="xx",
                    path="src/test/java/x/ChainSliceTest.java",
                    intent="end-to-end request-path slice for the ingress chain",
                    hints=xu_hints)
    xw2_e2e2 = gtask("T2-948", "com.x.ChainSliceSupport", 2, deps=("T1-948",), project="xx",
                     path="src/main/java/x/ChainSliceSupport.java",
                     intent="test support", hints=xu_hints)
    rc_x = emit([xw2_chain_t1, xw2_chain_t2, xw2_in_t1, xw2_in_t2, xw2_e2e, xw2_e2e2])
    check("X3 an at-least-once inbound over an append-only chain with NO idempotency duty "
          "on the chain is REFUSED (N4: a network retry must not mint a revision)",
          bool(rc_x) and "idempotency" in str(rc_x), str(rc_x)[:200])
    xw2_chain_t2b = dict(xw2_chain_t2)
    xw2_chain_t2b["intent"] = ("append-only revision store: dedup by the client-supplied "
                               "idempotency key (natural identity), nextRevision per new key")
    put_strategy("xx", ingress={"delivery": "at-least-once",
                                "dedup_key": "client idempotency key (natural identity)"})
    rc_x = emit([xw2_chain_t1, xw2_chain_t2b, xw2_in_t1, xw2_in_t2, xw2_e2e, xw2_e2e2])
    check("X3b the same chain ACCEPTS once the strategy declares `ingress.dedup_key`",
          rc_x is None, str(rc_x)[:200])
    drop_strategy("xx")


def test_x_substrate_gates_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    xs_tree()
    check("X4 the assembly gate REFUSES a delivered tree where no test ever sends a request "
          "(contextLoads-only boot, the N1 blind spot at delivered time)",
          bool(assembly._request_path_problems(xs, "java-springboot")))
    (xs / "src" / "test" / "java" / "com" / "a" / "EntrySliceTest.java").write_text(
        "package com.a;\n@SpringBootTest\nclass EntrySliceTest {\n"
        "  WebTestClient client;\n}\n")
    check("X4b one request-path slice satisfies the probe",
          not assembly._request_path_problems(xs, "java-springboot"))
    check("X5 the base document pinning the embedded substitute LITERALLY is REFUSED "
          "(N3 production fiction)", bool(assembly._base_config_problems(xs, "java-springboot")))
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  r2dbc:\n    url: ${DB_URL}\n  flyway:\n"
        "    locations: classpath:db/migration\n---\nspring:\n  config:\n"
        "    activate:\n      on-profile: test\n  r2dbc:\n    url: r2dbc:h2:mem:///db\n")
    check("X5b placeholder base + substitute isolated in the profile document ACCEPTS",
          not assembly._base_config_problems(xs, "java-springboot"))
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  r2dbc:\n    url: r2dbc:h2:mem:///xsdb\n")
    (xs / "src" / "test" / "java" / "com" / "a" / "ConfigPinTest.java").write_text(
        "package com.a;\nclass ConfigPinTest {\n  void baseUrl() {\n"
        "    assertThat(url).isEqualTo(\"r2dbc:h2:mem:///xsdb\");\n  }\n}\n")
    check("X5d the substitute probe goes SILENT when a delivered test pins the exact base "
          "value: the plan decided the embedded-default posture and the contract witnesses "
          "it (obeying a probe here would break the config unit's frozen "
          "test and force the terminal suite gate to reopen the owner - the VALUE "
          "twin of the N8 location collision)",
          not assembly._base_config_problems(xs, "java-springboot"))
    (xs / "src" / "test" / "java" / "com" / "a" / "ConfigPinTest.java").unlink()
    check("X5e without the witness test the literal base substitute is REFUSED again "
          "(the exemption cannot be conjured by unrelated files)",
          bool(assembly._base_config_problems(xs, "java-springboot")))


def test_x_substrate_gates_c(engine_world, monkeypatch):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    xs_tree()
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  flyway:\n    locations: filesystem:db/migrations\n  r2dbc:\n"
        "    url: ${DB_URL}\n")
    (xs / "db" / "migrations").mkdir(parents=True, exist_ok=True)
    (xs / "db" / "migrations" / "V1__x.sql").write_text("CREATE TABLE t (id INT);")
    check("X5c a delivered config whose locations token is filesystem: NO LONGER fails the "
          "assembly gate - that check collided with the config unit's own frozen test and "
          "livelocks T4; portability of the SAME shape is refused at EMIT "
          "instead, where the architect can still fix it",
          not assembly._base_config_problems(xs, "java-springboot"),
          str(assembly._base_config_problems(xs, "java-springboot"))[:200])
    (_ROOT_proj := settings.ROOT / "proj" / "db" / "migrations").mkdir(parents=True, exist_ok=True)
    (_ROOT_proj / "V1__x.sql").write_text("CREATE TABLE t (id INT);")
    _mp1 = workspace.project_root_for = lambda slug: settings.ROOT / "proj"
    monkeypatch.setattr(workspace, 'project_root_for', _mp1)
    # the (r) law is profile-driven: it judges the PLANNED stack, so the
    # fixture declares one - a minimal lawful strategy (the observability floor is
    # unconditional once a strategy exists; the pair step-log/meter keeps it self-consistent).
    # Without a profile the rule is silent BY DATA, which test_pg_k K1 pins directly.
    (settings.COMPLETE_DIR / "execution-strategy-wh.json").write_text(json.dumps(
        {"slug": "wh", "tech_stack": {"language": "Java 21"},
         "observability": {
             "correlation_key": "traceId",
             "step_logs": ["cfg applied"],
             "audit_trail": "configuration audit record",
             "metrics": [{"name": "cfg.applied", "tags": ["outcome"],
                          "counts": "cfg applied"}],
             "export": "meter registry endpoint"}}), encoding="utf-8")
    cfg_bad = dict(gtask("T2-952", "AppCfg", 2, project="wh",
                    path="src/main/resources/application.yml",
                    intent="runtime application.yml: spring.flyway.locations filesystem:db/migrations, "
                           "clean ${DB_URL} placeholders for the datasource"))
    cfg_bad["observability"] = {"step_logs": ["cfg applied"]}
    rc_x = emit([cfg_bad])
    check("X6 an emit config unit that pins migration locations CWD-relative into the "
          "project is REFUSED at plan time (jar-portability, enforced where it is "
          "fixable - not at the assembly gate against a frozen test)",
          bool(rc_x) and "CWD-relative" in str(rc_x), str(rc_x)[:200])
    cfg_good = dict(gtask("T2-953", "AppCfgOk", 2, project="wh",
                     path="src/main/resources/application.yml",
                     intent="runtime application.yml: spring.flyway.locations classpath:db/migration, "
                            "the scripts packaged under src/main/resources/db/migration",
                     hints={"package": "com.w", "implements": [], "dependencies": [],
                            "config": [{"path": "spring.flyway.locations", "kind": "value",
                                        "value": "classpath:db/migration"},
                                       {"path": "spring.datasource.url", "kind": "value",
                                        "value": "${DB_URL}"}],
                            "methods": []}))
    cfg_good["observability"] = {"step_logs": ["cfg applied"]}
    rc_x = emit([cfg_good])
    check("X6b the packaged classpath form ACCEPTS", rc_x is None, str(rc_x)[:200])
    (settings.COMPLETE_DIR / "execution-strategy-wh.json").unlink(missing_ok=True)
    # X6c/X6d: the (h) reader-connection leg is machine-checked at emit -
    # a draft may table spring.flyway.locations but no datasource URL path (URLs living
    # only in an UNOWNED file).
    _cfg_loc = gtask("T2-961", "AppLoc", 2, project="wj",
                     path="src/main/resources/application.yml",
                     intent="runtime config document seeding the reader locations and ceilings",
                     hints={"package": "com.w", "implements": [], "dependencies": [],
                            "methods": [], "meters": [], "routes": [],
                            "config": [{"path": "spring.flyway.locations", "kind": "value"},
                                       {"path": "spring.codec.max-in-memory-size", "kind": "value"}]})
    rc_x = emit([_cfg_loc])
    check("X6c a stage-2 config unit tableding a LOCATIONS-class path with NO URL-class path "
          "is REFUSED at emit (rule (h)'s connection leg, stack-neutral segment matching - no "
          "vendor name in the gate; an enabled reader with no tabled datasource migrates the "
          "auto-detected store while the app writes elsewhere)",
          bool(rc_x) and "LOCATIONS key" in str(rc_x), str(rc_x)[:200])
    _cfg_url = json.loads(json.dumps(_cfg_loc))
    _cfg_url["id"] = "T2-962"
    _cfg_url["export"] = "AppUrl"
    _cfg_url["ast_hints"]["config"] += [{"path": "spring.r2dbc.url", "kind": "value"},
                                        {"path": "spring.flyway.url", "kind": "value"}]
    rc_x = emit([_cfg_url])
    check("X6d the SAME unit ACCEPTS once the connection-URL paths are tabled (the gate "
          "refuses the gap, not the style)", rc_x is None, str(rc_x)[:200])
    for _q in (settings.ROOT / "blackboard" / "queue").glob("*-wj.json"):
        _q.unlink()
    check("X6e the planner brief's next-free numbers include T0 (else the manifest "
          "bootstrap id must be hand-guessed because only stages 1-3 are printed)",
          set(plan_wave._next_free_for("anything")) == {"T0", "T1", "T2", "T3"})


def test_x_substrate_gates_d(engine_world, monkeypatch):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    xs_tree()
    # X7: the terminal suite gate must read a red class whose owner is QUARANTINED as the
    # quarantine owning it - not as an ownerless mystery.
    (settings.ROOT / "blackboard" / "error" / "T2-954-wg.json").write_text(json.dumps(
        gtask("T2-954", "Holder954", 2, deps=("T1-954",), project="wg",
              path="src/main/java/g/Holder954.java")))
    (settings.ROOT / "blackboard" / "complete" / "T1-954-wg.json").write_text(json.dumps(
        gtask("T1-954", "Holder954Test", 1, project="wg",
              path="src/test/java/g/Holder954Test.java")))
    (settings.ROOT / "blackboard" / "red-phase" / "T1-954.json").write_text(json.dumps(
        {"executed": True, "status": "compile_error",
         "command": "./mvnw -q -Dtest=Holder954Test test"}))
    _mp1 = test_gate._tool_result = lambda root, command, timeout: (
    {"status": "passed", "exit_code": 0, "classes": {}, "counts": {}}
    if "compile" in command else
    {"status": "assertion_failure", "exit_code": 1, "counts": {"run": 3, "failures": 3},
     "classes": {"g.Holder954Test": "failed"},
     "failures": [{"test": "g.Holder954Test.works", "message": "expected 1 but was 2"}]})
    monkeypatch.setattr(test_gate, '_tool_result', _mp1)
    _buf7 = io.StringIO()
    with contextlib.redirect_stdout(_buf7):
        _wg_reopen = tdd_engine.terminal_suite_gate()
    check("X7 a red class whose owner is QUARANTINED reads as 'the quarantine already owns "
          "it' - not 'NO producing unit' (the owner map must see error/ records)",
          _wg_reopen == [] and "owner T2-954 is quarantined" in _buf7.getvalue(),
          f"{_wg_reopen} {_buf7.getvalue()[-220:]}")
    _mp2 = workspace.project_root_for = lambda project: settings.ROOT / "proj"
    monkeypatch.setattr(workspace, 'project_root_for', _mp2)
    # X8: plan rule (v) delivered machine half - structured config documents carry their
    # kind's NATIVE shape; flat dotted property keys inside a .yml are the properties
    # vocabulary smuggled into YAML (boot-green and test-green, yet a bug).
    # FORMAT CARRIES NO VALUES, so the probe
    # demands re-serialization at the gate where the assembler can act - the argued
    # exception to (r)'s frozen-value doctrine.
    check("X8 the config-format probe keeps the nested-shape delivered document clean",
          not assembly._config_format_problems(xs, "java-springboot"))
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring.flyway.locations: filesystem:db/migrations\nspring.r2dbc.url: ${DB_URL}\n"
        "telemetry.boundaries[0].metric: HEART_RATE\n")
    rc_x8 = assembly._config_format_problems(xs, "java-springboot")
    check("X8b a flat dotted-key YAML document is FLAGGED for re-serialization "
          "(root-level dotted keys = flattened property paths, e.g. 'telemetry."
          "boundaries[0].metric')",
          bool(rc_x8) and "Re-SERIALIZE" in str(rc_x8), str(rc_x8)[:200])
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  flyway:\n    locations: filesystem:db/migrations\n  r2dbc:\n"
        "    url: ${DB_URL}\ntelemetry:\n  boundaries:\n    - metric: HEART_RATE\n")
    check("X8c the re-serialized document (identical keys, identical values, nested "
          "shape + real SEQUENCE) passes - this is the exact fix the probe demands",
          not assembly._config_format_problems(xs, "java-springboot"))
    (xs / "src" / "main" / "resources" / "application.properties").write_text(
        "spring.application.name=demo\nspring.flyway.locations=filesystem:db/migrations\n")
    check("X8d flat dotted keys in a PROPERTIES artifact are their kind's native form - "
          "the probe never touches them",
          not assembly._config_format_problems(xs, "java-springboot"))
