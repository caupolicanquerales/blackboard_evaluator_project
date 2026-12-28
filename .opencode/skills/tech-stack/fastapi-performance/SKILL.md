---
name: fastapi-performance
description: "FastAPI coder/tester rules for bounded admission, concurrency, retries, caching, timeouts, batching, resource ceilings, and deterministic proof."
---
# Scope
For `PB-`/`PI-` performance claims, task mechanism, key, bound, status, and measurement win.
This skill composes them; omitted names/bounds are plan holes, never implementation guesses.
# Counting and concurrency
- A `query-count` observer wraps the same tabled port once, delegates while incrementing a
  safe counter, preserves sync/async shape, and exposes only tabled `calls()` evidence. Count
  at the repository/provider/loader boundary—not logs, mocks, or SQL inspection.
- Use `asyncio.Semaphore(N)`/bounded worker pool around only the protected critical path;
  release in `finally`. A request-path denial is immediate, never unbounded waiting or event-
  loop blocking. Finite fan-out uses the semaphore plus bounded `gather`; queues have a
  configured `maxsize` and `reject`/`drop`/`degrade` policy. Cancellation releases and propagates.
# Admission and streams
- ASGI middleware/FastAPI dependency owns admission at the interface. On saturation return
  the exact tabled `429`/`503` and `Retry-After` without invoking protected work.
- Hold a permit until normal, failed, disconnected, or cancelled response/stream completion;
  streaming releases in generator `finally`. Subscriber limits are finite; rate limiting uses
  the plan's mechanism/identity, never a recalled library/client-IP policy.
# Retry, timeout, fallback
- Retry only tabled transient failures behind idempotency/dedup identity. Attempts, delays,
  jitter, flow budget, and exhaustion outcome come from config; use a bounded loop, never
  retries of validation/auth/domain failures or cancellation.
- Bound external awaits with `asyncio.timeout`/client/transport timeout and map expiry to the
  tabled typed fallback/refusal. Backoff and per-call retries compose within one finite total
  flow budget. Only tabled metrics/labels observe attempts or failures.
# Cache
- Cache the port method actually crossed; one wiring unit activates the bounded backend.
  Namespace, key, TTL, capacity/bytes, negative-miss behavior, invalidation, and stampede
  collapse come from config. Unused decorators/disconnected backends are not controls.
- Authorization-sensitive entries are scoped by owner/tenant or use a preceding scoped
  adapter. Do not silently cache misses/negatives or change underlying-call counts.
# Ceilings, batching, configuration
- Request paths bind configured page/item limits: no unbounded `find_all`, `SELECT`, payload
  buffering, or stream materialization. Database/HTTP pools, connectors, body limits, worker
  counts, queues, and shutdown grace come from settings.
- Batches have tabled `max_size` and `max_wait`, flush on either boundary and final shutdown,
  and preserve configured failure/order posture. SQLAlchemy async adapters preserve pool/
  transaction behavior and do not hide calls behind lazy loading during serialization.
- Read positive finite bounds/durations from injected settings; zero is legal only when tabled.
  `ast_hints` names—cache, permit, timeout, retry, status, page cap, observer—are frozen and
  never harvested. Durations are `timedelta`/seconds, not wall-clock comparisons.
# Tester law
Use no sleeps, timing equality, flaky races, benchmark, or load threshold; inject fake
clock/sleep/deadline:
- `query-count`: flow once through observer; assert `calls()` at the PB-/PI- bound.
- `config-key`: runtime-load settings; assert finite positive bound and actual use.
- `status-code`: occupy all permits/enqueue the bound, issue one more ASGI call; assert exact
  `429`/`503`, `Retry-After`, and no protected collaborator call.
- `payload-size`/`queue-depth`: cross one declared cap; assert refusal/drop/degrade.
- `batch-load`: deterministic input proves size, wait trigger, final flush, order/count.
- `retry`: deterministic N failures prove bounded attempts/backoff and named exhaustion.
- `timeout`: suspended await/fake deadline proves cancellation and typed fallback without sleep.
- `cache`: injected time proves hit/miss/negative, scoped key, expiry, and tabled collapse.
- `stream`: permit spans all events and is released normally/on cancellation; over-cap is refused.
Every route, id, status, bound, and key comes from task tables; omissions are plan holes.
# Prohibitions
No unbounded permit wait, retry/queue/batch/pagination/cache/thread pool/response, swallowed
timeout/cancellation/failure, blocking IO, `time.sleep`, new event loop, unscoped cache key,
cardinality-heavy label, client-selected bound, or success-shaped saturation.
