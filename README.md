# Blackboard Evaluator Project

An agent-driven software factory. A business description in `seed/` becomes a
machine-checked plan, a dependency-ordered task queue, and a generated project under
`projects/`. The implementation units pass through a bounded **test → code → green gate →
refactor → assembly** lifecycle.

The architecture is intentionally split between:

1. **the control plane** — deterministic Python under `witness/`;
2. **the process plane** — independent watchers under `watchers/`;
3. **the agent plane** — authored profiles and skills under `.opencode/` and `.github/`;
4. **the tool plane** — AST extraction, code weaving, tests, and build tools;
5. **the data plane** — every durable fact on the board under `blackboard/`.

The system is not a central orchestrator. Each watcher owns one obligation predicate and
communicates with other watchers only through validated board files.

## Design summary

```mermaid
flowchart LR
  SEED["seed/*.md<br/>business description"]

  subgraph CP["Control plane: witness/"]
    LAW["schemas · validation · budgets<br/>routing · attribution · state transitions"]
  end

  subgraph PLAN["Planning watchers"]
    D["domain discovery"] --> M["context mapping"]
    M --> S["strategy + scaffold"]
    S --> X["security · performance · AI · database specs"]
    X --> P["context planner wave"]
    P --> Q[("blackboard/queue/<br/>T0-T4 task contracts")]
  end

  subgraph EXEC["Execution watchers"]
    T1["T1 tester"] --> R["sealed red"]
    R --> AST["AST/test contract"]
    AST --> T2["T2 coder payload"]
    T2 --> W["code weaver"]
    W --> G["green gate"]
    G --> T3["T3 evaluator"]
    T3 --> T4["T4 assembly"]
  end

  SEED --> D
  Q --> T1
  LAW -. judges every boundary .-> PLAN
  LAW -. judges every boundary .-> EXEC
  EXEC --> OUT["projects/<br/>tested and boot-gated code"]
```

### Non-negotiable design rules

- **The artifact is the record.** A phase is complete when its board artifact passes a
  deterministic gate, not because an agent reports completion.
- **The lock is the claim.** Watchers race through O_EXCL lock files; one holder runs.
- **The board is durable memory.** A watcher can die and restart without relying on model
  memory.
- **Dependencies are data.** Wake order emerges from file state and task dependencies.
- **The witness does not trust sessions.** Tests, builds, boot probes, task contracts, and
  output schemas are independently checked.
- **Stack shape belongs in the law; stack vocabulary belongs in profiles.** Ecosystem
  commands live in `witness/stacks/`; framework-specific words and assembly facts live in
  skill `stack-profile.json` files.
- **Every expensive loop is bounded.** Attempts, sessions, reopens, restores, bounces, tool
  reruns, lock claims, planner repairs, and outcome review all have persisted limits.
- **Tools own syntax.** The witness consumes normalized tool fields. Compiler/framework
  phrase parsing belongs in carrier tools such as `run-test-tool.py`, not in the engine.
- **A shared contract has ONE authority.** Where two sides must agree on a vocabulary or a
  machine-verified edit, one module owns it and the gauntlet cross-checks every implementation
  against it, so a divergence (a coder shape a weaver rejects, a scaffold with no manifest tool,
  a kind one language accepts) fails cheap at the gauntlet instead of stalling a live run. The
  current authorities are: `base_weaver.py` (the coder→weaver payload kind + supertype floor),
  each scaffold skill's sanctioned coordinate-append tool, and `witness/task_contract` (the
  closed `ast_hints` vocabulary). None of them names a language or framework.

## 1. The blackboard data model

`blackboard/` is the only durable coordination plane. With no `SWARM_BOARD_DIR`, the
repository board is used. A separate run can point the whole swarm at another directory.

Important areas:

| Area | Meaning |
|---|---|
| `seed.txt`, `project-root.txt` | This run's seed and generated-project root |
| `domain/`, `context-map/` | Bounded-context discovery and context map |
| `execution-strategy/`, spec folders | Strategy and security/performance/AI/database facts |
| `drafts/` | Paid planner work that survives process restarts |
| `queue/` | Open task contracts |
| `complete/`, `error/` | Accepted or quarantined tasks |
| `red-phase/` | Executed, engine-sealed red test records |
| `ast-context/` | Extracted production/test contract for the coder |
| `coder-changes/` | Stage-2 JSON payloads; the coder does not edit production |
| `weave-results/` | Typed result of the code-weaver |
| `green-verdicts/` | Green-gate decision and completion evidence |
| `evaluate-results/` | Stage-3 final-test result |
| `attempts/`, `lifecycle/` | Per-contract and lifetime attempt accounting |
| `locks/`, `parked/`, `swarm-attempts/` | Process claims, blockers, and watcher ceilings |
| `ledger/` | Append-only operational history |
| `gate-cache/`, `snapshots/`, `weave-baseline/` | Reuse, rollback, and consistency state |

