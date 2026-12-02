# ADR-001: Stigmergy blackboard swarm (orchestrator-less control, deterministic gates)

Date: 2026-12-02
Status: PARTIALLY SUPERSEDED by ADR-002 — the non-negotiables stand (delete the
scheduler, keep the witness; atomic claims; hop counters; fact-hash invalidation;
carrier-gate pins; the gauntlet split). The CONTROL LAYER designed here
(`swarm/task.py` task objects, `intake` daemon, `pipeline.json`) was rejected:
a dispatcher reading a policy file is still a center. The order now lives in each
agent's own wake() predicate. See docs/adr/002-distributed-watchers.md.

## Context

`witness/` (16.7k lines) entangles three different jobs in one process:

1. **Driving** — phase order, planner waves, repair routing, `--plan-only`, timeouts.
2. **Law** — the deterministic gates (`ddd.validate_*`, `task_queue.lint_draft`, the batch
   claim joins: z4 pair identity, D1 row-closure, anchors, literal join, token closure).
3. **Plumbing** — headless session launch, hard-kill, death shim, backends.

Every incident of the last two supervised sessions (§1.1–§1.9, and 2026-12-02: half-taught
closure laws, the silent `--validate-only` reader command, the z4 value-backfill that
mutated one binder twin) was a bug in the LAW, and every week of pain was in the DRIVING:
a skill/carrier change ripples into scheduler code and forces re-tuning of routing caps,
waves, budgets, freshness hashes — the coupling this design exists to remove.

## Decision

Replace the central driver with a **file-state swarm**: control is distributed across the
blackboard itself (stigmergy). Agents never talk to each other and never to a supervisor;
they react to artifacts and task files on the shared board.

**The one correction to the pure proposal: delete the scheduler, NOT the witness.**
Self-grading agents reintroduce every failure class the gates killed. The law survives as
importable code, but its invocation moves from "the orchestrator calls it between sessions"
to "the writer/claim gate the agent passes through is the only legal way to publish".

## The four pillars (as proposed, hardened)

1. **Independent agent processes.** One loop per role
   (`python3 -m swarm.cli worker --role X`), each with its own profile, tool grants and
   budget. Sessions are launched by the role's executor (copilot/opencode CLI), hard-killed
   by wall-clock; no central thread pool exists.
2. **Folder-state watchers as triggers.** A task file landing in `tasks/` matching a role
   wakes that role's worker. Events are HINTS; the claim is the decision (poll loop, stdlib
   only — `watchdog`/`chokidar` optional, never required).
3. **Atomic claiming.** `os.rename(tasks/<id> → claimed/<id>.<worker>)`: on POSIX the same
   filesystem, exactly one racer wins; the other gets `FileNotFoundError` and moves on.
   After claiming, the worker re-verifies input FACT hashes (TOCTOU) before running.
4. **Zero direct messaging.** Every handoff is an artifact on the board: the planner brief
   is built by reading `blackboard/complete/*` facts; the TDD coder reads
   `blackboard/red-phase/<T1>.json`. Agents read the board, write through writer scripts,
   and nothing else.

## The two guardrails

- **Hop counters in the task file.** `hop`/`max_hops` in metadata + `history[]` entries.
  A refusal is an attempt; a STALE FACT is not an attempt (the task parks in `blocked/`,
  no hop spent, and `intake` re-queues it when the facts heal — the anti-re-billing-storm
  rule from §1.4, now expressed as data). Past `max_hops` the task moves to `quarantine/`
  loudly, and the pipeline reports it — exhaustion must be an event, not a silence.
- **Global caps as config, not code.** `policy.json` holds `caps` (max sessions per task,
  stop-after-stage). The daemons read data; the alternative is a scheduler in disguise.

## The board (unchanged artifacts, new task states)

