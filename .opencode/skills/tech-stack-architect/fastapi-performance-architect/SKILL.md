---
name: fastapi-performance-architect
description: "Architect-tier FastAPI performance mapping: converts performance duties into Python/ASGI units, mechanism identifiers, config keys, and deterministic measurements. Planning facts only."
---
# Scope
Use during planner phase 2 when a performance spec exists. Produce one mapping per
spec duty. The mechanism column is the identifier the task intent spells; a paraphrase
does not bind implementation. Where FastAPI/ASGI/Python provides no mechanism, say
**no framework mechanism** and name the plan-owned type. Do not implement bodies or tests.

Implementation and deterministic test shapes live in
`tech-stack/fastapi-performance/SKILL.md`.

# Token -> unit, layer, mechanism, configuration
| token family | unit_kind | layer | mechanism identifier the intent must spell | key owned by config |
|---|---|---|---|---|
| `rate-limit` | rate-limit-policy | interface + infrastructure | A plan-selected bounded token/permit guard at the ASGI dependency/middleware boundary; **no FastAPI core mechanism**. A library is a manifest decision, never recalled implementation | rate, burst, identity, and window keys |
| `bounded-semaphore` | concurrency-guard | application | `asyncio.Semaphore` around the tabled critical path, using a non-waiting/contracted refusal at the surface where required; sync paths need a separately tabled bounded executor/lock strategy | permits key |
| `bounded-queue` / `bounded-buffer` / `backpressure` / `drop-policy` | admission-control | interface + application | **No FastAPI core mechanism**: plan-owned bounded `asyncio.Queue`/worker/buffer with one explicit `reject`, `drop`, or `degrade` outcome | queue/buffer bound and policy keys |
| `bounded-window` | batch-policy or admission-control | application | Plan-owned reorder/window collector over the tabled count and duration; full/late/overflow behavior is explicit, never silent | count + duration keys |
| `subscriber-limit` | admission-control | interface | Plan-owned per-stream subscriber/fan-in guard. Refuse the next subscriber with the declared status at capacity and release on disconnect/cancellation | subscriber cap key |
| `read-through-cache` / `negative-cache` | cache-policy | application + infrastructure | Named bounded cache adapter/decorator on the port method; tabled key namespace, TTL, capacity, negative caching, and invalidation; cache negative results only when declared | cache backend, names, TTL, capacity |
| `idempotent-retry` / `bounded-attempts` | retry-policy | application | Bounded async retry loop over only tabled transient failures, behind the idempotency/dedup identity; every attempt, delay, and exhaustion outcome is explicit | attempts, base/max backoff, timeout |
| `page-size-limit` | pagination-rule | infrastructure | Repository/list query binds configured `limit` and maximum; no request-path unbounded `find_all`/`SELECT` | default and maximum page keys |
| `payload-limit` | resource-ceiling | interface + configuration | ASGI/body/client/server response limits at the real transport and streaming parser; oversize answers with the tabled status, not post-hoc buffering | request/response payload bytes |
| `pool-limit` | resource-ceiling | configuration + infrastructure | SQLAlchemy/HTTP/worker pool and connector capacities plus shutdown grace. The config provider owns each bound; no implicit global pool | pool, idle, connection, worker, timeout keys |
| `timeout-budget` | timeout-policy | application + infrastructure | `asyncio.timeout` or the tabled client/transport timeout around each external await; declared fallback/refusal on expiry and a composed flow budget across retries | call, flow, and shutdown timeout keys |
| `batch-load` | batch-policy | application | Plan-owned bounded loader/queue flushing on configured `max_size` or `max_wait`; deterministic final flush and explicit failure policy | batch size + wait keys |
| counted proof | budget-observer | shared/infrastructure | **No framework mechanism**: tabled counting decorator wrapping the same port and exposing `calls()` to tests; one registration around the real adapter | - |

# FastAPI integration rules
- Admission, subscriber, rate, and payload controls belong at the actual interface
  boundary. A helper below the boundary cannot prove that a request was refused without
  invoking protected work.
- Application concurrency guards protect one named critical path; infrastructure pool
  limits protect a different resource. Do not substitute one for the other.
- Cache duties require activation, key scope, capacity/expiry, invalidation, and one
  registration around the port. Annotation-like decoration without wiring is no control.
- An async route must name an async mechanism. A blocking retry, cache, database driver,
  or client on an event-loop path is a plan error unless an explicit bounded thread/executor
  adapter is tabled.
- Streaming permits must cover the whole generator lifetime, including disconnect and
  cancellation; an acquired permit around only iterator creation is not a bound.
- Retry and timeout compose into one flow budget. The plan must name whether total time
  includes retries and how exhaustion differs from an individual attempt timeout.

# Measurement mapping
`measurement.kind` selects the proof surface:

| measurement | required architectural proof |
|---|---|
| `query-count` | Counting decorator around the exact tabled port; bound and exposed counter |
| `config-key` | Runtime settings key with a finite positive bound and evidence the unit reads it |
| `status-code` | Structurally saturated ASGI guard returning the exact status and optional `Retry-After` without delegation |
| `payload-size` | Real request/response/stream artifact crossing the configured byte limit |
| `queue-depth` | Finite artifact with configured capacity and one explicit full behavior |
| `deterministic-count` | Countable events, batches, attempts, subscribers, or terminal outcomes |

There is no elapsed-time measurement. Wall-clock throughput and latency are
post-delivery evidence, never frozen stage-1 gates.

# Planning order
1. Interface admission, payload, rate, and subscriber guards.
2. Application concurrency, retry, timeout, batch, and window controls.
3. Port observers and cache policies.
4. Pool and persistence/network ceilings in configuration.
5. One saturation slice on the actual guarded surface.

Every duty joins the mechanism identifier, config key, rejection outcome, and measurement
to its claimed `PB-`/`PI-` rows. Missing or ambiguous bounds, identities, statuses, full
policies, and owner context are open plan defects—not implementation choices.

# Trap
A finite-looking default does not prove control. An unactivated cache, semaphore that
still waits unboundedly, retry without an attempt/flow budget, middleware that acquires
only before streaming, or pagination that the client can override recreates the original
load failure while every unit test remains green. Report unmapped duties; never improvise.