Board paths resolve at access time through `witness/board_paths.py` and the dynamic
attributes in `witness/settings.py`. A watcher or session launched after
`SWARM_BOARD_DIR` is changed sees the same board as its parent; paths are not frozen at
module import.

## 2. Planning architecture

Planning converts the seed into one dependency-respecting task batch.

```mermaid
flowchart TD
  SEED["seed description"]
  BD["domain-boundary-discovery-specialist"]
  CM["domain-context-mapping-specialist"]
  ST["agent-strategy-architect"]
  DB["agent-database-architect"]
  SC["security / performance / AI architects"]
  PL["agent-planner-architect<br/>one session per bounded context"]
  LAW["task_creation + ddd + task_contract"]
  Q[("queue/T0-T4")]
  CO["agent-container<br/>scaffold + build manifest"]

  SEED --> BD --> CM --> ST
  ST --> DB
  ST --> SC
  DB --> PL
  SC --> PL
  PL --> LAW --> Q --> CO
```

### Planning roles

| Role | Output |
|---|---|
| discovery specialist | Domain slices, ubiquitous language, invariants, and events |
| context mapping specialist | Context relationships and boundary protection |
| strategy architect | Execution strategy and the T0 scaffold task |
| database architect | Concrete migration/scaffold tasks when persistence is declared |
| security architect | Threat/security duties and authorization matrix |
| performance architect | Measured performance duties |
| AI architect | AI capability contract, only when the seed carries an AI directive |
| planner architect | Per-context task draft |
| container agent | Scaffolded project and build/dependency manifest |

### Planning is a wave, not a single prompt

The planner receives a bounded context digest and drafts one context at a time. Parallel
context sessions are independent; the root/shared singleton pass remains serialized.
The engine then:

- claims each draft;
- fingerprints its plan inputs and the judging law;
- repairs bounded refusal classes;
- resolves anchors and producer references;
- synthesizes the T1/T2/T3 task relationships where required;
- mirrors the shared T1/T2 `ast_hints` contract;
- wires manifest edges and dependencies;
- emits one validated batch.

The planning gate is deliberately minimal. It refuses facts that make a queue impossible
to execute:

- missing required record fields;
- unsafe paths;
- duplicate or malformed ids;
- invalid stage/agent/kind combinations;
- dangling dependencies;
- cycles;
- illegal typed task structure.

Unexpected domain structure is not refused because a model paraphrased it. Meaning is
ultimately judged by build, test, and boot gates. Advisory findings such as incomplete
security prose are surfaced but do not replace deterministic evidence.

### Core planning modules

| Component | Responsibility |
|---|---|
| `witness/ddd/` | Discovery, maps, strategy, specs, digests, build coordinates |
| `witness/task_creation/` | Claim, draft state, bounded repair, wiring, graph emit |
| `witness/task_contract/` | Task identity, schema, signals, typed fields |
| `witness/plan_obligations.py` | One wake/gate predicate per planning role |
| `witness/spec_contracts.py` | Registry for spec roles |
| `witness/stack_profile.py` | Reads framework vocabulary from stack profiles |
| `witness/artifact_schemas.py` | Schemas derived from live gate constants |

## 3. Task model

A task is a small, durable contract. An example:

```json
{
  "id": "T2-007",
  "targetAgent": "agent-coder",
  "stage": 2,
  "kind": "code",
  "project": "chat-service",
  "dependsOn": ["T1-007"],
  "path": "app/domain/chat_session.py",
  "export": "ChatSession",
  "intent": "Implement the chat session aggregate contract.",
  "ast_hints": {
    "dependencies": [
      {"type": "Clock", "task_id": "T2-004"}
    ],
    "methods": [
      {"signature": "append(message: Message) -> None"}
    ]
  }
}
```