Artifact folders stay exactly as today — they are the cross-cutting contract:
`blackboard/domain/`, `context-map/`, `complete/` (strategy + specs), `queue/`, `complete/`
(TDD), `error/`, `red-phase/`, `ast-context/`, `coder-changes/`, `evaluate-results/`,
`attempts/`, `snapshots/`, `gate-cache/`.

The swarm adds one sibling tree for TASK state only:

```
blackboard/swarm/
├── tasks/        # enqueued, claimable
├── claimed/      # locked by a worker (<id>.<worker>)
├── blocked/      # inputs stale / unmet — parked, no hop spent
├── quarantine/   # hop ceiling hit — loud stop, needs a human
├── done/         # completed task records (verdict + history)
├── briefs/       # deterministic per-task input briefs
└── ledger/       # events.jsonl (every claim/refusal/completion) + beat-<role>.json
```

## Task schema (v1.0)

```json
{ "schema_version": "1.0",
  "id": "sw-<slug>-<role>-<unit>",
  "role": "domain-boundary-discovery-specialist",
  "project": "ai-chat-agent",
  "inputs":  [{"path": "seed/003.md", "optional": false}],
  "facts":   {"seed/003.md": "sha256:<hex>"},
  "outputs": [{"path": "blackboard/domain/domain-boundary-ai-chat-agent.json",
               "gate": "ddd.domain"}],
  "gate": "ddd.domain_files",
  "runner": {"profile": "Domain Boundary Discovery Specialist",
             "tool_calls": 10, "timeout_s": 900},
  "hop": 0, "max_hops": 3, "history": [],
  "status": "queued" }
```

- `id` is DETERMINISTIC (role+unit+project): intake double-events enqueue nothing new.
- `facts` are the FACT/LAW/VERDICT snapshot — captured at enqueue, rechecked at claim.
- `gate` is a NAME in `swarm/gates.py`'s registry — a thin bridge that imports the
  orchestrator's law modules (`ddd`, `task_queue`) and calls them. The law is not rewritten;
  it is re-hosted behind a CLI/library seam.
- `outputs[].path` must be published through the role's writer script (already the pattern:
  `writer_file.py`, `write-red-phase.py`): publish-through-gate or the artifact does not exist.

## Components (all stdlib Python)

| Module | Job |
|---|---|
| `swarm/board.py` | folders, atomic moves, fact hashes, ledger append, ids |
| `swarm/task.py` | schema, enqueue (dedup), hop bump, history, transitions |
| `swarm/gates.py` | gate NAME → callable bridge into `witness/` law |
| `swarm/executors.py` | StubExecutor (tests/daemons) + copilot/opencode session launch |
| `swarm/brief.py` | deterministic task brief rendering (ONE file, ONE full read) |
| `swarm/intake.py` | daemon: artifact-appearance → enqueue dependents (policy rules); heals `blocked/` when facts match again |
| `swarm/worker.py` | role loop: scan → claim → brief → run → gate → complete/refuse/quarantine |
| `swarm/janitor.py` | beats vs timeouts: release dead claims (counts hop), sweep reports |
| `swarm/cli.py` | `enqueue / intake --once / worker --role --once / janitor --once / status` |
| `pipeline.json` | DATA: stages, triggers, emits, budgets, caps (no phase order in code) |

## Failure modes and their homes

| Incident class (from the ledgers) | Swarm defense |
|---|---|
| Double claim | atomic rename; loser sees FileNotFoundError, never a warning |
| Endless re-trigger | hop ceiling → `quarantine/` + ledger event + nonzero `status` |
| Stale facts / re-billing storms | claim-time hash; `blocked/` parking; intake heals |
| Crash mid-session (orphan claims) | janitor release; beat files make death visible |
| Agent self-certification | publish only through writer/gate; the worker judges the FILE, never the prose |
| Half-taught law (skill vs gate drift) | the gauntlet carrier-pins (PF14/Q20b/S1w class) move to the swarm suites unchanged |
| Silent tool success | writer/gate must echo verdict; a zero exit with no artifact = refusal |

