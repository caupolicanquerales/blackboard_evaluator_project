---
name: python-unit-test
description: "Stage-1 Python/FastAPI tester rules for pytest, unittest.mock, async tests, httpx ASGI slices, fixtures, doubles, and deterministic red-phase evidence."
---
# Scope
- Write test code only at the task `path` or permitted test-support paths; never production,
  manifests, migrations, runner config, or scaffold files.
- Use manifest-declared pytest dependencies. Missing `pytest`, `pytest-asyncio`, `httpx`, or
  FastAPI test support is a plan/manifest hole: report it, never install or edit it.
- Read `ast_hints.methods` as the signature/return/binding oracle and its `semantics` as
  fixture clauses. When `methods` is empty, `ast_hints.record` is the oracle: the unit is a
  DATA unit (domain event, value object, DTO, immutable record) - assert construction and each
  declared field's name, type, nullability (`null`), default, and the invariant its
  `semantics` states; one behavior per test still (a construction test, a nullability/blank
  test per forbidden field, a default test, an equality/identity test). `package`, routes,
  meters, config, and collaborator names come only from the task/AST table; a unit with NEITHER
  `methods` NOR `record` (and no other tabled oracle) is a plan hole - report it, never harvest
  the shape from delivered code.

# Test shape
- Filename `test_<unit>.py`; module/package follows the task path. One behavior per test;
  descriptive `test_<method>_<condition>_<expected>`; Arrange/Act/Assert; no shared state.
- Assert each happy path, invariant, illegal input, nullability/absence, blank/empty,
  negative/range, duplicate, idempotency, and boundary named by the contract.
- No skips, always-true assertions, sleeps, unseeded randomness, network, real environment
  secrets, production edits, or app-context boot unless the intent is a composition/slice unit.
- Plain unit tests instantiate only the unit under test. Port doubles use domain/application
  types; never substitute a DTO, ORM model, or framework object for the tabled collaborator.

# Assertions
- Prefer plain `assert`, `pytest.raises`, `pytest.approx`, and exact equality for DTO fields.
- Collections: length plus ordered values/IDs where ordering is a contract. Pydantic models:
  assert typed fields or `model_dump`; never raw private ORM state.
- Async: `pytest.mark.asyncio` and awaited calls. Never `asyncio.run()` inside an async test
  and never use a blocking client to drive an async unit.
- Exceptions: `with pytest.raises(ExpectedError, match=...)`; message assertions only when
  the task tables the message. Preserve and assert the typed cause when contract-relevant.
- Parameterize only contract-owned cases with `pytest.mark.parametrize`; fixture data may
  not widen the contract.

# Doubles and fixtures
- Mock out-of-unit collaborators with `unittest.mock.Mock`/`AsyncMock` or a small in-memory
  fake. Never mock the unit, DTO/value object, tabled constant, or ownership predicate.
- Use `AsyncMock` for async collaborators, `Mock` for sync ones. Configure exact `return_value`
  or `side_effect`; assert awaited/called count and arguments with
  `assert_awaited_once_with`, `assert_called_once_with`, or the strictest tabled equivalent.
- Use fixture factories for valid contract inputs. Freeze time, IDs, UUIDs, and randomness by
  injection/fixture; `monkeypatch`/`patch` only for tabled process/environment boundaries.
- `dependency_overrides` replaces a port/provider fixture, not the authorization predicate
  or route dependency under test. Clear overrides/async resources deterministically.

# FastAPI slices
- Use `httpx.AsyncClient` with the tabled in-process ASGI transport/app. Assert the exact
  method/path from `ast_hints.routes`; do not invent URLs or statuses.
- A web slice may override collaborators explicitly declared by the table, but must register
  every concrete product required by middleware/router configuration it imports. Missing
  collaborators are plan holes—never remove the security/config import to make the slice load.
- Assert status plus the exact typed response/error shape. Persistence slices execute the
  real migration/schema against the declared in-memory substitute and read the inserted row.
  A mocked repository proves call shape, not schema fit.
- State is isolated per test. Assert relative deltas or values scoped to IDs seeded by that
  case; never depend on global count/order or test execution order.
- Keep app-wide boot tests reserved for wiring/composition intent.

# Observability
- Audit: recording fake; assert every tabled field, nullability, and correlation id.
- Logs: `caplog` records' fields/`extra`, not formatted human prose.
- Metrics: the exact tabled meter name and bounded tags; assert counting-port totals.
- HTTP: only tabled routes. A missing meter, route, config, or audit field is a plan hole.

# Red check and record
Run only:
`python3 <repo>/.opencode/skills/tester-framework/run-test-tool.py --cwd <project root> --cmd "python3 -m pytest <path>"`,
then pipe to the provided `write-red-phase.py` command. Maximum two runs. Expected red is
`compile_error` (missing import/symbol/attribute) or `assertion_failure`; passing means repair
the test/report, never production. Follow the writer paths given in the task.

# Specialized tests
- Security token: read `tech-stack/fastapi-security/SKILL.md` tester section once; require
  permitted, denied, and cross-owner cases with the actual route dependency and scoped query.
  For EVERY security duty this unit realizes (its code twin's `ast_hints.security`), carry the
  proof on the test record: `ast_hints.test_rows` [{ref: <duty>, case: "cross-owner" for an
  ownership rule, "asserts" for the duty's observable effect - redaction, ciphertext, refusal}.
  A duty realized but proven by no test is a plan refusal, not something to skip.
- `PB-`/`PI-`: read `tech-stack/fastapi-performance/SKILL.md` tester law once; use structural
  saturation, counters, finite bounds, and fake deadlines—no wall clock or lucky race.
- `AC-`/`AM-`: read `tech-stack/langchain-ai/SKILL.md` tester section once; test the port
  against an offline stub, call/schema/budget invariants, and graph/approval behavior—never
  model wording or a live endpoint.