Stages:

| Stage | Role | Durable output |
|---|---|---|
| T0 | container | scaffold, build file, manifest |
| T1 | tester | test and sealed red record |
| T2 | coder + deterministic tools | production source |
| T3 | evaluator | refactor result |
| T4 | assembly | booted/wired application |

`ast_hints` is the shared executable intent between T1 and T2. Producers, method
signatures, dependencies, references, and other stack-agnostic contract fields are
joined by the engine; `intent` is descriptive and is not used as a semantic verdict.

The key set is **closed** (`witness/settings.py`: `AST_HINT_KEYS` +
`AST_HINT_OPTIONAL_KEYS`). Beyond `package`/`implements`/`dependencies`/`methods` it carries the
typed tables the gates read first:

| Key | Meaning |
|---|---|
| `record` | `[{name, type?, null?, default?, semantics?}]` — the declared field shape of a **data-only unit** (domain event, value object, immutable record, DTO). It mirrors `methods` onto the T1 twin and is the tester's oracle when there are no boundary methods; `default` is any JSON value. |
| `test_rows` | `[{ref, case}]` — a security row a unit's test proves; `case` ∈ `cross-owner` (IDOR) or `asserts` (the duty's observable effect: redaction, ciphertext, refusal). Required for every owned authorization row **and** for every security duty a stage-2 unit realizes. |
| `security` | `[{ref, capability}]` — the duties a unit enforces, by spec token. |
| `meters` / `routes` / `config` / `files` / `installs` | the shared-literal tables (rule z). |

A unit whose interface is data, not behavior, declares it with `record`; the engine refuses a
unit with neither `methods` nor `record` (no oracle to fail on). See the planner contract in
`.opencode/skills/architect-practices/task-decomposition-dag/QUICKREF.md`.

## 4. Execution architecture

Execution is event-driven. The four stage agents and three deterministic tool watchers
run independently.

### T0 — scaffold

`agent-container` handles the queued scaffold/build-manifest record. Stack-specific
MCP skills can generate Spring Boot, FastAPI, or NestJS projects. The resulting source
tree and build manifest become the stage-2/green-gate inputs.

A **build-manifest augmentation duty** (an existing manifest plus owed `build_coordinates`) is
different work from generation, and it must never be a hand-edit: **every scaffold skill ships one
sanctioned, machine-verified, self-reverting coordinate-append tool** and the agent runs only that.

| Stack | Manifest | Sanctioned tool |
|---|---|---|
| Spring Boot | `pom.xml` | `mcp-server-springboot/repin-parent.py --add group:artifact[:scope]` |
| FastAPI | `requirements.txt` | `mcp-server-fastapi/append-requirements.py --add "<requirement>"` |
| NestJS | `package.json` | `mcp-server-nestjs/append-package.py --add "<name[@version][:scope]>"` |

Each idempotently adds missing coordinates, validates the result (PEP 508 / valid JSON / Maven
coordinates), confirms every owed row is present, and **restores the original bytes on any
failure** — so the board never inherits an unproven manifest. The gauntlet (`sec_manifest.py`)
fails if any scaffold skill lacks such a tool or stops advertising it, so a new stack cannot
silently reintroduce a build-manifest deadlock.

### T1 — red test

`agent-tester` writes test code and invokes the test carrier. `red_guard` then:

1. verifies the session touched only test scope;
2. rejects vacuous or wrong-reason reds;
3. reruns the test itself;
4. freezes the test bytes;
5. stamps `engine_verified`, `test_sha256`, and the command in the red record.

### AST/test-contract extraction

`ast-extractor` invokes `.opencode/skills/ast-dispatcher/ast-dispatcher.py`.

The dispatcher:

- discovers language builders at runtime;
- joins the T1 queue record, producer task, and red result;
- runs a native extractor when available;
- otherwise derives a test contract from the frozen test.

Current support is asymmetric:

- **Java:** uses the bundled AST extractor JAR when its builder resolves it.
- **Python:** uses `ast_extractor_python` for native class/module and greenfield test
  contract extraction.
- **TypeScript and Go builders:** do not currently provide a native AST executable; the
  dispatcher can still produce the test-derived contract path.

The Python extractor is fully integrated into the normal event-driven route:

