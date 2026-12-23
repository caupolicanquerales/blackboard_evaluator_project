# Gauntlet

The pre-flight for the blackboard pipeline. Seconds of compute instead of hours of a
live 80-unit drain discovering the same bug at agent-session prices.

## Why the gauntlet exists

The factory's product is code, but the factory itself is Python: the witness gates,
the watcher mechanics, the queue state machine. When one of those carries a bug, a
live run finds it the expensive way — a misrouted task burns billed sessions, a
silently dropped payload key poisons the board, an unbounded loop drains the budget
before anyone notices. Every defect of that kind was once discovered mid-drain, at
agent-session prices, and then locked by a new test.

The gauntlet is that accumulated memory, executed. Every failure class the live runs
ever exposed has a deterministic case here that replays it on a throwaway board in
seconds, at zero session cost. It is the factory's own regression suite: the thing
that lets the engine be refactored — as it was for stack-neutrality, when toolchain
facts moved out of the law into the `witness/stacks/` adapters — without fear that a
law silently stopped holding. A green gauntlet is the statement *"every law the
README describes still holds, proven on a board nobody bills"*.

Two rules keep it honest:

* **No merge without a case.** A fix to `witness/` or the skill tools ships WITH a
  fixture here, at the lowest layer that can hold it. A bug that reaches a live run
  is a gauntlet gap, not an unlucky language shape.
* **A new planner shape is not a bug.** The task gate refuses only what the queue
  cannot execute (record schema, safe path, unique ids, resolvable `dependsOn`, no
  cycle). Never add a blocking planner law for an unfamiliar plan; wire it
  mechanically or print `[advice]`, and let the build and tests judge the code.
* **Mutation-proven laws.** A new pin must go red when its fix is reverted — exactly
  its pins, no others. A test that cannot fail is decoration.

And one deliberate non-goal: the gauntlet does **not** police prompts. A mocked agent
proves the mock, not the model; prompt quality is graded by `bench_live.py` on real
sessions (below).

## Where it sits in the process flow

The production flow is: seed → planning watchers → witness gates → `queue/` → TDD
drain → `projects/`. The gauntlet is not a step inside that flow — it is the gate
*before* the flow is allowed to bill money. It drives the SAME witness law and
watcher bodies the live swarm runs, but on its own hermetic boards, and it never
joins a live run.

```mermaid
flowchart LR
  CHANGE["a change to<br/>witness / watchers / skill tools"] --> G["gauntlet<br/>hermetic boards · $0 · seconds"]
  G -->|ALL GREEN| LIVE["live drain<br/>watchers + witness on the real board"]
  G -->|FAILED| FIX["fix the engine + add the case<br/>(no merge without a case)"]
  FIX --> G
  PROMPT["a prompt / profile / model change"] --> B["bench_live.py<br/>real sessions · billed · scheduled"]
  B -->|"G1–G4 final-state grade"| LIVE
```

| You changed | Run | Why |
|---|---|---|
| anything in the repo | `run_gauntlet.py` | DEFAULT layer: skill tools, swarm mechanics, registries, 3 smokes |
| `witness/` (the law) | `run_gauntlet.py --deep` | + the planner/security gate suites — every refusal class re-proven |
| the weaver jar | `run_gauntlet.py --weaver` | + the Java weaver JUnit (needs maven) |
| prompts, profiles, model choice | `bench_live.py` | the only honest prompt grade: real backend, deterministic final state |
| before launching a live drain | `run_gauntlet.py` | quick-start step 1: prove the factory before it bills |

The dependency direction explains the split: `watchers → witness → board bytes`.
The gauntlet tests the two inner layers directly (law functions, watcher bodies) and
the whole journey through scripted-LLM smokes; the live model is the one component
it replaces with fixtures, because a fixture can prove the ENGINE obeys its contracts
but can never prove the MODEL obeys its prompt.

## Run

```
python3 gauntlet/run_gauntlet.py            # DEFAULT layer (fast, prompt-refactor-proof)
python3 gauntlet/run_gauntlet.py --deep     # + planner/security suites (witness-change pre-flight)
python3 gauntlet/run_gauntlet.py --weaver   # + the Java weaver JUnit (needs maven)
python3 gauntlet/run_gauntlet.py --shuffle  # randomize module order (independence proof)
python3 gauntlet/mini_pytest.py [module]    # just the pytest layer (no pytest needed);
                                            # a module may be a suite folder (expands to
                                            # its section files) or one section file;
                                            # -k <substring> isolates one section
python3 gauntlet/bench_live.py seed/003_description.md --backend opencode   # the live
                                            # prompt/agent benchmark (bills sessions;
                                            # grades the FINAL STATE deterministically)
```