## Gauntlet redesign

- **`test_swarm_kernel.py`** (new): claim race atomicity, hop ceiling + quarantine,
  blocked/heal cycle, intake idempotence, janitor release, ledger shape, and an E2E
  fake-agent run over a 2-stage synthetic pipeline. Self-tests required: every refusal
  assertion must be shown to be able to fail (Q29 doctrine).
- **Validator goldens**: the 375 engine decisions stay — they pin the LAW, which is
  re-hosted, not rewritten.
- **Carrier pins**: survive and grow (taught law == gate law per role package).
- **Pipeline goldens**: die WITH the orchestrator, replaced by E2E swarm runs against
  STUB agents writing canned lawful/unlawful artifacts — strictly easier without a driver.

## Migration checklist (strangler — each step ends: gauntlet green + a seed re-plan completed)

- [x] **Step 0**: kernel (`swarm/`), policy data, stub executors, `test_swarm_kernel.py`.
      No live sessions; the orchestrator still owns everything.
- [ ] **Step 1**: migrate `domain-boundary-discovery` + `context-mapping` roles (simplest,
      writers already gate them). Verify a swarm-run plan phase matches the orchestrator's
      artifacts byte-lawfully.
- [ ] **Step 2**: spec phases (security/performance/AI/database) — gates move to the
      writer seam nearly verbatim.
- [ ] **Step 3**: planner + emitter + repair (the last choreography): batch-emit refusal
      lines fan out as repair TASKS carrying `err_lines`; R3 routing/MAX_REDRAFTS become
      hop ceilings and quarantine (kernel-proven first).
- [ ] **Step 4**: drain (TDD stages) — the queue→complete→error machine is already swarm
      shaped; worker adopts `blackboard/queue/` directly.
- [ ] **Step 5**: delete `witness/orchestration/` driving halves + both
      `orchestrator_*.py` entrypoints; `ddd.py`/`task_contract`/`task_creation` remain as
      the law library behind `swarm/gates.py`; rebuild the gauntlet runner around the
      four suites.

## Rejected alternatives

- **Pure agent-only swarm with self-grading** — rejected: the witness is what makes the
  last month of fixes stick; self-validation was explicitly measured and refused.
- **Keep the orchestrator, extract validators** — rejected: the driving itself is the
  coupling (every carrier change ripples into scheduler code); a library seam without
  stigmergy keeps the monad.
- **Node.js watchers / message bus** — rejected: stdlib polling over atomic renames is
  testable, dependency-free, and keeps ONE language for board, gates and tests.

## Step-0 implementation log (2026-12-02, found by the kernel gauntlet)

- **Heal recomputes the content address.** A task parked for a MISSING input, whose
  bytes later arrive, re-baselines the fact AND its id: the re-fired emit of the same
  sweep computes the same id from the same bytes, and exact-id dedup collapses the
  duplicate by construction. A stale blocked task (present bytes changed) is NOT
  healed (its facts can never match) - the re-fire gets a fresh address and the old
  record is retired by the supersede sweep below.
- **Supersede sweep.** `intake.run_pass` retires blocked records whose (project,
  role, unit) prefix already has a done sibling: a re-plan leaves one truthful history
  in `done/`, not a pile of ghosts, and `status` keeps meaning pain.
- **Vanished-file races are weather.** Worker probe-loads, janitor and heal sweeps all
  treat FileNotFoundError as normal: the board is shared, listings go stale between
  glob and read, and no path may turn an opponent's completion into an exception.
- **Gate contracts verified against the real law library** (2026-12-02):
  `ddd.validate_*` return None-when-lawful; `task_queue.lint_draft` ALWAYS returns a
  string (LINT-CLEAN…/ERR…) - the bridge branches on the prefix, because treating a
  clean lint as falsy would refuse every lawful draft (the exact shape of a silent
  witness bug).

