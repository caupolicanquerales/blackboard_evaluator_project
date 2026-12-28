# Blackboard Evaluator Project

An agent-driven software factory. You drop a business description into `seed/`; a swarm of
AI agents plans it and then drains every unit of work through a strict **red → green → refactor**
TDD loop, producing a running project under `projects/`.

Two principles make it trustworthy:

- **No orchestrator.** Each role is an independent process (a *watcher*). They never call each
  other; they wake each other by leaving validated files on a shared **blackboard**. Kill the
  swarm at any moment and relaunch — the board, not any model's memory, is the record.
- **No agent claim is ever believed.** Every artifact is re-checked by deterministic Python
  gates (the *witness*). Phase transitions need a machine witness, never a self-report.

The whole process is two parts: **planning** generates every task as a machine-checked
contract, and the **TDD machine** executes each one.

- [The two parts at a glance](#the-two-parts-at-a-glance)
- [Part 1 — Planning: from description to tasks](#part-1--planning-from-description-to-tasks)
- [Part 2 — Execution: the TDD machine](#part-2--execution-the-tdd-machine)
- [The task model](#the-task-model)
- [Quick start](#quick-start)
- [CLI and environment](#cli-and-environment)
- [Repository layout](#repository-layout)

---

## The two parts at a glance

```mermaid
flowchart LR
  SEED["<b>seed/*.md</b><br/>business description"]
  subgraph P1["Part 1 · Planning"]
    direction LR
    DISC["discovery"] --> MAP["context mapping"]
    MAP --> STRAT["strategy + scaffold"]
    STRAT --> SPECS["spec wave"]
    STRAT --> PLAN["planner wave"]
    SPECS --> PLAN
    PLAN -->|"engine emits ONE batch"| QUEUE[("<b>queue/</b><br/>typed tasks T0–T4")]
  end
  subgraph P2["Part 2 · TDD execution"]
    direction LR
    DRAIN["test → code →<br/>green → refactor → assembly"] --> PROJ["<b>projects/</b><br/>boot-tested code"]
  end
  SEED --> DISC
  QUEUE --> DRAIN
```

| | **Part 1 — Planning** | **Part 2 — TDD execution** |
|---|---|---|
| **Question it answers** | *What* must be built, in what order, against which contract? | *How* each unit is proven correct before it lands. |
| **Who runs** | 9 LLM watchers (discovery → mapping → strategy → specs → planner → container) | 4 LLM + 3 tool watchers |
| **Output** | A queue of typed task contracts (`blackboard/queue/`) | Delivered code, gated green (`blackboard/complete/` + `projects/`) |
| **Failure cost** | Cheap — the minimal queue gate refuses broken records before any code or test is billed; meaning is judged by the execution gates | Bounded — every stage has a hard attempt cap |

Everything durable lives as **bytes on the blackboard** (`blackboard/`). Order emerges from
wake predicates over those files — stigmergy, like ants following a trail — never from a
schedule anyone issues.

---

## Part 1 — Planning: from description to tasks

Planning turns one business description into a queue of small, typed task contracts. Nothing
is billed that a machine can do: Python mints ids, synthesizes stages, mirrors contracts and
joins cross-context pins **at zero cost**. Only the drafting that a machine cannot do is paid.

```mermaid
flowchart TD
  SEED["seed/*.md<br/>business description"] --> DISC["<b>domain-boundary-discovery-specialist</b><br/>subdomains · bounded contexts<br/>· ubiquitous language · domain events"]
  DISC --> MAP["<b>domain-context-mapping-specialist</b><br/>context map: relationships,<br/>boundary protection, cross-context flows"]
  MAP --> STRAT["<b>agent-strategy-architect</b><br/>execution strategy: modules, layers,<br/>surfaces, persistence, observability<br/>+ the ONE T0 scaffold task"]
  STRAT --> SPECS["<b>spec wave</b> (parallel)<br/>security · performance · AI · database"]
  STRAT --> MAN["<b>agent-database-architect</b><br/>stage-0 migration tasks"]
  SPECS --> PLAN["<b>agent-planner-architect</b><br/>ONE session per bounded context<br/>drafts its task contract"]
  MAN --> PLAN
  PLAN --> BATCH["<b>engine</b> ($0)<br/>claims · repairs · emits ONE batch<br/>minimal gate: schema · ids · graph"]
  BATCH --> QUEUE[("blackboard/queue<br/>T0–T4 records")]
  QUEUE --> CONT["<b>agent-container</b><br/>project scaffold + build file<br/>(Docker MCP generators)"]
```

**What each planning role produces**

| Role | Wakes when | Publishes |
|---|---|---|
| `domain-boundary-discovery-specialist` | a seed exists, no lawful slices | one boundary JSON per subdomain |
| `domain-context-mapping-specialist` | a slice has no lawful map | context map (relationships, boundary protection) |
| `agent-strategy-architect` | maps lawful, strategy missing | execution strategy + the T0 scaffold task |
| `agent-database-architect` | maps + strategy lawful, strategy declares persistence | stage-0 migration tasks |
| `agent-security-architect` | strategy lawful, not waived | `security-spec` (one authorization row per surface) |
| `agent-performance-architect` | strategy lawful | `performance-spec` (deterministic measurement budgets) |
| `agent-ai-architect` | the description carries an `ai_directive` | `ai-spec` (closed capability tokens + offline model port) |
| `agent-planner-architect` | plan ready, nothing queued | one task draft per bounded context (the **wave**) |
| `agent-container` | maps + strategy lawful, an open stage-0 record | project folder, scaffold + build file |

**The wave, in one line.** The planner is the only role whose work is a *wave* rather than a
turn: one session per bounded context (each sees only its own digest slice + the symbol table),
then the **engine** claims each draft, runs bounded repair rounds, and emits the batch once.
The `--emit` gate is deliberately **minimal**: record schema, safe paths, unique ids and a
resolvable acyclic dependency graph — the only things that would break the queue. What a plan
*means* (naming, coverage, wiring) is judged by the execution gates that compile and run it,
never at emit; security-claim findings and unbound sibling anchors are printed as `[advice]`
and never block.

Specs use abstract capability tokens; stack words live in *skills*, never in the law. The
plan gate refuses no shape: an unexpected field or an untabled literal is emitted, and the
drain's typed verdicts — not a prose regex — decide what was wrong.

---

## Part 2 — Execution: the TDD machine

Each business obligation arrives as a **triple** — a stage-1 test task, a stage-2 code task, a
stage-3 refactor task — all pinned to **one** `ast_hints` contract table. The judged can never
edit the judge: the coder cannot touch the test that gates it.

```mermaid
flowchart TD
  T1["<b>agent-tester</b> (LLM)<br/>writes the failing test"] --> SEAL["<b>engine red_guard</b> ($0)<br/>scope-enforced · vacuity-linted<br/>re-run · sealed with test_sha256"]
  SEAL --> AST["<b>ast-extractor</b> (tool)<br/>AST contract from the real tree<br/>+ the test read as AST"]
  AST --> T2["<b>agent-coder</b> (LLM)<br/>emits a payload JSON only —<br/>never touches source"]
  T2 --> WEAVE["<b>code-weaver</b> (tool)<br/>splices payload → tree<br/>weave-results/T2.json"]
  WEAVE -->|"payload invalid<br/>(≤2 free bounces)"| T2
  WEAVE --> GATE["<b>green-gate</b> (tool)<br/>frozen test, one run per tree state"]
  GATE -->|"red (budget left)"| T2
  GATE -->|"green"| DONE[("complete/")]
  DONE --> T3["<b>agent-evaluator</b> (LLM)<br/>refactor, re-greened both sides"]
  T3 --> T4["<b>agent-assembly</b> (LLM)<br/>boot gate + probes"]
  T4 --> TERM["terminal suite re-run at every exit<br/>[tree] GREEN · RED · NEVER-BOOTED"]
```

**What each step guarantees**

- **Red is the engine's proof, not the tester's.** `red_guard` confines the session to test
  files, rejects vacuous tests, re-runs the suite itself, and freezes a copy of the test.
- **The coder is session-only.** It emits a payload; the weaver owns the tree. Weaver failures
  route by the jar's **typed `errorCode`** (never prose): a bad payload bounces the coder for
  free; a target/environment fault parks as a blocker and charges nobody.
- **The green gate is one wave.** While sibling payloads are pending it defers; once woven, one
  suite run per tree fingerprint decides, and verdicts are memoized. It is the **only** writer
  of the stage-2 completion move and the attempt charge.
- **Reopens are requests, not moves.** A broken delivered contract files `reopen/<id>.json`;
  the owner's watcher consumes it, capped by the lifecycle ledger.
- **Stage 4 is gate-only.** A boot claim is never trusted: the engine re-runs the scaffold's
  smoke test with structural probes (composition-root visibility, request-path evidence).

### Stages at a glance

| Stage | Agent | Kind | Owns |
|---|---|---|---|
| 0 | `agent-container` | tool/MCP | project scaffold + build file |
| 1 | `agent-tester` | LLM | the failing test (then frozen) |
| 2 | `agent-coder` + `code-weaver` + `green-gate` | LLM + 2 tools | implementation, woven and gated green |
| 3 | `agent-evaluator` | LLM | refactor under the same frozen test |
| 4 | `agent-assembly` | LLM | runtime wiring, boot gate |

The three **tool** watchers (`ast-extractor`, `code-weaver`, `green-gate`) run no model. They
share `watchers/_tool_agent.py`: same wake→claim→run→gate loop, but the "session" is a
subprocess. Every run is a `tool-run` line in the ledger.

### Budgets are bounded

No path loops forever: a unit is capped per contract *and* over its whole life
(`MAX_TDD_RETRIES` = 3 coder attempts, `MAX_SESSIONS_PER_TASK` = 8 billed sessions across all
stages, 2 free weave-reject bounces). At the cap the unit quarantines to `error/`. Arithmetic
is never billed; only what a machine cannot write is.

---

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
    "dependencies": [{"type": "ExchangeRateProvider", "task_id": "T2-004"}],
    "methods": [{"signature": "midRate(String pair)", "returns": "java.math.BigDecimal"}]
  }
}
```

`ast_hints` is the contract the T1/T2 twins share **identically** (the engine mirrors the
code-side table onto the test side): package, collaborators pinned to their producing tasks,
and exact method signatures. A tester asserts only against it; a coder creates exactly it.
`intent` is free text — an unchecked comment the plan gate never judges. Tasks are only ever
queued through the writer CLI (`watchers/board.py --emit`), which validates the record schema,
the ids and the dependency graph.

---

## Quick start

**Prerequisites.** Python 3.9+ (stdlib only); one configured backend (OpenCode or Copilot CLI);
Docker only for the MCP scaffold generators; Java 21 + Maven for the bundled AST/weaver JARs.

**1. Run the gauntlet** — the factory's own pre-flight, and the reason a refactor of
the engine is safe. It replays every failure class the live runs ever exposed on
throwaway boards: deterministic, seconds of compute, zero billed sessions. A law that
silently stopped holding is caught here instead of mid-drain at agent-session prices.
Add `--deep` after any `witness/` change. Design, layers and flow position:
[`gauntlet/README.md`](gauntlet/README.md).

```bash
python3 gauntlet/run_gauntlet.py            # add --deep after any witness/ change
```

**2. Launch the watchers** — one process per role, any order. `WATCHERS.txt` is the full
operator launch sheet. The shape:

```bash
export SWARM_BOARD_DIR=/tmp/run1 SWARM_SEED=seed/003_description.md
export SWARM_BACKEND=opencode SWARM_SUPERVISOR_MODEL=<provider/model> SWARM_MODEL=<provider/model>

# Part 1 — the nine plan watchers
for w in domain-boundary-discovery-specialist domain-context-mapping-specialist \
         agent-strategy-architect agent-database-architect agent-security-architect \
         agent-performance-architect agent-ai-architect agent-planner-architect agent-container; do
  setsid nohup python3 "watchers/$w.py" --watch > "/tmp/run1-$w.log" 2>&1 < /dev/null &
done

# Part 2 — the seven drain watchers (4 LLM + 3 tool), once queue/ holds T1..T4 records
for w in agent-tester ast-extractor agent-coder code-weaver green-gate agent-evaluator agent-assembly; do
  setsid nohup python3 "watchers/$w.py" --watch > "/tmp/run1-$w.log" 2>&1 < /dev/null &
done
```

`setsid` matters: without it a Ctrl-C kills the watcher *and its billed session* mid-write. Give
every run its own `SWARM_BOARD_DIR` — parks are board state.

**3. Watch status** (read-only, bills nothing):

```bash
python3 witness/status.py        # queue / complete / quarantine + token rollup
python3 watchers/doctor.py       # every watcher's own wake/gate answer at once
```

---

## CLI and environment

Every watcher shares one CLI: `--once` · `--watch [--interval N] [--ticks N]` · `--status` ·
`--backend github|opencode` · `--seed FILE`. There is deliberately no `--model` flag — the model
is an operator decision made through the environment.

| Variable | Decides |
|---|---|
| `SWARM_BOARD_DIR` | which board this process reads/writes (default `blackboard/`). One run, one dir. |
| `SWARM_BACKEND` | which profile tree starts an agent id (`.opencode/` vs `.github/`) |
| `SWARM_SEED` | the description for seed-reading watchers |
| `SWARM_SUPERVISOR_MODEL` / `SWARM_MODEL` | model for the 8 planning roles / the drain roles (empty = the CLI's default) |
| `BLACKBOARD_TMP_BASE` | root of the scratch channel (digests, slices, drafts) — not the board. Left unset, the planner's context drafts live in `<board>/drafts/` and the stage-0 task drafts in `<board>/drafts/tasks/`, so they survive a reboot and never cross boards |
| `SWARM_WEAVER_CLASSPATH` / `SWARM_WEAVER_SEMANTIC_MODE` | turn on the weaver jar's javac semantic gate |

`watchers/board.py` is the **one** writer CLI: `--lint` · `--emit` · `unpark` · `retry` ·
`tree-report` · `release-dead` · `retire-foreign` · `isolate-domain`. The planner additionally
carries `--replan <slug>` (archive a whole plan) and `--retask <slug>` (archive only its
stage 1–3 records).

---

## Repository layout

```text
├── watchers/                  # one process per obligation
│   ├── _lib/                  #   kernel: board seam, facts, locks, records, park, agent loop
│   ├── _stage_agent.py        #   shared body of the 4 LLM stage watchers
│   ├── _tool_agent.py         #   shared body of the 3 tool watchers
│   ├── board.py               #   the ONE writer CLI (--lint/--emit) + operator verbs
│   ├── doctor.py              #   read-only X-ray of every watcher's predicates
│   └── <role>.py × 16         #   9 plan + 4 stage + 3 tool
├── witness/                   # the LAW: gates, schemas, planning, TDD engine, backends
│   └── README_witness.md      #   design, mechanisms and reasons of the law (start here)
│   ├── ddd/                   #   discovery, context mapping, strategy, specs
│   ├── task_creation/         #   claim, lint, batch emit, refusal routing, wiring
│   ├── tdd_engine/ test_gate/ #   the drain decisions and the green verdict
│   ├── task_contract/ backends/   # record schema · session launch
│   ├── tdd_stage2.py          #   the event-driven green phase (coder→weaver→gate)
│   ├── red_guard.py           #   sealed reds: scope, vacuity lint, re-run, frozen copies
│   └── lifecycle.py           #   per-task lifetime ledger + hard caps
├── gauntlet/                  # regression suites (run_gauntlet.py) — proves the factory
├── .opencode/agents/          # authored profiles (`.github/agents/` are generated mirrors)
├── .opencode/skills/          # tech-stack + role skills: where stack vocabulary lives
├── tools/                     # render_agents.py · render_carriers.py (mirrors are DERIVED)
├── ast_tools/ ast_weaver_tools/  # the two Java tools (plain CLI jars)
├── seed/                      # input business descriptions
├── blackboard/                # the shared memory: domain/ context-map/ queue/ complete/
│                              #   red-phase/ ast-context/ coder-changes/ weave-results/
│                              #   green-verdicts/ attempts/ lifecycle/ ledger/ …
├── projects/                  # generated code, stamped with their board's identity
└── WATCHERS.txt               # operator launch sheet
```

**Dependency direction is the architecture:** `watchers → witness → board bytes`. `witness`
never imports `watchers`; skills are read as data. Adding a new tech stack is data + prose (a
skill folder with a `stack-profile.json`) — never a Python edit.

---

## Status

The gauntlet is the record. It is the factory's own regression suite, and it sits
**before** the production flow, never inside it: the same witness law and watcher
bodies the live swarm runs are driven here on hermetic temp boards — one world per
process, settings redirected before any test imports, the working `blackboard/`
hashed around every suite so a test that touches it fails even when its own cases
pass. `python3 gauntlet/run_gauntlet.py --deep` re-proves that every law this document
describes still holds; `--shuffle` proves the suites need nothing from each other.
What it deliberately does not judge is the model: a mocked agent proves the mock, so
prompt quality is the other leg — `gauntlet/bench_live.py` runs the real backend on a
benchmark seed and grades the deterministic final state (gate verdicts, queue schema,
storm ratio, cost-per-phase from the ledger). Two laws keep the suite honest — **no
merge without a case**, and every new law ships **mutation-proven** (revert the fix
and exactly its pins must go red). The full design and layer map:
[`gauntlet/README.md`](gauntlet/README.md).

### Gauntlet pins (active)

<!-- pins:begin -->
- Control plane: LF3-LF7 (law fingerprints), OB1-OB6 (one obligation), BR1-BR4 (one board root), LA1-LA4 (one launcher).
- Generated mirrors: AG1-AG5.
- Assembly rows and drain watchers: AS1-AS4, DW1-DW6, DOC1 (this block).
- Run identity: BC1-BC2.
- Event-driven stage 2: LC1-LC7 (lifecycle caps), TR1-TR8 (typed tool routing), P1-P5 (phase-3 pins).
- Bounded wave review: RV0-RV4 (one outcome pass, replan once, quarantine once, then silence).
<!-- pins:end -->

This remains an **experimental** evaluator: agent runs create files, install dependencies, and
execute builds. Review generated code, migrations, and security decisions before using any of it
for real.
