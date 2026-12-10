# Blackboard Evaluator Project

> **ARCHITECTURE UPDATE (2026-12-02) — ADR-002, current through the 2026-12-10 run-identity round.**
> The orchestrator is retired.
> The plan is produced by independent **watchers** in `watchers/` — each role is a
> separate process that wakes from the blackboard state (`wake()`), runs one
> headless session whose system prompt is its markdown profile, publishes only
> through the gated writers (`watchers/board.py` hosts `--lint` / `--emit` and the
> operator verbs `unpark / retry / tree-report / migrate-typed / release-dead /
> retire-foreign`), and lands done/refused/parked as FILE STATE (O_EXCL locks with a
> pid + HOST + heartbeat + TTL liveness rule — a holder provably dead on this host is
> stealable NOW, and `release-dead` is the janitor; attempt ceilings that PARK as soon
> as the SAME verdict repeats, before the ceiling, because a rewrite that cannot move
> the verdict must not be billed twice; fact-addressed parks stamped with the law
> fingerprint). The TDD drain runs as four more watchers over the same
> loop body (`watchers/_stage_agent.py`). The former `orchestrators/` folder is now
> `witness/`: gates, writers, session plumbing — no scheduler, no driver (the
> orchestrator is deleted). Control is stigmergy: artifacts on the board, never
> agent-to-agent calls.
> There is no stage-ordered drain either: ordering lives ON THE BOARD — every T4
> record names its upstream units as `dependsOn` edges, and stage-0 records close by
> PER-FAMILY delivery rules (watchers/agent-container.py), never by an implicit pass
> order (2026-12-10: a phantom boot task minted from a previous run's leftovers was
> the proof that disk state cannot stand in for plan state).
> A run is SELF-IDENTIFYING from its first tick: each watcher echoes and ledger-records
> `board=… project-root=… backend=…`, the seed and project root are board facts
> (`blackboard/seed.txt`, `blackboard/project-root.txt`), the generated tree is stamped
> (`.swarm-run.json` naming its board), gates refuse a slice whose cited description
> differs from the run's seed, and `board.py retire-foreign` archives project trees no
> board owns. One fact, one home — including WHERE THE RUN ITSELF LIVES.
> Each watcher file is **named after the agent it launches**:
> `watchers/<agent-id>.py` ↔ `.github/agents/<agent-id>.agent.md` (the session's
> system prompt) — one agent, one profile, one watcher. The profiles are not
> hand-mirrored: `.opencode/agents/<id>.md` is the ONE authored copy and the
> `.github/` tree (plus every budget line and stack-skill allow-list) is GENERATED
> from it by `tools/render_agents.py`.
> Each watcher also **declares its backend** (which profile tree starts the id):
> `github` → `.github/agents/<id>.agent.md` via `copilot --agent "<name>"`,
> `opencode` → `.opencode/agents/<id>.md` via `opencode run --agent <id>`.
> Override per run with `--backend github|opencode` or `SWARM_BACKEND` env; the
> profile file is preflighted and recorded in the ledger before the first call.
>
> ```bash
> python3 watchers/domain-boundary-discovery-specialist.py --once
> python3 watchers/agent-security-architect.py --watch --backend opencode
> python3 watchers/agent-security-architect.py --status   # shows backend + profile file
> ```
> Design law: `docs/adr/002-distributed-watchers.md` (supersedes the control
> layer of `docs/adr/001-stigmergy-swarm.md`). The plan-phase forensics behind it are
> under `docs/audit/`; the 2026-12-09 "one home per fact" consolidation (milestones
> M0–M5) that made the design stack-agnostic at the gate level is summarized in
> [One home per fact](#one-home-per-fact--the-consolidation-2026-12-09-milestones-m0m5).

An experimental, agent-driven software factory that turns a business description into a domain-oriented codebase.

Independent watchers read a seed document, discover bounded contexts, plan the architecture, set the security, performance and — when the description itself directs it — AI posture, create database and application tasks, and drain the queue through specialized agents that scaffold, test, implement, and evaluate each unit of work. Agents do not call one another directly: they communicate through validated JSON files stored on a local **blackboard**.

The same workflow can run with either **OpenCode** or **GitHub Copilot CLI**.

Contents:

- [What the project does](#what-the-project-does)
- [How the swarm is designed](#how-the-swarm-is-designed) — the eight principles, the blackboard, the golden rule, where the money goes, one home per fact
- [How it works](#how-it-works) — the two parts: the TASK FACTORY (seed to queue) and the TDD MACHINE (agents, tools, skills)
- [Core mechanisms](#core-mechanisms) — planning, resilience (R1–R6), verdict contract (O1–O5), red phase, weaving, test gate, assembly, attempts, cost, observability
- [Gauntlet](#gauntlet-engine-and-swarm-regression-suites) — pre-flight for the engine and the swarm control layer
- [Repository layout](#repository-layout) · [Prerequisites](#prerequisites) · [Quick start](#quick-start) · [Options](#common-options)
- [The blackboard task model](#the-blackboard-task-model) — including the `ast_hints` contract table
- [Scheduling and failure handling](#scheduling-and-failure-handling) · [Verification](#verification) · [Telemetry](#optional-telemetry)
- [Customizing the system](#customizing-the-system) · [Status](#status)

## What the project does

- Applies Domain-Driven Design (DDD) to split a business description into bounded contexts, then drives every unit through a strict TDD loop (red → green → refactor) — the pair exists to make hallucination structurally impossible: DDD pins *what to build* as machine-checkable contracts before any code exists, TDD proves *what is true* through artifacts no agent can talk over.
- No agent claim is ever a completion criterion: every phase transition is verified by a deterministic tool witness (revalidated red records, weaver results, engine-run verdicts, boot gates, terminal suite verdicts).
- Creates an execution strategy and a separate project for each discovered domain.
- Selects persistence technologies and queues database migration tasks.
- Designs each domain's security posture — threat model, authentication/authorization matrix, data classification, trust boundaries — as a machine-parsed `security-spec`. The phase runs for **every** domain and there is no flag to skip it; the one lawful omission is a `security_directive` on the domain's slice whose `quote` the engine finds **verbatim** in the business description file the slice names (discovery transcribes it, no agent decides it), and a waived domain is printed as `WAIVED` in the phase log and marked `SECURITY WAIVED by directive` in the terminal verdict written in abstract capability tokens. It authors no tasks and names no mechanism; the decomposition must claim each duty, and mapping tokens to real framework mechanisms stays the architect's job. The matrix is tabled against the plan: phase 1 declares every inbound surface in its `surfaces` table, the spec owes one row per declared name, and the enforcing unit must be wired into the adapter that IS that surface (see rule (y)). Duty closure now also covers the data tier: a PII `data_classification` row whose masking posture promises work must be discharged by at least one duty — prose agreement is not a claim (2026-11-25: the binding had existed only as convention).
- Designs each domain's performance posture — workload per declared surface, budgets, worst-case invariants — as a machine-parsed `performance-spec`, also unconditional; its budget promises close at the TEST tier too (rule (z7): every tabled measurement is asserted by a stage-1 test). Its distinguishing law is the wall-clock ban: `measurement.kind` comes from a CLOSED deterministic enum (query-count, config-key, status-code, payload-size, queue-depth, deterministic-count) because a limit provable only by a stopwatch flakes in CI and is a wish, not a gate contract; every budget and invariant is discharged by a duty the decomposition must claim, same channel as security's.
- Plans AI capability ONLY when the business description states it: discovery records an `ai_directive{required:true, quote}` whose sentence the engine re-finds VERBATIM in the seed file — the security waiver's mirror with flipped polarity: an AI capability is a product decision the user makes, never an agent's inference. The `ai-spec` tables model roles whose memory tier (`none|session|durable`) and technique (`sliding-window|rolling-summary|semantic-episodic`) are decided by triggers the gate enforces where provable (an approval pause forces durable; semantic recall forces the retrieval-scope guard; durable memory forces a persisted concept in the strategy), a CLOSED 14-token vocabulary covering single-agent boundaries, the multi-agent trio (delegation topology, loop termination, human approval) and the delivery-shape token — with three machine laws the artifact cannot dodge: delegation without a cycle bound is refused, an approval gate around no tool is ceremony, and naming SSE/websocket/gRPC in the spec is refused because TRANSPORT is phase 2's mapping, not a requirement. The mandatory `offline-model-port` invariant keeps the drain's defining economics intact: no test path may reach a live endpoint, and the offline stand-in must WIN WITNESSED (`@Primary` precedence, the bound proven by an assertion, never assumed).
- Breaks application work into dependency-aware test, code, and evaluation tasks — drafted **one file per bounded context, one planner session per context, and queued by the engine in a single `--emit` batch**, so the atomic cross-context checks still see the whole plan while no single output turn carries a 57-unit document (23,585 tokens) and no session carries another context's draft — each task carrying an **`ast_hints` contract table** (package, supertypes, pinned collaborators, exact method signatures, plus the shared-literal vocabulary fields `meters`, `routes` and `config`) that is validated at emit time — contradictory or under-specified plans are rejected before any agent session is billed.
- Runs each new test in **red phase**, records the result, and extracts **AST context** for the target class/method to guide the coder. A missing red record is re-derived deterministically by the engine; a session is never paid to re-observe a build result.
- Batches both stage-1 testers and stage-2 coders: one session writes up to four same-domain units, sharing a budget that scales with the batch.
- Processes tasks with an in-memory dependency graph instead of repeatedly searching the queue after every task.
- Groups ready work by domain to improve execution locality and make logs easier to follow; a domain's green test gate runs as **one wave** once all payloads are woven, and verdicts are memoized by source-tree fingerprint.
- Attributes green-gate failures to the owning unit — including **runtime bean-graph demands** — so a unit is never charged for a peer's missing bean.
- Gives every task a stable, readable filename such as `T0-023-treasury-fx.json`.
- Refuses to proceed when a discovered domain has no execution strategy: every later phase iterates *strategy* slugs, so an unplanned domain used to lose its database, **security**, and decomposition work in total silence (`ddd.validate_strategy_coverage`, a phase-1 post-check on both backends).
- Validates task schemas and dependencies, quarantines invalid work, and records failures; quarantined tasks can be restored with `--retry`, and a domain whose PLAN is obsolete (a strategy with no `surfaces` table, a security spec that arrived after its decomposition) is re-planned with `--replan <slug>`, which archives its strategy, its security/performance/AI specs and stage 1-3 records to `blackboard/archive/` and re-runs those phases — delivered sources are untouched; when only the EMITTED TASKS are defective (a gate fixed after the batch landed), `--retask <slug>` is the narrow rung: strategy, specs, stage-0 and the DRAFTS survive, and the claim gate re-adjudicates them under the current law.
- Audits test-import closure before draining, so a domain that can never go green stops the run early instead of burning agent calls.
- Keeps the plan phase inside a token budget. The monolithic architect became **two agents** (2026-11-20 split, following the `agent-ai-architect` / `agent-performance-architect` precedent): `agent-strategy-architect` runs phase 1 alone, and `agent-planner-architect` runs **one short session per bounded context** — its context's digest slice (duties pre-joined to their rule rows AND to their matched mapping-table rows, build coordinates extracted), the strategy, and a Python-built symbol table of the already-drafted contexts' exports; the **engine** claims the drafts (id-collision renumbering, dangling-pin refusal, both in-process), runs the single `--emit` batch itself (cross-context closure, the claim law and the shared-literal joins still see every file — at zero sessions), and routes a batch refusal to a bounded repair session carrying only the `ERR [id.field]` pointers. Phase 2 reads only the strategy and the digests; the profiles no longer restate rules (a)–(z) — the deterministic linter enforces them and cites them by letter, and the full contract ships once, in `task-decomposition-dag`. The carriers themselves are compressed (2026-11-20): each profile keeps only its own phase's law, example commentary is a caption, and rule letters appear only as inline cross-reference tags — what remains is schema, not narrative. `intent` is a specification, not an essay (40–80 words, **180 refused at planning**); refusals demand an **edit pass over the named task objects**, never a regenerated draft; each profile carries **exact skill paths for its own phase only** — a strategy session never pays for decomposition law (`--burn-report` measures it).
- Enforces per-agent tool-call budgets, kills runaway sessions, caps the number of *billed* sessions per unit through an attempt ledger with honest grant accounting, and keeps documents inside size caps the gauntlet actually enforces: per-family ceilings on the rulebooks and mapping tables (security rulebook <1000 words; performance <800; AI strategy <1400; architect tables capped per grounded row) and line/marker pins on the profiles — an uncapped doc is a cap waiting to be silently broken.
- Runs independent domains concurrently with `--parallel` while preserving stage order.
- Boots the generated application through a stage-4 assembly gate backed by the scaffold's own smoke test — with structural probes that refuse a vacuous green (composition-root visibility, request-path evidence, base-document substitution discipline with its test-witnessed exemption, config documents in their kind's native form) and a terminal tree verdict at every exit.
- Ships a **gauntlet** — a regression suite in three layers (skill carriers, the swarm-watcher control plane, and the engine's plan/TDD decision modules) that pins every incident class observed during live runs, hashes the live board around each suite, and refuses any test that mutates it; it reports its own case count on every run rather than quoting one in prose — plus a read-only board status tool with token rollups.
- Supports optional compilation/build checks and OpenTelemetry tracing.

## How the swarm is designed

The whole system follows from one sentence: **the blackboard decides, language
models are hired for one obligation each and paid per claim, and they never talk to
each other — they wake each other by leaving validated files on the board.** There is
no central dispatcher process: each role is an independent watcher (`watchers/`) that
polls the board, claims its own unmet obligation with an atomic rename, runs ONE
headless session whose system prompt is its markdown profile, and publishes only
through a gate. The rest of this section unpacks that sentence; each principle exists
because its absence once cost a real run.

### The architecture at a glance

Five layers, each with exactly one reason to change:

```text
 ┌─ SKILLS ─────────────────────────────────────────────────────────────────────┐
 │ .opencode/skills/ (one physical tree; .github/skills symlinks to it)         │
 │ the ONLY home of stack vocabulary: tech-stack/<skill>/stack-profile.json     │
 │ declares the words the plan laws ask about (runner naming, packaged form,    │
 │ handler markers, config tails, stream shapes…); architect/coder/tester tiers │
 │ carry the mechanism tables and DSLs. A LAW owns its shape; a SKILL owns     │  ← add a stack:
 │ the words. Adding a stack = data + prose, never Python.                      │    write a skill
 └──────────────────────────────┬───────────────────────────────────────────────┘
                                │ read at access time by gates and briefs
 ┌─ WITNESS (witness/) ─────────▼───────────────────────────────────────────────┐
 │ the law: ddd (plan validity, strategy/spec gates), task_contract (what a      │
 │ task record IS), task_creation/plan_laws (the a–z batch joins), tdd_engine,   │
 │ test_gate, assembly, closure, verification, stacks.py (the ONE toolchain      │  ← a refusal
 │ registry, keyed by build markers), artifact_schemas, prompts (data-only       │    lives here
 │ briefs), agent_profiles (profiles read as data: grants, producers, mirrors)   │
 │ pure functions over board bytes; refuse with ERR [pointer] + remedy; 0 $      │
 └──────────────────────────────┬───────────────────────────────────────────────┘
                                │ gates every write; answers wake() predicates
 ┌─ BOARD (blackboard/) ────────▼───────────────────────────────────────────────┐
 │ seed.txt · project-root.txt (run identity, stamped at first contact) ·        │  ← the ONLY
 │ domain/ · context-map/ · complete/ (strategy + specs + done records) ·        │
 │ queue/ · red-phase/ · coder-changes/ · weave-results/ · attempts/ ·           │    shared memory;
 │ snapshots/ · locks/ (pid+HOST+heartbeat+ttl) · parked/ · swarm-attempts/ ·    │    every handoff
 │ ledger/swarm.jsonl · archive/ (retask/replan) + scratch channel               │    is schema+gate
 │ (BLACKBOARD_TMP_BASE: drafts, digests, slices) — files, never messages;       │
 │ the generated tree answers "whose are you?" via .swarm-run.json               │
 └──────────────────────────────▲───────────────────────────────────────────────┘
                    claim/gate  │  publish         wake() reads board facts
 ┌─ KERNEL (watchers/_lib/) ────▼───────────────────────────────────────────────┐
 │ pure mechanics, no role vocabulary: O_EXCL locks with token/stamp takeover,   │
 │ fact-hashed parks + await clause, attempts ledger (survives restarts),        │  ← coordination
 │ wake→claim→session→gate loop, status surface; watchers/board.py = the ONLY    │    mechanics
 │ writer CLI (--lint/--emit) sessions may touch; witness/stack_profile.py is   │
 │ the kernel-side reader of skill vocabulary                                    │
 └──────────────────────────────▲───────────────────────────────────────────────┘
                                │ one bounded session per claim
 ┌─ AGENTS (watchers/ + profiles)▼──────────────────────────────────────────────┐
 │ 9 plan watchers (one process each, any host) + drain roles (tester/coder/     │
 │ evaluator/assembly); each = wake() predicate + facts() join + brief + gate;   │  ← intelligence,
 │ each starts ONE headless session: .{github,opencode}/agents/<id> profile is   │    hired per claim,
 │ the system prompt; backends/ parse the stream, arm the call budget, hard-kill │    bounded, disposable
 └──────────────────────────────────────────────────────────────────────────────┘

 GAUNTLET (gauntlet/) wraps all five: skill carriers, swarm control plane, engine
 decisions — every law lives in three homes (prose, gate, PIN), the board hash is
 checked around every suite, and a mutated live board fails the run.
```

The roster — nine plan watchers, one obligation each (the four DRAIN watchers —
`agent-tester`, `agent-coder`, `agent-evaluator`, `agent-assembly` — complete the
thirteen; their one shared body is `watchers/_stage_agent.py`, detailed below);
nothing else may write their artifacts (grants live in the profiles, and
`agent_profiles.producer_for/owner_for` derive routing from them):

| watcher | wakes when (its own predicate over the board) | publishes | gate on its output |
|---|---|---|---|
| domain-boundary-discovery-specialist | a seed exists, no lawful slices | `domain/domain-boundary-<slug>.json` | `ddd.validate_slice_report` |
| domain-context-mapping-specialist | lawful slice, no lawful map | `context-map/context-map-<slug>.json` | `ddd.validate_context_maps` |
| agent-strategy-architect | maps complete and (strategy unlawful OR scaffold unqueued OR unrouted spec gaps) | `complete/execution-strategy-<slug>.json` + the one T0 scaffold task | `ddd.validate_strategy` (+ tech_stack law, surfaces table, floor shape) |
| agent-database-architect | strategy declares persistence, no storage tasks queued | stage-0 migration records | promise-vs-delivery join (`_migration_files`) |
| agent-security-architect | strategy lawful, not waived by a VERBATIM description quote, spec missing/open questions | `complete/security-spec-<slug>.json` | leak/shape/closure gates |
| agent-performance-architect | same shape; the floor never waives | `complete/performance-spec-<slug>.json` | closed measurement enum, duty closure |
| agent-ai-architect | the slice carries `ai_directive{required, quote}` re-found in the seed | `complete/ai-spec-<slug>.json` | closed 14-token vocabulary, offline-port invariant |
| agent-planner-architect | PLAN READY (strategy, scaffold, storage delivered, every registered spec closed, nothing stage-1+ queued yet) | one draft per bounded context | the engine claims, repairs (bounded, routed), emits ONE batch |
| agent-container | an OPEN stage-0 record this board owes, delivered per family: the scaffold first, then the build-manifest (PHASE 1.5's record); refuses to claim while docker is unreachable (no billed loss) | the generated project root (pom, wrapper, migration dirs) + the stamped `.swarm-run.json` | `delivered()`: scaffold = marker not older than the record; manifest = the TYPED `build_coordinates` all join the build file; stage-0 closes via `close_delivered()` (watcher mode has no drain to do it) |

One domain, end to end — who moves when, with the money visible:

```text
 THE RUN'S OWN FACTS (stamped at first contact, joined by every later gate)
   discovery's brief  ─▶  blackboard/seed.txt           (the ONE description this board is about)
   strategy's brief   ─▶  blackboard/project-root.txt   (the ONE tree every watcher resolves)
                      └▶  projects/<seed>/  .swarm-run.json  (the tree names its board back)

 seed/003.md ─discovery─▶ slice ─mapping─▶ context-map ─strategy─▶ strategy + T0 minted
    ($1, cites seed.txt)    ($1)              ($1)                 ($1)  + project-root fact

                                   ├──────────────────┬──────────────────┬─────────────────┐
                                   ▼                  ▼                  ▼                 ▼
                             security spec      performance spec     ai spec         ENGINE PHASE 1.5
                             ($1; waived only    (never waived;       (only if a      build-manifest record:
                             by a VERBATIM       deterministic        VERBATIM        TYPED build_coordinates,
                             quote)              measurements)        ai_directive)   adjudicated at mint,
                             ($1 each)                                ($1)            never prose-scraped
                                   └──────────────────┴────────┬─────────┘────────────────┘
                                                              ▼
                                   agent-database-architect ($1): migration records,
                                     self-emitted — the file-exists family closes them
                                                              ▼
                     PLANNER WAVE  ($1 per bounded context: ROOT pass first, siblings
                       CONCURRENT, pinned to each other by {type, context} anchors;
                       the ENGINE then: claim ids · synthesize T3 · mirror T1 · lint ·
                       cycle-check the DERIVED graph · repair ONLY guilty buckets ·
                       ONE batch emit — all at $0)
                                   ▼
              queue/ T0-T3 + complete/ receipts ⇒ the DRAIN WATCHERS
                 agent-tester → RED (engine re-runs the test)
               agent-coder  → PAYLOAD → weaver → GREEN WAVE (one build per tree state)
            agent-evaluator → REFACTOR (the same frozen test re-greened)
             agent-assembly → BOOT GATE: T4 is minted ONLY for a domain THIS board
                 planned (a tree on disk is not a plan), carries every upstream unit
                 as dependsOn — there is no structural "last stage", only board edges
              every verdict re-run by the engine; receipts on disk.
 Kill it at any millisecond: the board is the memory, the drafts are the work,
 the law fingerprints decide what re-rolls (R2/R5) — a relaunch continues, it
 does not repeat; a RELAUNCH ON A DIFFERENT BOARD never inherits this run's trees
 (`board.py retire-foreign` names what does not belong).
```

### The life of one claim — the watcher loop, in one picture

Every watcher is the same ten lines of mechanics around a role-specific predicate;
this loop IS the multi-agent system (the `watchers/_lib` kernel, no scheduler, no
IPC — and the same loop serves the TDD drain: `watchers/_stage_agent.py` is the one
shared body of the four stage watchers, which differ only in a stage number and an
agent id passed as class attributes):

```text
  every tick (interval, finite --ticks budget)
    │
    ├─ identity          the process announces itself once: `board=… project-root=…
    │                    backend=…` on stdout AND in the ledger's launch line — a run
    │                    is never invisible to the operator watching the default view
    │                    (2026-12-10: an isolated board looked like a dead swarm).
    ├─ wake()            the role's OWN predicate over board facts (gates re-run,
    │                    never cached claims). For plan roles it IS
    │                    witness/plan_obligations.obligation(role, key): the same
    │                    function answers wake() and gate(), so the two can no
    │                    longer disagree. [] ⇒ silent tick, $0.
    ├─ park check        parked? lift ONLY if the recorded facts moved (or the
    │                    law fingerprint did) AND no awaited verdict survives
    │                    ⇒ else sleep, $0, once-loud.
    ├─ claim             O_EXCL lock <role>.<key>.lock — body in witness/locks.py,
    │                    ONE liveness rule shared by the watcher kernel, the
    │                    planner wave and the drain: the holder beats a HEARTBEAT
    │                    every 30s, so a live pid with a fresh beat is NEVER
    │                    stolen, however old the lock (a long session is not a
    │                    dead one); a holder recorded dead ON THIS HOST is
    │                    stealable NOW (the lock carries its host); any other
    │                    dead-or-silent holder is stealable after its OWN ttl —
    │                    the ADR-002 staleness bound for boards shared across
    │                    hosts ("pid absent HERE proves nothing THERE").
    │                    Takeover markers serialize stealers; `board.py
    │                    release-dead` is the janitor for provably-dead claims.
    │                    Alive rival ⇒ "waiting state, printed once per reason".
    ├─ session           ONE headless CLI call through witness/backends/launch.py
    │                    — the ONE launcher every billed session in the system
    │                    shares (watcher, planner wave, drain): argv from the
    │                    backend, profile tree chosen by --backend/SWARM_BACKEND,
    │                    profile file PREFLIGHTED before any billing (refusal
    │                    names the exact path it tried), model from the operator
    │                    env (never from a profile), brief = data-only (the
    │                    profile is the law), ONE budget source
    │                    (settings.call_budget), hard kill at 2x.
    ├─ gate()            the witness re-reads the BYTES the session left (its own
    │                    artifact + everything the obligation joins). None ⇒ done.
    ├─ done              attempts reset, ledger `done`. The artifact is the
    │                    record: wake() now answers false — idempotence by gate.
    ├─ refused           attempts bump recorded on the board; ≤ max_attempts ⇒
    │                    retry next tick with fresh eyes (facts moved? new brief) —
    │                    BUT the identical verdict repeating parks NOW, not later:
    │                    a rewrite that cannot move the gate must not be billed
    │                    twice (2026-12-10: two container attempts reasoned
    │                    correctly from a contradictory record; the second
    │                    refusal parked the role and saved the third session).
    └─ parked            ceiling hit OR verdict repeat: park stores facts + verdicts
                         + the FULL reason + the LAW fingerprint it was judged
                         under (witness/law_fingerprint.py); the role stops billing
                         itself until a real change — a moved law (gate fixed,
                         profile edited: releases ONCE, release counter on the
                         record), or an operator verb — moves it.
  ledger/swarm.jsonl gets one line per claim/launch/done/refused/parked/unparked —
  the supervisor's ghost: `--status` and doctor.py replay it, never re-derive it.
```

### Principle 1 — the board decides, the model drafts

The factory is plain Python split in two kinds of code: **witnesses** (`witness/` —
schemas, hashes, graph joins, gate verdicts, session plumbing) and **watchers**
(`watchers/` — each one's `wake()` predicate over board state). Neither ever asks a
model a question it can answer itself, and neither keeps a schedule: order is emergent
— mapping wakes because a slice exists without a map; strategy wakes because the maps
are lawful. A model is invoked only where generation is genuinely needed — a slice, a
spec, an intent paragraph, a test, a method body — and every invocation is a
**session**: bounded inputs, a fixed tool budget, a known set of output files, one
atomic claim. The roster is small and every seat has one job: domain discovery,
context mapping, strategy, the security/performance/AI specs, database planning,
per-context planning, container building, and in the drain — testers, coders,
evaluators, the assembler. Between sessions, the swarm runs at zero tokens.

The reason is cost asymmetry. A model that is also the referee turns every mistake
into a re-billed run; a model that only drafts turns every mistake into one refused
file, caught before anyone pays for it again.

### Principle 2 — the blackboard is the only telephone

```text
     seed/*.md (operator: the only ground truth)
          | wake: "a seed exists and no lawful slice"
          v
  +-----------------+   claim (O_EXCL lock +      +----------------------+
  | watcher: role A |   token + TTL, not a        | ONE headless session |
  | wake()/watch()  |   message), run, publish -->| profile = system     |
  +--------^--------+                             | prompt, bounded tool |
           | sees only bytes on the board         | budget, hard kill    |
  +--------+-----------------------------------------------+-------------+
  |                blackboard/  (the ONLY shared memory)   |
  |  domain/ . context-map/ . complete/ . queue/ .          |
  |  red-phase/ . coder-changes/ . weave-results/ .         |
  |  attempts/ . snapshots/ . locks/ . parked/ .            |
  |  swarm-attempts/ . ledger/swarm.jsonl . archive/        |
  |  + scratch channel: drafts, digests, slices ($0 work)   |
  |                                                         |
  |  every handoff = a file with a schema, a producer, a    |
  |  consumer - and a GATE that re-validates the BYTES,     |
  |  never the claim                                        |
  +--------^------------------------------------------------+
           | wake: "the maps are lawful and no strategy exists"
  +--------+--------+   same claim, same session shape; writes go
  | watcher: role B |   through the writer CLI only (board.py --lint/--emit)
  +-----------------+
```

No agent ever calls another agent, sees another agent's transcript, or edits a
file another agent owns mid-task; a watcher never tells another watcher to run —
it sees the artifact its own predicate waited for. Agents start with a fresh
context window, do one bounded job, and die. Everything durable lives on the
board. Three properties fall out of this for free:

- **Inspectable** — any question "what did the pipeline decide and why?" has an
  answer in a file, not in a scrollback.
- **Resumable** — the process can be killed at any millisecond; a relaunch re-reads
  the board and continues where it stopped (see R2/R5 below). Nothing is trapped in
  a model's memory.
- **Auditable** — a plan audit (like the 2026-11-26 one) can re-check every promise
  made by every artifact against every unit, mechanically, after the fact.

### Principle 3 — a claim is never a completion criterion

Every agent output is treated as a *promise about bytes*, and the engine checks the
bytes. The sequence for one unit through the drain:

```text
  tester session ----> test file + red record   -----> ENGINE re-runs the test,
                                                        re-validates the record
  planner session ---> task draft JSON          -----> ENGINE lints, claims ids,
                                                        joins it to every other draft
  coder session -----> PAYLOAD (never source)    -----> WEAVER splices it in, the
                                                        engine owns the source tree
  assembly session --> "the app boots"           -----> ENGINE boots it again with
                                                        its own smoke-test gate
  every exit --------> "done"                     -----> ENGINE re-runs the WHOLE
                                                        delivered suite
```

The party judged by a test can never edit it, and the party that claims success is
never the one that records it. "Trust, but verify" is too weak here: **verify, and
keep the receipt.**

### Principle 4 — the golden rule: agents agnostic, skills generic, witnesses generic

The machine must build a Java service, a Python service or a TypeScript service
with the same code. So stack knowledge is allowed in exactly two places, and the
rule is enforced by gates, not by good intentions:

```text
   WHO SPEAKS IT            WHAT THEY MAY SAY                   WHERE STACK WORDS LIVE
   ----------------------   -------------------------------     ------------------------
   security/perf/AI specs   capability tokens only               no framework names EVER
                            ("bearer-jwt-proof", not Spring)     (a spec gate refuses leaks)
        |
        v   mapping = an architect decision, per stack
   tech-stack architect     mechanism IDENTIFIERS + config keys  spring-*.md tables,
   skills                   (this token = that class/property)   chosen by strategy pin
        |
        v   composition = a coder decision, from a table
   coder/tester skills      the actual DSL / idioms              tech-stack/spring-security
        |
        v
   witness modules      NO stack words at all - only typed  stacks.py is the ONE
                       verdict fields, registry lookups,    toolchain registry; engine
                       filesystem facts, declared paths     modules read nothing else
         |
         v   the fourth tier (2026-12-09): after the case-fold and failure-
    PLAN-LAW         vocabulary incident classes, the WORDS every plan law asks
    VOCABULARY       about moved OUT of Python into tech-stack/<skill>/
    lives in         stack-profile.json (runner naming, packaged form, handler
    profiles         markers, config tails, stream/signal shapes, reserved
                   words); witness/stack_profile.py is the single reader.
                   Shape stays ENGINE law; a stack without a declaration makes
                   that rule SILENT BY DATA - never Java by default.
```

The fourth tier is what makes the golden rule complete rather than aspirational. A plan
law asks a shape question - "does the plan answer its own promises?" - and the answer is
spelled per ecosystem. Before it, the gates carried the vocabulary inline, and the two
live incident classes of 2026-12-09 were both blindness: a file-artifact join that
lowercased one side only (every lawful `V4__...` script looked unowned), and a
failure-metering rule that recognized "fail/drop/reject" while the board spelled its
counter `chat.session.denied` - each burned billed repair rounds chasing refusals no
lawful edit could clear. The fix was never a wider word list in Python: the join now
normalizes both sides alike, and every stack word reads from the ACTIVE plan's profile.
Two guards keep the tier honest: `stack_profile.profiles_problems()` fails the suite the
day an installed profile forgets a required key, and pin K8 proves each declared tail
reaches the real reader end to end - silent dormancy is caught at registration, not
discovered on a live board.

The same de-hardcoding ran on the SPEC side. The closed capability vocabularies
(security, performance, AI) have exactly one home each: the skill's
`references/vocab.json`, read through `witness/vocab_loader.py` — which fails LOUDLY on
a missing file, key or duplicate, because a silent fallback would let two copies drift
again. The Python constants the gates judge with are DERIVED from it at import, and so
is every prose/schema carrier (the SKILL.md marker blocks, the spec schema enums, the
agent profiles' token lists): `tools/render_carriers.py --write` re-renders them,
`--check` exits 1 on drift (pin D10). Only the non-derivable half — the architect
mapping-table rows in `tech-stack-architect/*` — stays CHECK-ONLY: every token must
still own a word-bounded occurrence there, because those rows carry prose no renderer
can write. The "five hand-synced copies of one enum" class (the retired PF12 parity
check) did not get a better sync — it got no second copy.

Every violation of this rule has the same shape: a framework fact leaked one level
too high, and every later incident added a special-case branch to whichever private
copy of it the fixer happened to touch. The 2026-11-26 consolidation found five
drifted copies of the build-toolchain facts in the engine — after `stacks.py`, all
five consumers read one registry, and a merge golden-verified every decision
byte-identical. The gauntlet bans dead stack vocabulary in witness sources
(SP16), realization vocabulary in the specs, and stack words in the plan-law
modules (K4 - a static sweep that fails the day a literal re-enters a law
file; the one declared exemption is the expiring publisher-classification
hub), so the leak class cannot silently
return.
return.

### Principle 5 — every law lives in three homes

A rule that lives only in prompt prose is a wish. A gate with no regression case
dies in the next refactor. So each law gets three homes, and an incident is only
closed when all three exist:

```text
   incident observed live  (supervised run STOPS on it - no silent workaround)
        |
        v
   root cause attributed to exactly ONE layer
   discovery | mapping | strategy | specs | planning | drain | engine | carriers
        |
        v
   fix written at that layer, for the whole CLASS of problem:
     1. PROSE   - the skill/profile states the law, in stack-neutral words
     2. GATE    - the engine refuses bytes that break it, at zero billed sessions
     3. PIN     - a gauntlet case proves the refusal still fires tomorrow
        |
        v
   the suite IS the count: `gauntlet/run_gauntlet.py --deep`; "no merge without a case"
```

This is what breaks the classic loop of "keep fixing the scheduler": the fix for
an incident is never a new special case around that incident — it is a generic law
(the class it belongs to), a generic gate, and a pin that keeps all three honest.

**The fourth condition: a gate may only refuse on a rule the agent was given.** Three homes
are not enough if the PROSE home is skipped — a model cannot obey a field it never saw, and
a gate that fires on such a field is a trap, not a law. Observed 2026-12-03: the strategy's
`tech_stack` key was read by three engine consumers (skill resolution, the phase-2 mapping
tables, the language-keyed rules), refused by no gate, and named in **no profile and no
skill**. Phase 1 therefore wrote a strategy that satisfied every gate it was shown, the
planner resolved no tech-stack skill, and the wave parked after seven billed sessions of
two tool calls each. The repair is structural rather than a smarter prompt:

```text
   ddd.STRATEGY_CONTRACT_KEYS  =  the keys the gate refuses a strategy for missing
              |                                  |
              v                                  v
   the refusal message prints them      gauntlet K14 asserts the artifact's PRODUCER
   and names where to fix them          profile names every one, in BOTH mirrors
```

The producer side of that pair is derived, not asserted by hand: `witness/agent_profiles.py`
reads each profile's front matter as data, so `producer_for("execution-strategy-x.json")`
answers `agent-strategy-architect` from the grants and the output sentence in that profile's
own law — no role table to drift, and a new architect routes itself the day it is written.
Capability and authorship are separate questions, and the answer differs: the planner may
*edit* the strategy (its law allows rewording, `never add, rename or delete a strategy key`),
which is precisely why a blocker must route to the producer rather than to whoever holds a
write grant.

### Principle 6 — the plan phase is where mistakes are cheap

```text
   cost of one defect, same seed, found at:

   emit gate ......... 1 refused draft line + 1 bounded repair session (~free)
   red phase ......... 1 tester batch re-rolled, contract still open
   green phase ....... up to 3 billed coder attempts + quarantine bookkeeping
   mid-drain ......... a whole run: the 2026-11-18 board froze 11 units behind
                       contradictory contracts - three billed sessions each
```

Hence the wall: 26 letters of plan-validity rules (a)–(z) fire at lint AND at the
single `--emit` batch, before any test freezes — impossible pairs, unowned literals,
unclaimed duties, unschedulable registrations all die there. And hence the
direction of repair: when reality does break a promise mid-drain, blame is attributed
to the OWNING unit (typed verdict fields, never prose-scraping), and the reopening
moves the contract, not the victim.

### Principle 7 — arithmetic is never billed

The economics principle that reshaped the code: anything a machine can compute must
be moved OUT of sessions, and anything that can resume must not re-bill.

```text
   FREE (engine, deterministic)                 BILLED (one bounded session each)
   -------------------------------------------  --------------------------------
   task ids, renumbering, collision healing     drafting prose the machine cannot
   symbol tables, digest slicing, joins         write: intents, tests, bodies
   stage-3 synthesis, T1 table mirroring        ...one per bounded context, one
   build-manifest queueing (phase 1.5)          batch per up-to-4 units
   re-running tests, parsing verdicts           ...budgeted: 6-22 calls measured
   routing refusals to the owning draft         against live sessions, killed past 2x
   FACT/LAW/VERDICT resume (R2/R5): a killed
   run's compliant drafts resume at zero cost
```

When a measured behavior resisted moving off the bill, the answer was structural,
not exhortative: the planner's wall clock was dominated by the model *decoding* one
huge draft per turn, so contexts now draft **concurrently** against `{type, context}`
anchors the engine binds afterwards — a 222-task plan phase landed in 3m26s on three
billed sessions (2026-11-26) — after a week in which the same phase cost days
of relaunches, every one of them an invalidation storm or a cap-killed draft re-billed
whole.

### Principle 8 — the repair ladder has rungs, and each one is bounded

A refusal is not an error state; it is a **routing event with a ceiling**. The plan
pipeline climbs a fixed ladder, cheapest rung first, and every rung is a board fact —
so a killed run resumes on the same rung it was on:

```text
 1. LINT          per file, inside the session's own budget (board.py --lint): the
                  draft edits itself; costs the agent a turn, the operator nothing.
 2. CLAIM         engine, free: id collisions renumber, dangling joins die in-process;
                  only a PLAN defect leaves the file.
 3. BATCH EMIT    engine, free: the whole-plan joins run over every draft at once —
                  duty closure, rules (a)-(z), the derived-graph CYCLE check (pins
                  become scheduling edges mechanically, so the check must live where
                  the wiring lands, not where the draft was typed).
 4. ROUTED REPAIR refusal lines carry ERR [id.field] pointers; route_refusals
                  buckets them to the OWNING context file; each guilty bucket gets
                  TWO billed sessions over ITS OWN lines — a session that changes no
                  byte exhausts its bucket instantly (starvation guard), and the
                  sweep total is capped. Every standing line reaches the RECORD
                  whatever shape the rule wrote it in (an ERR-prefix filter once
                  dropped a whole verdict from a park note).
 5. PARK          attempt ceiling hit OR the SAME refusal repeating (2026-12-10:
                  `_records.repeated_refusal` — a rewrite cannot move a verdict the
                  first rewrite already met, so the role parks on the repeat, not on
                  the ceiling; every session after a known-impossible verdict is pure
                  waste): the role sleeps WITH its input facts,
                  its awaited verdicts, its reason and the LAW fingerprint it
                  was judged under; the park opens when the bytes move OR the
                  law fingerprint moved (release ONCE, counted on the record),
                  and only while no awaited verdict survives — never on a
                  timer, so a retry storm is structurally impossible, and the
                  ceiling survives process restarts because it is bytes, not
                  memory. A moved fingerprint is what unparks a board when a
                  gate is fixed: the ladder opens the parks the new law makes
                  obsolete without mass-releasing parks judged under the
                  unchanged one.
 6. OPERATOR      named rungs, all engine verbs, all archive-never-delete.
                  PLAN rungs — `--retask <slug>` archives ONLY the stage 1-3 records: strategy,
                  specs, stage-0 AND the drafts survive, so the claim gate
                  re-adjudicates the kept bytes under the CURRENT law — the rung
                  for "the gate was fixed after the batch emitted" (2026-12-09:
                  the cycle and prose-meter defects met their batch here, and the
                  final repair cost ONE session because the drafts were kept).
                  `--replan <slug>` archives the whole plan with its drafts: the
                  rung for foundation moves (strategy or spec must change itself).
                  HYGIENE rungs — `board.py unpark/retry` (a park or quarantine the
                  operator has out-decided), `board.py release-dead` (provably-dead
                  claims; live holders are never touched), `board.py retire-foreign`
                  (projects/ trees stamped by ANOTHER board — archived, never deleted).
                  Hand-editing a queue record or a draft is the forbidden rung:
                  agents author plans; operators retire them through verbs whose
                  effects the gauntlet can re-check.
```

The ladder is why the plan phase's worst day is `~1 refused line + 1 bounded
session`, and why the drain's worst day is a quarantine instead of a silent wrong
program: every rung refuses **loudly, cheaply, and at the layer that can still fix
it** — and every refusal names its own remedy (edit the object, never regenerate
the plan; move the ENFORCEMENT, never the edge that re-cycles it).

### The shape of the code

```text
   witness/                        the LAW — pure functions over board bytes
   ├── settings.py  stacks.py  family_paths.py     budgets, the ONE toolchain
   │   stack_profile.py  prompts.py  workspace.py  registry (build markers), the
   │   ...                                         plan-law VOCABULARY reader
   │                                               (stack profiles are data),
   │                                               data-only briefs
   │                                      (no orchestration/: WHEN things run is each
   │                                       watcher's wake(), never a driver)
   ├── task_creation/  task_queue + plan_drafts, plan_board, plan_wiring,
   │                 plan_laws/ (package)        how a PLAN comes to be
   ├── task_contract/  tasks + task_identity, task_signals,
   │                 task_rules                  what a TASK record IS
   ├── backends/       opencode_backend, copilot_backend
   │                                          how a SESSION talks to a CLI
   │                                          (stream parse, tool budgets,
   │                                          hard kill, profile preflight)
   └── kernel pkgs     ddd/, tdd_engine/, test_gate/ (packages with intact
                      facades); assembly, closure, agent_runners,
                      verification, attempt_ledger, status, telemetry,
                      artifact_schemas, spec_contracts (the REGISTERED per-spec
                      law families — a new spec role joins the planner gate
                      with no engine edit), agent_profiles (profiles read as
                      data: grants, producers, mirror identity)

   watchers/                       the OBLIGATIONS — one process per role
   ├── _lib/          the swarm KERNEL, one namespace split by concern (board,
   │                  facts, locks, records, park, backend, agent) — knows no
   │                  role, no order, no stack
   ├── board.py       the ONLY writer CLI a session may run (--lint / --emit);
   │                  operator verbs: unpark / retry / tree-report / migrate-typed /
   │                  release-dead (dead-claim janitor) / retire-foreign (orphan trees)
   ├── doctor.py      read-only X-ray: drives each watcher's OWN wake/gate/status
   │                  at zero cost, so it can never disagree with a watcher
   └── <role>.py × 9  wake()/facts()/brief()/gate()/route()/blockers() per
                      obligation, plus --once/--watch/--status and the operator
                      rungs (--replan / --retask on the planner)

   .opencode/skills/               the VOCABULARY — data + prose, one physical
                                   tree (.github/skills is a symlink to it)
   ├── tech-stack/<skill>/stack-profile.json   the words plan-law gates ask about
   ├── tech-stack-architect/  tech-stack/  coder-framework/  tester-framework/
   ├── architect-practices/  mcp-server-alternatives/  read-write-file-ddd/  …

   gauntlet/                       the MEMORY — three layers, one runner
   ├── test_skill_scripts/   carriers ·  test_swarm_watchers/  control plane
   │                         (M/K/W/G sections) ·  test_plan_gates/,
   │                         test_tdd_attribution/, test_ledger_and_waves/,
   │                         test_agent_contracts/, test_smoke_e2e/,
   │                         test_board_carriers.py (BC: board↔carrier seam)
   └── run_gauntlet.py       hashes the LIVE board around every suite — a test
                             that mutates it fails the run; scratch is isolated
                             per world (BLACKBOARD_TMP_BASE, SWARM_BOARD_DIR),
                             loads every test_* module by DISCOVERY (a suite no
                             runner loads is prose — the lesson of a green run
                             that silently skipped its own new pin), and the
                             runner prints its own case count — prose
                             never quotes one
```

Each family keeps its root module as the public facade (callers import `pipeline`,
`tasks`, `task_queue`, `plan_laws` exactly as before — package splits are proven
zero-behavior by goldens that compare record digests and byte-identical outputs,
never by "looks the same") and a README that is a **failure-home map**: symptom →
the module that owns it. The dependency direction is itself the architecture:
`watchers → witness → board bytes`; `witness` never imports `watchers`, skills are
read as data, backends are chosen by the operator at launch, and no layer knows a
role that is not its own.

### One home per fact — the consolidation (2026-12-09, milestones M0–M5)

Every incident the factory ever paid for had the same anatomy: **one fact, several
copies**, and each fix touched whichever copy was in the blast radius until the
copies disagreed. The 2026-12-09 consolidation is the systematic answer — a sweep
that gave every shared fact exactly one home and made every other consumer DERIVE
from it. It is not tidiness: each row below retired a class of blindness that cost
billed sessions or silent wrong decisions on a live board.

| FACT | ITS ONE HOME | WHO DERIVES FROM IT | THE DRIFT CLASS IT KILLED |
|---|---|---|---|
| Closed spec vocabularies (tokens, enums, spec keys) | `architect-practices/<x>-strategy/references/vocab.json` | `witness/vocab_loader.py` (gates' constants at import); all carriers via `tools/render_carriers.py` | five hand-synced copies of one enum — the parity check became a RENDER, and `--check` fails on drift (D10) |
| Plan-law WORDS per stack | `tech-stack/<skill>/stack-profile.json` | `witness/stack_profile.py`; registration guard `profiles_problems()`; profile-edits re-adjudicate drafts | Java-by-default gates, case-fold and failure-word blindness — a stack with no declaration makes that rule SILENT BY DATA, and K1–K9 prove both sides by deleting profile KEYS, not code |
| Assembly contract rows (entry, schema wiring, locations, request path, base config, package) | the same profile's `assembly` block | `stack_profile.assembly_rows()` → `assembly.STACKS` | structural rules branching on a stack name through if/elif (AS1–AS4); a new framework = one profile block + one probe + one skill |
| Toolchain facts (markers, commands, wrappers, scoped-test shapes) | `witness/stacks.py` | verification, test_gate, closure, assembly | the five private copies that drifted before the merge — a refusal now names the registry row to fix |
| The identity of the LAW | `witness/law_fingerprint.py` (SHA-256 over gate modules + stack profiles + vocab.json) | parks AND draft sidecars (`LAW_VERSION`) | a prose tune releasing parks / re-billing compliant drafts; a hand-bumped version nobody remembers to bump — the fingerprint bumps itself the day a gate edits (LF3–LF7) |
| "What this role owes on this key" | `witness/plan_obligations.obligation()` — returns `None` or the SAME `Reason` a refusal prints | every plan watcher: `wake(k)` and `gate(k)` are both this call | wake-gate disagreement (a session that routed gaps reported DONE and re-billed itself next tick; a half-emitted batch counted as planned and stayed silent) (OB1–OB6) |
| Where the board lives | `witness/board_paths.py`; `set_board` WRITES `SWARM_BOARD_DIR` instead of keeping a private override | `settings.*_DIR`, `_lib`, locks, `status.py`, `doctor.py`, and every CHILD session (the env is inherited; the skill writers/readers/dispatchers read it at call time and map a leading `blackboard/` path onto it, `--root` writers prefer it over `<root>/blackboard`) | paths frozen at import — the class that once landed a test park on the LIVE board (BR1–BR4) |
| The swarm plane's state (parks, locks, attempts, ledger) | `witness/board_view.py` | `status.py` AND `doctor.py` render from it | two read-only tools printing two truths about one board |
| Starting a billed session | `witness/backends/launch.py` — profile preflight, argv, ONE budget source, ONE kill ceiling | the watcher kernel and the drain/planner waves, on both backends | two entries arming two different ceilings for one role (12 through the watcher vs 24 through the drain, live 2026-12-03) (LA1–LA4) |
| Claim liveness | `witness/locks.py` — pid + 30s HEARTBEAT + TTL + takeover marker | the watcher kernel, the planner wave, the drain | stealing a live long session (pid absent HERE proved nothing THERE), and two liveness rules disagreeing |
| What a record IS | `witness/task_contract/` + `witness/artifact_schemas.py`, derived from the gates' OWN constants (`settings.REQUIRED_KEYS`, `ddd.*_SPEC_KEYS`, …) | schema_check at emit, every gauntlet fixture | the schema living twice (English in a prompt, regex in a test) — rename a gate key and the schema renames the same day; a schema edit without the gate fails the equality pins |
| Unit facts the gates judge | TYPED fields (`ast_hints.files/test_rows/security/installs`, `pairs`, `kind: integration`, strategy `ingress`/`correlation.mechanism`), dual-read by `witness/task_contract/typed_fields.py` | the plan laws; `[legacy-prose]` counts what still answers from English; `board.py migrate-typed <slug>` upgrades gen-1 drafts at $0 | prose-scraping decisions — the O1 verdict contract extended UP the pipeline into the plan tier; `STRICT_TYPED_FIELDS` makes the typed spelling the only claim on new boards (TY1–TY13) |
| Agent profiles | `.opencode/agents/*.md` — the ONLY authored copy | `tools/render_agents.py` generates the `.github/agents/*.agent.md` mirrors, every `Budget <=N` line from `settings.AGENT_CALL_BUDGETS`, and the stack-skill allow-list from the INSTALLED profiles | hand-mirrored drift between the trees, stale numbers in prose (the container's 14-vs-10 was caught this way), a profile knowing a stack that isn't installed (AG1–AG5) |
| The drain stage loop | `watchers/_stage_agent.py` — one body; the four stage watchers pass a stage number and an agent id as CLASS ATTRIBUTES | `agent-tester/coder/evaluator/assembly.py` | a second copy of the claim/gate/ledger dance per stage file (DW1–DW6) |
| WHERE THE RUN LIVES — its seed | `blackboard/seed.txt` (written by the discovery brief from the ONE resolver `workspace.resolve_seed`: `--seed` > `SWARM_SEED` > first file) | `ddd._wrong_seed` refuses a slice citing another description; strategy/planner roots and every launch ledger line | a lawful-but-wrong-seed board invisible to every gate (five banking slices passed the whole gate family before a human noticed, live 2026-12-10), and two resolvers disagreeing on what `SWARM_SEED` means |
| WHERE THE RUN LIVES — its project tree | `blackboard/project-root.txt` + the tree's own `.swarm-run.json` stamp (written by the strategy brief; read back by `workspace.board_project_root`) | every `project_root_for` join in container/planner/assembly/doctor, `board.py retire-foreign` | the per-process root that let one watcher mint a stage-4 task from a PREVIOUS run's tree and three gates "prove" its leftovers were deliveries (live 2026-12-10) |
| WHAT A STAGE-0 RECORD OWES | per-family delivery rules in `watchers/agent-container.delivered()`: scaffold = marker not older than its record; build-manifest = the record's TYPED `build_coordinates` field, joined coordinate-by-coordinate; self-emitted = the declared file exists | `close_delivered()` (watcher mode has no drain to close T0), planner blockers, `_manifest_rows` filtering the stack table against the PLANNED duties and recording the adjudication | the mtime law that could never pass records whose producer wrote the file first; a manifest record whose PROSE said "add only if a bearer duty is planned" while its GATE demanded the coordinate unconditionally — correct agents parked on an unsatisfiable duty (BC1–BC2, TY1–TY13 carry the typed-fields law) |

The same sweep ran through the COMMENTS: incident-story narratives in law bodies were
replaced by the RULE the incident produced (the story lives in git, the law lives in
the code — a profile or module restating how it was discovered is a second home for a
narrative), and the last pre-ADR diagrams and duplicate vocab lists in documentation
were retired with the code they described.

None of these homes is a convention. Each is enforced by the layer that can fail:
`--check` exits on drift, the static sweeps (K4, the G5 unresolved-name pass, SP16)
turn re-introduction into a red suite, and the gauntlet PROVES ITS PINS MUTABLE —
every law landed with a mutation run (the fix reverted, a profile KEY deleted, a
profile file moved away) in which exactly the pins measuring that rule go red; a
check that cannot fail is not a check. `DOC1` re-verifies this document's pin block
against the suites, so even the README's claims are board-adjacent bytes.

### What this design deliberately is not

- **Not an agent chat room — and since ADR-002, not a central dispatcher either.**
  No LLM plans in a loop, no intake daemon hands out work, no pipeline file declares
  the order: each obligation lives in its watcher's own predicate over the board, and the
  intelligence is hired per claim, bounded, and file-mediated.
- **Not a stage-ordered pipeline.** The retired orchestrator drained stages ascending;
  watchers do not. What replaces that implicit order is board state: `dependsOn` edges
  (every T4 names every upstream unit of its domain), per-family delivery rules that
  close stage-0 records, and assembly minting only for a domain THIS board has planned.
  A queued record nobody owns is now a defect the doctor shows, not a race the scheduler
  used to hide.
- **Not prompt engineering with retries.** Every refusal is an `ERR [id.field]`
  pointer demanding an EDIT of the named object — regenerate is the expensive
  fallback, edit is the designed path.
- **Not a framework demo.** Nothing in `witness/` may know Spring, Maven or
  pytest; those names live in skills and in the generated project, where a swap of
  stack changes one skill folder (its `stack-profile.json`, its mapping tables, its
  tier docs) — and the K4 sweep fails the suite the day a stack word crawls back
  into a law module.

## How it works

Two disciplines run the machine. **DDD decides WHAT to build** — subdomains,
invariants, ubiquitous language — and pins them as machine-checkable contracts
*before any code exists*. **TDD proves WHAT IS TRUE about the code** — a test frozen
before its implementation is the only voice a unit gets, and the party judged by a
test can never edit it. Between them, no agent claim is ever a completion criterion:
every stage transition is a deterministic artifact produced or re-verified by tools.

**The board encodes a data-flow — nobody runs it as a script.**
Each box is an independent watcher in `watchers/`, named after the agent it launches;
it wakes when its own `wake()` predicate over the board is true, and nothing else.
There is no arrow from one agent to another and no central caller: discovery leaves a
slice in `blackboard/domain/`, and *that file* is what makes mapping's predicate true
on its next poll. Everything left of the wall is the **task factory** (part one),
everything right of it is the **TDD machine** (part two):

```text
                        B L A C K B O A R D   (the only shared memory)

  seed/003.md ─┐                                                        ┌─▶ projects/<run>/
               │   P A R T   O N E   ·   T H E   T A S K   F A C T O R Y│      (stamped, owned)
               ▼                                                        │
   ┌──────────┐   ┌──────────┐   ┌─────────────┐   ┌──────────────────┐ │
   │ discovery│──▶│ mapping  │──▶│  strategy   │──▶│  the spec wave   │ │
   │  slices  │   │   map    │   │ + T0 mint + │   │ security · perf  │ │
   └──────────┘   └──────────┘   │ root facts  │   │ · ai · database  │ │
                                 └─────────────┘   │ + ENGINE mint:   │ │
        ┌──────────────────────────────────────────│ T0 manifest      │ │
        │        ($0 arithmetic, gates, stamps)    └──────────────────┘ │
        ▼                                                               │
   ┌─────────────────────────┐    claim · lint · wire · emit            │
   │      planner wave       │──────────────────────────────┐          │
   │  ROOT pass, then ONE    │   rules (a)-(z) at $0;       ▼          │
   │  session PER CONTEXT,   │   bounded routed repair;     queue/ ────┘
   │  concurrent drafts      │   ONE batch              T0…T4 + receipts
   └─────────────────────────┘
                                   │  the wall: only FILES cross it  │
                                   ▼                                 ▼
                        P A R T   T W O   ·   T H E   T D D   M A C H I N E
   ┌───────────────────────  per unit, ordered by BOARD edges  ───────────────────────┐
   │  T1 tester ─▶ RED (re-run by engine) ─▶ AST extract ─▶ T2 coder ─▶ PAYLOAD       │
   │      ▲                                   ─▶ WEAVER splice ─▶ GREEN WAVE (1 build │
   │      └── charge to the OWNING unit ◀── per tree state, memoized verdicts)        │
   │                    └─▶ T3 evaluator ─▶ REFACTOR (same frozen test re-greened)    │
   └──────────────────────────────────────┬───────────────────────────────────────────┘
                                          ▼
     T4 assembly  — boot gate over the real context; structural probes refuse the
                                          ▼  vacuous green (minted ONLY for a domain
     terminal suite gate — the WHOLE delivered suite re-run at every exit; a broken
                                            delivered contract REOPENS its owner ──▶ T2
```

### Part one — the task factory: how every task is generated

This is the seed-to-queue path in full: **who writes each artifact, who mints each
task, and which deterministic gate answers for it.** Nine plan watchers, one wall of
emit gates, and arithmetic that is never billed: the engine — not any session —
claims ids, synthesizes stage-3 records, mirrors stage-1 tables, wires pins,
cycle-checks the derived graph and emits the batch, all at $0.

```text
  THE RUN'S OWN FACTS (each stamped once, joined by every later gate)
    blackboard/seed.txt          ← discovery's brief, via the ONE resolver
    blackboard/project-root.txt  ← strategy's brief  (--seed > SWARM_SEED > first file)
    projects/<run>/.swarm-run.json  (the tree names its board back)

  seed/003_description.md
    │  wake: a seed exists, domain/ holds no lawful slice, no slice cites ANOTHER seed
    ▼
  [1] domain-boundary-discovery-specialist  ─▶ blackboard/domain/domain-boundary-<slug>.json
    │      per subdomain: bounded contexts, invariants, ubiquitous language,
    │      assumptions (never silent invention), security_directive / ai_directive
    │      quotes VERBATIM from the pinned seed                gate: ddd.validate_slice_report
    ▼                                                          + _wrong_seed (run identity)
  [2] domain-context-mapping-specialist     ─▶ blackboard/context-map/context-map-<slug>.json
    │      relationships, boundary protection, cross-boundary flows, open decisions
    │                                                            gate: ddd.validate_context_maps
    ▼
  [3] agent-strategy-architect  (PHASE 1 — alone)
    │      ─▶ complete/execution-strategy-<slug>.json: bounded contexts, layers,
    │         ports/adapters, tech_stack pin, persistence, surfaces table (the join
    │         key every spec row must copy), UNCONDITIONAL observability floor
    │      ─▶ MINTS + emits the ONE T0 scaffold record (draft via board.py --lint/--emit)
    │      ─▶ records project-root.txt and stamps the tree              gate: ddd.validate_strategy
    ▼
  [4] ENGINE PHASE 1.5 — no session, no prose:
    │      queues the ONE build-manifest record from the stack table's
    │      Build-coordinates rows FILTERED against the planned duty set —
    │      the record carries the TYPED adjudication (build_coordinates[]),
    │      not the table's conditional prose
    ▼
  [5] the spec wave (independent watchers, all wake on "strategy lawful"):
    ├─ agent-database-architect    ─▶ stage-0 storage records (migrations: self-emitted;
    │    the record is the delivery promise; the container's close rule is file-exists)
    ├─ agent-security-architect    ─▶ complete/security-spec-<slug>.json
    │    one authorization row per declared surface, capability tokens ONLY (leak gate
    │    refuses realization names), duties + data classification + risk register
    ├─ agent-performance-architect ─▶ complete/performance-spec-<slug>.json
    │    workload keyed VERBATIM to surfaces, budgets with CLOSED deterministic
    │    measurement kinds (no wall clock), invariants, duties
    └─ agent-ai-architect          ─▶ complete/ai-spec-<slug>.json  (ONLY when the slice
         carries ai_directive{required,quote} re-found VERBATIM in seed.txt's file;
         closed 14-token vocabulary, memory-tier triggers, offline-model-port invariant)
  [6] agent-planner-architect  (PHASE 2 — one session PER BOUNDED CONTEXT, a wave):
    │      ROOT pass first  ("Root & Infrastructure": the ONE config unit, the scaffold's
    │      build-manifest pairing, the root admission gate — every context pins it through
    │      the engine-built symbol table);
    │      sibling contexts draft CONCURRENTLY, each reading ONLY its own strategy slice
    │      + digest slice (duties pre-joined to rule rows AND matched architect-table rows)
    │      + the symbol table of already-drafted contexts; per unit a T1/T2/(T3) contract
    │      pinned to ONE ast_hints table; the draft may omit what the engine derives (R4)
    │      drafts land on the SCRATCH channel (BLACKBOARD_TMP_BASE/tasks), not the board
    ▼
  [7] ENGINE — claim → wire → batch → repair → emit (all $0):
         id claim & collision renumbering · T3 synthesis · T1 table mirroring · anchor
         binding · import-closure audit · DERIVED-GRAPH CYCLE check · rules (a)–(z) over
         EVERY draft at once (duty closure, shared literals z1–z7, writable channel,
         spec-claim joins, manifest reachability) · refusals routed as ERR [id.field]
         to the OWNING bucket, bounded repair sessions only for guilty files
           │  batch accepted
           ▼
  blackboard/queue/  T0-scaffold · T0-storage · T0-manifest · T1/T2/T3 triples
  blackboard/complete/  strategy + specs + receipts        … the wall: FILES only …
```

Task families and their closers (watcher mode has NO structural stage order — only
these board edges and facts):

| family | minted by | carries | closed by — the PER-FAMILY delivery rule |
|---|---|---|---|
| T0 scaffold | strategy session (`--emit`) | export `project_scaffold`, build-marker path | `agent-container` session; `delivered()`: marker exists AND not older than its record |
| T0 build-manifest | **the ENGINE**, PHASE 1.5 | typed `build_coordinates[]` (the adjudication, not the prose) | container session edits the build file; `delivered()`: EVERY coordinate joins the file |
| T0 storage (migrations) | database session (`--emit`) | declared script paths | self-emitted; `delivered()`: the declared file exists — the record IS the promise |
| T1 test / T2 code / T3 refactor | planner wave → engine claim+batch | one `ast_hints` table shared by the twins | the TDD machine (part two), verdict by verdict, receipts on disk |
| T4 assembly | `assembly.ensure_tasks()` — ONLY for a domain with this board's stage-1..3 records on it | `dependsOn` = every upstream unit of its domain | the engine's boot gate + structural probes; a green from the agent is never evidence |

### Part two — the TDD machine: agents, tools and skills

Once `queue/` holds stage-ready records (all `dependsOn` complete), four more watchers
— the same `_lib` loop, the shared body `watchers/_stage_agent.py` — run each unit
through red → green → refactor, and a fifth boots the application. **The judged never
grades itself: every transition is a tool artifact the engine re-verifies.** This is
the complete inventory of what integrates a unit's journey:

```text
  stage watcher (claim ONE ready record)          WHAT THE ENGINE RUNS, not the agent
  ────────────────────────────────────────        ──────────────────────────────────────
  T1  agent-tester                                red re-verification      derive-red recovery
      writes the failing test at its OWN path     wave/terminal re-runs    attempt ledger
      ──▶ tester-framework/<lang>-<fw> skill      import-closure audit     gate-cache fingerprints
          + read-write-file-ddd writers
  T2  agent-coder                                 payload weave            green WAVE gate
      emits a PAYLOAD (JSON), never edits source  one build per tree state  blame by typed fields
          + coder-framework/<lang> skills
  T3  agent-evaluator                             before/after re-green    engine_diff
      refactors under the SAME frozen test        global verify            reopen-the-OWNER routing
          + same framework skills, refactor law
  T4  agent-assembly                              boot gate = the scaffold's own smoke test
      closes runtime wiring in production only    + the stack profile's assembly rows (probes)
          + assembly-framework/<lang>-<fw>        terminal suite re-run at every exit
```

| component | what it is | used by |
|---|---|---|
| **watchers** `agent-tester/coder/evaluator/assembly.py` | the four drain processes; wake = a stage-ready queue record, one task per claim, park at quarantine | — |
| `witness/tdd_engine/` | the loop per unit: `execute_with_tdd`, batching, deferrals, WOVEN-CLEAN quarantine, reopen routing | every stage claim |
| `witness/test_gate/` | import repair, external-type index, wave verdicts, `bean_demands` attribution, memoized verdicts | stage 2–3 gates |
| `witness/attempt_ledger.py` | the per-contract lifetime budget (grants, informed retries, honest accounting) | stage 2 retries |
| `witness/assembly.py` | stage-4 task mint (board-owned domains only), boot gate + structural probes from the stack's `assembly` rows | stage 4 |
| `.opencode/skills/tester-framework/run-test-tool.py` | the ONE test runner: executes, parses, classifies (`passed / compile_error / assertion_failure / not_run`), stamps `verdict_version` (O1) | tester red; every engine re-run |
| `read-write-file-ddd/writer-red-phase/` · `writer-coder-changes/` · `writer-evaluate-results/` | the ONLY lawful writers for `red-phase/`, `coder-changes/`, `evaluate-results/` (`executed:true` contracts; `SWARM_BOARD_DIR`-aware) | tester, coder, evaluator sessions |
| `ast-dispatcher/` + `ast_tools/` | AST context of the REAL tree per unit (`blackboard/ast-context/`), Java/Go/Python/TS builders | after red, before green |
| `code-weaver-dispatcher/` + `ast_weaver_tools/` | splices coder payloads into the pinned surface (create-if-missing, idempotent members, weave-baseline) | stage 2 |
| `watchers/board.py` | the sessions' ONLY writer CLI (`--lint/--emit`); operator verbs `unpark/retry/tree-report/migrate-typed/release-dead/retire-foreign` | every session, every operator |
| `tech-stack/<lang><ver>/` | the stack's words: `stack-profile.json` (plan-law vocabulary + assembly rows) + mechanism tiers (`spring-security`, `spring-performance`, `spring-ai`) | architect mapping (plan side), coder/tester composition |
| `coder-framework/java-{standard-best-practices,springboot}` | the green-phase DSL and idioms | coder payloads |
| `assembly-framework/<lang>-<fw>/` | per-stack failure-reading map, ordered fix menu, editable roots | stage 4 sessions |
| `mcp-server-alternatives/` | the Docker MCP scaffolding generators (Spring Boot, FastAPI, NestJS) | agent-container |

The loop per unit, end to end:

```text
  T1 claim ─▶ tester session writes test + red record ─▶ ENGINE re-runs it
  │         (a PASSING pre-implementation test is refused; a LOST record is
  │          re-derived deterministically — arithmetic is never billed)
  ├─▶ AST dispatcher extracts the real-tree context for the pinned surface
  ├─▶ T2 claim ─▶ coder session emits PAYLOAD ─▶ WEAVER splices ─▶ weave-result
  │          (tool-reject bounces FREE — no attempt consumed)
  ├─▶ GREEN WAVE once every payload of the domain is woven: ONE build per tree
  │          state, verdicts memoized by fingerprint; red is charged to the OWNING
  │          unit — foreign blame follows typed blamed_files, never prose;
  │          unsatisfied bean demands DEFER while their owner's payload is pending,
  │          and CHARGE once the class is materialized (no bystander dies for a peer)
  ├─▶ 3 failed attempts ─▶ error/ quarantine; dependents quarantined; rollback may
  │          not hole the delivered tree (dangling consumers are NAMED, owners REOPENED)
  ├─▶ T3 claim ─▶ evaluator refactors under the SAME frozen test (re-green both sides)
  │          ─▶ engine_diff records what the session actually changed
  └─▶ quiet board ─▶ T4 boot gate + structural probes ─▶ terminal suite verdict
                     ─▶ [tree] <slug>: GREEN | RED | NEVER-BOOTED  (the last word)
```


### Processing stages

| Stage | Agent / Tool | Responsibility |
| --- | --- | --- |
| 0 | `agent-container` | Deliver the stage-0 records THIS board owes, sequenced: the project scaffold first (build marker not older than its record), then the engine-minted build-manifest (every typed `build_coordinates[]` entry joins the build file); stage-0 closes via the per-family `delivered()` rule — watcher mode has no drain to do it. |
| 1 | `agent-tester` | Write tests for implementation-ready units (up to four per batch session), run the red-phase check, and record the result. |
| - | `ast-dispatcher` | Extract AST context for the target class/method into `blackboard/ast-context/<id>.json`. |
| 2 | `agent-coder` | Emit the payload (pure method body + creation metadata) for the unit described by the task, guided by the test, AST context, and `ast_hints` table; up to four units per batch session. |
| - | `code-weaver-dispatcher` | Splice the coder payload into the source tree and record `blackboard/weave-results/<id>.json`. |
| 3 | `agent-evaluator` | TDD refactor: audit clean code, architecture, performance, and security while keeping the recorded test green; record `blackboard/evaluate-results/<id>.json`. |
| 4 | `agent-assembly` | Application assembly: boot the generated application. Stack-agnostic — detects the framework, loads its skill from `assembly-framework/`, closes runtime wiring gaps in production sources only, and re-runs the scaffold smoke test until the application starts. The engine re-verifies the boot with its own deterministic gate (the assembly row's probes from the stack's `stack-profile.json`); there is no agent artifact to trust. |

Before the drain, these planning watchers produce the DDD and architecture artifacts (each wakes on its own predicate; the order below is what the board produces, not a schedule anyone issues):

- `domain-boundary-discovery-specialist` writes one domain boundary file per subdomain.
- `domain-context-mapping-specialist` writes the corresponding context maps.
- `agent-strategy-architect` (phase 1) writes execution strategies — including each domain's `surfaces` table of inbound surfaces, the join key the security phase is measured against, the persistence strategy and the unconditional `observability` floor — and emits the one scaffold task; it never reads the decomposition contract.
- `agent-planner-architect` (phase 2) decomposes the work into tasks, **one session per bounded context**: it reads TWO Python-sliced inputs - the context's strategy slice (phase 1 filtered to its context) and its digest slice (every duty arrives COMPLETE: surface/test_duty/measurement joined onto it, matched mapping-table cells attached; no rules map, no spec prose) - plus the symbol table of the drafted contexts, loads the DAG **QUICKREF** by default (the full SKILL.md only when an `ERR` pointer cites a shape the map lacks), writes one draft file and lints it (`--lint`); the engine claims ids, emits the batch and routes refusals to bounded repair passes. Every unit carries its `ast_hints` contract table, and mapping a capability token onto a real mechanism is this phase's job — from the digest's rows, never from recall. The domain ships ONE scaffold and ONE build-manifest task, and since the 2026-11-25 restructure the manifest is not scheduled by ANY session: the ENGINE queues it at plan start (PHASE 1.5) from the stack table's *Build coordinates* rows filtered against the planned duty set (`plan_build_manifest`) — and the record carries the ADJUDICATION as a typed `build_coordinates[]` field, never the table's conditional prose: the gate that closes it joins the typed list, and the agent sees *what* to add and *why*, not a rule to re-litigate (2026-12-10: a record whose prose said "add only if a bearer duty is planned" while its scraped gate demanded the coordinate unconditionally parked a correct agent on an unsatisfiable duty), the ONE config unit and the ONE root admission gate belong to a dedicated **ROOT pass** (the reserved pseudo-context `Root & Infrastructure`, drafted before the bounded contexts, whose ids every context pins through the symbol table), and the old `missing_coordinates`/`config_paths` gap channels are DELETED — arithmetic and singletons are never billed to a session. In a board draft the session may also omit the engine-derivable half of every unit: stage-3 records are synthesized and stage-1 tables mirrored at claim (R4). Because a module's test compile pulls the whole module's classpath in every stack (Maven, Gradle, npm, pip alike), every stage-1/2 task must reach that manifest transitively through `dependsOn` - a purely structural machine gate (`_manifest_order_errors`), fired at lint AND at emit, with zero framework vocabulary in the check.
- `agent-database-architect` selects storage technologies and queues database tasks — records it emits AFTER writing the scripts, closed by the file-exists family rule (the record is the session's own delivery promise).
- `agent-security-architect` designs the access-control and data-protection posture per domain and writes `blackboard/complete/security-spec-<slug>.json` — requirements and capability tokens only, one authorization row per surface phase 1 declared; it queues nothing.
- `agent-performance-architect` sizes the load side per domain and writes `blackboard/complete/performance-spec-<slug>.json` — workload keyed verbatim to `surfaces[].name` (or a reasoned exemption), budgets carrying a `measurement` from the closed deterministic enum, worst-case invariants, duties; no product, library or key name may appear in it. Unconditional, like security.
- `agent-ai-architect` plans AI capability per domain — and runs ONLY on the engine-verified `ai_directive` quote. It writes `blackboard/complete/ai-spec-<slug>.json`: model roles with statefulness + memory technique, capabilities from the closed 14-token vocabulary keyed verbatim to surfaces/flows, deterministic measurements, the mandatory offline-port invariant, duties. The gate enforces what the artifact can prove (termination, scoping, durable triggers); the prompt-contract home is a SOURCE TYPE, never a template file. It queues nothing and names no framework, vendor or transport.

### How the TDD is implemented — the loop per unit

Every business obligation reaches the drain as a **triple of tasks pinned to one
contract**: a stage-1 TEST task, a stage-2 CODE task, and a stage-3 REFACTOR task, all
three describing the same unit and carrying the **identical `ast_hints` table**
(package, supertypes, collaborators pinned to their producing tasks, exact method
signatures). The loop then runs classic red → green → refactor, but each phase belongs
to a different agent and is verified by a different machine, so no single session ever
grades its own homework:

1. **RED (stage 1).** The tester writes ONE failing test at its task `path` — which is
   its own test file, never the production file (rule (w)) — asserting only against the
   pinned table, and runs it through `run-test-tool.py`, piping the verdict into the
   official writer. A red is only valid if the engine can RE-VERIFY it: the record must
   show the test ran and failed with a `compile_error` (missing symbol — the
   implementation genuinely does not exist yet) or an `assertion_failure`; a test that
   PASSES before implementation is rejected, and a missing record is re-derived
   deterministically at zero cost (the engine refuses to pay a session to re-observe a
   build result it can produce itself). Once the test is frozen, the AST dispatcher
   extracts the real context of the target file so the next phase implements against
   the tree as it is, not as remembered.
2. **GREEN (stage 2).** The coder never touches a source file: it emits a *payload* —
   pure method bodies plus creation metadata, one JSON per unit — and the **code
   weaver** splices it into the pinned surface, recording the result. A rejection by
   the weaver tool itself is a bounce back to the coder that consumes **no attempt**
   (a session spent on a tool rejection is pure waste). Verification is the wave gate:
   when the domain's payloads are woven, the engine runs the frozen tests ONCE per tree
   state — a shared build, verdicts memoized by source-tree fingerprint — and
   normalizes each outcome through the same tool that read the red phase.
3. **REFACTOR (stage 3).** The evaluator audits and cleans the implementation under the
   same recorded test: it may change bodies and structure, must keep the green verdict
   (re-run before and after), may not touch the test contract, and its diff is recorded
   for attribution to answer later.
4. **BOOT (stage 4) and the terminal suite gate.** Assembly proves the application
   actually starts over its real bean graph, and on a quiet board the engine re-runs
   the WHOLE delivered suite — a completion claim never survives on yesterday's
   verdicts.

The asymmetry that makes this anti-hallucination, not just test-first: **the judged
cannot edit the judge.** The coder cannot edit the test that gates it; the evaluator
cannot edit the test that anchors it; if the contract itself is wrong, the fix must
happen where it is still cheap — the emit gate refusing the plan, or a deterministic
reopening of the OWNING unit, never a silent edit of a frozen artifact.

### DDD + TDD as one hallucination defense

A language model hallucinates in three directions, and each has a mechanical answer
in this pipeline:

| Hallucination channel | Closed by |
| --- | --- |
| **Inventing the domain** (facts not in the description) | The DDD tier: discovery must trace every entity, bound and status literal to the seed VERBATIM or record the deviation as a named Assumption; open questions surface as operator decisions, never silent choices. |
| **Planning a contradiction** (artifacts that freeze against each other) | The emit gates, rules (a)–(z): every duty owned by a path, prose never fighting the table, request-encoding agreement, signalling returns describing both branches, consumer closure, the correction value axis, promised mechanisms scheduled as duties, test artifacts separate from production files, handler registrations the framework can actually execute — and the shared-literal class (rule (z)): a meter name, route or property path two contracts spell differently, a slice that cannot construct the guard it imports, or a unit planned onto a path no writer owns. A refused plan costs one rewrite; the same plan discovered mid-drain costs a whole run (2026-11-18 proved it: five frozen-contract deaths, three billed sessions each). |
| **Claiming success that did not happen** | The TDD tier: no agent report closes a unit. Each transition needs a machine witness — a revalidated red record, a weaver result, a wave verdict from the engine's own run, an evaluate diff with the test re-greened, a boot gate re-run by the engine, and the terminal suite verdict at every exit. Even the cost rollup is read from backend session events, not from what agents say they did. |

And when reality breaks a promise anyway, the loop repairs at the right seam:
verdicts are attributed to the producing unit, blame on foreign files follows the
runner's typed `blamed_files`/`stack_files` fields joined to the task registry (the
engine deleted every prose-scraping decision path on 2026-11-25 — see the
[verdict contract](#the-verdict-contract-o1o5)), a unit whose *peer* closed a type it
must stub is deferred while the closer is reopened, a cross-stage regression reopens
the contract's OWNER rather than charging the bystander whose test turned red — and
every such routing is pinned by a gauntlet case, so a fixed class stays fixed.

## Core mechanisms

### Plan-time contracts (`ast_hints`)

Every stage-1/stage-2 task may carry an `ast_hints` table — `package`, `implements`, `dependencies` (each collaborator pinned to the task that produces it), and `methods` (exact signature + return spelling), plus three optional **vocabulary keys**: `meters` `[{name, duty: owns|uses}]`, `routes` `[{method, path, duty: serves|uses}]`, and `config` `[{path, kind: value|list|map, fields?}]`. The board validates the table shape at emit time, and a **cross-task gate** rejects any plan that pins a collaborator whose own table does not spell the surface its consumers use. A tester writes assertions only against this table; a coder creates or edits exactly the pinned surface. Because the table is injected directly into the tester's and coder's messages, agents do not hunt the board for filenames.

### Rule (z): shared literals are tabled, not prose

Meter names, request paths and property paths are literals used by two or more contracts — the registering unit, the recording units, the frozen test pair. While they lived only in `intent` prose, one board carried BOTH spellings as frozen law (the facade registered `telemetry.validation.failed` while the plan and the consumer's test said `telemetry.samples.validation_failed`; a controller test posted `/ingress/packets` while the chain, the intent and the slice said `/telemetry/ingress`), and no payload can satisfy a contradicted pair — the coder between them died 3/3 while every per-unit gate stayed green. The fields make the vocabulary visible; the emit gate joins it:

- **z1** every meter name `owns`ed by exactly one unit; every `uses` matched VERBATIM (a near-miss spelling is refused NAMING the closest tabled one); tabled names must exist in the strategy's observability floor, and once the domain carries the fields, every floor meter must have an owner.
- **z2** every (method, path) `serves`d by exactly one inbound unit; `uses` cite it verbatim.
- **z3** a route-shaped literal or floor meter spelled in a staged unit's OWN text while its table omits it is refused — prose may never be a shared literal's only home.
- **z4** one unit, one table: the T1/T2 twins carry IDENTICAL `ast_hints` (against a delivered twin, shared keys must agree; either side may ADD vocabulary keys), so a frozen test and its implementation can never be written from two spellings.
- **z5** one property path, one shape: the binding record owns kind and element fields, the config writer cites them verbatim (relaxed-binding canonicalization makes `secretHash` and `secret-hash` one literal, as the runtime reads them); two kinds, differing fields, or a dotted child under a tabled list prefix are refused.
- **z6** a guard's world is visible to the surface it guards: a unit pinning a guard that cites its served route must also pin every project product the guard's table declares — a slice importing that chain builds it from the container, and an untabled bean is NoSuchBeanDefinition at every slice boot.
- **z7** budget-assertion closure (2026-11-25): every performance budget the spec tables with a deterministic `measurement` must be cited by at least one stage-1 test — the measurement text is quoted INTO the refusal. Enforcement without proof is a limit that regresses silently; the cold6 audit found two budgets proved nowhere, and the join now fires at lint (inside the drafting session's own budget) and at the batch.

Two sibling emit gates close the adjacent classes: the **writable channel** (a stage-1/2 `path` must be a language source or a configuration document — no agent authors template files, so a `prompts/system.st` unit is a duty without a channel and dies at zero sessions), and **planning-spec claims** (every performance/AI duty is discharged inside a stage-2 unit by spelling its `spec_ref` + `capability` verbatim, the (y)-family channel; unclaimed duties also stop a resumed board, with `--replan` as the remedy).

**This roadmap has shipped**: plan-content roots are now dead on arrival, refused at emit by stack-neutral plan-validity rules (full contracts live in `task-decomposition-dag`; every refusal class is pinned in the gauntlet): (a) every file duty an intent assigns must be owned by a task's `path`; (b) intents that externalize values imply a scheduled config unit; (c) pinned request-parameter types must agree with the body encoding the paired test mandates; (d) null-rejecting intents must table their initial-state `semantics`; (e) **prose must not fight the table** — an intent asserting an unconstructible shape (`private constructor` / `utility class`) while the table binds instance members, or calling a pinned producer's member in static form (`Type.member(`) while that table binds it as instance, are refused as impossible pairs (the 2026-11-12 drain froze its whole domain behind exactly this contradiction); (f) provider closure — every type a table constructor injects must have a named provider duty in the DAG; (g) composition-root visibility — the entry point must be the ancestor of every component package or declare its coverage as a scheduled duty; (h) config-surface completeness — every document the paired test pins, an enabled runtime reader's datasource keys in that reader's own document, and the stack's test-profile activation route; (i) stream egress — every published port names its consumer unit or declares the out-of-process boundary; (j) step-log claim coverage — every step log the execution strategy plans must be claimed VERBATIM by exactly one stage-2 unit, and the strategy's observability floor itself is unconditional (below); (k) consumer closure / source reachability — a unit whose table publishes a stream must be pinned by a CONSUMER (a wiring unit's own pin counts as production, not consumption) or declare its out-of-process boundary per unit (2026-11-16 F1: the reordering service was a registered island and the seed's core rule never ran); (l) shared literals have one owning unit — consumers pin the owner instead of re-spelling values; config readers whose URL forms differ need distinct keys; (m) signalling returns — a tabled `boolean`/`Mono<Boolean>` method without `semantics` naming both outcomes is refused (F2: the unowned false branch dropped samples while the API lied 202); (n) one registration mechanism per product — a type both factory-produced and self-registration-claimed is refused (F8); (o) a unit executing SQL/DML is refused when its paired test intent lacks the REAL-SUBSTRATE demand — the embedded substitute executing the actual migration DDL: a mocked database client verifies call shape, never schema fit (2026-11-16 second drain N1 — every production audit write died on `NULL not allowed for "AUDIT_ID"` while 186 tests stayed green); (p) an inbound adapter without one end-to-end request-path slice task is refused (the boot proves the graph resolves; only a driven request proves controller, store and schema agree); (q) at-least-once inbound over an append-only revision chain needs a named dedup identity on the receiving contracts or a strategy at-most-once segment (a network retry must not mint a domain revision); (r) a config unit enabling a migration runner must spell the PACKAGED (classpath:) location, never a CWD-relative `filesystem:` path into the project — portability is refused at EMIT only and never relitigated at the assembly gate against the config unit's own frozen test (the 2026-11-16 T4 livelock); (s) correction axis — a chain that dedups inbound over an append-only history that speaks of corrections must state the VALUE-AXIS decision beside the identity (payload inside, or excluded plus a named retry-vs-correction discriminator) and table both resend classes as test duties (PART III G2: a value-excluding identity silently reclassified every value-correction as a duplicate no-op while (q) stayed satisfied); (t) a strategy-promised mechanism ("... via \<mechanism\>") must appear UNNEGATED as some unit's install duty (dependency + enablement at wiring/boot) — the emit gate refuses the promise/duty disagreement using the strategy's own token, and the concrete mechanism shape belongs to the tech-stack skill (PART III G3); (u) no acknowledged outcome is unmetered — every step log the floor promises pairs with a metric or an explicit `uncounted_steps` reason, and every failure/drop outcome contracted in tabled `semantics` pairs with a counting meter or a declared `uncounted_failures` posture (PART III G4: audited-but-uncounted failures are how a losing pipeline reports a healthy dashboard); (v) config format follows the artifact kind — KEY/VALUE pairs tabled in a config unit are SEMANTIC PROPERTY PATHS, never a file layout; the runtime artifact is serialized in the native form of its file kind per the tech-stack skill (structured documents nest, flat key-value kinds spell dotted keys), and the assembly gate re-serializes a mismatched delivered document (shape moves; values and loader-based tests never do); (w) a stage-1 test task owns a test file — the tester writes its frozen test AT the task `path`, so a test task sharing an implementation task's path is refused at emit: one file cannot hold both the frozen test and the unit later woven over it, and a test class under the production root never sees the test-scoped dependencies (2026-11-17: every tester task of a 57-task plan was emitted on the production path; the import-closure guard stopped the drain at the first red close-out, zero agent sessions wasted beyond the plan itself); (x) a mapped inbound handler names the ONE registration mechanism its framework can execute — the stack's handler marker on its own class or a functional router owned by the wiring unit; forbidding the marker while the factory alone registers boots green and answers 404 (WebFlux maps only annotated classes — the 2026-11-17 e2e slice caught the impossible pair), refused at emit for the planned language; (y) **security duty claim coverage** — every duty in the domain's `security-spec-<slug>.json` must be claimed inside a unit of the domain's per-context drafts (the batch the engine emits): the unit's intent carries BOTH the duty's `spec_ref` token (`AZ-03`, `SI-01`, …) *and* its `capability` token (`tenant-scoped-query`, …), the chosen mechanism is named in the same sentence, and a token the spec never declares is refused too — an id without its capability is a citation, not a mapping. Either way the rule ships in no unit while every per-unit gate stays green (the same completeness hole (j) closed for step logs). Coverage alone is not placement, and a 2026-11-18 probe proved the difference: a plan whose every duty was claimed shipped an entry adapter with NO guard on its path — the claim lived in an island unit the adapter never pinned — and every gate stayed green. So (y) has three placement refusals: **(y1)** the claim sits on the stage-2 unit that enforces it (a token living only in a tester's or an evaluator's intent implements nothing); **(y2) reach** — the unit that IS a surface (its intent names the strategy's `surfaces[].name`) must pin the enforcing unit in `ast_hints.dependencies` and carry it in `dependsOn`, or the predicate belongs on the unit that performs the lookup, because the drain orders units only by `dependsOn` and testers assert only against pinned tables — an unwired guard is implemented after the frozen pair it would have changed; **(y3) assertion at the surface** — that adapter's own stage-1 test carries the row id and its cross-owner case, since a permission rule proven only on its predicate's unit test is a rule no request ever meets. A declared surface no inbound unit names is refused outright (ownership): the join cannot be dodged by silence. **(y1-row) coverage is not scheduling** (2026-11-26 audit: 3 of 8 authorization rows hid behind another duty's `covers` and reached NO unit): every `authorization_matrix` row must also be spoken at the unit that IS its surface entry — row id beside the covering duty's capability — and the digest join INHERITS the covered row's `test_duty`/`surface` onto the duty when its own row states none, so a cross-owner case cannot die in transit between the spec and the session. The spec's own language is gated before it ever reaches emit — `ddd.validate_security_spec` refuses realization vocabulary (a framework or library name, an annotation, a framework-suffixed class, a file name, a package path, a property-style path, a task id, a board folder) wherever it appears in the design content, because mapping a capability token onto a stack's real mechanisms is the architect's decision with the tech-stack skill, not the security step's; For Java that decision is not left to recall either: `tech-stack-architect/spring-security-architect` tables every declared capability token against its Spring Boot 3 mechanism, build coordinates, config keys and wiring order, and the table is machine-pinned against the token vocabulary and against Boot's own `spring-configuration-metadata.json`. The chain DSL and the `spring-security-test` configurers are NOT in that planning file: they live one tier down in `tech-stack/spring-security`, the coder/tester-tier skill the java framework skills point at (the two files must never share a skill `name` — same-id skills shadow each other in the loader). It also refuses a row that discharges no duty, an ownership-blind IDOR row, `restricted` data allowed on any egress surface, a `unit_kind` or capability token outside its closed set, and — the join back to phase 1 — a declared strategy surface with no authorization row, an invariant owned by a context the strategy never declared, a `principals[].source` that traces to no entry of the domain slice, and an empty classification table over a `persistence.data_model` that names persisted concepts. The claim gate skips a domain with no spec, a batch that stages no application task (the scaffold and database steps emit stage 0 only and cannot answer a decomposition duty), and a project whose decomposition has not landed yet. A board whose decomposition PREDATES its spec is the one shape the emit gate structurally cannot police — its units are already frozen — so the pipeline now reads the live board itself (`task_queue.security_claim_gaps`) and stops with `security claim gap(s)` plus the remedy `--replan <slug>` instead of printing a hint and draining on over an unenforced permission table; the same phase stops on a spec that leaves an `open_questions` entry, because an undecided posture is an unprotected surface and only phase 1 can answer it. The assembly gate carries the matching delivered-time probes: request-path evidence in the delivered test tree, no embedded substitute spelled in the BASE config document (literal or placeholder-default) UNLESS a delivered test asserts that exact value — a test-witnessed base default is a planned, disclosed posture, and the probe goes silent for it (2026-11-17: the assembler obeyed the unwitnessed rule, broke the config unit's frozen test, and the terminal suite gate reopened the owner to undo it — rule (r)'s livelock doctrine applied to VALUES), and structured config documents spelled in their kind's native serialization (rule (v)) — with one sanctioned ADDITIVE route for legacy trees (create the missing slice, never edit an existing test).

### Plan robustness primitives (R1–R6)

2026-11-25 stopped the "fix a skill → the next launch dies" loop by moving four
behaviors from law text into machine structure; 2026-11-26 finished the job
(R5's prose-hash coupling proved the loop had merely changed shape, R6 healed a
stage-0 destruction found only by auditing the emitted queue):

- **R1 — snapshot and auto-revert.** The plan phase snapshots its binding inputs
  (strategy, specs) before any session runs and re-validates them at every mutation
  boundary. A session's rule (t) text amendment — same schema shape, file still
  passes its own gate — is accepted; anything that restructures an input is rolled
  back to the phase-1 bytes and the run continues. A desperate repair can no longer
  poison the NEXT launch (a live death: an invented strategy key killed a cold run at
  its shape gate after a fully paid plan).
- **R2 — content-hash freshness.** A draft is kept only when the FACT hashes (strategy,
  specs) it was claimed under still match the inputs on disk (a `.draft-meta.json`
  sidecar stamps them). mtimes re-billed compliant drafts whenever a doc was resaved;
  a killed run's compliant drafts RESUME at zero sessions, and touch-churn re-bills
  nothing. (2026-11-26: the contract SKILL.md is NO LONGER a hashed input — prose is
  law, not fact; see R5.)
- **R3 — refusal routing.** Batch refusals carry `ERR [id]` pointers, ids carry blame,
  blame routes to the ONE owning draft file: each bucket gets its lines, its files,
  its own repair rounds (a no-op exhausts ITS bucket and lets the others keep their
  turns — never a whole-domain fatal). The 2026-11-25 cold runs measured the effect:
  routed repairs cost 56–176K where whole-domain repair storms used to spend 500K+ per
  round.
- **R5 — FACT/LAW/VERDICT resume machine.** The sidecar records the claim VERDICT and
  the LAW fingerprint — since 2026-12-09 a COMPUTED identity, not a hand-bumped version:
  `witness/law_fingerprint.py` SHA-256s the raw normalized bytes of every gate module,
  every `stack-profile.json` and every `vocab.json`. Carrier prose (SKILL.md text) is
  deliberately OUTSIDE the hash — a doc tune must never move the law. `fresh` skips the
  session, `unjudged` (no sidecar, a moved `LAW_VERSION`, or a pre-split sidecar)
  re-VALIDATES bytes for FREE at the claim gate, `rejected` escalates to ONE real
  re-draft (counted), and `exhausted` after `MAX_REDRAFTS=2` stops loudly — a refusal
  storm can no longer replay across launches, and a rejected draft can never launder as
  fresh. Skill-prose edits are physically incapable of re-billing a plan (two of them
  re-drafted eight sessions on 2026-11-26 before this split), while a REAL gate fix
  self-releases: the same fingerprint stamps every park and releases each park exactly
  once under the new law (pins LF3–LF7).
- **R6 — stage-0 self-heal by export marker.** The build manifest never overwrites a
  board record (collision-safe ids, never-write-over guard); a manifest-without-scaffold
  board is healed from the phase-1 agent's OWN draft file (`[heal] ... zero sessions`);
  and stage-0 identity is the EXPORT MARKER everywhere — the scaffold/manifest shape
  collision silently deleted the domain's only boot task on 2026-11-26, and the emitted
  queue looked healthy until a plan audit found it.
- **R4 — machine-enforced draft economy.** A board draft may omit what the engine can
  derive: stage-3 records are SYNTHESIZED at claim from the code side, stage-1 tables
  are MIRRORED from their stage-2 twins, and `uses_meters`/`uses_routes`/`uses_config`/
  `claims_steps` references expand into the tabled entries they pin. A session can no
  longer make a draft expensive — or inconsistent — by its writing style.

### The verdict contract (O1–O5)

The same day, the execute/drain side stopped being a semantic recovery layer. The
orchestrator used to reverse-engineer what agents meant from compiler prose, file
naming conventions and post-processor patches — so ANY skill edit that shifted tool
output phrasing or file layout silently inverted a defer/charge decision. The law now:
**every decision that can bill a token binds ONLY to typed verdict fields, registry
lookups, or filesystem facts.**

- **O1 — versioned verdict schema.** `run-test-tool.py` stamps every output with
  `verdict_version` and normalizes the toolchain grammar there (the tool owns syntax):
  `problem_kinds`, `member_demands`, `bean_demands`, `mock_impossible`,
  `package_symbol_demands`, `blamed_files`, `stack_files`, `unit_match`, failures'
  `class`. The engine's phrase tables (`SUPERTYPE_CONFLICT_PHRASES`,
  `CASCADE_PHRASES`, `is_cascade`, `error_locations` scanning, the `symbol:`/`location:`
  regexes) are DELETED, and every cache door (memo, wave, verify) refuses pre-schema
  verdicts — a stale cached verdict costs a rebuild, never a wrong decision. Build
  verification output (`verify_project`) is normalized through the TOOL's own parser,
  so deferral reads fields, not the reason string.
- **O2 — registry attribution.** Ownership answers "which task declares this path /
  exports this type" (queue+complete+error records joined by exact declared identity);
  the fuzzy `_norm_stem`/`_matches_class`/`_selector_of` guessers are gone and the
  selector→class join is the tool's typed `unit_match` — an ambiguous match falls to
  the unit's own scoped build (a compile, never a misattribution).
- **O3 — structure from the contract.** Supertype names ride the verdict's typed
  `supertypes`; port materialization is registry+filesystem, not source-grammar regex.
- **O4 — one canonicalization boundary.** `canonicalize_tree()` is the ONLY place the
  engine admits to touching the tree (wrapper chmods, import repair), every fingerprint
  is taken after it, cache writes are atomic (`os.replace`), and a killed build's
  poisoned output heals across stacks — Maven dumpstreams, Gradle test-results,
  truncated `.tsbuildinfo` — through the one `heal_interrupted_build` boundary.
- **O5 — shared-tree deferral is arithmetic.** While sibling payloads are unwoven the
  module-wide build poisons every verdict; the untangling survives but now reads the
  pending-export registry and typed fields, never CamelCase tokens scraped from prose.

Detection vocabulary that still lives engine-side (`_suite_command` shapes,
`BUILD_FILE_NAMES`, JDK inventories) is derivation/whitelist data, not blame — the
deferred R5 pass moves it to stack-skill data the same way.

### Red-phase checks and AST context extraction

Stage 1 is not just "write a test". The tester agent:

1. Loads the matching `tester-framework/<language-framework>/SKILL.md` (for example `java-junit5`).
2. Writes the test at the task `path`.
3. Runs only that test through `tester-framework/run-test-tool.py`, which parses the output and classifies it as `passed`, `compile_error`, `assertion_failure`, or `not_run`.
4. Persists the result with `read-write-file-ddd/writer-red-phase/write-red-phase.py` as `blackboard/red-phase/<id>.json`. The file must contain `{"executed": true}` for the engine to proceed.

When at least four stage-1 tasks of the same domain still have no test file on disk, the engine opens a **tester batch session**: one `agent-tester` run writes up to four units, sharing a budget (3 calls for the first unit plus 4 per additional one) whose session timeout scales with the batch. Each unit still runs its own red probe, and the batch message carries each unit's collaborator table so testers share the cold start a per-unit session pays twenty times over. If the batch writes no test, the tasks fall back to ordinary per-task sessions; a thin batch red (passed, unrun, malformed) never quarantines the siblings.

If a test file is on disk but its red record was lost (a session killed mid-unit), `dispatchers.derive_red_phase()` re-runs the scoped command through `run-test-tool.py` and persists the verdict through the official writer — zero sessions spent re-observing a build result the engine can produce itself. A genuinely wrong red still falls through to a real session, because the re-derived record passes the same validation gate.

After validating the red-phase record, the drain engine invokes the **AST dispatcher**:

```text
python3 .opencode/skills/ast-dispatcher/ast-dispatcher.py \
  --root <project_root> --task-id <id>
```

The dispatcher:

- Detects the language/framework from project files (`pom.xml`, `package.json`, `go.mod`, etc.).
- Selects the matching builder from `ast-dispatcher/builders/` (Java, Go, Python, TypeScript).
- Merges the task context from `blackboard/queue/<id>.json` (target class via `export`) and `blackboard/red-phase/<id>.json` (target method from missing symbols or assertion failures).
- Runs the configured AST executable and writes the result to `blackboard/ast-context/<id>.json`.

For Java/Spring Boot projects, the executable is the fat JAR located by `AST_TOOL_ROOT` and `AST_JAR_NAME` in `.env`. The bundled Java extractor is at `ast_tools/ast_extrator_java`; a fresh clone has no `target/` directory, so the dispatcher builds it with Maven on first use, within `TOOL_BUILD_TIMEOUT` seconds (default `900`). Point `.env` to the extractor you want to use.

A dispatcher failure is logged but does not block `agent-coder`; the context is treated as optional guidance.

### Green-phase code weaving

Stage 2 is not just "write the implementation": `agent-coder` never touches production code. It loads the skills from `coder-framework/` — the language's standard-best-practices base, then the framework overlay that wins on conflict — and records the pure method body and return type (`returns`) in `blackboard/coder-changes/<id>.json` (via `read-write-file-ddd/writer-coder-changes/write-coder-changes.py`, which sets `executed: true`). The engine then runs the weaver as part of the stage 2 verification gate, before the build/test command:

```text
python3 .opencode/skills/code-weaver-dispatcher/code-weaver-dispatcher.py \
  --root <repo_root> --project-root <project_root> --task-id <id>
```

The dispatcher:

- Loads builders from `code-weaver-dispatcher/builders/` at runtime (Java, Go, Python, TypeScript) and selects one by the payload `language`, falling back to project detection.
- Validates `blackboard/coder-changes/<id>.json` (required keys, `targetFile` stays inside the project root; a missing target file is allowed because the weaver creates it) and hands the payload file to the weaver executable.
- For Java/Spring Boot, the executable is the `ast_weaver_java` fat JAR located by `WEAVER_TOOL_ROOT` and `WEAVER_JAR_NAME` in `.env`; it replaces the target method body through JavaParser with lexical preservation, adding `imports` and leaving the rest of the file untouched.
- Create-if-missing: when the target class or overload does not exist yet (the usual red for new units), the JAR creates the file (package from the FQ `export` or the Maven path), the type, and the method using payload `returns` (`void` when blank), optional `kind` (`class|interface|enum|record`) and `members` (constructor/fields, abstract signatures, enum constants, record components). Member injection is idempotent (normalized-text dedupe), so deferred re-weaves never duplicate fields or ctors. Existing methods keep lexical-preserving edits; created nodes print with the default formatter.
- Writes the run record to `blackboard/weave-results/<id>.json` with `executed: true`.

Two safeguards keep repeated weaves clean:

- **Weave baseline**: before the first weave of a unit, the target file is snapshotted into `blackboard/weave-baseline/<id>/`. Before a *new* payload re-weaves the same file, the engine restores the pre-weave state, so retry payloads cannot merge onto the previous splice and accumulate duplicate constructors or vestigial methods. Cache hits (unchanged payload) never reach a re-weave.
- **Payload rejects don't burn attempts**: when the rejection comes from the weaver tool itself (the payload does not parse, no builder matched, unsupported grammar), the reason is prefixed and bounced back to the coder without counting a TDD attempt — the unit's code never ran, and a session on a tool rejection is pure waste. Genuine compile/assertion failures still consume attempts.

Coder batching mirrors the tester batching: when at least four stage-2 tasks of the same domain still have no payload, one `agent-coder` batch run produces up to four units (4 calls for the first plus 3 per additional), and if the batch writes no payload the tasks fall back to per-task sessions.

### Green-phase test gate

Immediately after weaving, the engine re-executes the tester's scoped test command through the shared `tester-framework/run-test-tool.py` — no agent involvement. The gate is not run per unit: a woven task defers its gate while sibling payloads of the domain are still pending, so **one wave of full builds decides the whole domain** against a complete source tree, instead of one build per unit where every failure belongs to a peer that never ran.

Before running, the engine's canonicalization boundary (`canonicalize_tree`, O4) deterministically adds missing same-project imports to test files (a tester can reference a production type in another package without importing it; an added import never changes behavior) — and because EVERY verdict fingerprint is taken after that boundary, the engine's own repair can never masquerade as an agent's tree change. The name scanners read a **comment- and string-stripped view** of each file — an identifier mentioned in prose is not an import demand (an earlier build inserted a classpath-colliding `A` into a production file because a comment said "A lone late sample"). FQN resolution uses an **external type index** built once per build manifest and cached at `blackboard/external-index.json`.

The command is read from the `command` key that `write-red-phase.py` records in `blackboard/red-phase/<id>.json`; legacy records without a command get it rebuilt from the stage-1 task path for the detected framework. The verdict — pass or fail — is memoized in `blackboard/gate-cache/<id>.json` keyed by a fingerprint of the coder payload and both source trees: while nothing changes, the cached verdict is reused and the suite is not re-run. Runner output is normalized per stack so wave failures arrive **named with messages** (e.g. Surefire console summary lines are rewritten to `Class.method:line » Kind message`); the engine reads only normalized fields and never parses a toolchain's text. Gate outcomes:

| Result | Engine behavior |
| --- | --- |
| `status: passed` | continue to the build gate, then mark the task complete (stage 3 `agent-evaluator` becomes ready) |
| `assertion_failure` / `compile_error` / `error` | retry the stage 2 coder with the compact failure log (up to `MAX_TDD_RETRIES` = 3 attempts, subject to the attempt ledger) |
| `not_run` (silent exit-0, or a `&&`/`$VAR` command refused by the argv-only guard) | treated as failure and retried: an unexecuted suite never passes the gate |
| still failing after 3 attempts | the task moves to `blackboard/error/` and its dependents are quarantined |
| no `command` recorded and none derivable from the stage-1 path | the gate is skipped with a warning; the build gate still applies |
| classification | patterns cover Maven/Surefire, Gradle, Jest/ts-jest, pytest, unittest, `go test`, and cargo; the tool ships its own suite in `run-test-tool-tests.py` |

**Runtime bean-graph attribution.** A Spring context boot can fail because of a bean another unit is supposed to provide. The runner normalizes such context-boot demands into structured `bean_demands`; the engine then:

- **defers** the booting unit while a pending peer owns the demanded bean (its payload stays woven — reverting it would open a hole in the shared test tree for the whole domain);
- applies the **materialized-bean rule**: once the demanded bean's *class* is on the tree, the failure is a registration gap someone can write in their own file (the plan's wiring unit) — the booting unit is charged instead of deferred, or nineteen innocent units deadlock on one boot failure;
- **charges** only own-bean or ownerless demands, capped and honestly recorded. Wave verdicts carry the attribution fields.

**WOVEN-CLEAN quarantine.** When a unit finally quarantines, the engine reverts only the payloads the evidence proves poisonous. An *adjudicated* `assertion_failure` — the module compiled and the suite completed with the payload woven — keeps that payload in the tree; blanket-reverting failed units was deleting a type ten peers import and freezing an entire domain.

**Rollback may not hole the delivered tree.** When a quarantine does revert its payload, the engine scans the domain's NON-test sources for references to the deleted artifact: consumers OWNED by a completed unit are reopened to their owner (their next gate defers at zero bill while the symbol's owner waits in `error/`, and the queue stops lying about being empty); consumers NOBODY owns (assembly-era files) are NAMED — a `[DANGLING-CONSUMERS: ...]` note in the pass log and appended to the quarantine record the operator reads. Without this, a quarantine rollback deleted a class a completed wiring file still imported, the delivered tree stopped compiling, and the board still reported 89/96 + boot green (seed-002 rerun, 2026-11-12 17:11).

Stage 3 reuses the same mechanism: `agent-evaluator` refactors against the test command recorded in `blackboard/red-phase/<T1-id>.json` (resolved through the task `dependsOn` chain), re-runs it through `run-test-tool.py` after every step, and persists an `evaluate-results` artifact via `writer-evaluate-results.py` — which refuses to write when the final test is not green. The hand-off back to the engine is deterministic: (1) `evaluate_result_problem` checks that `blackboard/evaluate-results/<id>.json` exists, is `executed`, and reports `final_test.status == "passed"`; (2) the stage-3 verify step runs the final **global** compile/check gate for the domain project (`verify_project`, skipped under `--verify none`); (3) only then is the task moved from `blackboard/queue/` to `blackboard/complete/`. Any step failing sends the task to `blackboard/error/` with the reason. After the green hand-off, the engine appends `engine_diff` to the artifact: a ground-truth unified diff of every production source the session actually changed (computed by `refactor_audit.py` from before/after snapshots, not from the agent's self-reported `changes[]`).

### Import-closure audit and fatal checks

The whole test source set compiles on every run, so a single imported production type without a producer task keeps an entire domain permanently red. Two deterministic checks stop the pipeline before it spends agent runs on an impossible repair:

- Before draining, the pipeline scans each domain's test imports and aborts with a `task closure` error when an import has no producing task. `python3 witness/closure.py` reports those gaps, and `python3 witness/closure.py --emit` queues the missing stage-2 producer tasks (with matching stage-3 evaluators) through the validated queue writer.
- At every drain, recorded red-phase results are scanned for packages imported by tests that no task produces and the scaffold classpath lacks. That is a build-file problem stage 2 is not allowed to edit, so the run aborts with a fatal reason instead of retrying. Stale records from before a build-file rewrite are ignored: fixing the scaffold is enough for the run to continue.

The "known JDK types" inventory is **derived from the installed JDK** (jrt-filesystem probe, cached, with a fallback vocabulary) instead of a hand-enumerated list — a closure gate must not kill a fresh run because some `java.lang` type was never written down.

### Application assembly (stage 4)

No scoped gate ever boots the application: unit tests construct collaborators with
`new` and mocks, so a class the framework container cannot supply (an unregistered
service, a port without an adapter, a driver without configuration) passes every
unit gate and still fails to start. The scaffold's own smoke test is the only
contract that proves the whole application wiring resolves, so the pipeline queues
**one stage-4 task per domain** (`assembly.py`) — and in watcher mode there is no
"last stage": the T4 record carries **every upstream unit of its domain as `dependsOn`
edges**, and it is minted only for a domain THIS board has planned (see below):
`agent-assembly` detects the stack, loads the matching skill from
`.opencode/skills/assembly-framework/<language>-<framework>/` (Spring Boot, NestJS,
FastAPI — each owns its failure-reading map, ordered fix menu, and editable roots),
runs the smoke command through `run-test-tool.py`, and closes wiring gaps in
production sources only — never tests, manifests, or unit contracts. The agent and
the queue carry no framework vocabulary; per-stack detection rules live in the small
detector registry in `assembly.py`. The engine re-checks the boot with its own
deterministic gate after every session, retrying the agent with the fresh log up to
`MAX_TDD_RETRIES`. There is no agent artifact to trust: the gate is the proof.

The gate is more than the smoke command — the assembly CONTRACT rows are skill data
since the M5 consolidation: each stack's `tech-stack/<skill>/stack-profile.json`
carries an `assembly` block (one row per framework: composition-root entry, schema
runner, source locations, request-path evidence, base config, package rule; an
inapplicable group is an explicit `null`), `stack_profile.assembly_rows()` flattens
them into `assembly.STACKS`, and no structural rule in the module branches on a stack
name. The rows make the gate refuse the *vacuous* green (2026-11-13 inspection,
PART II):

- **Hollow-boot guard**: the composition root must see the main sources (its package an ancestor-or-self of every main package, or an explicit scan-coverage declaration), AND every context-discovering test (`@SpringBootTest`/slice-style annotation) must sit package-under the entry point. The upwards package search that locates the configuration IGNORES scan directives, so the test half is deliberately NON-WAIVABLE: the only repair is moving the composition root to the shared ancestor (a marker-only "fix" once booted the smoke test green while two slice units stayed unweavable-red forever — live at 13:45).
- **The gate is stage 4's ONLY contract**: a session's recorded `path` is never a completion criterion, because the mandated composition-root repair legitimately MOVES that file (`_missing_artifact_problem` exempts stage 4).
- **Board-owned scheduling**: `ensure_tasks()` re-runs EVERY watch pass — on a fresh run the `projects/` folder only exists mid-drain (a launch-time-only scheduler silently ended whole drains having never booted the application, 13:33 live shape) — but it mints a T4 ONLY for a domain whose stage-1..3 records are ON THIS BOARD: **a tree on disk is not a plan** (2026-12-10 live: a phantom boot task minted from a previous run's leftovers billed three sessions against bytes this board never produced).
- **Terminal tree verdict**: every terminal exit (`[exhausted]`, stuck-fatal, blocked) re-runs the boot gate over the DELIVERED bytes and prints `[tree   ] <slug>: GREEN|RED`; a domain with no completed boot reports `RED - NEVER BOOTED` instead of silence. Cached earlier verdicts and stale `target/` output can no longer be reported as the final state.
- **Config-surface probes**: the delivered-time machine halves of plan rules (v) and the substitute discipline — a structured config document spelled as flat dotted keys is RE-SERIALIZED (shape moves, values never), and a base document carrying the embedded substitute is refused — UNLESS a delivered test asserts that exact base value: a test-witnessed default is a planned, disclosed posture, and ordering the assembler to rewrite it would command it to break a frozen contract (2026-11-17: exactly that happened live; the terminal suite gate caught the red, charged the OWNER, and the owner restored the value at zero billed sessions — the (r) livelock doctrine, now applied to VALUES and pinned X5d/X5e).

Once a wave converges, the assembly watcher runs the ONE bounded outcome gate
(`witness/wave_review.py`): the strategy still validates against itself, every spec
duty is discharged by a live-board unit, and — when the seed carries a
`## Acceptance` section — every backticked name appears in the plan's own
declarations. Routing is the anti-treadmill half: FIRST sighting triggers the
remedy the finding itself names (replan, riding the watchers' own predicates);
SECOND sighting quarantines to one `error/` record and goes silent forever. No
permanent inspector, no loop — either the swarm closed the gap or a human reads
one file.

The text writer that weaves config artifacts (`code-weaver-dispatcher/builders/_text_write_exec.py`) validates with `safe_load_all`: multi-document YAML — a base document plus each profile document separated by `---` — is a legal, Spring-consumable surface, and a plan that mandates it must stay weavable (a single-document `safe_load` check once made a correct config unit impossible: three burned attempts before the tool, not the plan, was fixed).

The tester agent keeps deciding *which* test command proves the unit red (it needs domain judgment); the engine owns *re-running* it for green (pure mechanics). Both use the same generic script, so the red and green executions are identical commands parsed by identical regexes.

### Session cost budgets and compression

Every assistant turn re-sends the whole transcript, so a session's cost is driven by its number of tool calls. Every prompt therefore states an explicit budget (discovery and mapping 10 calls, container 14 — recalibrated 2026-12-04 when the generator catalog retired Boot 3.x and every compliant scaffold grew the repin/relocate steps — tester 8, coder 6, evaluator and assembly 12, `agent-strategy-architect` 16 and `agent-planner-architect` 22 per bounded-context session — strategy and database re-sized on 2026-12-10 after seed-003 cold runs died at 29 calls against the old 14, both re-measured against live sessions, after the brief collapsed every input into ONE pre-concatenated file (strategy slice + digest slice + symbol table + quickref + the resolved stack skills, read fully once) and capped the lint loop at THREE runs; the planner's mapping tables are still loaded only when its digest slice lists `unmapped_duties` — the matched rows ride the slice itself — and bounded-context sessions now run as a capped concurrent wave (`settings.PLAN_PARALLEL`), because a session's wall clock is dominated by the model DECODING its 40–85KB draft, not by its tool calls), database 16 (the profile gives exact paths; the number covers the lint-fix-emit loop, not a folder hunt), security 8, performance 8, AI 8; a coder batch shares a budget that scales with its unit count, 4 + 3 per extra unit, and a tester batch 3 + 4 per extra unit), and on the Copilot backend a session streaming past twice its budget (plus a slack of 4 calls) is killed mid-run rather than left to burn tokens — the kill line is deliberately ABOVE the budget, because a kill that lands on the call writing the artifact produced round 4's partial-file refusals. Budgets cap one session; the *number* of sessions a unit may bill is capped by the attempt ledger (see [Scheduling and failure handling](#scheduling-and-failure-handling)) and by lifetime weave-reject bounce caps.

Because prompt size multiplies across every turn of every session, every profile and skill is written telegraphically and delegated by tier (planning facts in architect tables, bodies and test DSL in the coder/tester tier), and the docs whose size is a live risk carry **gauntlet-pinned caps** — the ones raised this cycle (architect mapping tables, AI rulebook) were raised only by new grounded rows or gate-enforced vocabulary, each with the growth recorded in the check's own name. Compression regressions — a doc teaching an invented payload key, or an approximate enum where the writer demands the canonical one — are pinned mechanically by the gauntlet's K-section (doc-vs-schema checks), and every writer rejection prints an `--emit-template` hint showing the true contract.

`python3 witness/session_audit.py` reads the local Copilot session records and reports, per agent, the turns, tool calls, and tokens, flagging calls that left the agent's own inputs (skill folder listings, witness or AST-tool source reads, other tasks' records, board-folder listings such as `ls blackboard/coder-changes`, `git`); use `--since-hours`, `--budget-report`, or `--json` to slice the view.

`--burn-report` answers the *why*: it attributes every tool call in a session to `size × the turns that re-sent it` (a 5k-token skill loaded on turn 1 of a 12-turn session costs ~60k; the same skill on turn 10 costs 10k), and prints input/output/cache-read totals plus the worst single-turn output. `python3 witness/session_audit.py --burn-report --role planner --since-hours 96` (roles `strategy` and `planner` after the 2026-11-20 split; `architect` still matches historic monolith sessions) is the check to run after any prompt, skill or emission-shape change — output tokens are the expensive class, and the plan phase is where they are spent.

### Board status and observability

`python3 witness/status.py` is a read-only, restart-surviving view of the board:

- queue / complete / quarantine counters, queue by stage, and the most recent completions;
- for every quarantined unit, its attempt-ledger state (budget left, grants used, whether its last failure has been shown to a coder) and quarantine reason — the exact questions the drain answers when relaunched, so the operator sees *why* the board is where it is without reading a log;
- whether stage watchers or any watcher processes are currently running (each watcher's own `--status` reports its resolved backend, profile file, live locks, parked keys and current wake list); parks, locks and ledger rows come from `witness/board_view.py` — the same ONE read view `doctor.py` renders, so the two observers cannot print different truths about one board;
- a **token rollup** read from the backend's own session-state events: sessions, input and output tokens since launch, cost per completed unit, and a watchdog line for the largest single session (a runaway is visible continuously instead of by post-mortem).

Every session log carries a `[live]` heartbeat — turn opens/closes and each counted tool call with elapsed time — so a healthy multi-minute drafting turn is never again mistaken for a stall (2026-11-25 supervision fix), and drain logs carry timestamps and per-pass heartbeats for the same reason.

## Gauntlet: engine and swarm regression suites

`gauntlet/` is the pre-flight for the pipeline itself: seconds of compute instead of hours of a live 80-unit drain discovering the same bug at agent-session prices.

```bash
python3 gauntlet/run_gauntlet.py            # carriers, swarm, and the pytest layer modules
python3 gauntlet/run_gauntlet.py --weaver   # + the Java weaver JUnit (needs Maven)
python3 gauntlet/run_gauntlet.py --shuffle  # + module-order independence proof
```

| File | Tests | Allowed vocabulary |
|---|---|---|
| `gauntlet/test_skill_scripts/` | writer payload schema; run-test-tool normalization; multi-document YAML write gate; the sanctioned scaffold tooling (`repin-parent` surefire guardrail), the skill-law content pins (tester substitute-credentials/aggregate-decode laws, packaged migration directory, composition-root placement check, WebFlux handler-marker law) and the security pins (reference schema keys equal to `ddd.SECURITY_SPEC_KEYS`, no engine mechanics or restated schema inside the rulebook, IDOR / duty-closure / token-form laws, profile-body equality, one-skill allow-list and one-file write scope) and the architect-consumption pins (the split's phase isolation: the strategy profile carries no decomposition law and the planner profile no strategy law; digest ingestion; rule (y); the 26-letter restatement ban — the refusal classes live in the skill and the ERR-pointer linter, not in the resident profiles), and the Spring mechanism table (every capability token mapped, unrealizable tokens marked as NO mechanism, EVERY framework-backed row naming the identifier the intent must spell - a bare paraphrase fails the case - Boot property keys verified against the configuration metadata on disk, grant present in the architect profile, and the TIER SPLIT enforced: no execution DSL in the planning file, the idioms present in the coder/tester-tier `tech-stack/spring-security` the framework skills point at, and the skill-name-collision law), and the (z)-family carrier pins (SE/PF: vocabulary PARITY across engine, skill, schema, architect table and profile — one hand-maintained list in five places is the R1 disease wearing a vocabulary hat; every cited Boot property key and framework class verified against the configuration metadata and the jars ON DISK, absent jars skip rather than pass; the writer-scope, cap and tier-split laws of the performance and AI tables; the memory-tier and delivery bodies pinned at both tiers; the writable-channel and stub-precedence laws; since ADR-002 the one-law-one-home pins: every closed-set/teaching phrase must live in skill+profile+watcher-header exactly where its gate enforces it (PF14/Q20b), no reading carrier may instruct the silent --validate-only command (PF15/Q17), and the briefs are pinned from the profiles that ARE the system prompts) | **compiler output text lives only here** — this tool owns syntax (183 cases) |
| `gauntlet/test_ledger_and_waves/` | the ATTEMPT boundary: wave gate sharing (decisive verdicts cost one build per state), the attempt ledger with granted informed attempts and zero-session closeouts, auto-grant selection with its storm guards | structured fields only — no compiler strings |
| `gauntlet/test_tdd_attribution/` | the DRAIN boundary: attribution on structured fields (own-type demands, nested-vs-top-level, hole subtraction), charge precedence (the frozen test's own implementer answers first), tester batch + collaborator truth in the message, import repair reading CODE not prose, quarantine rollback that must not hole MAIN sources, the hollow-boot composition-root guard, the assembly schedule (incl. request-path evidence, base-document substitution discipline WITH the test-witnessed exemption, config native-format re-serialization), the double-defect path guards + zombie records, the step-log claim coverage, the terminal-suite gate + reopen attribution, and the SESSION-ROBUSTNESS laws (the orchestrator-era guarantees re-proven behaviorally) — no-bill-after-a-no-op-repair and the BEHAVIORAL two-level SIGTERM adoption probe (the old source greps of agent_runners/plan_flow retired against their observable proofs); since 2026-12-09 also the DRAIN-WATCHER bodies (DW1–DW6: stage-ready claim, one task through the engine, park at quarantine, ledger continuity) and the assembly CONTRACT ROWS as skill data (AS1–AS4), plus DOC1 — this README's pins block must cite only checks that exist | structured fields only — no compiler strings |
| `gauntlet/test_plan_gates/` | the PLANNING boundary: plan-validity refusals (reserved package segments, phase-order claim skip, consumer closure of published streams, signal-returns-need-semantics, registration XOR, real-substrate adapter pairing, request-path integration slice, ingress idempotency duty, correction value axis, promised-mechanism duty, floor pairing, stage-1 test-artifact path separation, handler-marker registration impossibility), the security spec gate (language-separation leak scan, deny-by-default, IDOR, disclosure, duty closure, token and unit_kind enumerations), scaffold identity by export marker, security duty-claim coverage (id + capability pair) with its three phase-order skips, the phase-1 surface table and the spec↔strategy join, the (y1)/(y2)/(y3) placement refusals, the risk register, the always-secure default with its one verbatim-quote waiver, `--replan` archiving, the rule-(z) joins with their near-miss and false-positive guards (incl. the self-tests proving a check can fail), the performance-spec and AI-spec gates (deterministic measurement enums, the wall-clock refusal, verbatim surface keying, closed vocabularies, topology termination / approval-ceremony / memory-tier / semantic-scoping laws, the transport-free law, the spec_ref discharge rule), the planning-duty claim channel with its replan-domain remedy, and the phase-2 duty digest join; since 2026-12-09 also the wave-BRIEF composition laws (PLW: the planner/repair messages the flow actually renders must carry runnable commands — one interpreter token, the BOARD_CLI single home), the file-artifact join both ways (G17b: owned-in-authored-case accepted / unowned refused), the derived-graph cycle check and the prose-meter claim join (K5/K6), the STACK-PROFILE tier itself (K1–K3, K7–K9: same bytes refuse under a profiled stack and stay SILENT under an unprofiled one — proven by deleting profile KEYS, not code; K4 the static no-stack-words sweep with its one declared expiring exemption; K8 profile registration validation; K11–K12 verdict recording: refusals reach the echo and the park whatever shape they were written in), and `--retask` archival (Z16) | structured fields only — no compiler strings |
| `gauntlet/test_agent_contracts/` | the REGISTRY layer (2026-12-03 redesign): settings' own profile-header preflight; every profile's stated budget == `settings.call_budget` (one number, stated and enforced — the container's stale 14-vs-10 is exactly what this caught); every `.opencode` write grant == the registered ROLE_WRITES contract (an UNREGISTERED agent is red by design); both-tree mirror byte-identity; rendered prompts (zero unresolved `{placeholders}`, no identity prose, the security slip carries no emitter verb); the **SpecContract suite** parameterized over `witness/spec_contracts.py` (absent/sections-by-name/closed vocabulary/realization leak/duty closure refusals, the open-question stop with wake/gate agreement, facts over the full join, `--replan` archival — a fourth spec agent registers a contract + fixture and needs ZERO new test logic); and the driver stdout contract (refusals name the watcher, open questions are FATAL, waivers print — the behavioral successors of the retired `_phases_src` greps); and the **no-implicit-contract** law `K14`: every key `ddd.STRATEGY_CONTRACT_KEYS` refuses on is named in that artifact's PRODUCER profile, in both mirrors — with ownership DERIVED from the profiles (`producer_for` distinguishes an amendment grant from authorship, an unowned path routes to nobody, and every route is a watcher script that exists); since 2026-12-09 the SINGLE-LAUNCHER suite (LA1–LA4: the watcher and the drain waves arrive at the same argv, the same budget, the model read back from what WILL run) and the DERIVATION pins (D10–D14: `render_carriers --check` exits 0, `ddd/_vocab.py` holds zero hardcoded vocabulary literals, and deleting one token from `vocab.json` provably reddens schema + profile + carrier checks together; AG1–AG5: `render_agents --check` — the github mirror, the budget lines and the stack-skill allow-list are GENERATED, and drift is a suite failure) | registry data + rendered output — never source text |
| `gauntlet/test_swarm_watchers/` | the ADR-002 control layer: wake predicates of all NINE plan watchers against a HERMETIC fixture copy of a lawful plan board (silence when met, firing when not, slug fan-out, the directive flip, and upstream-readiness = EXISTENCE+validity so no downstream wakes before strategy exists); O_EXCL claim races across live threads; the heartbeat liveness rule of the claim (live pid + fresh beat ⇒ never stolen, silent holder ⇒ TTL takeover via the serialization marker); attempt ceiling → park → fact-move → heal/unpark, INCLUDING the await clause (a park records the blocking verdicts and stays shut while one still stands even when other bytes move — strictly stricter, never looser) and the LAW-fingerprint release (a moved fingerprint unparks exactly ONCE per park, an unchanged one releases nothing); the ONE-obligation law (OB: `wake(k)` and `gate(k)` are the same `plan_obligations.obligation` call, and the Reason text is the refusal text and the park note); the ONE board root (BR: every path resolves through `board_paths` at call time, `set_board` moves the env var a child inherits); the board seam itself (`_lib` paths resolve at access time, `set_board`/`snapshot_board`/`restore_board` are the only redirect, and no patch may leave a shadow attribute behind); a self-check that the suite's own working set is closed (board, scratch channel and generated-project root all inside its temp dir, so no wake assertion can be answered by another module's tree); intake-free idempotence (content-addressed dedup); janitor-style dead-claim release; the writer CLI verbs (lint/emit/unpark/retry/tree-report/migrate-typed); and the CARRIER LAWS: watcher-file==agent-id 1:1, per-file backend declaration + both-tree resolution with missing-profile refusal, the data-slip rule (headers carry zero identity/law/scope/budget prose), one-law-one-home (the law phrases live in exactly one of skill/profile), and the self-tests proving every refusal assertion can fail | filesystem + subprocess mechanics + rendered contracts only |
| `gauntlet/test_board_carriers.py` | the BOARD↔CARRIER seam (2026-12-10): with `SWARM_BOARD_DIR` pointing OUTSIDE the repo and a cwd that has no `blackboard/` folder, every path the carriers teach (`blackboard/...` literals in profiles and writer defaults) resolves onto THE BOARD — `writer_file` taught literals, and the `--root` writers, land their records where the gates read them; the round that parked the mapping role for honoring its own profile proved the class, and BC1/BC2 are its mutation-proof pin | subprocesses against the real scripts — no imports of the law tree needed |
| `ast_weaver_tools/.../JavaASTWeaver*Test.java` | weaver grammar (generics, supertypes, static reconcile, idempotency) | Java — it *is* the Java tool |

Two rules keep the swarm honest. **No merge without a case:** a fix that ships
without a fixture here is how next week's incident is born — and since 2026-11-19 the
pins audit the fixers too: three same-day defects in NEW code (a law block before its
binding, a needle broken by a line wrap, an assertion disagreeing with its own
refusal) died at this suite rather than at a drain. And since 2026-12-09 the pins prove
themselves MUTABLE: every new law lands with a mutation run — the fix is temporarily
reverted (or a profile KEY deleted, or the profile file moved away) and only the pin(s)
measuring THAT rule may go red; a check that cannot fail is not a check. The same day
retired the last family of engine-side stack vocabulary into tech-stack skill profiles
(`stack-profile.json` files, read via `witness/stack_profile.py`), which is why K4 can
afford to BAN such words in law modules outright: the data home now exists. **The live board is sacred:**
`run_gauntlet.py` hashes `blackboard/` before and after every suite and FAILS the run
if a test mutates it (2026-12-02, after one supervised session found the plan facts
gone mid-suite); suites needing plan artifacts read the snapshots in
`gauntlet/fixtures/`, never the working board.

That guard earned its keep the day it fired. Board paths used to be computed once at
import and suites redirected them by ASSIGNING module attributes — which worked while
the attributes were the source of truth, and did nothing at all once they were not. The
result was a gauntlet park for a real role and key sitting in the LIVE board, where the
next watcher would have read it and stayed silent: a test artifact silencing production,
invisible in an isolated run. The seams are now explicit and symmetric (`set_board` writes
the one variable a child process inherits, `snapshot_board`/`restore_board` pair it, and a
pin asserts no redirect may leave a shadow attribute or reach outside its own temp dir),
and the same lesson fixed a second leak of the identical shape: a project-root patch that
survived its world's teardown, so one module's delivery gate was answered by another
module's fixture files.

The engine suites carry the stack-agnosticism law with teeth: witness modules bind
every decision ONLY to typed verdict fields, registry lookups and filesystem facts
(prose survives for display), which SP16 pins as a dead-vocabulary ban plus behavior
doors (a pre-schema memo is refused; an ambiguous typed selector falls to the scoped
build); `witness/stacks.py` is the ONE stack-toolchain registry — markers, wrappers,
verify commands, scoped-test shapes — and no engine module may read a build marker or
command shape itself (five private copies had drifted behind every incident before the
2026-11-26 consolidation, which also removed one ecosystem's FILE NAMING from the
generic migration gate; consumer decisions were golden-verified byte-identical).
Every incident class from the live runs has a pinned case: silent payload-key drops
(W), javac line shapes (G), receiver-vs-enclosing attribution (A/B), scheduling-hole
aborts (A5-A6), rebuild storms (C), blind granted attempts and grant livelock (D/E),
doc-vs-schema regressions (K, incl. multi-document YAML), red-recovery pins (H),
import-repair pins (R), full-tree attribution and sibling-wave gates (A19-A26),
contract-regression reopen (A25-A26), prose-vs-table plan refusals (G21-G24), rollback
dangling-consumer surfacing and reopen (A27-A28), hollow-boot and slice-discovery
structural gates (S1-S5), late assembly scheduling and NEVER-BOOTED terminal verdicts
(T1-T5), gate-only stage 4, zombie-id supersede and ledger continuity (U1-U4), the
unconditional observability floor and step-log claim coverage (V1-V8), the security
spec laws, duty-claim coverage and the id+capability mapping pair (S1-S25), the
surface table, the spec↔strategy join and the placement laws (Z1-Z17), and the
re-plan remedy (`replan_domain`, with the doc pins Q1-Q20 including the architect's
consumption of the spec). Shared-literal drift and its writable-channel cousin
(SF1–SF20), the planning-spec gates and claim law (PG1–PG19), the closed-token
vocabularies enforced at the SPEC tier for both performance and security
(PG5b/PG5c, S1v/S1w — a coinage has no mapping row), the config-coverage wire that
must never mutate one half of a pair (SF17), and the tier/parity/grounding locks
across every carrier (SE1–SE11, PF1–PF15) are pinned the same way.

## Gauntlet pins (active)

<!-- pins:begin -->
- M2/M3 control plane: LF3-LF7 (law fingerprints), OB1-OB6 (one obligation), BR1-BR4 (one board root), LA1-LA4 (one launcher).
- M4 typed fields and generated mirrors: AG1-AG5 (`tools/render_agents.py`), TY1-TY13, QR1 (QUICKREF reachability).
- M5 assembly rows and drain watchers: AS1-AS4, DW1-DW6, DOC1 (this block).
- Run identity (2026-12-10): BC1-BC2 (carrier tools land on the env board; `gauntlet/test_board_carriers.py`).
<!-- pins:end -->

`settings.STRICT_TYPED_FIELDS` and `settings.STRICT_STACK_RESOLUTION` are **True**: typed fields
(`ast_hints.files|test_rows|security|installs`, `pairs`, `kind: integration`, strategy
`ingress` / `observability.correlation.mechanism`) are the only claim the gates read, and a language
that resolves to no `tech-stack` profile refuses the strategy. Upgrade an old draft with
`python3 watchers/board.py migrate-typed <slug> --apply`.

## Repository layout

Agent profiles: `.opencode/agents/*.md` is the only authored copy. `.github/agents/*.agent.md`
is generated from it (`python3 tools/render_agents.py --write`; `--check` fails on drift),
which also renders every `Budget <=N<!-- budget -->` from `settings.AGENT_CALL_BUDGETS` and the
stack skills between `# stack-skills:begin/end` from the installed `tech-stack/*/stack-profile.json`.

```text
.
├── watchers/                      # THE CONTROL LAYER (ADR-002): one independent process per agent,
│   │                              #   file named exactly after the agent id it launches
│   ├── _lib/                      #   pure mechanics ONLY, one namespace (watchers/_lib) split by concern:
│   │   │                          #   _board.py = the ONE env-backed board seam + paths (resolve at call
│   │   │                          #   time, never at import); _locks.py = the claim, delegating liveness
│   │   │                          #   to witness/locks.py (pid + heartbeat + TTL + takeover marker);
│   │   │                          #   _park.py = attempts' landing + the await-clause + law_fp release rule;
│   │   │                          #   _records.py = flock ledger + atomic attempt files; _facts.py = digests;
│   │   │                          #   _backend.py = the github|opencode indication; _agent.py = the base loop
│   ├── board.py                   #   the ONE CLI: --lint / --emit for carriers; unpark / retry /
│   │                              #   tree-report / migrate-typed / release-dead / retire-foreign
│   │                              #   as operator verbs (still no driving flags)
│   ├── doctor.py                  #   read-only X-RAY of the swarm: drives each watcher's OWN wake/gate/
│   │                              #     status at zero cost (it cannot disagree with a live watcher)
│   ├── domain-boundary-discovery-specialist.py   # wakes: seed present, board's domain/ not lawful
│   ├── domain-context-mapping-specialist.py      # wakes: a lawful slice without a lawful map
│   ├── agent-strategy-architect.py               # wakes: maps lawful, strategy missing/unlawful or scaffold absent
│   ├── agent-database-architect.py               # wakes: strategy has persistence drivers, no stage-0 storage tasks
│   ├── agent-security-architect.py               # wakes: strategy lawful, not waived, spec missing/unlawful
│   ├── agent-performance-architect.py            # same shape; the load floor never waives
│   ├── agent-ai-architect.py                      # wakes: the slice's ai_directive is required, spec absent
│   ├── agent-container.py                         # wakes: a stage-0 scaffold record whose build marker
│   │                                              #     is not on disk; refuses to claim when the
│   │                                              #     generator image is unreachable (no billed loss)
│   ├── agent-planner-architect.py                 # wakes: strategy + every registered SpecContract
│   │                                              #     lawful, scaffold minted, storage delivered, no
│   │                                              #     stage 1..3 task; delegates the per-context wave
│   │                                              #     to plan_wave (never a second claim/emit copy);
│   │                                              #     carries the operator rungs --replan/--retask
│   ├── agent-tester.py / agent-coder.py           # stage 1 / 2: the stage-ready queue record; one task
│   ├── agent-evaluator.py / agent-assembly.py     #   through tdd_engine (stage 3 / 4; assembly queues its
│   │                                              #   own T4 task and runs the wave-convergence gate)
│   └── _stage_agent.py                            # their shared body (gated by settings.DRAIN_MODE)
├── witness/                       # THE LAW + plumbing the watchers call (formerly orchestrators/)
│   ├── board_paths.py             # THE ONE board-root resolver: SWARM_BOARD_DIR read at ACCESS time;
│   │                              #   set_board writes that same env var so child sessions inherit
│   │                              #   the redirect (M3 — no private override can outrank the env)
│   ├── board_view.py              # THE ONE read-only view of the swarm plane (parks, locks,
│   │                              #   attempts, ledger) — status.py and doctor.py cannot disagree
│   ├── law_fingerprint.py         # THE law's identity: SHA-256 over the gate modules, the stack
│   │                              #   profiles and the vocab.json files (prose deliberately OUT);
│   │                              #   parks and draft sidecars stamp it, so a gate fix releases
│   │                              #   its parks and re-adjudicates kept drafts — a doc tune does neither
│   ├── locks.py                   # THE claim body: O_EXCL + pid + 30s heartbeat + TTL + takeover
│   │                              #   marker, one liveness rule for watchers, planner wave and drain
│   ├── plan_obligations.py        # THE one predicate: obligation(role, key) -> None | Reason —
│   │                              #   wake() and gate() are the same call, the refusal text is the
│   │                              #   reason text; spec roles delegate to the spec_contracts registry
│   ├── vocab_loader.py            # THE reader of architect-practices/<x>-strategy/references/
│   │                              #   vocab.json — the single source of every closed vocabulary;
│   │                              #   fails loudly on a missing file/key (no silent fallback)
│   ├── spec_contracts.py          # THE SPEC REGISTRY: one entry per architect (its path, validator, open
│   │                              #   questions and owning watcher), so gates, briefs, gap routing and the
│   │                              #   suite iterate a list instead of knowing roles
│   ├── artifact_schemas.py        # The four handoff contracts (plan record, emit payload,
│   │                              #   spec, ledger state) AS DATA, derived from the gates'
│   │                              #   own constants — + schema_check.py, a dependency-free
│   │                              #   validator for the JSON-Schema subset they use
│   ├── wave_review.py             # ONE bounded outcome gate per converged wave (remedy-route
│   │                              #   once, quarantine once, silence forever)
│   ├── drain_report.py            # operator reports (terminal tree, stuck, waiver/risk disclosure)
│   ├── family_paths.py            # sys.path bootstrap for the family folders below
│   ├── settings.py                # stages, schema, timeouts, call budgets, the STRICT flags
│   ├── workspace.py               # Seed and project-root resolution
│   ├── prompts.py                 # planner + drain briefs, batch messages, the shared discipline
│   │                              #   tail (plan-role briefs now live in their profiles/watchers)
│   ├── ddd/                       # Discovery, context-map, strategy, security/performance/AI spec
│   │                              #   gates and the directives (package split 2026-12-04, facade `import ddd`)
│   ├── spec_contracts.py          # THE SPEC REGISTRY: one entry per architect (its path, validator, open
│   │                              #   questions and owning watcher), so gates, briefs, gap routing and the
│   │                              #   suite iterate a list instead of knowing roles
│   ├── agent_profiles.py          # ONE reader of what a profile DECLARES, as data: tool grants, which role
│   │                              #   PRODUCES an artifact (grants + its own output sentence), mirror identity
│   ├── assembly.py                # Stage 4: scaffold smoke-test detection, task emit, boot gate
│   ├── closure.py                 # Test-import closure audit; emits missing producer tasks
│   ├── refactor_audit.py          # Engine-computed diffs of what stage-3 sessions changed
│   ├── session_audit.py           # Per-session tool-call/token audit; role attribution from the
│   │                              #   recorded agentDisplayName (falls back to historic message markers)
│   ├── status.py                  # Read-only board status, ledger states, token rollup
│   ├── verification.py            # Framework build/check gates + Docker access gate
│   ├── stacks.py                  # ONE stack-toolchain registry (markers, commands, wrappers)
│   ├── stack_profile.py           # ONE reader of tech-stack/<skill>/stack-profile.json — the plan-law
│   │                              #   VOCABULARY as skill DATA (runner naming, packaged form, handler
│   │                              #   markers, config tails, stream/signal shapes, reserved words);
│   │                              #   declared-absent ⇒ the law is SILENT, never defaulted; profiles_problems()
│   │                              #   guards required keys and language claims at registration
│   ├── dispatchers.py             # Red-phase/AST/weaver dispatch, weave baseline, red recovery
│   ├── test_gate/                 # Green gate: import repair, external index, wave verdicts,
│   │                              #   bean_demands attribution, memoized verdicts, WOVEN-CLEAN
│   │                              #   (package split, facade `import test_gate`)
│   ├── attempt_ledger.py          # Cross-pass TDD attempt memory: billed-session grants
│   ├── agent_runners.py           # Subprocess plumbing and log tails
│   ├── tdd_engine/                # execute_with_tdd, drain_queue, batching, deferrals
│   │                              #   (package split, facade `import tdd_engine`)
│   ├── telemetry.py               # Optional OpenTelemetry integration
│   ├── task_contract/             # tasks family (root: tasks.py - record contract)
│   │   ├── tasks.py               #   validate() + stable re-export surface
│   │   ├── task_identity.py       #   record schema/shape: ids, exports, ast_hints, stage-0 families
│   │   ├── task_signals.py        #   prose-vs-table signals from unit intent
│   │   ├── typed_fields.py        #   M4 dual-read: gates ask the TYPED field first, the prose
│   │   │                          #   regex only when absent (and print [legacy-prose]); the
│   │   │                          #   structured Refusal (pointer, message) that stays a str
│   │   └── task_rules.py          #   mechanized plan rules + batch consistency join
│   ├── task_creation/             # task_queue family (root: task_queue.py - queue ENTRY)
│   │   ├── task_queue.py          #   claim/lint/emit/routing top layer + re-exports
│   │   ├── plan_wave.py           #   the planner's per-context concurrent draft wave
│   │   ├── plan_drafts.py         #   FACT/LAW/VERDICT state machine, sidecars, snapshots
│   │   ├── plan_board.py          #   queue records: index, ids, quarantine, stage-0 recovery
│   │   ├── plan_wiring.py         #   deterministic rewrites: expand/hydrate/mirror/wire, anchors
│   │   ├── plan_migrate.py        #   migrate-typed: gen-1 prose drafts to gen-2 typed fields, $0
│   │   └── plan_laws/             #   every plan-time law check as pure verdict functions
│   │                              #   (package: _claims, _security_laws, _structural,
│   │                              #   _closure_laws, _vocab + the re-exporting facade)
│   └── backends/                  # CLI adapters (session mechanics the watchers reuse)
│       ├── launch.py              #   THE ONE session launcher (M3): profile preflight, argv,
│       │                          #   kill ceiling, budget — watcher and drain waves both go
│       │                          #   through it, so one role cannot be armed two different ways
│       ├── opencode_backend.py    #   ``opencode run`` command build + drain pass
│       └── copilot_backend.py     #   Copilot CLI profiles, JSON events, budget kill (no plan-phase wrappers)
├── gauntlet/                      # Engine + swarm regression suites (see above)
│   ├── run_gauntlet.py            # Pre-flight runner; hashes the LIVE board around every suite
│   ├── fixtures/                  # HERMETIC plan-fact snapshots (suites never read blackboard/)
│   ├── conftest.py                # engine_world fixture + the failed-check section guard
│   ├── gauntlet_lib.py            # the hermetic EngineWorld (tmp board, settings redirect)
│   ├── mini_pytest.py             # fixture/parametrize runner for images without pytest
│   ├── _pytest_compat.py          # the pytest surface the suites use (shim, never forked)
│   ├── test_skill_scripts/        # carriers/writers/tables (owns compiler vocabulary)
│   ├── test_swarm_watchers/       # wake propagation, claim races, park/heal, backend indication
│   ├── test_agent_contracts/      # profile/budget/permission/mirror registries + SpecContract suite
│   ├── test_plan_gates/           # planning-boundary decisions (normalized fields only)
│   ├── test_tdd_attribution/      # drain-boundary decisions (normalized fields only)
│   └── test_ledger_and_waves/     # attempt-budget decisions (normalized fields only)
│                                  #   each suite is a FOLDER: suite.py/_shared.py + one
│                                  #   file per section family (test_pg_sf_literals.py …);
│                                  #   every module passes ALONE and under --shuffle
├── docs/adr/                      # 001-stigmergy-swarm.md (superseded control layer),
│   │                              #   002-distributed-watchers.md (the design law now in force)
│   └── ...                        # docs/audit/ = the 2026-11/12 forensics + drift map the
│                                  #   consolidation (M0–M5) was planned from
├── tools/                         # render_agents.py: .opencode/agents is the ONE authored
│   │                              #   profile tree; .github/agents/*.agent.md, every
│   │                              #   `Budget <=N` line and the stack-skill allow-list are
│   │                              #   GENERATED (--write / --check, pins AG1–AG5);
│   │                              #   render_carriers.py does the same for every closed-
│   │                              #   vocabulary carrier of references/vocab.json (D10)
├── seed/                          # Input business descriptions
├── ast_tools/                     # AST extractor executables (e.g. ast_extrator_java)
├── ast_weaver_tools/              # Code-weaver executables (e.g. ast_weaver_java)
├── blackboard/
│   ├── seed.txt · project-root.txt  # THE RUN'S OWN FACTS: the pinned description (discovery's
│   │                              #   brief writes it) and the project root (strategy's); the
│   │                              #   discovery gate refuses slices citing another description
│   ├── domain/                    # Discovered domain boundaries (optional security_directive waiver / ai_directive trigger)
│   ├── context-map/               # DDD context maps
│   ├── queue/                     # Tasks waiting to run
│   ├── complete/                  # Completed tasks, execution strategies, security/performance/AI specs
│   ├── error/                     # Invalid or failed tasks with error details
│   ├── locks/                     # swarm: <watcher>.<key>.lock - O_EXCL claim; pid+HOST+heartbeat:
│   │                              #   dead on THIS host = stealable NOW, else TTL-bound; the
│   │                              #   `board.py release-dead` janitor sweeps provable corpses
│   ├── parked/                    # swarm: hop-ceiling stops, carrying the input facts AND the blocking
│   │                              #   verdicts they wait on — a verdict still standing cannot re-bill
│   ├── swarm-attempts/            # swarm: per (watcher,key) attempt counters (survive restarts)
│   ├── ledger/                    # swarm: events.jsonl (claim/launch/done/refused/parked/healed) + beats + watcher logs
│   ├── ...                        # red-phase, ast-context, coder-changes, weave-results,
│   │                              #   evaluate-results, attempts, gate-cache, snapshots (TDD tiers)
│   ├── archive/                   # A domain's retired PLAN: --replan (strategy, specs, stage 1-3 records,
│   │                              #   drafts) or --retask (stage 1-3 records ONLY - drafts and foundation
│   │                              #   survive to be re-adjudicated under the current law); archive-never-delete
│   ├── red-phase/                 # Red-phase test-run records produced by agent-tester
│   ├── ast-context/               # AST context extracted for each stage-1 task
│   ├── coder-changes/             # Pure method-body payloads produced by agent-coder
│   ├── weave-results/             # Code-weaver runs applied to the source tree
│   ├── weave-baseline/            # Pre-weave file snapshots (retry re-weaves start clean)
│   ├── evaluate-results/          # Stage-3 refactor reports (final green test + engine diff)
│   ├── gate-cache/                # Memoized green-test verdicts keyed by source-tree fingerprint
│   ├── attempts/                  # Per-unit TDD attempt ledger (grants, billed sessions, last failure)
│   └── external-index.json        # Cached external classpath type index (per build manifest)
├── projects/                      # Generated source code
├── .opencode/
│   ├── agents/                      # OpenCode agent definitions (bodies mirrored byte-identical to
│   │                                #   .github/agents by the K14d carrier law; size/marker pins)
│   └── skills/                    # Architecture, stack, coding, testing, and AST guidance
│       ├── tester-framework/      # Language/framework testing skills + run-test-tool.py
│       ├── coder-framework/       # Coder rules (java-springboot, java-standard-best-practices)
│       ├── assembly-framework/    # Per-stack boot skills (java-springboot, python-fastapi, typescript-nestjs)
│       ├── ast-dispatcher/        # Language detection and AST executable dispatch
│       ├── code-weaver-dispatcher/# Language detection and code-weaver dispatch
│       ├── read-write-file-ddd/   # Blackboard writers (red-phase, coder-changes, evaluate-results, ...)
│       ├── architect-practices/   # DDD, context mapping, the decomposition DAG, and the security/performance/AI strategy rulebooks (+ spec schemas)
│       ├── tech-stack/            # The concrete stacks: java-springboot3/, python-fastapi/, typescript-nestjs/ —
│       │                          #   each carries its stack-profile.json (the plan-law vocabulary: script
│       │                          #   naming, packaged form, handler markers, config tails, stream/signal
│       │                          #   shapes, self-registration words, reserved segments — read by
│       │                          #   witness/stack_profile.py), plus selection/migration skills (concrete-
│       │                          #   database-migration, database-technology-selection) and the stage-1/2
│       │                          #   Spring idiom tiers (spring-security, spring-performance, spring-ai)
│       ├── tech-stack-architect/  # Architect-tier stack guidance (java-reactive-patterns, spring-security-architect, spring-performance-architect, spring-ai-architect)
│       └── mcp-server-alternatives/ # Docker MCP scaffolding skills (Spring Boot, FastAPI, NestJS)
├── .github/
│   ├── agents/                      # Copilot agent profiles
│   └── skills/                    # Copilot-accessible skills (symlink to .opencode/skills)
├── mcp_server/                    # Docker image sources for the scaffolding MCP servers
├── WATCHERS.txt                   # Operator launch sheet: all watchers in one command, one
│                                  #   terminal per role, backend/model indication, status, stop
└── README.md                      # this document. Root-level run reports (`PROJECT-REPORT-*`,
                                   #   `RUN-SUPERVISION-*`, `PROCESS-REPORT-*`) belonged to the
                                   #   pre-redesign drain workflow and were retired with it: the
                                   #   board, its ledger and the gauntlet are the record now.
```

## Prerequisites

- Python 3.9 or newer (the watchers, the witness tree and the gauntlet use the standard library only; OpenTelemetry packages are optional).
- One configured agent backend:
  - [OpenCode](https://opencode.ai/) with access to the configured model, or
  - [GitHub Copilot CLI](https://docs.github.com/en/copilot) available as `copilot`.
- Docker when using the containerized MCP scaffolding servers. The pipeline checks daemon access before stage 0 and fails fast instead of spending agent runs; override with `--skip-docker-check`.
- The build tools required by the generated projects, such as Maven/Gradle, Node.js, or another stack selected during planning.
- Java 21 and Maven for the bundled Java AST extractor and code weaver. A fresh clone has no built JARs; the dispatchers compile both tool projects on first use within `TOOL_BUILD_TIMEOUT` seconds (default `900`).

Configure the AST extractor, the code weaver, and the MCP scaffolding images in `.env`:

```dotenv
# AST extractor: folder of the extractor project and its JAR name inside target/
AST_TOOL_ROOT=ast_tools/ast_extrator_java
AST_JAR_NAME=ast_extrator_java-0.0.1-SNAPSHOT.jar

# Code weaver: folder of the weaver project and its JAR name inside target/
WEAVER_TOOL_ROOT=ast_weaver_tools/ast_weaver_java
WEAVER_JAR_NAME=ast_weaver_java-0.0.1-SNAPSHOT.jar

# Seconds allowed to compile either tool when target/ is missing
TOOL_BUILD_TIMEOUT=900

# Docker images of the MCP servers used by the agent skills
SPRINGBOOT_MCP_IMAGE=caupolicanquerales/springboot_mcp_server:latest
SPRINGBOOT_MCP_PORT=8900
FASTAPI_MCP_IMAGE=caupolicanquerales/fastapi_mcp_server:latest
NESTJS_MCP_IMAGE=caupolicanquerales/nestjs_mcp_server:latest
```

## Quick start

### 1. Add a business description

Create a Markdown file in `seed/`. The first level-1 heading is used to derive the default output directory name.

The repository includes three examples:

- `seed/001_description.md`: a core banking platform covering Accounts, General Ledger, Payments, Treasury/FX, and Compliance/Risk.
- `seed/002_description.md`: a high-performance time-series telemetry ingestion pipeline — the seed the plan-phase resilience and verdict machinery was tuned against.
- `seed/003_description.md`: an AI chat agent service (WebFlux + Spring AI) — the first seed that exercises the AI-directive path and the swarm's agent-by-agent migration.

### 2. (Optional) run the gauntlet

```bash
python3 gauntlet/run_gauntlet.py
```

### 3. Wake the plan watchers (GitHub Copilot backend)

The plan is produced by independent watchers, each named after the agent it runs. There is
no launcher and no scheduler: start whichever watchers the plan needs and let each one's
wake predicate decide whether it has work — **the board decides the order**. Give the run
its own board with `SWARM_BOARD_DIR` (so a rerun never inherits another run's parks — the
carrier writers/readers/dispatchers honor it too, and every watcher's first line echoes
`board=… project-root=… backend=…` so an isolated run is never invisible), and pin the
business description with `SWARM_SEED` (the ONE resolver every seed-reading watcher now
shares; `--seed` stays the per-call override, and the run stamps its answer into
`blackboard/seed.txt`, which the discovery gate joins every slice against):

```bash
mkdir -p /tmp/run1

# one watcher, watch mode, in its own session: an interrupted command cannot kill it
SWARM_BOARD_DIR=/tmp/run1 SWARM_BACKEND=github SWARM_SUPERVISOR_MODEL=claude-haiku-5.5 \
  setsid nohup python3 -u watchers/agent-strategy-architect.py --backend github \
  --watch --interval 20 > /tmp/run1-strategy.log 2>&1 < /dev/null &

# one sweep in the foreground, no watch loop
python3 watchers/domain-boundary-discovery-specialist.py --once --backend github \
  --seed seed/003_description.md

# why is a watcher silent? it answers in its own process, at zero session cost
python3 watchers/agent-planner-architect.py --status --backend github
```

`setsid` is not decoration: launched without it a watcher shares the shell's process group,
so a Ctrl-C (or an interrupted tool call) takes the watcher and its **billed** child session
down with it — mid-write. The same fact governs stopping a run: the watcher and the CLI
child are in *different* groups, so kill both, and match the interpreter rather than your own
command line, or the pattern kills the shell that is searching for it:

```bash
# watchers (comm is exactly python3, so this command can never match itself)
ps -eo pid=,comm=,args= | awk '$2=="python3" && $0 ~ /watchers\/[a-z-]+\.py/ {print $1}' | xargs -r kill
# the sessions they started
ps -eo pid=,comm=,args= | awk '($2=="copilot" || $2=="node") && $0 ~ /--agent/ {print $1}' | xargs -r kill
```

Or drive a watcher directly (OpenCode backend, or the GitHub default):

```bash
python3 watchers/domain-boundary-discovery-specialist.py --once --backend github   --seed seed/003_description.md
python3 watchers/agent-security-architect.py --watch --backend opencode --interval 10
python3 watchers/agent-ai-architect.py --status            # shows the backend + profile file it starts
```

Every watcher preflights its profile file before a claim, runs ONE headless session,
publishes only through the gated writers, and parks loudly at its attempt ceiling.
Order comes from the board: each watcher's `wake()` reads the same deterministic gates
the old phase ladder called, so an upstream that is not lawful keeps every downstream
watcher silent (zero sessions).

### 4. Drain the queue (the stage watchers)

Once the plan watchers have filled `blackboard/queue/`, the TDD stages run as four more
watchers (`SWARM_DRAIN_MODE=watchers`, the only mode):

```bash
for r in agent-container agent-tester agent-coder agent-evaluator agent-assembly; do
  python3 watchers/$r.py --watch &
done
python3 watchers/board.py retry [ids...]     # restore quarantined tasks
python3 watchers/board.py tree-report        # the delivered-tree verdict
```

Output is written below `projects/<seed-title>/` (the project root the container watcher creates).

Each domain is generated as a separate project:

```text
projects/my-platform/
└── projects/
    ├── <context-a>/
    ├── <context-b>/
    └── <context-c>/
```

While a run is in flight, get the cumulative picture with:

```bash
python3 witness/status.py            # queue/complete/quarantine, token rollup
python3 watchers/<agent>.py --status # that watcher: backend, profile file, locks, parks, wake list
```

## Common options

The plan **watchers** share one CLI (each in `watchers/`):

| Option | Description |
| --- | --- |
| `--once` | One wake/claim/run sweep in the foreground (exit 1 if a key just parked). |
| `--watch` | Poll the board forever; `--interval N` sets the pause (default `10`). |
| `--ticks N` | With `--watch`, stop after N sweeps (tests/cron). |
| `--status` | Print the resolved backend, the exact profile file, live locks, parked keys and the current `wake()` result. |
| `--backend github\|opencode` | Which profile tree starts the agent: `github`→`.github/agents/<id>.agent.md`, `opencode`→`.opencode/agents/<id>.md`. Default: `SWARM_BACKEND` env, else the watcher's declared backend. |
| `--seed FILE` | Per-call pin for the seed, through the ONE resolver (`workspace.resolve_seed`); the tree-wide default is `SWARM_SEED`, the last fallback is the first `seed/*_description.md`. |

### Environment

Every one of these is read **at call time**, not at import: a process that changes them is
followed by every later session, which is what lets one watcher tree serve a sandbox, a bench
run and a live run without a reload.

| Variable | What it decides |
| --- | --- |
| `SWARM_BOARD_DIR` | The board a watcher reads and writes — its `queue/`, `complete/`, `domain/`, `context-map/`, `locks/`, `parked/`, `swarm-attempts/` and `ledger/`; every `settings.*_DIR` resolves through it (`witness/board_paths.py`), so the engine, the watchers, `status.py` and `doctor.py` agree on one board. Default `<repo>/blackboard`. Give every run its own directory: a **park is board state**, so a rerun that inherits another run's `parked/` records starts out silent on keys the previous run abandoned. |
| `SWARM_BACKEND` | `github` \| `opencode` when `--backend` is absent; each watcher also declares its own default. The backend decides which profile tree resolves the agent id. |
| `SWARM_SEED` | The business description for seed-reading watchers (`--seed` overrides per call); discovery stamps the resolved path as `blackboard/seed.txt`, and `ddd` refuses any slice citing a different description (the wrong-seed board class, live 2026-12-10). |
| `SWARM_SUPERVISOR_MODEL` | `--model` for the plan side: discovery, mapping, strategy, planner, database, security, performance, AI. Unset means **no `--model` flag** — and then the CLI picks its own default: on 2026-12-03 one plan wave billed 1,707,649 input tokens because nobody chose. |
| `SWARM_MODEL` | `--model` for every other role (tester, coder, evaluator, assembly, container). |
| `BLACKBOARD_TMP_BASE` | Root of the **scratch channel**: `plan_drafts` (`<base>/tasks/`), phase-2 digests and slices, planner context files, symbol tables. Default `/tmp`. It is not the board: drafts are the plan's transient working files, and the board is the only durable record — so an isolated world that redirects this never leaves its drafts behind for the next run to mistake for its own. |

The writer verbs the carriers speak — and the operator verbs the old runner used to
hide behind flags — live in one scheduler-free CLI:

```bash
python3 watchers/board.py --lint <draft.json>        # the planner's single-file finish gate
python3 watchers/board.py --emit <draft.json> ...    # validate + queue task JSON, then exit

# operator verbs (the same law functions the watchers run; no driving flags):
python3 watchers/board.py unpark <role> <key> --note "..."   # delete a park, reset attempts, ledger it
python3 watchers/board.py retry [ids...]                     # restore quarantined tasks to the queue
python3 watchers/board.py tree-report                        # the delivered-tree verdict
python3 watchers/board.py migrate-typed <slug> --dry-run|--apply  # gen-1 prose drafts -> gen-2 typed fields, $0
python3 watchers/board.py release-dead                       # janitor: release provably-dead claims (live holders never touched)
python3 watchers/board.py retire-foreign [--apply names...]  # list/archive projects/ trees stamped by ANOTHER board (never deletes)
```

The stage watchers take the common watcher options (`--once`, `--watch`, `--interval`, `--backend`); the engine options below are the `tdd_engine.drain_queue` arguments they pass per task:

| Option | Description |
| --- | --- |
| `--seed FILE` / `--output DIR` | Business description / generated-project root. |
| `--watch` / `--interval N` | Poll the queue continuously / seconds between polls. |
| `--timeout N` | Seconds before an agent session is aborted (wall clock; default `900`). |
| `--verify MODE` | Post-task gate: `none`, `typecheck`, or `build` (default `typecheck`). |
| `--verify-scope` / `--verify-timeout N` | `task`/`global` scope; seconds per verification command. |
| `--limit N` | Stop after N tasks (`0` = no limit). |
| `--parallel N` | Concurrent domains during the drain; one task per project in flight. |
| `--retry [ID ...]` | Move quarantined tasks from `blackboard/error/` back to the queue, then continue. |
| `--skip-docker-check` | Do not gate the drain on a reachable Docker daemon. |

OpenCode also supports `--no-auto`. The GitHub backend supports `--copilot-bin` and
`--allow-tool` (defaults via `COPILOT_BIN` / `COPILOT_ALLOW_TOOL`). Run either drain
entry or a watcher with `--help` for the full reference. The plan flags the old
orchestrator carried (`--force`, `--replan`, `--plan-only`, `--lint`, `--emit`) are
gone: a re-plan is now a fact change on the board (retire an artifact and the owning
watcher wakes), and the writer verbs moved to `watchers/board.py`.

## The blackboard task model

A task is a small JSON contract containing everything an agent needs to perform one unit of work:

```json
{
  "id": "T2-007",
  "targetAgent": "agent-coder",
  "stage": 2,
  "dependsOn": ["T1-007"],
  "path": "src/main/java/com/example/treasury/fx/RateCalculator.java",
  "kind": "implementation",
  "layer": "domain",
  "feature": "fx-rate",
  "export": "com.example.treasury.fx.RateCalculator",
  "intent": "Compute the mid rate for a currency pair from pinned provider quotes.",
  "project": "treasury-fx",
  "ast_hints": {
    "package": "com.example.treasury.fx",
    "implements": [],
    "dependencies": [
      {"type": "ExchangeRateProvider", "task_id": "T2-004"}
    ],
    "methods": [
      {"signature": "midRate(String pair)", "returns": "java.math.BigDecimal"}
    ]
  }
}
```

Important conventions:

- IDs use `T<stage>-<number>` with stage `0`–`4`, for example `T0-023` or `T2-104`.
- `dependsOn` references earlier task IDs and defines the execution graph.
- `path` is relative to the domain project root, not the repository root.
- `project` is the domain slug and determines the generated project, filename suffix, and execution grouping.
- New queue filenames follow `<id>-<project>.json`, such as `T0-023-treasury-fx.json`.
- `ast_hints` (optional, required from the architect on planning stages) is validated structurally at emit time: its required keys are `package`, `implements`, `dependencies`, `methods`; dependencies pin each consumed type to its producing task; methods carry the exact signature and return spelling. The optional vocabulary keys `meters`, `routes` and `config` carry the shared literals (see rule (z)) — one owner per name/route, one shape per property path, cited VERBATIM by every consumer, joined by six emit checks. A cross-task gate rejects a plan whose pinned collaborator's own table does not spell the surface its consumers use. Older boards without the fields remain readable (planning-time enforcement only).
- `observability` (optional, stage-2 units): `{"step_logs": [...]}` — the VERBATIM execution-strategy step logs this unit OWNS and its stage-1 test must assert. The field, not intent prose, is the machine surface: vocabulary overlap in prose proves nothing ("samples", "ingress" appear everywhere in an ingestion plan) while a claim is checkable. Emit refuses plans that leave a planned entry unowned, double-claim one, or claim an entry the strategy never planned — and refuses the strategy itself if its observability floor (correlation key, step logs, audit trail, metrics, export) is absent or incomplete: the audit + logging floor is UNCONDITIONAL for every executable context, whether or not the business description asked for it. Boards without a strategy file (legacy, unknown stacks) skip the rule; the attempt-ledger contract hash ignores absent optional fields, so introducing this key never re-armed budgets on resumed boards.
- `execution-strategy-<slug>.json` (written by `agent-strategy-architect`, phase 1 of the split): the domain's plan — `tech_stack{language,framework}`, `bounded_contexts`, `modules`, `layers`, `build_order`, `module_layout`, `persistence`, the `observability` floor, `risks`, and `surfaces`: ONE entry per inbound surface (`{name, kind, context, operations, traced_from}`, `kind` in `http|consumer|job|cli|internal-call`). The `name` is a JOIN KEY, not a label — the spec's row and the enforcing unit's intent both copy it, which is what makes rule (y2) checkable. A bounded context that receives nothing from outside declares itself in `contexts_without_inbound` WITH a reason: silence is not a decision. `tech_stack` is where the stack is NAMED IN A FIELD rather than described in prose, because three consumers resolve from exactly that table: the planner's brief resolves `tech-stack/<language>-*` and its architect counterpart from it, the phase-2 mapping tables and `build_coordinates` key off it, and the language-keyed plan rules (reserved words, layout, record keys) skip or apply on it — all three through one accessor, `task_rules.stack_terms`, so the gate can never demand more than the readers use. A `framework` is not required (it only unlocks the mapping tables); a `language` is. `ddd.validate_strategy` is the strategy watcher's post-check, so the file cannot land without its surfaces table or its stack language; a strategy written before the contract existed stops the preflight — the remedy is a fact change on the board (retire the strategy file and the watcher re-fires its session), or `task_queue.replan_domain(slug)` to archive a whole domain plan.
- `security-spec-<slug>.json` (written by `agent-security-architect` into `blackboard/complete/`, one per domain): the domain's access-control and data-protection contract — `principals`, `trust_boundaries`, `authorization_matrix` (one row per entry of the strategy's `surfaces` table, its `surface` field copying `surfaces[].name` verbatim, each carrying `ownership_rule`, `decision_point`, `effect_on_deny` and a `test_duty`), `data_classification` (class, PII/secret flags, at-rest/in-transit protection, log/error/export visibility), `invariants`, `secrets`, `error_policy`, and `duties` — the handoff that says which rule needs discharging, with what capability and in what shape. The byte contract is the skill's `references/security-spec.schema.json`, and the artifact is engine-gated, not merely documented: `ddd.validate_security_spec` refuses a row whose `default` is not deny, a row addressed by client-supplied ids with no ownership predicate (the IDOR law), `restricted` data allowed on any surface, a rule that discharges no duty, a dangling `spec_ref`, a capability token that is not an abstract kebab token, and any realization name — the language law that keeps this phase's output stack-agnostic instead of merely claiming to be. It carries no top-level `id` and queues no task, so the queue index, status board and drain never mistake it for work, and the security step writes exactly one file. It is checked by the security WATCHER's gate after every session (`ddd.validate_security_spec`, re-checked by the drain preflight before the planner wave) and the agent is never given a self-validation command: the judged party is not its own witness. Its inputs are routed deliberately too — the execution strategy arrives through the read tool, because the reader refuses files that carry no `schema_version`, while the boundary slice and context map go through the reader so their own gates run first.
- `performance-spec-<slug>.json` (written by `agent-performance-architect`, one per domain, unconditional): `workload` (one entry per declared surface name, verbatim, or a reasoned exemption), `budgets` (each with a `measurement` from `PERFORMANCE_MEASUREMENT_KINDS` — there is no wall-clock member in that enum by design), worst-case `invariants`, and `duties` (`unit_kind` from `PERFORMANCE_UNIT_KINDS`). `ddd.validate_performance_spec` refuses paraphrased surface keys, off-plan exemptions, non-deterministic measurements, and budgets or invariants that discharge no duty; the pipeline prints its risk register every launch and stops on its open questions. The decomposition claims each duty (spec_ref + capability verbatim in a stage-2 unit) or the emit gate refuses; the mapping to pools, semaphores and cache mechanics lives in `tech-stack-architect/spring-performance-architect` (honest `no framework mechanism` cells where Boot supplies nothing).
- `ai-spec-<slug>.json` (written by `agent-ai-architect` — which runs ONLY when the slice's `ai_directive{required:true, quote}` survives the verbatim check against the seed file): `model_roles` (statefulness + `memory_technique`, the tier decided by triggers the gate enforces where provable: an approval-bound role is durable, a durable role's concept must exist in `persistence.data_model`, semantic memory requires the retrieval-scope guard), `capabilities` keyed verbatim to surfaces/flows from the CLOSED 14-token vocabulary (`AI_CAPABILITY_TOKENS`) with deterministic `AI_MEASUREMENT_KINDS` proofs, `duties` whose `spec_ref` may cite ONLY rule rows (roles and assumptions are context — a duty discharging them has no token to match), and the mandatory `offline-model-port` invariant. `ddd.validate_ai_spec` additionally refuses delegation topologies without a `loop-budget-cap` invariant, approval gates around nothing, and TRANSPORT names (SSE/websocket/gRPC — the protocol is phase 2's mapping onto the concrete surface). Every token maps in `tech-stack-architect/spring-ai-architect` — identifiers grounded against the installed jars by the gauntlet, never recalled — and composes in `tech-stack/spring-ai`, split into `### Reactive` and `### Blocking` blocks exactly like the chain DSL precedent; the prompt contract's home is a Java SOURCE TYPE, because the writable-channel gate refuses template files for any unit.

Tasks can be emitted through the gated writer CLI (the same one the planner/database carriers speak):

```bash
python3 watchers/board.py --emit /tmp/tasks/T0-023.json
```

The board writer validates the complete schema before writing to `blackboard/queue/`; task files should not be copied into the queue directly.

## Scheduling and failure handling

Scheduling lives in two places, and neither is a central loop. **In the plan tier,
there is no scheduler at all**: each watcher's `wake()` predicate over the board is
the schedule — an obligation fires exactly when its inputs are lawful and its
artifact is not, with O_EXCL renames for mutual exclusion, an attempt counter that
parks a failing key at its ceiling, and a park that re-opens only when the input
facts actually move **and** the blocking verdicts it recorded have stopped being
true (a re-plan heals; a retry storm cannot, and — 2026-12-03 — neither can an
unrelated edit to a file whose defect is still standing: each strategy rewrite used
to re-bill a wave that could not possibly succeed). Order is emergent: no
watcher can wake before its upstream artifact exists and passes the same gates the
old phase ladder called, and a dead claim cannot wedge a key: a holder recorded dead
**on this host** is stealable NOW, a cross-host one after its own TTL, and `board.py
release-dead` sweeps provable corpses (the hop was already spent at claim either way).
A stop always says who can end it: every refusal names the
watcher to run, and when a refusal names a board artifact the engine adds the
producer it derives from the profiles (`witness/agent_profiles.producer_for`), so
"waiting on watchers/<role>.py" survives in the ledger instead of living only in
transcript prose. **In the drain tier** the stage watchers drive the queue, one claimed task each:

A stage watcher wakes on a queued record of ITS stage whose `dependsOn` are all
complete (and whose domain is not being held by the container's live lock); its session
is ONE `tdd_engine` run scoped to that key. Inside an engine pass, ready work is placed
in a priority heap ordered by:

```text
(stage, project, path)
```

This keeps work from the same domain together and stage order *within* what the engine
executes — but across the swarm there is no structural order at all: a stage-4 record is
claimable only because it names every upstream unit in `dependsOn`, and a stage-0 record
closes only by its per-family delivery rule. A claim whose engine pass leaves the record
queued (peers pending) returns with NOTHING billed beyond that pass; completing a task
updates dependent records immediately, without rescanning.

With several stage watchers alive, independent domains proceed concurrently by
construction (one claim per process); within one engine pass `parallel` still holds at
most one task per project in flight, so two builds never share a `target/` directory. Work that is blocked by not-yet-finished siblings — a woven task whose domain is still being woven, a unit whose bean demand belongs to a pending peer, or an evaluator artifact pending while peer units remain queued — is deferred to a later pass instead of being marked failed.

Invalid tasks and failed executions are moved to `blackboard/error/` with an `error` field explaining the reason. Dependents of failed work are quarantined when they can no longer be resolved. Successful tasks move to `blackboard/complete/` using the same filename. After fixing the environment or the scaffold, relaunch with `--retry` to restore quarantined tasks to the queue. Re-emitting a task id SUPERSEDES its stale quarantine record — one id, one record across the board, because producers that resolve types through `error/` would otherwise defer live work behind a zombie.

### The attempt ledger

Stage 2 supports up to three implementation attempts (`MAX_TDD_RETRIES` = 3) when verification fails. The verification output is returned to the coder as focused feedback for the next attempt. These attempts are a **lifetime budget per contract**, recorded in `blackboard/attempts/<id>.json`:

- A later pass or a `--retry` restore of a unit whose task record, red record and AST contract are unchanged does **not** re-arm the budget from zero — it grants one informed attempt whose prompt already carries the previous failure, and a gate verdict whose normalized signature repeats a recorded failure quarantines the unit immediately instead of billing further coder sessions (a session costs a flat per-turn floor regardless of what the agent finds, so re-deriving a known failure is pure waste). The full budget returns only when the unit's contract actually moves. Up to `MAX_INFORMED_GRANTS` = 3 such grants exist.
- **Grant accounting is honest**: a grant is consumed only when the attempt actually bills a session. Replay closes that quarantine a unit at zero billed sessions return the grant — a mechanism that spends nothing must not eat the budget cap.
- A structural supertype conflict in the unit's own file is deferred, not charged, while the supertype's producing task is still unresolved: the adapter cannot converge on a moving port. The classification is the runner's typed `problem_kinds` verdict — the engine reads no phrase (O1).
- A weaver *payload rejection* (bad grammar, no builder) bounces back for re-emission without counting an attempt at all.

`python3 witness/status.py` shows each quarantined unit's ledger state and whether a restore would advance, replay-close, or lock it.

## Verification

Verification detects the generated project's build system and runs an appropriate check:

- `typecheck` performs a lightweight compile or static check where supported.
- `build` runs the detected build command.
- `none` disables verification.

After the queue drains, each discovered domain project is verified again unless verification is disabled. Build tools and dependencies must be available locally for these checks to succeed.

## Optional telemetry

Tracing is disabled by default. To enable it, configure an OTLP endpoint in the environment or in a local `.env` file:

```dotenv
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
OTEL_SERVICE_NAME=blackboard-evaluator
```

The OpenTelemetry SDK and an OTLP HTTP or gRPC trace exporter must also be installed. If the endpoint or packages are missing, the watchers and the drain continue normally without tracing.

## Customizing the system

- **Business input:** add or replace files in `seed/`.
- **Agent behavior:** edit `.opencode/agents/*.md` — the ONLY authored profile tree.
  `.github/agents/*.agent.md` is GENERATED from it, as are the `Budget <=N<!-- budget -->`
  lines (from `settings.AGENT_CALL_BUDGETS`) and the stack-skill allow-lists (from the
  installed `tech-stack/*/stack-profile.json`): `python3 tools/render_agents.py --write`,
  and `--check` fails on drift (AG pins). Hand-mirroring a profile is how the trees
  drifted before; respect each document's size cap, and remember the doc-vs-schema pins:
  a profile that teaches what the writer/gate does not accept fails the suite.
- **Closed vocabularies (security/performance/AI):** the single source is the strategy
  skill's `references/vocab.json`. Change a token, enum or spec-key list THERE, then
  `python3 tools/render_carriers.py --write` re-renders every carrier (SKILL.md marker
  blocks, schema enums, profile token lists); `--check` fails on drift. The engine
  constants (`ddd.*`) read the JSON at import via `witness/vocab_loader.py`; a silent
  fallback is refused by design, because two copies drifting is the disease this cures.
- **Plan contracts:** the `ast_hints` rules live in `witness/task_contract/tasks.py` (schema) and `witness/task_creation/task_queue.py` (the cross-task gate, the rule-(z) joins `_shared_literal_errors`, the writable-channel gate `_writable_channel_errors`, the planning-spec claim gate `_planning_claim_lines`); vocabulary and emission duties in the architect skill and profiles.
- **Security posture:** the requirements laws live in `.opencode/skills/architect-practices/security-strategy/SKILL.md`, the byte contract in its `references/security-spec.schema.json`, and the machine gates in `witness/ddd/` (`validate_security_spec`, the key list, the leak vocabulary) plus `witness/task_creation/task_queue.py` (`_security_claim_errors`, the scaffold's export marker). Changing a key, an enum, or the allowed vocabulary means changing the skill, the reference, the gate and the Q/S gauntlet pins together — the pins exist precisely so that a rename on one side fails a case instead of blinding a gate. Mechanism naming for a stack belongs to the tech-stack skills and the architect, never to this phase.
- **Performance posture:** same triangle for `performance-strategy` + its schema + `ddd.validate_performance_spec` (closed `PERFORMANCE_MEASUREMENT_KINDS` — adding a kind means touching skill, schema, gate and the PG/SF pins together; a timing kind is the refusal this enum exists to keep).
- **AI posture:** `ai-strategy` + schema + `ddd.validate_ai_spec` (`AI_CAPABILITY_TOKENS`, `AI_UNIT_KINDS`, `AI_MEMORY_TECHNIQUES`, the directive witness `ai_required`/`validate_ai_directives`) + the claim gate. The lists no longer need a five-way parity merge check: they RENDER from `references/vocab.json` (see **Closed vocabularies** above); what remains hand-worked is the architect MAPPING — `tech-stack-architect/spring-ai-architect` (identifiers grounded against the installed jars, never recalled) — and the carriers' non-derivable prose, checked token-by-token by the mapping-table pins. Mechanisms compose in `tech-stack/spring-ai`.
- **Test conventions:** update `agent-tester` and the skills under `tester-framework/<language-framework>/`.
- **Red-phase record:** change `read-write-file-ddd/writer-red-phase/write-red-phase.py` or `witness/dispatchers.py`.
- **AST extraction:** add builders under `ast-dispatcher/builders/` and configure `AST_TOOL_ROOT`/`AST_JAR_NAME` in `.env`; the dispatchers build the JAR automatically when `target/` is missing (`TOOL_BUILD_TIMEOUT`).
- **Code weaving:** add weavers under `code-weaver-dispatcher/builders/` and configure `WEAVER_TOOL_ROOT`/`WEAVER_JAR_NAME` in `.env`. Weaver grammar changes go with JUnit cases in `ast_weaver_tools`.
- **Green-gate behavior:** verdict normalization lives in `tester-framework/run-test-tool.py` (it owns all compiler vocabulary); attribution, deferrals, and WOVEN-CLEAN policy live in `witness/test_gate/` and `witness/tdd_engine/`. Add a gauntlet case with every behavior change.
- **Architecture rules:** update the skills under `.opencode/skills/architect-practices/`.
- **Technology choices:** update `.opencode/skills/tech-stack/`, the stack-specific guidance under `tech-stack-architect/`, and the MCP scaffolding configuration (images in `.env`, sources under `mcp_server/`).
- **Coding standards:** update the skills under `coder-framework/<language-framework>/`.
- **Application assembly:** edit the per-stack skills under `assembly-framework/<language>-<framework>/`, the assembly CONTRACT ROWS in the stack's `tech-stack/<skill>/stack-profile.json` (`assembly` block — AS pins check every row's shape and the entry-univalence rule), and the small detection registry in `witness/assembly.py`. A new framework = one profile block + one probe + one skill: no structural rule branches on a stack name.
- **Plan-law vocabulary for a new stack:** add `tech-stack/<skill>/stack-profile.json` (runner words, packaged form, handler markers, config tails, stream/signal shapes, substrate, reserved segments, writable suffixes, assembly rows) and the engine's profiled rules light up for it; leave a group out and the matching law is SILENT BY DECLARED ABSENCE — never Java by default. `stack_profile.profiles_problems()` fails the suite on an incomplete or double-claiming profile (K1–K9).
- **Task closure:** tune gap detection and the auto-emitted producer tasks in `witness/closure.py`.
- **Cost control:** change the per-agent tool budgets and hard-kill factor in `witness/settings.py` (`AGENT_CALL_BUDGETS`, `BUDGET_HARD_KILL_FACTOR`) and audit real spend with `witness/session_audit.py` and `witness/status.py`.
- **Queue behavior:** change `witness/task_creation/task_queue.py` and `witness/tdd_engine/`; both backends reuse them.

Keep both backends' agent profiles aligned when changing the workflow, and run `python3 gauntlet/run_gauntlet.py` before and after — no merge without a case.

## Status

The gauntlet is the record: `python3 gauntlet/run_gauntlet.py --deep` re-derives, on a
throwaway board, that every law this document describes still holds. Dated run reports are
deliberately **not** kept here or in the repository root — a status section that quotes
"cases green" from one afternoon is documentation that starts rotting the moment it is
written, while the suite re-proves the same claim on every run.

This remains an experimental evaluator and orchestration project, not a guarantee of production-ready generated software. Agent runs can create and modify files, install project dependencies through their workflows, and execute build commands. Review generated code, migrations, security decisions, and test results before using them in a real environment.