```text
watchers/ast-extractor.py
  -> witness/dispatchers.py
  -> .opencode/skills/ast-dispatcher/ast-dispatcher.py
  -> builders/python.py
  -> ast_tools/ast_extractor_python
  -> blackboard/ast-context/<T1>.json
```

For an existing production type, the Python builder runs:

```text
ast-extractor-python --src-dir <project/src-or-root>
  --target-class <dotted.class-or-module> --target-method <name>
```

For a greenfield unit, it runs:

```text
ast-extractor-python --test-file <frozen-test> --target-type <Type>
```

The Python builder prefers the tool's local `.venv`, then an installed
`ast-extractor-python` entrypoint. `AST_PYTHON_TOOL_ROOT=ast_tools/ast_extractor_python`
points the dispatcher at the repository tool. `tdd_stage2.tool_sha("ast")` includes the
Python extractor's `.py` and `pyproject.toml` bytes, so changing the extractor makes an
existing `ast-context/` record stale rather than silently reusing it.

The watcher itself remains generic: `ast-extractor.py` does not contain Python or Java
selection logic. The dispatcher builder registry owns that language decision.

That result is written to `ast-context/`, fingerprinted against its inputs, and consumed
by the coder.

### T2 — coder payload

`agent-coder` does not directly own production files. Its only delivery is
`coder-changes/<T2>.json`.

The payload can use:

- ordered `operations[]`: `ADD`, `PATCH`, `REPLACE`, `REMOVE`, `RENAME`;
- unordered `members[]`;
- `declarations[]`;
- imports, decorators/annotations, bases, and language-specific metadata;
- the legacy method/body fields retained for Java compatibility.

The writer schema accepts extra producer bookkeeping but the code-weaver dispatcher owns
the source mutation.

The **payload shape vocabulary is a single shared contract**, not a per-tool convention.
`code-weaver-dispatcher/builders/base_weaver.py` owns `CANONICAL_UNIT_KINDS` and the supertype
field (`extends`/`bases`), and the dispatcher validates every payload against it **before
selecting a weaver** (`payload_shape_problem`). The vocabulary is a **floor, not a ceiling**: it
names only stack-neutral shapes (`class`, `dataclass`, `pydantic_model`, `interface`/`protocol`/
`port`, `function`/`method`, `router_endpoint`, `exception`, and the DDD data kinds `record`/`event`/
`value_object` that mirror the plan's `ast_hints.record`); a language-specific kind (`enum`, `struct`,
`sealed`) falls through to that language's weaver. `sec_payload.py` cross-checks that the dispatcher
enforces this authority and that every implemented weaver accepts the whole floor, so a coder shape
a weaver would reject (the divergence that once made `kind:"interface"`/`extends` bounce) fails at
the gauntlet, not in a live run.

### T2 — deterministic code weaving

```mermaid
flowchart LR
  CW["watchers/code-weaver.py"]
  D["witness/dispatchers.py"]
  CD["code-weaver-dispatcher.py"]
  REG["language builders registry"]
  J["ast_weaver_java"]
  P["ast_weaver_python"]
  TREE["generated project tree"]

  CW --> D --> CD --> REG
  REG -->|Java| J
  REG -->|Python| P
  J --> TREE
  P --> TREE
```

The outer process is:

1. `code-weaver.py` claims the payload and the project lock.
2. `tdd_stage2` fingerprints the payload and current tree.
3. `dispatchers.py` restores a stale weave to the baseline when necessary.
4. The dispatcher selects a builder by explicit payload language or project detection.
5. The selected weaver executes and emits one JSON result.
6. The watcher records `applied`, `no_op`, `payload_invalid`,
   `rejected_charged`, or `blocked`.

#### Java weaver

`ast_weaver_java` is a JavaParser/Javac CLI. It accepts the Java coder payload directly,
preserves targeted source ranges where possible, supports a classpath semantic gate, and
accepts exit `0` for applied and `2` for idempotent no-op.

The Java builder can build the JAR automatically from its Maven/Gradle project when the
artifact is absent.

#### Python weaver

`ast_weaver_python` is a Python 3.11+ LibCST CLI for Python and FastAPI. It supports:

- module, class, function, async function, and method operations;
- **greenfield units**: creates the target file and any missing parent package directories, and
  materializes a brand-new class container from the payload (supertypes, decorators);
- the **legacy single-method payload** the coder emits (`method`/`signature`/`returns`/`body` +
  `extends`/`annotations`), routing a class container's method into the class and a plain factory
  to module scope;