## Design: how a run stays hermetic and honest

**One hermetic world per process.** `gauntlet_lib.EngineWorld` boots a fresh temp
board (under `/tmp/opencode`), redirects every `settings.*` path at it BEFORE any
test module imports (module-level constants must resolve against the temp world,
never the live repo), and patches the project-root seam so delivery gates answer
from the world's own fixture tree. The scratch channel (`TMP_BASE`) is redirected to
a sibling of the world root, so the planner's drafts — which in a live run live ON
the board (`<board>/drafts/`, paid work that survives a reboot) — stay inside the
world too. It is session-scoped: the law modules cache
module state once, so a second boot would double-patch import state. Teardown
restores the seam first, then removes the tree — a patch that outlives its world
would make a later module answer from a corpse.

**Modules independent, sections chained.** Every suite is a FOLDER, not a monolith.
Pytest suites carry `_shared.py` (plan-shaped constants + builders, module scope on
purpose) and one `test_*.py` per section family — the letter families keep their
a/b/c chain inside one file (source order = the chain, the folder is the module).
Script suites carry `_carrier.py` (check/recorder/preamble) and `sec_*.py` fragments
executed in ONE shared namespace by `suite.py` — the identical semantics the old
single function body had, filed by section. A module-scoped isolation fixture
snapshots and restores the engine attributes suites monkeypatch, and resets the
mutable board dirs at each module boundary: a leaky patch or a leftover record
cannot poison a later module. Every module passes ALONE (`mini_pytest.py <module>`),
and `--shuffle` proves the modules need nothing from each other.

**The board-integrity guard.** The live `blackboard/` is hashed before and after
every suite. A suite that touches the working board FAILS the gauntlet even if its
own cases pass — tests read `gauntlet/fixtures/`, never `blackboard/`. When a
supervised swarm is polling the same board, the digest delta belongs to that run:
the guard says so, with the process count it saw, and still fails whenever no swarm
is alive. A pass may never alter the working plan facts, and a real mutation may
never hide behind a live swarm.

**Two loaders, one suite.** The modules are plain pytest files (fixtures,
parametrize, monkeypatch, tmp_path). Real pytest runs them when installed;
`mini_pytest.py` runs the SAME files where pip is absent, resolving the same fixture
names. The `_section_guard` converts any recorded failed `check()` inside a test's
span into a failed test, so exit codes and per-test reports stay truthful. The
recorder deliberately does not stop at the first red: a chained section records
every verdict and keeps going (a red DG1 cannot hide DG2..DG6), and each failure is
tagged with the file:line of its `check()` call.

**Discovery, not lists.** A test module or suite folder under `gauntlet/` that no
runner list names still runs in the default layer unless excluded BY NAME — a pin
no runner loads is prose.

**One set of plan facts.** `gauntlet/fixtures/` holds the lawful plan artifacts of
one benchmark domain (`ai-chat-agent`: boundary slice, context map, strategy, the
three specs, the T0 records). The engine suites install them (`install_fixtures`),
the watcher and smoke suites publish them as scripted session output — one shared
contract judged by every layer, not two hand-tuned copies.

## What it judges: the rule of thumb

Delete a test only if its absence lets a Python bug corrupt the board silently. The
suite keeps exactly three kinds:

1. **State machine & queue invariants** - atomic moves queue/complete/error, bounded
   retries, park/heal, stale-lock takeover, wave routing (swarm M*, deep engine trio).
2. **Hard schema & AST validators** - artifact_schemas (derived from the gates' own
   constants), ddd/tasks refusals, the skill writer/runner tools (skill suite, K12).
3. **Deterministic CLI/routing without an LLM** - board verbs, preflight ordering,
   budgets where the engine ENFORCES them (call_budget is tested at its use sites, not
   as text inside a profile).

Everything of the form "assert the .md/.agent.md contains phrase X" or "the mocked
agent produced lawful YAML" is gone: the first breaks on every prompt tune while
telling nothing about behavior; the second tests the mock. Prompt behavior is graded
by `bench_live.py` on real sessions - final artifacts, ledger cost, gate verdicts.

## The engine/agent boundary

The gauntlet follows the ENGINE, not the prompts. The engine is **strict on process,
permissive on structure**:

* PROCESS invariants (Python law, tested here): queue transitions, atomic writes,
  locks, budgets, bounded retries, quarantine, claim pairs, join-key resolution,
  compile/test execution, and the ONE bounded wave-review gate
  (`witness/wave_review.py`: first finding routes its own named remedy - replan -
  once; the same finding after the replan quarantines to a single error/ record;
  silence forever after - no permanent inspector, no loop).
