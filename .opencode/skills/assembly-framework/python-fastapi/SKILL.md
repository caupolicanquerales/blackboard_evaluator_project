---
name: python-fastapi
description: "Assembly rules for FastAPI (Python): app construction, router wiring, settings, dependencies, and runtime migration wiring."
---
# Boot contract
The scaffold smoke imports and constructs the app. A green boot alone does not prove a
request path exists; engine probes separately check that delivered tests contain request
evidence and that schema wiring can see the migrations.
# Failure map
- `ImportError`/`ModuleNotFoundError`: broken package or missing export.
- Settings `ValidationError`: required fields lack safe code-side defaults.
- Empty routes: routers are not imported or passed to `include_router`.
- Failed `Depends(...)`, startup, or lifespan: an existing provider/adapter is not wired.
- Schema scripts invisible to the runner: Alembic `script_location` or
  `version_locations` does not point at the delivered migrations.
# Fix menu (smallest first)
0. Preserve the app object/factory and exports used by the smoke test.
1. Repair package imports; add only necessary `__init__.py` exports and register every
   delivered router once with `include_router`.
2. Give settings safe non-secret defaults. Keep environment overrides and the runtime
   settings object as the configuration source; never invent endpoints or credentials.
3. Register real dependency callables and adapters in the composition root or lifespan.
   Use one thin wiring module when needed; it delegates and contains no business logic.
4. Wire Alembic to the migration folder in `alembic.ini` or runtime settings, keeping
   migration content and planned values unchanged.
5. If a real provider is absent, first restore/reuse the existing unit. Use a disclosed
   substitute only when boot is otherwise impossible.
# Constraints
- Never rename/retype test imports, exported constructors, app objects, or factories.
- Keep `dependency_overrides` in tests. Never edit tests, manifests, lockfiles, migrations,
  runner code, or another domain.
- Editable roots: `app/**` or `src/**`, wiring, and runtime configuration files such as
  `settings.py`, `config.py`, and `alembic.ini`; engine task intent governs the final scope.
- Re-run the exact assembly gate against delivered bytes; stale pytest state is not proof.
- Disclose every substitute. A green boot does not authorize weakening or bypassing it.