- data kinds (`record`/`event`/`value_object`/`dataclass`/`pydantic_model`) and Protocol ports
  (`interface`/`protocol`/`port`, whose methods may omit `self`);
- **import normalization**: full statements or dotted shorthand (`"asyncio"`, `"dataclasses.field"`);
- same-module import merging;
- strict UTF-8 and line-ending preservation;
- atomic writes and per-file locks;
- syntax, ruff, and optional mypy/venv gates (the semantic gate self-skips when the project has no
  mypy);
- baseline-diff fairness for pre-existing diagnostics.

The Python builder resolves the source tool from `WEAVER_PYTHON_TOOL_ROOT`, using its
`.venv` when present, then falls back to an installed `ast-weaver-python`.

Go and YAML builders are registered but currently remain unsupported at this
source-weaving boundary; TypeScript follows its registered builder's availability.
Unsupported stacks fail as infrastructure (`no_builder` or `stack_unsupported`), never as
a coder defect.

### Typed tool failure routing

Routing uses `weave.errorCode`, `category`, and dispatcher `fault`; it does not infer the
answer from prose.

| Result | Owner |
|---|---|
| `PAYLOAD_INVALID` | coder: free bounce, capped |
| syntax/structural `GATE_FAILED` | coder: payload rejection |
| semantic `GATE_FAILED` | coder: charged attempt |
| target or I/O failure | tool/environment blocker |
| missing/timeout/crash builder | infrastructure blocker |
| no-op | successful idempotent re-weave |

Tool identity includes both the dispatcher sources and the Python/Java weaver input. A
tool fix therefore makes an earlier rejection stale and eligible for re-judgment.

### Green gate

`green-gate` is the only writer of the stage-2 completion move and the stage-2 attempt
charge. It waits for sibling payloads when a shared build wave requires them, reruns the
frozen test, memoizes by tree fingerprint, and either:

- moves the unit to `complete/`;
- charges a red attempt and feeds the failure back to the coder;
- defers on a missing producer/dependency;
- parks on an environment/tool fault.

The test command is normalized by `.opencode/skills/tester-framework/run-test-tool.py`.
Its output schema carries typed findings, including missing symbols/packages, member
demands, problem kinds, test failures, and stack frames.