* STRUCTURE belongs to the SEED — and the plan gate judges almost none of it. The
  emit/lint/claim gate is deliberately MINIMAL: record schema, safe paths, unique ids
  and a resolvable acyclic dependency graph — the only facts whose absence breaks the
  queue itself (`test_pt_minimal_gate.py` pins both halves: an unexpected shape, an
  invented field, an untabled literal or a ghost anchor is EMITTED; a missing key, an
  escaping path, a duplicate id, a dangling dep or a cycle still refuses). What a plan
  MEANS — naming, layering, duty coverage, wiring — is judged by the execution gates
  that compile and run it, never by a plan-time prose regex. Security-claim findings
  and unbound sibling anchors are printed as `[advice]` and never block. A new seed
  with a new architecture needs ZERO engine edits and ZERO new gauntlet tests — the
  treadmill's end, now enforced by deletion rather than by per-convention pins.
* MODEL behavior is graded OUTSIDE pytest by `bench_live.py` (real sessions,
  deterministic final-state grading). It grades ONE board: `SWARM_BOARD_DIR`
  names artifacts (`settings.*`) and bookkeeping alike. Which
  model runs is an environment choice, not a profile edit: `SWARM_SUPERVISOR_MODEL` (the
  planning roles) and `SWARM_MODEL` (the stage roles) reach `opencode run --model`, the
  grade prints both, and the argv itself is pinned by K13. Use `--keep-board` to inspect
  what a run produced, `--grade-only` to re-grade without billing a session.

## The two layers (contract-only)

A test that restates a skill's English sentence as a Python regex keeps two
representations of one rule: a prompt reflow breaks it and a real semantic break
passes. So:

  * **STRUCTURE** lives in schemas derived from the SAME constants the gates read
    (`witness/artifact_schemas.py` + `witness/schema_check.py`) - one representation;
  * **SEMANTICS** live in the gates — the plan tier's minimal queue gate (`tasks`,
    `task_queue`) and the execution gates that compile and run the plan (`ddd` spec
    gates, `test_gate`, `assembly`) — tested as RETURNED refusals on synthetic boards;
  * **end-to-end confidence** lives in three scripted-LLM smoke fixtures;
  * **prompts are not policed at all.** The rule of thumb, applied to every test:
    *"if I delete this, could a bug in the Python silently corrupt queue/, misroute a
    failed task, or let invalid code through a gate?"* Yes -> the test stays (it is a
    control-plane test). No (it only inspects a prompt file or a mocked agent turn)
    -> deleted: budgets-as-prose, brief-wording, style-guide asserts. A mocked agent
    proves the mock, not the model - so prompt quality moved OUT of pytest to
    `gauntlet/bench_live.py`, which runs the real backend on a benchmark seed and
    grades the deterministic final state (gates pass, queue schema, storm ratio,
    cost-per-phase from the ledger).

**DEFAULT layer**

| file | tests | vocabulary |
|---|---|---|
| `test_skill_scripts/` | the skill TOOLS executed: writer payload schemas, run-test-tool normalization, multi-doc YAML, scaffold tooling, DDD writer waiver-shape, the reader on real reports; DOC1 structural floor (skill frontmatter + reference schemas) | **compiler output text lives only here** - this tool owns syntax; NO check greps .md prose |
| `test_swarm_watchers/` | wake predicates, claim races + takeover markers, park/heal, atomic state files, ledger flock, W5 backend indication, rendered brief slips | filesystem + rendered contracts |
| `test_agent_contracts/` | profile headers parse (the launch preflight), write grants==ROLE_WRITES (machine config the CLI enforces), mirrors, SpecContract suite, artifact schemas==gate constants, driver stdout routing, mapping-table registry, drift ratchet (known_gaps.json may only shrink) | registry data + machine config - no prose, no budget-text checks |
| `test_smoke_e2e/` | THREE deterministic fixture runs with scripted LLM responses: happy path (seed->planned board, schema-valid records, TDD close), failure loop (verify fails once -> retry runs INFORMED -> green), hard stop (lawless watcher parks at max_attempts and heals on a fact move; TDD ceiling terminates) | behavior only |
| `test_board_carriers.py` | the carrier tools honour `SWARM_BOARD_DIR` when the board lives outside the repo (BC1-BC2) | run identity |

**DEEP layer** (`--deep`) - the planner and security gate suites. Engine behavior,
immune to prompt refactors; run on any witness/ change:

