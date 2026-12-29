---
name: python-fastapi
description: "Coder rules for Python 3.11+ and FastAPI. Method-body generation, payload syntax, async use, dependency injection, errors, and persistence."
---
# Syntax
- Python 3.11+; Pydantic v2; FastAPI 0.115+ unless the strategy pins a different compatible version.
- `body` is one pure indented-agnostic method/function body: no `def` line, braces, or class wrapper.
- `signature` is copied exactly from `ast_hints.methods[].signature`; keep parameter defaults, annotations, `async`, and return type.
- Preserve Python `decorators`/`function_decorators` without `@` when the AST context emits
  them; otherwise carry complete router/endpoint declarations in `members` or `body`.
  Never emit Java-style `methodAnnotations`. Put imported decorator/model types in `imports`.
- `imports` contains the exact module-qualified symbols needed by the payload; never use wildcard imports.
- `returns` is the normalized annotated return type; use `None` when the callable returns none.

# Payload shaping
- One payload creates or updates one callable/member. Keep `export` as the unit's declared symbol and `method` as its callable name.
- For a missing class, use `kind: "class"` plus complete constructor and method declarations in `members`; fields belong in the class body, not in invented globals.
- For a DATA unit (a domain event, value object, record, or Pydantic model — the plan tables its
  shape in `ast_hints.record`): EVERY class-level statement — fields, defaults, `model_config`/
  `__slots__`, validators, helper methods — goes in `members`; do NOT put content in `body`
  (`body` is only the single method of a behavioral unit). Pick the kind the stack realizes:
  frozen dataclass → `kind: "dataclass"` with `@dataclass(frozen=True)` in `annotations`; a Pydantic
  frozen model → `kind: "pydantic_model"`/`"record"` with `extends: "BaseModel"`. A neutral DDD kind
  (`record`/`event`/`value_object`) is accepted and maps to the same class construct — but an import
  you name must then be USED by a member, or the structural gate bounces it (`F401`).
- `implements`/`extends` carry declared base classes or Protocols; do not duplicate them in `members`.
- The unit `kind` you emit must come from the SHARED payload floor defined in
  `.opencode/skills/code-weaver-dispatcher/builders/base_weaver.py` (`class`, `dataclass`,
  `pydantic_model`, `interface`/`protocol`/`port` for Protocols, `function`/`method`,
  `router_endpoint`, `exception`); spell supertypes in `extends`. The plan's `ast_hints.record`
  (for an event/value object/DTO with no methods) is the field shape to materialize in the class
  body; `ast_hints.methods` is the callable to implement. Emit what the tables state - the dispatcher
  and the weaver validate against this same floor, so a shape outside it is a payload bounce, never
  silent code loss.
- Pydantic request/response models are boundary types. Never expose ORM instances from a route.
- Use `kind: "exception"` for a contract-defined domain error; raise that exact tested type, not a generic `Exception`.

# Imports and typing
- Import only symbols used by the emitted body/decorators; standard-library, application, and installed-package symbols only.
- If a required symbol is not in the AST contract, production context, test imports, or standard library, list it in `missing`; never invent its signature.
- Use `Protocol` for ports, `Annotated[T, Depends(provider)]` or the contract's established dependency form, and concrete collection/generic types.
- Avoid `Any`, type ignores, dynamic `getattr`, and reflection unless the frozen contract explicitly requires them.

# FastAPI handlers
- Keep route handlers thin: validate/translate at the boundary, call the injected application unit, and return its declared DTO/status.
- Match the exact path, verb, status code, response model, and parameter source in the contract. Do not add routes or redirects.
- Use `Depends` through named provider callables. Never instantiate a service, repository, or driver inside a handler.
- Let Pydantic produce validation errors. Translate domain errors through the declared exception-handler path; do not return fabricated `JSONResponse` shapes unless the contract owns them.
- Use `UploadFile`, `BackgroundTasks`, streaming, and multipart behavior only when the task declares them.

# Async and I/O
- `async def` code must not call blocking DB, file, socket, CPU-heavy, `sleep`, or subprocess APIs directly.
- Await only declared async callables. For an existing synchronous collaborator, use the call form established by the contract or offload through `run_in_threadpool`; never block the event loop.
- Do not create event loops, threads, tasks, or global background workers inside request paths.
- Close/rollback resources through the injected session/transaction contract, not ad hoc `try/finally` around a new connection.

# Settings and configuration
- Read configuration from the injected settings object or provider; never call `os.getenv` in a body or at module import.
- Preserve safe defaults and Pydantic Settings semantics already declared by the unit. Never emit secrets, guessed endpoints, or test-only credentials.
- Configuration literals not owned by the task stay unchanged; do not re-shape an entire settings model to satisfy one method.

# Persistence
- Use the existing repository/driver abstraction named by the contract. A router or use case must not execute ORM queries directly.
- SQLAlchemy 2.x async units await the declared session operations and honor the existing transaction boundary.
- Do not call Alembic, run migrations, alter schema, or return ORM entities from request paths.
- Preserve pagination, ordering, tenant filters, idempotency keys, and row-locking/posture literals exactly when the intent names them.

# Body rules
- Guard invalid states early; raise the tested typed exception with the contract's message shape.
- Keep methods small and side-effect scope explicit. Queries may not mutate unrelated state.
- No logging, metrics, audit records, IO, sleeps, randomness, global state, or swallowed exceptions unless the task's intent/table requires them.
- Background work uses `BackgroundTasks` or the declared worker port; no detached coroutines that the request cannot own.
- Use `async for` only for declared async iterables/streams; return `StreamingResponse` only when the contract names streaming.

# Errors
- Missing dependency/provider: name the unavailable symbol in `missing`; do not define a substitute.
- Frozen signature disagreement: stop and report it; task/AST tables win over convenience.
- Foreign-type or manifest failure: do not encode around it in the body.
