# Gauntlet

The pre-flight for the blackboard pipeline. Seconds of compute instead of hours of a
live 80-unit drain discovering the same bug at agent-session prices.

## Run

```
python3 gauntlet/run_gauntlet.py            # DEFAULT layer (fast, prompt-refactor-proof)
python3 gauntlet/run_gauntlet.py --deep     # + the per-law suites (witness-change pre-flight)
python3 gauntlet/run_gauntlet.py --weaver   # + the Java weaver JUnit (needs maven)
python3 gauntlet/run_gauntlet.py --shuffle  # randomize module order (independence proof)
python3 gauntlet/mini_pytest.py [module]    # just the pytest layer (no pytest needed);
                                            # a module may be a suite folder (expands to
                                            # its section files) or one section file
python3 gauntlet/bench_live.py seed/003_description.md --backend opencode   # the live
                                            # prompt/agent benchmark (bills sessions;
                                            # grades the FINAL STATE deterministically)
```

## Layout

Every suite is a FOLDER, not a monolith. Pytest suites carry `_shared.py`
(plan-shaped constants + builders, module scope on purpose) and one `test_*.py`
per section family - the letter families keep their a/b/c chain inside one file
(source order = the chain, the folder is the module). Script suites carry
`_carrier.py` (check/recorder/preamble) and `sec_*.py` fragments executed in ONE
shared namespace by `suite.py` - the identical semantics the old single function
body had, filed by section. Every module passes ALONE (`mini_pytest.py <module>`),
and `--shuffle` proves the modules need nothing from each other.

## The rule of thumb (why each surviving test survives)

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
* STRUCTURE belongs to the SEED: strategies declare their own `layers`; task records
  must be SELF-consistent with that declaration (LAY1-LAY3), never consistent with a
  global tuple (settings.LAYERS and SECURITY_LAYER_WORDS are legacy fallbacks only).
  Stack-keyed rules fire only when the plan names that stack (CON2 skips java keyword
  law for a python plan); claim-triggered rules (CON3: a DML intent against a mocked
  store) fire for EVERY stack because they grade the unit's own promise, not a
  convention. A new seed with a new architecture needs ZERO engine edits and ZERO
  new gauntlet tests - that is the treadmill's end, tested as a property (CON1-CON3).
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
  * **SEMANTICS** live in the gates (`ddd`, `tasks`, `task_queue`) and are tested as
    RETURNED refusals on synthetic boards;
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
| `test_skill_scripts/` | the skill TOOLS executed: writer payload schemas, run-test-tool normalization, multi-doc YAML, scaffold tooling, DDD writer waiver-shape, the reader on real reports; DOC1/DOC2 structural floor | **compiler output text lives only here** - this tool owns syntax; NO check greps .md prose |
| `test_swarm_watchers/` | wake predicates, claim races + takeover markers, park/heal, atomic state files, ledger flock, W5 backend indication, rendered brief slips | filesystem + rendered contracts |
| `test_agent_contracts/` | profile headers parse (the launch preflight), write grants==ROLE_WRITES (machine config the CLI enforces), mirrors, SpecContract suite, artifact schemas==gate constants, driver stdout routing, mapping-table registry | registry data + machine config - no prose, no budget-text checks |
| `test_smoke_e2e/` | THREE deterministic fixture runs with scripted LLM responses: happy path (seed->planned board, schema-valid records, TDD close), failure loop (verify fails once -> retry runs INFORMED -> green), hard stop (lawless watcher parks at max_attempts and heals on a fact move; TDD ceiling terminates) | behavior only |

**DEEP layer** (`--deep`) - the per-law gate tests. Engine behavior, immune to
prompt refactors; run on any witness/ change:

| file | tests | vocabulary |
|---|---|---|
| `test_plan_gates/` | emit/lint refusals, plan-validity classes, spec joins, (z)/(y)/(k-m-n) laws, replan archival, duty digest | structured fields only - no compiler strings |
| `test_tdd_attribution/` | blame attribution, charge precedence, tester batch, import repair, hollow-boot/assembly, quarantine rollback, the behavioral SIGTERM adoption probe | structured fields only - no compiler strings |
| `test_ledger_and_waves/` | wave gate sharing, attempt ledger + grants, auto-grant | structured fields only - no compiler strings |

The pytest modules run under real pytest when installed, else under
`mini_pytest.py` (same files: fixtures, parametrize, monkeypatch, tmp_path).
`--shuffle` proves the modules are independent of each other's order.

## The neutrality rule

Engine/law modules must stay stack-agnostic: they read the runner's normalized
fields (`status`, `missing_symbols`, `member_demands`, `classes`) and never parse a
toolchain's text. A case that needs a compiler phrase to exist belongs in
`test_skill_scripts/` feeding the normalization, not in the engine suite.

## Behaviour pinned here

Each of these failure classes has a case: silent payload-key
drops (W2-W5, writer schema + its run-test-tool normalization), `[ERROR]`-prefixed
vs bare javac lines (G3), receiver-vs-enclosing attribution (A1-A4, B22), false
scheduling-hole aborts (A5-A6, deep), per-unit rebuild storms (C1-C3, deep), blind
granted attempts (D2, deep), doomed repeats (D4, deep), cascade livelock and the
grant cap (E1-E6, deep) - and the SIGTERM orphan billing (R1d, the live two-level
process probe).

**Rule: no merge without a case.** A fix that ships without a fixture here can
silently regress. The case goes at the lowest layer that can hold it:
schema if it is structure, gate refusal if it is semantics, smoke if it is the
journey - and NEVER a prompt-phrase regex.

## Text-derived verdicts do not block

A gate refuses a draft only for a typed or structural fact. A verdict reached by
matching words in free prose goes through `witness/law_policy.py` (`text_signal`):
it is printed as `[advice]` and never blocks, because it flips on a paraphrase.
`SWARM_TEXT_LAWS=enforce` restores refusal; the gauntlet sets it so the detector
pins stay live, and `test_plan_gates/test_pt_text_policy.py` pins the default.
Single-file laws run when a draft is claimed, not first at the batch emit.
