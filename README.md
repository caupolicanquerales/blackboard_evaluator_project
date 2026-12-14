# Blackboard Evaluator Project

An agent-driven software factory: you drop a business description in `seed/`, and a swarm
of AI agents plans it (DDD), decomposes it into tasks, and drains every task through a
strict red → green → refactor TDD loop — producing a running project under `projects/`.

The core trick: **no agent's claim is ever believed.** Every artifact an agent produces is
re-checked by deterministic Python gates ("the witness"), and every phase transition needs
a machine witness, not a self-report. That, plus planning as machine-checkable contracts
before any code exists, is what makes hallucination structurally impossible here.

Runs on either backend: **OpenCode** (`opencode run`) or **GitHub Copilot CLI** (`copilot`).

- Contents: [Big picture](#big-picture) · [Watchers](#the-watchers) ·
  [Life of a unit](#life-of-a-unit-the-tdd-machine) · [Design rules](#the-rules-the-design-follows) ·
  [Budgets & loop caps](#budgets-and-loop-caps) · [Blackboard](#the-blackboard-on-disk) ·
  [Task model](#the-task-model) · [Quick start](#quick-start) · [CLI & env](#cli-and-environment) ·
  [What the refactors changed](#what-the-refactors-changed) · [Gauntlet](#gauntlet) ·
  [Layout](#repository-layout)

## Big picture

There is **no orchestrator and no pipeline script** (ADR-002, retired 2026-12-02). Each
role is an independent process in `watchers/` that:

1. **wakes** when its own predicate over the board files turns true,
2. **claims** the work with an atomic file lock (nobody else can take it),
3. runs **one headless CLI session** whose system prompt is the agent's markdown profile,
4. **publishes** only through gated writers, and lands done / refused / parked as *file state*.

Agents never call each other — they wake each other by leaving validated files on the
**blackboard** (`blackboard/`). This is stigmergy: coordination through shared state, like
ants and a trail. Kill the whole swarm at any millisecond; relaunching continues, because
the board — not a model's memory — is the record.

```mermaid
flowchart LR
  SEED["seed/*.md<br/>business description"] --> DISC["discovery<br/>(LLM)"]
  DISC --> MAP["context mapping<br/>(LLM)"]
  MAP --> STRAT["strategy<br/>(LLM)<br/>+ T0 scaffold task"]
  STRAT --> SPECS["spec wave (LLM)<br/>security · performance<br/>· AI · database"]
  STRAT --> MAN["engine phase 1.5 ($0)<br/>build-manifest task"]
  SPECS --> PLAN["planner wave (LLM)<br/>one session per context"]
  MAN --> PLAN
  PLAN -->|"engine claims, wires,<br/>emits ONE batch ($0)"| QUEUE[("blackboard/queue<br/>T0–T4 records")]
  QUEUE --> DRAIN["TDD machine<br/>4 LLM watchers + 3 tool watchers"]
  DRAIN --> PROJ["projects/&lt;run&gt;/<br/>boot-tested code"]
```

The whole system is five layers, each with one reason to change:

| Layer | Home | In one line |
|---|---|---|
| **Skills** | `.opencode/skills/` | The vocabulary: rules prose + *stack data*. Every framework-specific word lives here, nowhere else. |
| **Witness** | `witness/` | The law: pure functions over board bytes. Gates every artifact, refuses with `ERR [id.field]` + a remedy. Costs $0. |
| **Board** | `blackboard/` | The only shared memory: validated JSON files. Every handoff is schema + gate, never a message. |
| **Kernel** | `watchers/_lib/`, `watchers/board.py` | The mechanics: locks, claims, parks, ledger, and the ONE writer CLI sessions may run. Knows no role. |
| **Agents** | `watchers/*.py` + `.opencode/agents/` | The obligations: one process per role; the intelligence is hired per claim, bounded, disposable. |

Dependency direction is the architecture: `watchers → witness → board bytes`; `witness`
never imports watchers, and skills are read as data. Adding a new tech stack is
data + prose (a skill folder with a `stack-profile.json`) — never a Python edit.

## The watchers

Every watcher file is named after the agent it launches, and each declares its backend.
One agent, one profile, one watcher. (The three *tool* watchers are the exception: they
run subprocesses, so they have no profile and no model.)

### The nine plan watchers (seed → queue)

| Watcher | Wakes when | Publishes | Gate on its output |
|---|---|---|---|
| `domain-boundary-discovery-specialist` | a seed exists, no lawful slices | `domain/` boundary JSON per subdomain | slice validity + wrong-seed refusal |
| `domain-context-mapping-specialist` | a lawful slice without a lawful map | `context-map/` JSON | context-map validation |
| `agent-strategy-architect` | maps lawful, strategy unlawful or scaffold missing | execution strategy + the ONE T0 scaffold task | strategy contract keys, `surfaces` table, stack pin |
| `agent-database-architect` | strategy declares persistence, no storage tasks | stage-0 migration records | promise-vs-delivery file join |
| `agent-security-architect` | strategy lawful, not waived by a **verbatim** description quote | `security-spec` JSON | capability-token-only vocabulary, duty closure |
| `agent-performance-architect` | same shape; the load floor never waives | `performance-spec` JSON | closed deterministic measurement enum (no wall clock) |
| `agent-ai-architect` | only when the slice carries an `ai_directive` re-found **verbatim** in the seed | `ai-spec` JSON | closed 14-token vocabulary, offline-model-port invariant |
| `agent-planner-architect` | the plan is ready and nothing stage-1+ is queued | one task draft per bounded context | engine claims / repairs / emits one batch; also hosts `--replan` / `--retask` |
| `agent-container` | an open stage-0 record this board owes | the project scaffold + build file (via Docker MCP generators) | per-family delivery rules (`delivered()`) |

Each billed session is one headless CLI call: the profile is the system prompt, the tool
budget is declared, the session is hard-killed past 2× its budget, and the model comes
from the operator's environment — never from a profile.

### The four stage watchers (LLM, drain) — and three tool watchers (no LLM)

Since the 2026-12-14 refactor the green phase is fully event-driven: the tools that used
to run *inside* an agent session are watchers too. Nothing calls anything; artifacts wake
each other.

| Watcher | Kind | Job |
|---|---|---|
| `agent-tester` | LLM, stage 1 | writes the failing test; the engine re-runs it and **seals** the red record |
| `ast-extractor` | tool | wakes on a sealed red, writes `ast-context/<T1>.json` (only re-runs when input bytes move) |
| `agent-coder` | LLM, stage 2 | wakes on a valid AST context; writes a **payload** JSON — never touches source |
| `code-weaver` | tool | splices the payload into the tree, writes `weave-results/<T2>.json` with a typed outcome |
| `green-gate` | tool | runs the frozen test, writes `green-verdicts/<T2>.json`; the ONLY writer that completes or charges a stage-2 unit |
| `agent-evaluator` | LLM, stage 3 | refactors while the same frozen test stays green (engine re-runs both sides) |
| `agent-assembly` | LLM, stage 4 | closes runtime wiring; the engine re-boots the app with its own gate |

Tool watchers share `watchers/_tool_agent.py`: same wake→claim→run→gate loop, but the
"session" is a subprocess. They run no model, honor no backend, and every run is a
`tool-run` line in the ledger. `python3 watchers/ast-extractor.py --status` shows
`tool:ast-extractor (deterministic, no LLM session)`.

## Life of a unit (the TDD machine)

One business obligation arrives as a **triple** — a stage-1 test task, a stage-2 code task,
a stage-3 refactor task — all pinned to ONE `ast_hints` contract table. The judged can
never edit the judge: the coder cannot touch the test that gates it.

```mermaid
flowchart TD
  T1["agent-tester (LLM)<br/>writes the test"] --> SEAL["engine red_guard ($0)<br/>scope-enforced, linted,<br/>re-run and sealed with test_sha256"]
  SEAL --> AST["ast-extractor (tool)<br/>AST contract from the real tree<br/>+ the test read as AST"]
  AST --> T2["agent-coder (LLM)<br/>payload JSON only"]
  T2 --> WEAVE["code-weaver (tool)<br/>weave-results/T2.json"]
  WEAVE -->|"payload invalid (≤2 bounces, free)"| T2
  WEAVE --> GATE["green-gate (tool)<br/>frozen test, one run per tree state"]
  GATE -->|"red (budget left)"| T2
  GATE -->|"green"| DONE[("complete/")]
  DONE --> T3["agent-evaluator (LLM)<br/>refactor, re-greened both sides"]
  T3 --> T4["agent-assembly (LLM)<br/>boot gate + probes"]
  T4 --> TERM["terminal suite re-run at every exit<br/>[tree] GREEN · RED · NEVER-BOOTED"]
```

What each step guarantees:

- **Red is the engine's proof, not the tester's.** `red_guard` confines the session to test
  files, rejects vacuous tests, re-runs the suite itself, and freezes a copy of the test
  (`snapshots/frozen-tests/`). A lost record is re-derived deterministically at $0.
- **The coder is session-only.** It emits a payload; the weaver owns the tree. Weaver
  failures route by the jar's **typed `errorCode`** (never by prose): a bad payload bounces
  the coder for free, a target/environment fault parks as a blocker and charges nobody.
- **The green gate is one wave.** While sibling payloads of the domain are pending the gate
  defers; once woven, one suite run per source-tree fingerprint decides, and verdicts are
  memoized (`gate-cache/`). The gate is the only writer of the stage-2 completion move and
  of the attempt-ledger charge; a peer's missing bean defers instead of being charged.
- **Reopens are requests, not moves.** When a delivered contract breaks, a gate files
  `reopen/<id>.json`; the owner's own watcher consumes it, capped by the lifecycle ledger.
  A refused reopen charges the *requester*.
- **Quarantine never holes the tree.** An adjudicated, compiling-but-failing payload stays
  woven; a rollback that must revert names the dangling consumers and reopens their owners.
- **Stage 4 is gate-only.** A boot claim is never trusted: the engine re-runs the scaffold's
  smoke test with structural probes (composition-root visibility, request-path evidence,
  config-shape) read from the stack's `assembly` profile rows.

## The rules the design follows

1. **The board decides; the model drafts.** Nothing asks a model a question a file can
   answer. Order is emergent from wake predicates, never a schedule anyone issues.
2. **The blackboard is the only telephone.** No agent sees another's transcript or edits a
   file another owns mid-task. Inspectable, resumable, auditable — everything durable is bytes.
3. **A claim is never a completion criterion.** Verify, and keep the receipt: revalidated
   reds, weaver results, wave verdicts, boot gates, ledger lines.
4. **Stack words live in skills, not in law.** Specs use abstract capability tokens;
   architects map tokens to mechanisms via skill tables; the gates read stack *vocabulary*
   from `tech-stack/<skill>/stack-profile.json`. A stack that declares nothing makes that
   rule silent — never "Java by default". A static sweep fails the suite the day a
   framework word crawls back into a law module.
5. **Every law lives in three homes:** prose (skill/profile), gate (witness refusal), and a
   gauntlet pin. And only on rules the agent was actually *given* — a gate may not refuse
   on a field no profile names.
6. **The plan phase is where mistakes are cheap.** ~26 plan-validity rules (a)–(z) fire at
   `--lint` and at the single `--emit` batch, before any test freezes: unowned duties,
   prose fighting a table, contradictory shared literals, unreachable wiring all die there
   at $0.
7. **Arithmetic is never billed.** Task ids, stage-3 synthesis, table mirroring, pin
   binding, cycle checks, test re-runs: the engine does them between sessions at zero cost.
   Billed sessions only write what a machine cannot.
8. **The repair ladder has bounded rungs:** lint → engine claim → batch emit → routed
   repair (two sessions per *guilty* bucket) → park → operator verbs
   (`--retask`, `--replan`, `unpark`, `retry`). A park only lifts when the input bytes or
   the law fingerprint moves — so a retry storm is structurally impossible. Hand-editing a
   queue record is the forbidden rung.

## Budgets and loop caps

Every number below is a `settings.py` constant enforced by a pinned gate:

| What | Cap | At the cap |
|---|---|---|
| Tool calls per session (per role) | discovery/mapping 10 · strategy 16 · planner 22 · database 16 · security/perf/AI 8 · container 14 · tester 8 · coder 6 · evaluator/assembly 12 | hard kill past 2× the budget |
| Coder attempts per contract lifetime | 3 charged (`MAX_TDD_RETRIES`) | quarantine to `error/` |
| Free weave-reject bounces | 2 | afterwards charges like a failure |
| Informed grants after a restore | 3 | enforced at charge time |
| **Task total — billed sessions, all stages** | **8** (`MAX_SESSIONS_PER_TASK`) | terminal `exhausted` in `error/` |
| Reopens of a completed unit | 2 | request refused, requester charged |
| Operator restores (`retry`) | 2 | `retry` refuses without `--override-budget` |
| Rerun of a tool on identical failing bytes | 1 | parked until inputs or the jar moves |
| Watcher claims per key, repeat verdicts | parks on the **second identical refusal** | sleeps until facts or the law change |

So a unit is bounded per contract *and* over its whole life: no automatic path can loop
forever, and anything that resumes does so without re-billing.

## The blackboard on disk

One folder per fact family; the run itself is self-identifying from its first tick.

| Path | What lives there |
|---|---|
| `seed.txt` · `project-root.txt` | the run's identity: the ONE description and the ONE tree every later gate joins |
| `domain/` · `context-map/` | discovery slices and DDD context maps |
| `complete/` | execution strategies, the three specs, finished unit records |
| `queue/` · `error/` · `parked/` | pending work (`T<stage>-<nnn>-<slug>.json`), quarantines, bounded stops |
| `red-phase/` · `snapshots/frozen-tests/` | engine-sealed red records and the frozen test copies |
| `ast-context/` · `coder-changes/` · `weave-results/` · `green-verdicts/` | the stage-2 artifact chain, one file per step |
| `attempts/` · `lifecycle/` · `reopen/` | per-contract budgets, per-task lifetime counters, reopen requests |
| `locks/` · `swarm-attempts/` · `ledger/swarm.jsonl` | claims (pid + host + heartbeat + TTL), attempt counters, one line per claim/launch/done/refused/park/tool-run |
| `archive/` | `--replan` / `--retask` / `retire-foreign` land here — archive, never delete |

## The task model

A task is a small JSON contract — everything one agent needs for one unit:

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
    "dependencies": [{"type": "ExchangeRateProvider", "task_id": "T2-004"}],
    "methods": [{"signature": "midRate(String pair)", "returns": "java.math.BigDecimal"}]
  }
}
```

- `ast_hints` is the contract the T1/T2 twins share **identically**: the package, the
  collaborators pinned to their producing tasks, and the exact method signatures. A tester
  asserts only against it; a coder creates exactly it.
- Shared literals (meter names, routes, config paths) are **tabled, not prose** — one
  owner per name, cited verbatim by every consumer; six emit checks join them. A plan
  that spells the same literal two ways is refused before any session is billed.
- Gates read **typed fields**, never English: the strict flags make `files`/`test_rows`/
  `security`/`installs`/`pairs` the only claim a plan can make.
- Emission goes through the writer CLI only (`watchers/board.py --emit`), which validates
  the full schema; task files must not be dropped into `queue/` by hand.

Alongside tasks, each domain gets machine-gated spec artifacts: `security-spec`
(one authorization row per declared surface, tokens only), `performance-spec`
(budgets with deterministic measurement kinds only), and — only when the description
demands it — `ai-spec` (closed capability vocabulary + mandatory offline model port).

## Quick start

### Prerequisites

- Python 3.9+ (standard library only) and one configured backend: OpenCode or Copilot CLI.
- Docker (only for the MCP scaffold generators; the pipeline checks access and fails fast).
- Java 21 + Maven for the bundled AST/weaver JARs — a fresh clone builds them on first use.

### 1. Add a description and (optionally) run the gauntlet

```bash
# seeds included: 001 banking, 002 telemetry, 003 AI chat (exercises the ai_directive path)
python3 gauntlet/run_gauntlet.py
```

### 2. Launch the watchers — one process per role, any order

`WATCHERS.txt` is the operator launch sheet (one command for all, one terminal per role,
how to stop). The shape:

```bash
export SWARM_BOARD_DIR=/tmp/run1 SWARM_SEED=seed/003_description.md
export SWARM_BACKEND=github SWARM_SUPERVISOR_MODEL=<provider/model> SWARM_MODEL=<provider/model>

# the nine plan watchers
for w in domain-boundary-discovery-specialist domain-context-mapping-specialist \
         agent-strategy-architect agent-database-architect agent-security-architect \
         agent-performance-architect agent-ai-architect agent-planner-architect agent-container; do
  setsid nohup python3 "watchers/$w.py" --watch > "/tmp/run1-$w.log" 2>&1 < /dev/null &
done

# once queue/ holds T1..T4 records: the seven drain watchers (4 LLM + 3 tool)
for w in agent-tester ast-extractor agent-coder code-weaver green-gate agent-evaluator agent-assembly; do
  setsid nohup python3 "watchers/$w.py" --watch > "/tmp/run1-$w.log" 2>&1 < /dev/null &
done
```

`setsid` matters: without it a Ctrl-C kills the watcher *and its billed session* mid-write.
Every watcher echoes `board=… project-root=… backend=…` on its first tick, so a run is
never invisible. Give every run its own `SWARM_BOARD_DIR`: parks are board state.

### 3. Watch status (read-only, bills nothing)

```bash
python3 witness/status.py                  # queue/complete/quarantine + token rollup
python3 watchers/doctor.py                 # every watcher's OWN wake/gate answer at once
python3 watchers/agent-planner-architect.py --status
```

## CLI and environment

Every watcher shares one CLI: `--once` · `--watch [--interval N] [--ticks N]` · `--status`
· `--backend github|opencode` · `--seed FILE` (only discovery reads it). There is no
`--model` flag by design — the model is an operator decision made through the environment.

| Variable | Decides |
|---|---|
| `SWARM_BOARD_DIR` | which board this process reads/writes (default `blackboard/`). One run, one dir. |
| `SWARM_BACKEND` | which profile tree starts an agent id: `.github/agents/*.agent.md` vs `.opencode/agents/*.md` |
| `SWARM_SEED` | the description for seed-reading watchers (`--seed` overrides) |
| `SWARM_SUPERVISOR_MODEL` / `SWARM_MODEL` | the model for the 8 planning roles / for the drain+container roles (empty = the CLI's own default — a 2026-12-03 wave billed 1.7M input tokens because nobody chose) |
| `BLACKBOARD_TMP_BASE` | root of the scratch channel (drafts, digests, slices) — not the board |
| `SWARM_WEAVER_CLASSPATH` / `SWARM_WEAVER_SEMANTIC_MODE` | turn on the weaver jar's javac semantic gate (`warn` default, `fail` to enforce) |

`watchers/board.py` — the ONE writer CLI:

```bash
python3 watchers/board.py --lint draft.json              # single-file law check
python3 watchers/board.py --emit draft.json ...          # validate + queue a batch
python3 watchers/board.py unpark <role> <key> --note ... # lift one park
python3 watchers/board.py retry [ids] [--override-budget]  # restore quarantines (metered)
python3 watchers/board.py tree-report                    # delivered-tree verdict
python3 watchers/board.py migrate-typed <slug> --apply   # old prose drafts -> typed fields, $0
python3 watchers/board.py release-dead                   # free provably-dead claims
python3 watchers/board.py retire-foreign                 # archive projects/ trees of OTHER boards
```

The planner watcher also carries the two plan rungs:
`--replan <slug>` (archive the whole plan of a domain) and `--retask <slug>` (archive only
its stage 1–3 records; strategy, specs and drafts survive and are re-adjudicated under the
current law).

## What the refactors changed

A quick map for readers of older versions of this file — everything above already reflects
these; the items in the left column no longer exist.

| When | Gone | Instead |
|---|---|---|
| 2026-12-02 (ADR-002) | `orchestrators/`, the driver loop, phase-ordered drain | independent watchers + board edges (`dependsOn`, per-family delivery rules); `witness/` kept only the law & plumbing |
| 2026-12-09–10 (M0–M5) | five hand-synced copies of each vocabulary, if/elif stack branching, prose-scraped verdict decisions, two launchers, hand-mirrored profiles | one home per fact: `vocab.json` + `stack-profile.json` as data, renderers for every carrier, typed fields, `backends/launch.py`, generated `.github` mirrors |
| 2026-12-10 | the invisible run (per-process roots, boards inheriting other runs' trees) | run identity on the board: `seed.txt`, `project-root.txt`, `.swarm-run.json` stamp, `retire-foreign` |
| 2026-12-14 (stage-2 refactor) | tools running synchronously inside agent sessions; cross-unit batching (≤4 units per session); prose-marker weave failures; unbounded reopen/restore loops; the Spring-based extractor jar | the three tool watchers + `green-verdicts/`; one claim = one unit; typed `errorCode` routing; the lifecycle ledger; plain-CLI lean JARs (extractor 3.8 MB / ~0.5 s start, weaver atomic + golden-tested) |

## Gauntlet

The pre-flight for the factory itself: seconds of compute instead of hours of live drain
discovering a known bug at session prices. It runs three layers — skill carriers, the
swarm control plane, the engine's decision modules — and hashes the live `blackboard/`
around every suite: **a test that mutates the real board fails the run.**

```bash
python3 gauntlet/run_gauntlet.py            # default layer
python3 gauntlet/run_gauntlet.py --deep     # + every per-law incident suite
python3 gauntlet/run_gauntlet.py --weaver   # + the Java weaver JUnit (needs Maven)
python3 gauntlet/run_gauntlet.py --shuffle  # module-order independence proof
```

| Suite folder | Guards |
|---|---|
| `test_skill_scripts/` | the carriers: writer schemas, run-test-tool normalization, skill-law content, mechanism tables vs the jars on disk |
| `test_swarm_watchers/` | wake predicates of all nine plan watchers, claim races, heartbeat liveness, park/heal + law-fingerprint release, the one-obligation / one-board-root laws |
| `test_plan_gates/` | the emit-gate refusals: plan rules, spec gates, the (z) shared-literal joins, stack-profile behavior (both-sides: profiled ⇒ refuse, unprofiled ⇒ silent) |
| `test_tdd_attribution/` | drain decisions on typed fields, session robustness, and DOC1 (this README's pin block cites only checks that exist) |
| `test_ledger_and_waves/` | the attempt boundary, the wave gate, and the 2026-12-14 stage-2 suites: lifecycle caps (LC), typed tool routing (TR), the coder→weaver→gate watcher chain (S1–S9), phase-3 pins (P) |
| `test_agent_contracts/` | the registry: budgets stated = budgets enforced, profile mirrors, one launcher, vocab derivation |
| `test_board_carriers.py` | every path a carrier teaches resolves onto *the* board, never a frozen default |
| `test_smoke_e2e/` | end-to-end engine smoke shapes |

Two laws keep it honest: **no merge without a case**, and every new law ships
**mutation-proven** — the fix is reverted and exactly its pins must go red (a check that
cannot fail is not a check). The runner prints its own case count; prose never quotes one.

### Gauntlet pins (active)

<!-- pins:begin -->
- Control plane: LF3-LF7 (law fingerprints), OB1-OB6 (one obligation), BR1-BR4 (one board root), LA1-LA4 (one launcher).
- Typed fields and generated mirrors: AG1-AG5, TY1-TY13, QR1.
- Assembly rows and drain watchers: AS1-AS4, DW1-DW6, DOC1 (this block).
- Run identity: BC1-BC2.
- Event-driven stage 2 (2026-12-14): LC1-LC7 (lifecycle caps), TR1-TR8 (typed tool routing), P1-P5 (phase-3 pins).
<!-- pins:end -->

## Where each fact lives (one home, everything else derives)

The 2026-12-09 consolidation gave every shared fact exactly one home; each row retired a
real class of blindness. The most load-bearing ones:

| Fact | Its one home | Derives from it |
|---|---|---|
| Closed spec vocabularies | `architect-practices/<x>-strategy/references/vocab.json` | gate constants + every carrier, rendered by `tools/render_carriers.py` (`--check` fails on drift) |
| Plan-law stack words | `tech-stack/<skill>/stack-profile.json` | `witness/stack_profile.py` + the gates that ask them; an undeclared group = a silent rule |
| Toolchain facts | `witness/stacks.py` | verification, test gate, closure, assembly |
| Identity of the law | `witness/law_fingerprint.py` (SHA over gates + profiles + vocab) | parks and draft sidecars — a gate fix releases parks; a prose tune moves nothing |
| What a role owes | `witness/plan_obligations.obligation()` | each watcher's `wake()` and `gate()` are the same call |
| The board root | `witness/board_paths.py` (`SWARM_BOARD_DIR` at access time) | every settings path, the kernel, status, child sessions |
| Starting a session | `witness/backends/launch.py` | watcher, planner wave, drain — one budget source, one kill ceiling |
| Agent profiles | `.opencode/agents/*.md` (only authored copy) | `tools/render_agents.py` generates the `.github` mirrors, budget lines, stack allow-lists |
| Stage-2 attempt rules | `witness/tdd_stage2.charge_failure()` | the green-gate watcher is the only writer of completion and charges |
| Task lifetime | `blackboard/lifecycle/<id>.json` | caps checked at the one place a session is billed |

## Repository layout

```text
├── watchers/                  # one process per obligation (ADR-002)
│   ├── _lib/                  #   kernel: board seam, facts, locks, records, park, agent loop
│   ├── _stage_agent.py        #   shared body of the 4 LLM stage watchers
│   ├── _tool_agent.py         #   shared body of the 3 tool watchers (ast-extractor, code-weaver, green-gate)
│   ├── board.py               #   the ONE writer CLI (--lint/--emit) + operator verbs
│   ├── doctor.py              #   read-only X-ray driving each watcher's own predicates
│   └── <role>.py × 16         #   9 plan + 4 stage + 3 tool
├── witness/                   # the LAW: gates, schemas, plan creation, TDD engine, backends
│   ├── ddd/ tdd_engine/ test_gate/ task_contract/ task_creation/ backends/   # package families, facades intact
│   ├── lifecycle.py           #   per-task lifetime ledger + hard caps (2026-12-14)
│   ├── tdd_stage2.py          #   the event-driven green phase (coder→weaver→gate chain)
│   ├── red_guard.py           #   sealed reds: scope, vacuity lint, re-run, frozen copies
│   ├── session_policy.py      #   runtime tool-call allowlist per stage session
│   ├── law_fingerprint.py     #   the SHA that decides what re-rolls and what releases parks
│   └── stacks.py · stack_profile.py · vocab_loader.py · …  # the one-home registry of facts
├── gauntlet/                  # regression suites (one folder per layer) + run_gauntlet.py
├── .opencode/agents/          # authored profiles    .github/agents/ = generated mirrors
├── .opencode/skills/          # architect-practices · tech-stack(-architect) · coder/tester/assembly-framework
│                              # · read-write-file-ddd writers · ast/code dispatchers · mcp-server-alternatives
├── tools/                     # render_agents.py · render_carriers.py (mirrors and carriers are DERIVED)
├── ast_tools/ ast_weaver_tools/  # the two Java tools (plain CLI jars)
├── seed/                      # input business descriptions
├── blackboard/                # the shared memory (see table above)
├── projects/                  # generated code, stamped with their board's identity
├── docs/adr · docs/audit      # the design law (002) and the forensics behind the consolidation
├── TDD-AUDIT-REPORT.md        # the 2026-12-14 audit that drove the stage-2 refactor
└── WATCHERS.txt               # operator launch sheet
```

## Status

The gauntlet is the record: `python3 gauntlet/run_gauntlet.py --deep` re-proves on a
throwaway board that every law this document describes still holds. Dated run reports are
deliberately not kept here — a count quoted from one afternoon rots; the suite re-proves
the claim every run.

This remains an **experimental** evaluator: agent runs create files, install dependencies,
and execute builds. Review generated code, migrations, and security decisions before
using any of it for real.