| file | tests | vocabulary |
|---|---|---|
| `test_plan_gates/` | the MINIMAL gate (unexpected shapes emitted; schema/ids/graph still refuse), the duty digest joins, the law fingerprint's effect on kept drafts, path coordinates, the perf/AI spec phase gates, the generation-flow joins (one message per record, unique-anchor binding, refusal routing), runnable wave messages, the security SPEC gates + advisory claim check, stack isolation, prose hygiene | structured fields only - no compiler strings |
| `test_tdd_attribution/` | blame attribution, charge precedence, tester batch, import repair, hollow-boot/assembly, quarantine rollback, drain-watcher pins (DW1-DW6), death classification (a stop signal is `interrupted` with no crash strike; an exception is a named crash), the behavioral SIGTERM adoption probe | structured fields only - no compiler strings |
| `test_ledger_and_waves/` | wave gate sharing, attempt ledger + grants, auto-grant, lifecycle caps, phase-3 pins, the bounded wave-review gate (RV0-RV4) | structured fields only - no compiler strings |

The pytest modules run under real pytest when installed, else under
`mini_pytest.py` (same files: fixtures, parametrize, monkeypatch, tmp_path).
`--shuffle` proves the modules are independent of each other's order.

## The neutrality rule

Engine/law modules must stay stack-agnostic: they read the runner's normalized
fields (`status`, `missing_symbols`, `member_demands`, `classes`) and never parse a
toolchain's text. Toolchain facts (build markers, wrappers, verify commands, scoped
test shapes, source roots) live in the `witness/stacks/` adapter registry; a new
ecosystem is one adapter file plus its tech-stack skill, discovered automatically —
`test_pt_stack_isolation.py` refuses any engine module that names a build manifest
itself. A case that needs a compiler phrase to exist belongs in
`test_skill_scripts/` feeding the normalization, not in the engine suite.

## Behaviour pinned here

Each of these failure classes has a case: silent payload-key
drops (W2-W5, writer schema + its run-test-tool normalization), `[ERROR]`-prefixed
vs bare javac lines (G3), receiver-vs-enclosing attribution (A1-A4, B1-B2), false
scheduling-hole aborts (A5-A6, deep), per-unit rebuild storms (C1-C3, deep), blind
granted attempts (D2, deep), doomed repeats (D4, deep), cascade livelock and the
grant cap (E0-E2, deep) - and the SIGTERM orphan billing (R1d, the live two-level
process probe).

The plan tier carries the minimal-gate classes: an unexpected task shape (invented
field, untabled route/meter in prose, a ghost sibling anchor) must be EMITTED — the
queue gate judges only what would break the queue — while a missing key, an escaping
path, a duplicate id, a dangling dependency and a cycle must still refuse, with every
problem of a record riding ONE message. The generation-flow pins hold the wave
together: the engine binds an anchor whose named context has a single product
(uniqueness is not a guess), and refusals route to the bucket whose files can answer
them. Each case mutates the law inside the same flow and must fail back into the
defect it refuses.

The death-classification class: a stop signal counted as a crash strike (the
operator's SIGTERM/SIGINT is `interrupted`, clears the inflight marker and costs no
strike; an exception is a named `crashed` and counts). This pin is mutation-proven:
reverting the fix turns exactly its pin red.

**Rule: no merge without a case.** A fix that ships without a fixture here can
silently regress. The case goes at the lowest layer that can hold it:
schema if it is structure, gate refusal if it is semantics, smoke if it is the
journey - and NEVER a prompt-phrase regex.

## Text-derived verdicts do not block

A plan gate refuses a draft only for a typed or structural fact — schema, ids, the
dependency graph. A record's `intent` is an unchecked comment: no plan law reads prose
at all. Findings that rest on what a unit SAYS (the security-claim check, an unbound
sibling anchor, an undrafted pin) are printed as `[advice]` and never block, because a
verdict that flips on a paraphrase is a guess.
Meaning is judged where it is executable: the drain's typed compile/test verdicts.

## The live benchmark (the other leg)

`bench_live.py` is the replacement for every prompt-wording test the gauntlet
deleted. It launches the real planning watchers on a benchmark seed, lets the
stigmergy settle, and grades the FINAL STATE with the same law code the pipeline
runs — no LLM judge, no prose assertions:

* **G1 plan ladder** — every registered SpecContract + upstream role gate passes on
  the artifacts a real model produced;
* **G2 queue integrity** — every emitted record conforms to the plan schema, ids
  unique, `dependsOn` resolvable;
* **G3 no storm** — zero parked roles, refused→claim ratio under a sane ceiling;
* **G4 cost** — billed sessions per role from the ledger vs the engine budget.

Exit 0 pass, 1 grade failure, 2 backend CLI missing (never a silent skip). It bills
real sessions by design: run it after prompt changes, on a schedule, not per commit.
The container role is deliberately excluded — a bench must not materialize source
trees as a side effect of grading prompts.
