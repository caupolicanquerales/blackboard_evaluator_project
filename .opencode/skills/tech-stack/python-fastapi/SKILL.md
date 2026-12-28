---
name: python-fastapi
description: "FastAPI stack constraints for planning, emission, payloads, persistence, observability, and scaffold dependencies."
---
# Stack and code
Python 3.11+, strategy-pinned FastAPI >=0.115, Uvicorn, Pydantic v2 and `pydantic-settings`.
Preserve pins and `app = FastAPI(...)`/`create_app()`. Layout is `src/app` or `app`, with
routers, application services, domain models, and adapters behind `Protocol` ports.
- Match module/export/`body`/signature/return exactly. Signatures include `def`/`async def`.
  Preserve AST `decorators`/`function_decorators`; otherwise use complete `members`/body.
  Never emit Java `methodAnnotations`.
- Routers own HTTP parameter/response mapping only and include once. Use tabled `Depends`,
  parameter source, verb/path, status, `response_model`, and `response_class`; no invented
  routes. Providers yield owned sessions/resources and handle transaction/cleanup.
- Async paths never block: sync drivers/CPU use declared sync dependencies or
  `run_in_threadpool`; await only async contracts. Background work uses tabled
  `BackgroundTasks`/worker, never detached tasks, threads, or globals.
- DTOs are Pydantic boundary models, never ORM entities. Map/validate explicitly, raise the
  exact typed domain error, and use the tabled exception-handler status/shape.

# Config, wiring, persistence, tests
- One injected `BaseSettings` owns config. Safe non-secret defaults may boot locally; no
  module-level `os.getenv`, secrets, or duplicate `ast_hints.config` facts.
- One root registers routers, middleware, handlers, dependencies, and `lifespan`; lifecycle
  cleanup is async/idempotent, middleware calls downstream once. CORS/security/trusted hosts
  exist only when tabled.
- Use tabled async SQLAlchemy 2.x/driver ports, never queries/sessions in routers/use cases.
  Await async operations and preserve tenant filters, ordering, pagination, idempotency,
  transaction, and row lock. Request code never calls Alembic/DDL.
- Alembic is expand-only `<rev>_<slug>.py`; runtime `script_location`/`version_locations`
  in `alembic.ini` or settings points at planned scripts. Tests use pytest/httpx
  `AsyncClient`, `dependency_overrides`, and real schema substitute; mocks do not prove schema.

# Payload and scaffold
- `signature` is a complete header without terminal `:`; `returns` repeats its type (`None`
  allowed). Decorator AST values omit `@` when emitted. `imports` are exact non-wildcard
  symbols; `missing` names absent required symbols; `members` defines only a tabled type.
- `package` is dotted module path; `implements` carries bases/Protocols; `config[].path` is
  a settings field; `routes` is verb/path; coordinates are exact requirement strings.
- The FastAPI MCP generator is the dependency source. Use requirement-native names:
  pinned `fastapi`, `uvicorn[standard]`, `pydantic`, declared driver, `pytest`, `httpx`.
  Re-pin generator defaults to strategy. Run `uvicorn main:app`; no poetry/pipenv unless said.

# Observability
Use one configured logger/declared structlog, never `print()`. Settings own structured
rotating-file path/size/backups; direct OTLP/Elasticsearch requires an endpoint and stays
offline in tests. Middleware carries `request_id` through state/contextvars. Audit is a
`Protocol` plus append-only adapter/migration on the owning driver; transaction/best-effort
is tabled. Metrics use exact names and bounded tags; tests assert `caplog` fields, audit fake,
and meter totals—not prose. Missing route/meter/config literals are plan holes.

# Worked draft example
Two honest unit records; owner literals are canonical and consumers reference them verbatim:
```json
[
 {"n": 21, "project": "telemetry", "layer": "interface", "feature": null,
  "dependsOn": {"test": ["T0-001", "T1-020"], "code": ["T0-001", "T2-020"]},
  "test": {"path": "tests/intake/test_ingress_router.py",
           "export": "test_ingress_router",
           "intent": "End-to-end request-path slice drives POST /ingress/packets AT the lookup: owner's packet appended (AZ-02 permitted); a VALID packet bearing a foreign tenant's id REFUSED 403 (cross-owner); duplicate key a no-op; assert the appended row, the refused status, the counted meter."},
  "code": {"path": "app/intake/ingress_router.py",
           "export": "ingress_router",
           "intent": "Unit IS the surface 'packet ingest HTTP inbound': AZ-02 tenant-scoped-query enforced at the lookup - get_for_tenant on the injected SampleStore dependency, a foreign tenant's packet never fetched, 403 on refusal; counts telemetry.ingest.accepted per append; duplicate key a no-op.",
           "claims_steps": ["packet received"],
           "ast_hints": {"package": "app.intake", "implements": [],
             "dependencies": [{"type": "SampleStore", "task_id": "T2-020"}],
             "methods": [{"signature": "async def ingest(request: IngressRequest) -> None", "returns": "None"}],
             "meters": [{"name": "telemetry.ingest.accepted", "duty": "owns"}],
             "routes": [{"method": "POST", "path": "/ingress/packets", "duty": "serves"}],
             "config": []}}},
 {"n": 22, "project": "telemetry", "layer": "application", "feature": null,
  "dependsOn": {"test": ["T0-001"], "code": ["T0-001", "T2-021"]},
  "test": {"path": "tests/intake/test_window_reader.py",
           "export": "test_window_reader",
           "intent": "test_window_reader proves the reader forwards accepted frames and counts the SHARED meter on both branches, against the tables the engine hydrated from unit 21's ownership - no literal unit 22 does not own appears in the test."},
  "code": {"path": "app/intake/window_reader.py",
           "export": "window_reader",
           "intent": "window_reader subscribes the accepted-sample feed and counts the shared meter per forwarded frame; it owns no literal - every fact it reads belongs to unit 21's table.",
           "ast_hints": {"package": "app.intake", "implements": [],
             "dependencies": [{"type": "ingress_router", "task_id": "T2-021"}],
             "methods": [{"signature": "async def drain(frame: SampleFrame) -> None", "returns": "None"}],
             "meters": [], "routes": [], "config": []},
           "uses_meters": ["telemetry.ingest.accepted"],
           "uses_routes": ["POST /ingress/packets"],
           "claims_steps": ["packet received"]}}
]
```

# Prohibitions in tasks
Blocking IO in async endpoints, module-level env reads, ORM models in responses, test
secrets, unpinned dependencies, or `python -m pytest` with network fixtures.