The runner is the **shared test carrier for every stack** (pytest, `./mvnw`, npm, go), so it
absolutizes its working directory (`--cwd`, or the module caller's root) before resolving the
project interpreter or a relative program like `./mvnw`. A relative `--cwd` used to make a real
venv look missing and return a spurious `EXEC_ERROR`/`not_run` — which the tester's pair-heal then
deleted as an unsealed red. Because the engine only treats an executed, engine-verified red/green as
a fact, this resolution is verified directly (`sec_payload.py` F-checks).

### T3 — refactor

`agent-evaluator` may refactor the implementation but cannot change the frozen judge.
`refactor_audit` records what actually changed, and the evaluator's final result must be
green under the same frozen test contract.

### T4 — assembly

`agent-assembly` closes runtime wiring gaps. The deterministic assembly gate then uses
the selected stack profile to find:

- the composition root;
- migration/schema wiring;
- a smoke or boot test;
- request-path evidence.

The application is not complete because an agent says it booted. The boot/smoke test must
run and structural probes must pass.

## 5. Watcher runtime architecture

There are 16 role watchers:

- 9 planning LLM watchers;
- 4 execution LLM watchers;
- 3 deterministic tool watchers.

`board.py` and `doctor.py` are operator utilities rather than independently run roles;
`_lib/` and `_stage_agent.py` / `_tool_agent.py` are support layers, not watchers.

Every role reuses the common process kernel:

```text
obligation -> claim lock -> read facts -> session/tool run -> gate -> record/park
```

| Runtime layer | Files |
|---|---|
| shared mechanics | `watchers/_lib/` |
| stage-agent base | `watchers/_stage_agent.py` |
| deterministic tool base | `watchers/_tool_agent.py` |
| lifecycle/session law | `witness/lifecycle.py`, `attempt_ledger.py`, `locks.py` |
| backend launch | `witness/backends/` |

### Session and profile ownership

The two supported profile trees are:

- `.opencode/agents/` for OpenCode;
- `.github/agents/` for GitHub Copilot.

`.github/agents/*.agent.md` files are generated mirrors of authored `.opencode/agents/`
profiles. `tools/render_agents.py --check` verifies synchronization.

Before billing a session, the launcher:

- resolves the exact backend profile;
- validates its write grants and header;
- applies the model policy;
- builds the backend command;
- enforces the session's tool/write scope;
- records launch and usage evidence;
- kills the whole child process group when the ceiling is reached.

### Tree-lock scheduling

One `stage-project.<project>` lock serializes every mutation and test run on a generated tree. The
long LLM stage roles (tester, evaluator, assembly) hold it for the whole session, while the fast
deterministic tools (weave, extract, green run) need it only for sub-second operations. A tool that
must wait raises a short-lived **awaiting marker** (`witness/locks.py`: `mark_await`/`is_awaited`,
self-expiring after `AWAIT_FRESH`); a stage role defers its re-claim for at most `TOOL_YIELD_WAIT`
while the marker is fresh. This gives the sub-second tool a reliable window instead of starving
behind a tester that re-claims the instant it releases — the difference between woven code and a
silent stall. It is pure scheduling (no language is named, no per-unit outcome changes) and is
pinned by `sec_payload.py` (E-checks).

## 6. Stack neutrality

The engine separates three kinds of stack information.

### `witness/stacks/`: ecosystem/toolchain facts

Adapters provide:

- build markers and wrappers;
- compile/typecheck commands;
- scoped and suite test commands;
- source/test suffixes;
- build output and skip directories;
- import-gap normalization;
- smoke-test discovery;
- dependency declaration readers where available.

Current registered ecosystems include JVM/Maven/Gradle, Python, Node/TypeScript,
Go, Rust, and Flutter-shaped adapters. Registration is discovered from modules; the
engine does not import one stack by name.

### `stack-profile.json`: framework/architecture vocabulary

One profile per supported framework owns:

- language aliases;
- source/config roots;
- migration conventions;
- writable document suffixes;
- reserved names and type-name shapes;
- composition-root markers;
- schema runner markers;
- request/e2e evidence;
- assembly skill linkage.

Current complete profiles cover Java/Spring Boot, Python/FastAPI, and TypeScript/NestJS.

### `.opencode/skills/`: prompt and carrier behavior

Skills are data and carrier scripts, not imported engine modules. They hold:

- stack-specific architecture guidance;
- testing and coder rules;
- security/performance/AI mappings;
- scaffold MCP procedures;
- writer/readers and deterministic carrier tools.

## 7. Safety, caps, and recovery

The system persists every bound:

- at most 3 stage-2 coder attempts per contract;
- at most 8 billed sessions per task over its lifetime;
- at most 2 free weaver rejection bounces;
- bounded planner repair and redraft rounds;
- bounded tool reruns;
- bounded lifecycle grants, reopens, and restores;
- lock TTLs with heartbeat and dead-holder takeover;
- project-scoped locks for source-tree mutation.

On a hard cap, the task is quarantined to `error/`. Recovery is explicit through the
board CLI; it is never a silent budget reset.

Useful operator controls:

```bash
python3 watchers/board.py --lint FILE
python3 watchers/board.py --emit FILE...
python3 watchers/board.py unpark ROLE KEY --note "reason"
python3 watchers/board.py release-dead
python3 watchers/board.py retry [ids...] [--override-budget]
python3 watchers/board.py tree-report
python3 watchers/board.py retire-foreign --apply NAME...
python3 watchers/board.py isolate-domain PROJECT --apply --note "reason"
python3 watchers/agent-planner-architect.py --replan SLUG
python3 watchers/agent-planner-architect.py --retask SLUG
```

## 8. Verification architecture

The `gauntlet/` is the factory's regression pre-flight. It exercises the same witness
and watcher code against hermetic boards and proves that the live `blackboard/` remains
unchanged.

```bash
python3 gauntlet/run_gauntlet.py
python3 gauntlet/run_gauntlet.py --deep
python3 gauntlet/run_gauntlet.py --weaver
python3 gauntlet/run_gauntlet.py --shuffle
```

| Change type | Required verification |
|---|---|
| normal repository change | default gauntlet |
| `witness/` or dispatcher/law change | `--deep` |
| Java weaver change | `--weaver` |
| prompt/profile/model behavior | `gauntlet/bench_live.py` |

The Python weaver has its own checks:

```bash
cd ast_weaver_tools/ast_weaver_python
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/ruff check src tests
.venv/bin/mypy src
.venv/bin/pytest -q
```

The Python extractor has the same standalone verification shape:

```bash
cd ast_tools/ast_extractor_python
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/ruff check src tests
.venv/bin/mypy src
.venv/bin/pytest -q
```

The deep gauntlet also contains a hermetic route pin: a Python task must execute the
`ast_tools/ast_extractor_python/.venv` CLI through `builders/python.py`, write a real
`ast-context/` document, and expose the expected native contract. Merely returning the
dispatcher's raw test-usage fallback does not satisfy this check.

The detailed law and mechanism notes remain in
[witness/README_witness.md](witness/README_witness.md), and the regression architecture is
documented in [gauntlet/README_gauntlet.md](gauntlet/README_gauntlet.md).

### Active gauntlet pins

<!-- pins:begin -->
- Control plane: LF3-LF7 (law fingerprints), OB1-OB6 (one obligation), BR1-BR4 (one board root), LA1-LA4 (one launcher).
- Generated mirrors: AG1-AG5.
- Assembly rows and drain watchers: AS1-AS4, DW1-DW6, DOC1 (this block).
- Run identity: BC1-BC2.
- Event-driven stage 2: LC1-LC7 (lifecycle caps), TR1-TR8 and TR4C (typed routing plus the native Python AST route), P1-P5 (phase-3 pins).
- Bounded wave review: RV0-RV4 (one outcome pass, replan once, quarantine once, then silence).
- Cross-stack contracts (stack-neutral, language-agnostic):
  - M1-M4 (`sec_manifest.py`) — every scaffold skill ships a sanctioned, self-reverting `--add`
    coordinate-append tool advertised in its `SKILL.md`.
  - C0-C5 (`sec_payload.py`) — one coder→weaver payload floor authority; the dispatcher enforces it;
    every implemented weaver accepts the whole floor.
  - D1-D7 (`sec_payload.py`) — the closed `ast_hints` data-unit `record` contract (mirrored,
    documented, tester-usable), and security duty-PROOF coverage with no framework named.
  - E0-E2 (`sec_payload.py`) — the tree lock gives fast deterministic tools priority over long LLM
    roles (awaiting markers, bounded self-expiring yield).
  - F0-F4 (`sec_payload.py`) — the shared test runner absolutizes its working directory so a
    relative cwd never turns a real venv into a spurious `not_run`.
- Weaver unit suite: `ast_weaver_tools/ast_weaver_python/tests` (greenfield, protocol/port,
  record/data kinds, supertypes, import normalization, path jail).
<!-- pins:end -->

## 9. Running the system

### Prerequisites

- Python 3.11+;
- a configured GitHub Copilot or OpenCode CLI;
- Java 21 and Maven when using the Java AST/weaver tools;
- the relevant generated-project toolchain;
- Docker for stack scaffold MCP servers;
- Python virtualenv/install environments for `ast_extractor_python` and
  `ast_weaver_python` when the Python AST and weaving tools are used from their repository
  source trees. Configure `AST_PYTHON_TOOL_ROOT` and `WEAVER_PYTHON_TOOL_ROOT`, or install
  their console entrypoints on `PATH`.

### Start

Use an isolated board for each run:

```bash
export SWARM_BOARD_DIR=/tmp/blackboard-run-1
export SWARM_BACKEND=opencode
export SWARM_SEED=seed/003_description.md
export SWARM_SUPERVISOR_MODEL=provider/planning-model
export SWARM_MODEL=provider/stage-model
```

The model is an operator decision read **only from the environment at watcher-process start**
(`witness/settings.py:model_for`); the authored profiles stay model-free. `SWARM_SUPERVISOR_MODEL`
applies to the 8 planning roles, `SWARM_MODEL` to the container and the execution (drain) roles; an
empty value means "inherit the CLI/chat model." An explicit override is refused if it matches
`SWARM_MODEL_DENY` (default `sonnet`).

The canonical launcher is **`start_watchers.sh`**: it sets the model/backend/seed env, refuses to
double-launch, and starts all 16 role watchers (planning tier, then the TDD phase, tools with no
`--backend`) into `/tmp/opencode/watcher-logs`:

```bash
SWARM_MODEL=claude-haiku-5.5 SWARM_SUPERVISOR_MODEL=mai-code-2 ./start_watchers.sh
```

To launch roles manually (e.g. one terminal each, or opencode backend):

Launch planning watchers:

```bash
for w in \
  domain-boundary-discovery-specialist \
  domain-context-mapping-specialist \
  agent-strategy-architect \
  agent-database-architect \
  agent-security-architect \
  agent-performance-architect \
  agent-ai-architect \
  agent-planner-architect \
  agent-container
do
  python3 "watchers/$w.py" --watch
done
```

Launch the execution watchers after the queue exists:

```bash
for w in \
  agent-tester ast-extractor agent-coder code-weaver \
  green-gate agent-evaluator agent-assembly
do
  python3 "watchers/$w.py" --watch
done
```

In production, run each role in a separate terminal or as a detached process. The
complete launch sheet is [WATCHERS.txt](WATCHERS.txt).

### Inspect

```bash
python3 witness/status.py
python3 watchers/doctor.py
python3 watchers/<role>.py --status
```

Status commands do not bill sessions.

## 10. Repository map

```text
.
├── start_watchers.sh           # canonical launcher: model/backend/seed env + all 16 watchers
├── watchers/                   # independent role processes and operator tools
├── witness/                    # deterministic gates, laws, state machines, launchers
│   ├── ddd/
│   ├── task_contract/
│   ├── task_creation/          # incl. plan_laws/_security_laws (claim + proof coverage)
│   ├── tdd_engine/
│   ├── test_gate/
│   ├── stacks/
│   ├── locks.py                # O_EXCL claims + tool-await priority markers
│   └── backends/
├── .opencode/
│   ├── agents/                 # authored agent profiles (source of the .github mirrors)
│   └── skills/                 # stack guidance, carriers, dispatchers
│       ├── code-weaver-dispatcher/builders/base_weaver.py   # shared payload contract
│       ├── mcp-server-alternatives/*/{append-requirements,append-package,repin-parent}.py
│       └── tester-framework/run-test-tool.py                # shared test carrier
├── .github/agents/             # generated profile mirrors (tools/render_agents.py --check)
├── ast_tools/                  # Java and Python AST extractors
│   ├── ast_extrator_java/      # JavaParser extractor JAR
│   └── ast_extractor_python/   # stdlib ast Python/FastAPI extractor
├── ast_weaver_tools/
│   ├── ast_weaver_java/        # JavaParser/Javac code weaver
│   └── ast_weaver_python/      # LibCST Python/FastAPI code weaver (greenfield-aware)
├── mcp_server/                 # stack scaffold MCP servers
├── gauntlet/                   # engine/process regression system (incl. sec_manifest, sec_payload)
├── seed/                       # business descriptions
├── blackboard/                 # default durable run state
├── projects/                   # generated application trees
├── docs/adr/                   # accepted architecture decisions
├── AUDIT-*.md                  # dated engineering audits of a run
└── tools/                      # generated-mirror renderers and support tools
```

## Current architectural limitations

- **Python** now has a complete native path: AST extraction, greenfield-aware LibCST weaving
  (new files/packages, ports, data/record kinds, supertypes, import normalization), and the shared
  test carrier. **Java** remains the most exercised end-to-end.
- **TypeScript and Go** still use the dispatcher's test-derived AST fallback and have no native
  weaver at the source boundary; they fail as infrastructure (`no_builder`/`stack_unsupported`),
  never as a coder defect, and a new stack that forgets a manifest or weaver contract fails the
  gauntlet cross-checks rather than a live run.
- The shared contract authorities (`base_weaver` payload floor, the scaffold manifest tools, the
  closed `ast_hints` vocabulary) are cross-checked by `sec_manifest.py`/`sec_payload.py`. A stack
  that diverges is caught before launch, but the guards verify the *contract*, not that any single
  model produces good prose.
- Agent-produced migrations, security decisions, and generated dependencies still require
  human review before production use.
- Prompt/model quality is not proven by the gauntlet. Deterministic final-state live
  benchmarks (`gauntlet/bench_live.py`) are the separate evidence layer; model choice is an
  operator environment decision (`SWARM_MODEL` / `SWARM_SUPERVISOR_MODEL`), never a profile one.

The project is an experimental software-factory evaluator. Generated code, dependencies,
migrations, and infrastructure must be reviewed before real-world use.
