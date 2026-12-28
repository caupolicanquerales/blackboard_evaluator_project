# Witness — the law of the blackboard factory

The witness is the deterministic Python half of the factory: every gate, schema, budget,
state machine and verdict that decides what is **true** on the blackboard. The watchers
(`watchers/`) are processes that owe work; the witness is the law they answer to.
**No agent claim is ever believed.** Every artifact an agent publishes is re-checked by
this code, and every phase transition needs a machine witness, never a self-report.

Everything here is stdlib-only Python (the runner images carry no pip; PyYAML is optional
with a heuristic fallback). The witness never imports the watchers and never spawns a
session on its own — it reads board bytes, runs gates, and returns verdicts. The sessions
it *provokes* are always the normal watchers waking on the facts it leaves behind.

```
dependency direction:   watchers  →  witness  →  board bytes
                        (processes)   (the law)   (the record)
```

Skills (`.opencode/skills/`) are read as **data** — vocabulary tables, stack profiles,
carrier scripts — never as code to import. Adding a tech stack, a spec architect or a
whole new architecture is data + prose; the engine files do not change.

---

## Why the witness exists

An LLM swarm left to its own reports fails in four expensive ways, and each one has a
mechanism here that exists to kill it:

| Failure class | The witness's answer |
|---|---|
| The agent *says* it did the work | Every deliverable is re-derived: the engine re-runs the red test (`red_guard`), re-runs the green suite (`test_gate`), re-boots the app (`assembly`), diffs the refactor itself (`refactor_audit`). |
| Two agents freeze contradictory contracts | One typed contract table (`ast_hints`) shared identically by the T1/T2 twins (the engine mirrors it); the plan gate refuses only what breaks the queue, and the execution gates — compile, test, boot — judge what the plan MEANS, with typed attributable verdicts. |
| A loop bills sessions forever | Every budget is bounded and persisted: per-contract attempts, per-task lifetime caps, failure-signature short-circuits, repair-round caps, zero-byte fingerprint starvation, lock heartbeats (`attempt_ledger`, `lifecycle`, `locks`, `plan_wave`). |
| The engine hardcodes one stack's words | Shape lives in the law, words live in data: the `stacks/` toolchain registry, `stack-profile.json` vocabulary, `vocab.json` closed tokens. A missing key makes a law *silent*, never Java-by-default. |

Two principles govern every module:

* **Strict on process, permissive on structure.** Queue transitions, atomic writes, locks,
  budgets, claim pairs, join-key resolution and gate execution are invariant Python law.
  Structure belongs to the seed — and the plan gate judges almost none of it: schema,
  ids and the dependency graph are the only refusal grounds; naming, layering, coverage
  and wiring are judged by the execution gates that compile and run the plan.
* **One representation per rule.** A rule that lives twice (English in a prompt, regex in
  a test) drifts. Schemas are *derived* from the gates' own constants
  (`artifact_schemas`), vocabularies are loaded from one JSON source (`vocab_loader`),
  and prose-derived verdicts are advice, never refusals.

And one economic law: **nothing is billed that a machine can do.** Id arithmetic,
renumbering, table mirroring, triple synthesis, pin wiring, hydration and re-validation
are free Python passes; only drafting a machine cannot do costs a session.

---

## Where the law fires in the flow

The witness is not a stage — it is the judgment at **every boundary** of both parts of
the process:

```mermaid
flowchart TD
  SEED["seed/*.md"] --> DISC["discovery / mapping / strategy<br/>watchers (LLM sessions)"]
  DISC -->|"ddd.validate_* after every session"| SPEC["spec wave + planner wave"]
  SPEC -->|"plan_obligations: wake == gate"| WAVE["plan_wave: claim · repair · ONE batch emit"]
  WAVE -->|"task_queue: minimal gate — schema · ids · graph, $0"| QUEUE[("queue/ T0–T4")]
  QUEUE --> T1["stage 1 tester session"]
  T1 -->|"red_guard: scope · vacuity · re-run · seal"| RED[("red-phase/ + frozen test")]
  RED --> T2["stage 2 coder payload"]
  T2 -->|"dispatchers → weaver jar (typed errorCode)"| WEAVE[("weave-results/")]
  WEAVE -->|"test_gate: one wave build per tree fingerprint"| GREEN[("green-verdicts/ → complete/")]
  GREEN --> T3["stage 3 evaluator"]
  T3 -->|"refactor_audit + re-green under the frozen test"| T4["stage 4 assembly"]
  T4 -->|"assembly: boot gate + structural probes"| DONE["projects/ + terminal suite verdict"]
  DONE -->|"wave_review: ONE bounded outcome gate"| RV["replan once → quarantine once → silence"]
```

Concretely, the law is called:

* **before a session** — `plan_obligations.obligation(role, key)` decides whether a role
  owes anything at all (silence is never a duty to bill); `settings.model_veto` and
  profile resolution refuse *before* any billing;
* **after a session** — the backend's post-check (`ddd.validate_*`,
  `task_queue.draft_reason`) judges the artifact, not the exit code;
* **at claim / lint / emit** — the task-creation tiers decide what enters `queue/`, and
  every refusal becomes a `plan-refusal` ledger line (rule, context, tier, repair round);
* **at every drain step** — red seal, weave routing, green verdict, attribution,
  quarantine, reopen, boot;
* **at wave convergence** — `wave_review` grades outcomes against what the plan and the
  seed promised.

The gauntlet (`gauntlet/`) drives this same law on hermetic throwaway boards; any change
here is proven with `python3 gauntlet/run_gauntlet.py --deep` before a live drain.

---

## The module map

Families are folders with a **root module that keeps the stable public surface**
(`tasks.X`, `task_queue.X`, `ddd.X` callers work unchanged across the split).
`family_paths` puts the family folders on `sys.path` so flat imports keep working;
`settings` imports it first, which is why no other file needs a bootstrap line.

### Layout, vocabulary, operator surfaces

| Module | Responsibility |
|---|---|
| `settings.py` | The shared vocabulary: roots, stage agents/kinds, required keys, `ast_hints` keys, budgets and hard caps, model-choice policy, profile preflight. Board paths resolve **at access** through `board_paths` (module `__getattr__`), never frozen at import. |
| `board_paths.py` | The ONE resolver of where the board lives (`SWARM_BOARD_DIR`, read at access time). `set_board` writes the environment so child sessions agree with their parent. |
| `family_paths.py` | The `sys.path` bootstrap for the family folders (idempotent, imports nothing). |
| `workspace.py` | Seed resolution and project-root selection; the run's project root is a **board fact** (`project-root.txt`) so every watcher resolves the same tree. |
| `board_view.py` | The ONE read-only view of the swarm plane (parks, locks, attempts, ledger) — `status.py` and `watchers/doctor.py` render from it, so their counts cannot differ. |
| `board_ledger.py` | The ONE writer of `ledger/swarm.jsonl` — shared by the engine and the watchers (`_lib.ledger` delegates here). Also the planning-refusal records: which law refused which context, at which tier and repair round (`tag`/`retag`/`rule_id`/`refusals`). A nested-write guard lets a signal handler record an interruption without deadlocking on the interrupted thread's own flock. |
| `status.py` | Read-only cumulative board status: queue/complete/quarantine counters and each quarantined unit's ledger state — why the board is where it is, without reading a log. |
| `drain_report.py` | Pure reporting functions: per-pass heartbeat, closure verdict, stuck-queue escalation, terminal delivered-tree verdict. Nothing here schedules, bills or moves a record. |
| `telemetry.py` | Inert tracing surface (`span()` yields None). A documented no-op, not a dormant half-integration. |

### Planning gates (Part 1's law)

| Module | Responsibility |
|---|---|
| `ddd/` | The DDD artifact gates: discovery slices, context maps, strategies, the three specs. `_vocab` holds the verbatim constants; `_security`/`_specs` judge the specs; `_digest`/`_slice`/`_planning` build the planner's joined inputs; `_manifest` mints the ONE build-manifest; `_waiver`/`_directive` read the description's own security waiver and AI directive. |
| `spec_contracts.py` | The registry every spec-producing architect joins in ONE place: pure data + the ddd trio (`spec_path`/`validate`/`open_questions`) resolved by naming law. A new spec role = one entry + one fixture; the generic gauntlet suite covers it with zero new test logic. |
| `plan_obligations.py` | The ONE predicate behind every plan role's `wake()` and `gate()` — the two can never disagree. Pure board reads; every refusal names the watcher that closes the gap. |
| `vocab_loader.py` | Reads the closed capability vocabularies from each strategy skill's `references/vocab.json` — the single source; fails loudly rather than let copies drift. |
| `stack_profile.py` | The plan laws' vocabulary data: one `stack-profile.json` per tech-stack skill. A law owns the SHAPE; the profile owns the WORDS; a missing key makes that law silent for that stack. |

### Task creation — how work gets into the queue

| Module | Responsibility |
|---|---|
| `task_creation/task_queue.py` | Top flow + stable surface: `claim_draft`, `lint_draft`, `emit_tasks`, `route_refusals`. The gate is MINIMAL — record schema, safe paths, unique ids, resolvable acyclic graph, plus two typed batch joins (sibling anchor → export, owned authorization row → cross-owner `test_rows`); everything else (security claims, undrafted pins) is `[advice]`, never a refusal. Every refusal is ledgered with its tier (`claim_draft` is the recording wrapper of `_claim_draft`). |
| `task_creation/plan_drafts.py` | THE TASK-CREATION CONTRACT: the FACT/LAW/VERDICT draft state machine, sidecars, plan-input snapshots and lawful-amendment healing. The drafts channel (`planner_draft_dir`): paid-for drafts live on the board (`<board>/drafts/`) by default so they survive a reboot; a redirected scratch channel keeps them. |
| `task_creation/plan_board.py` | Queue records: index, ids, quarantine/retry, stage-0 discovery & recovery, replan/retask archival, reopen requests, symbol table, the drafting "world". |
| `task_creation/plan_wiring.py` | Deterministic rewrites: compact-unit expansion, stage-3 triple synthesis, T1/T2 table mirroring, shorthand hydration, pin + manifest edge wiring, sibling-anchor resolution. Bookkeeping no session should pay tokens for; what cannot resolve is reported, never refused. |
| `task_creation/plan_laws/` | The security claim check, ADVISORY ONLY: does the plan claim, wire and assert every duty of the security spec? Findings are printed at emit and never refuse a batch. The hard gate is `tasks.validate`. |
| `task_creation/plan_wave.py` | The phase-2 loop: one session per bounded context, engine claim, routed bounded repair, ONE batch emit, strategy shape gates before and after. Sessions decide; Python joins and judges. Stamps the ledger's `repair_round` while it re-judges, so every refusal line says which round produced it. |

### The task contract — what a record IS

| Module | Responsibility |
|---|---|
| `task_contract/tasks.py` | Front door: the MINIMAL `validate()` — required keys, stage/id/agent/kind consistency, safe project-relative paths, a resolvable acyclic graph, `ast_hints` for stages 1–2. Unknown extra keys are tolerated; `intent` is free text, never judged. Every problem rides ONE message. |
| `task_contract/task_identity.py` | Schema & shape: ids, file names, exports, produced types, `ast_hints` rules, stage-0 family membership, the type-shape grammar. |
| `task_contract/task_signals.py` | Filesystem facts read off a record's path (config-artifact tails from the stack profiles). A record's `intent` is an unchecked comment: nothing here reads prose. |
| `task_contract/task_rules.py` | Strategy readers shared by the phase-1 gates and the prompts: stack terms, declared layers, the observability floor, the correlation carrier. Nothing here judges a task record. |
| `task_contract/typed_fields.py` | Typed-field accessors and the structured refusal line: `Refusal` is the `(pointer, message)` form that is still a `str`, so every consumer keeps working. |

### TDD execution (Part 2's law)

| Module | Responsibility |
|---|---|
| `tdd_engine/` | The bounded attempt loop and the dependency-graph drain: `_execute` (stages 0/1/3/4), `_drain` (heap-ordered eligibility, the one place a session is billed), `_attribution` (who answers for a failure), `_pending` (deferral & scheduling holes), `_grants` (quarantine cascade, tester close-out), `_terminal` (terminal suite gate, rollback holes). |
| `tdd_stage2.py` | The event-driven green phase: pure board predicates + the single writers (`charge_failure`, `write_verdict`, `complete_unit`) and the attempt-ledger semantics. |
| `test_gate/` | The green verdict: re-runs the tester's recorded command; one wave build per tree fingerprint; typed verdicts only; memoized; heals interrupted builds. `_gate` (wave + memo), `_verdict` (normalization), `_index` (commands, external types), `_green` (scoped result). |
| `red_guard.py` | Sealed reds: scope enforcement, vacuity lint, the engine's own re-run, wrong-reason refusal, the seal (`test_sha256` + `engine_verified`) and the frozen test copy. Also the evaluator's scope guard and source restore. |
| `refactor_audit.py` | The engine's own diff of what a stage-3 session really changed (`engine_diff`). Evidence, never a gate. |
| `attempt_ledger.py` | Cross-pass stage-2 memory: consumed attempts, bounces, last failure, digit-normalized signature. Resets ONLY when the unit's contract bytes move. |
| `lifecycle.py` | The cross-stage, never-resetting per-task ledger: billed sessions, charges, grants, reopens, restores, tool failures — and the terminal `exhausted` state. Every field has one writer; every mutation is a locked read-modify-write. |
| `dispatchers.py` | Shells out to the skill carrier scripts (AST extractor, code weaver, run-test-tool) and interprets their JSON contracts; routes weaver failures by typed `errorCode`; records tool runs against input hashes. |
| `verification.py` | Stack build/typecheck gates (commands from the `stacks` registry), memoized on tree bytes; Docker reachability preflight for the MCP scaffolders. |
| `closure.py` | Producer-closure: every production type the tests import must have a producer task; emits the missing stage-2/stage-3 units through the validated writer. Import grammar lives in the adapters. |
| `assembly.py` | Stage 4: detects the scaffold's boot smoke test per stack and re-runs it as a deterministic gate; structural probes (one composition root, hollow-boot guard, schema-applied guard). Completion is the green boot itself, never an agent report. |
| `wave_review.py` | ONE bounded outcome gate at wave convergence: strategy self-consistency and the seed's acceptance names. First finding routes replan once; the same finding after replan quarantines once; silence forever after. |

### Sessions — the billed seam

| Module | Responsibility |
|---|---|
| `backends/launch.py` | The ONE session launcher for both backends and both entry points: profile resolution before billing, argv from the backend's own builder, the one kill-ceiling policy, budget registry, overshoot line, post-check. |
| `backends/copilot_backend.py` | GitHub Copilot CLI adapter: JSON event stream, hard tool-budget kill, per-call policy watchdog, deny-rule mirroring from the authored profile. |
| `backends/opencode_backend.py` | OpenCode CLI adapter (`opencode run`): command builder, phase runners, post-checks via the same launch seam. |
| `agent_runners.py` | Generic subprocess plumbing and log tails: the death-shim that orphans nothing (group-kills the CLI wrapper AND its billed native child), the `on_death(hook)` registry the watchers use to name an interrupted session, and SIGHUP handling that honors nohup's ignore. |
| `agent_profiles.py` | ONE reader of what a profile DECLARES, as data: launch preflight, write grants, artifact ownership (`edit` allow-list IS the ownership declaration), mirror drift. Draft-channel grants (`blackboard/drafts/**`) are work-in-progress, never ownership. No role names hardcoded — the roster is a directory listing. |
| `prompts.py` | All prompt builders: skill-tier resolution by name pattern, the planner context file, digest slices, worked example delivered once, feedback append, budget/discipline lines. The engine knows section MARKS, never framework vocabulary. |
| `session_policy.py` | Runtime enforcement of what profiles only SAY: per-call shell allowlists (quote-aware segment judging), write-path law, per-unit tool caps. A violation kills the session at once; the scope guards undo the rest. |
| `session_audit.py` | What sessions really cost: turns, tool calls, tokens, out-of-scope reads — from the CLI's local session records. |

### Neutrality and structure

| Module | Responsibility |
|---|---|
| `stacks/` | The ONE toolchain registry. Each adapter (`base.Ecosystem`) owns the facts true of its build ecosystem only: markers, verify/scoped/suite commands, smoke detection, import-gap parsing, corrupt-output healing. Discovered by file — a new ecosystem is one adapter + its skill. `jvm/`, `node/`, `python/`, `go`, `rust`, `flutter`. |
| `law_fingerprint.py` | The deterministic identity of the LAW: SHA-256 over the normalized bytes of the gate modules, stack profiles and closed vocabularies. Skill prose is deliberately excluded — a prompt edit can never release a park. |
| `artifact_schemas.py` | The four handoff artifacts (plan record, emit payload, spec, ledger state) as JSON contracts DERIVED from the gates' live constants — one representation, enforced twice. |
| `schema_check.py` | Dependency-free validator for the JSON-Schema subset the artifacts use; error messages copy the gates' own shapes. Structure only — semantics stay in ddd/tasks. |
| `locks.py` | The O_EXCL claim, takeover marker keyed to the observed lock generation, PID + heartbeat liveness rule, the janitor. The lock IS the claim: two instances race, one session runs. |

---

## The core mechanisms, and why they are built this way

### 1. State is read at access time

`board_paths.board_root()` reads `SWARM_BOARD_DIR` on every call; `settings` resolves its
board directories through module `__getattr__`; `workspace.get_project_root()` follows
the board fact unless pinned. **Why:** a path frozen at import binds every later reader
to whichever world existed first — a test harness would write into the live repo, and a
child session would read a different board than its parent. `set_board` writes the
environment variable itself (no private override) precisely so children inherit the same
answer. This is what makes the gauntlet's hermetic worlds possible.

### 2. One obligation predicate: wake == gate

`plan_obligations.obligation(role, key)` returns `None` (owes nothing — done, or upstream
not ready) or a `Reason(code, text)`. The watcher's `wake()` is the keys with a Reason;
its `gate()` is the same call. **Why:** a role that wakes on a gap its gate never checks
runs a session that routes nothing, reports DONE, and is billed again next tick. One
predicate makes that disagreement impossible. Silence names its cause (`blocked()`), and
every refusal names the WATCHER that closes the gap — never a scheduler.

### 3. The task-creation contract: FACT / LAW / VERDICT

Every draft carries a sidecar stamping three things: the **input hashes** it was drafted
under (strategy + specs), the **law fingerprint** that judged it, and the claim
**verdict**. `draft_state` routes on them:

* facts moved → `stale`: clear and re-draft (units for an old plan cannot be repaired
  into a new one);
* law moved or no sidecar → `unjudged`: re-VALIDATE for free — Python re-judging costs
  nothing, a session is billed only when the law actually refuses;
* facts + law match, verdict clean → `fresh`: skip the session entirely;
* refused under this law → `rejected`: bounded re-drafts (`MAX_REDRAFTS = 2`), then
  `exhausted` — stop loudly instead of looping.

Plan inputs are snapshotted before any session; at every mutation boundary
`verify_plan_inputs` rolls back unlawful edits and accepts shape-identical text
amendments that still pass the input's own gate. **Why:** a killed run, a law refactor or
a rogue session must never re-bill work that is already proven, and damage must never
reach the next launch.

The drafts themselves are **paid-for work, so they live on the board**: by default
`planner_draft_dir()` is `<board>/drafts/`, which survives a reboot — a relaunch
re-validates the kept bytes for free instead of re-billing the drafting sessions. Only a
redirected scratch channel (`BLACKBOARD_TMP_BASE` ≠ `/tmp`, e.g. a hermetic test world)
keeps them off the board. The symbol tables, the planner brief's DRAFT CHANNEL, the
`draft_world` pin space and the "unplanned" refusal all name that one directory;
`--replan` archives drafts from both channels, `--retask` keeps them (they are the
substrate the claim gate re-adjudicates under the current law).

### 4. The planning wave: sessions decide, Python joins and judges

`plan_wave` runs ONE session per bounded context (root first, then up to
`PLAN_PARALLEL = 4` concurrent drafters — each writes only its own file). Each session
sees only its digest slice (duties pre-joined to their rule rows and mechanism tables)
and the symbol table of already-drafted contexts, so context N's draft never rides
context N+1's transcript. Then the engine, at $0:

1. **claim** — expands compact units, hydrates shorthand, synthesizes the stage-3
   triples, mirrors the T1/T2 tables, renumbers colliding ids (references follow);
2. **sibling anchors** — parallel sessions pin siblings by `{type, context}` (the facts
   they legitimately hold); the engine binds them to concrete ids once every claim is
   final. Uniqueness is not a guess: exact, simple-name, canonical, or the context's
   single product. An anchor no context answers refuses the batch, naming the provider's
   exports, so no dangling dependency reaches the queue;
3. **ONE batch emit** — the minimal gate sees every file at once (batch-first indexing,
   so file order cannot manufacture unresolvable pins); schema, ids, the graph and a
   missing typed cross-owner row refuse, other security findings print as advice. One
   verdict per pass, so counts are comparable and must strictly decrease;
4. **routed bounded repair** — each `ERR [id]` line goes to the ONE draft that defines
   its id; cross-file lines go to the domain bucket scoped to the files they name. Two
   rounds per bucket; a repair that changed no draft byte exhausts its bucket
   (fingerprint starvation) — a zero-byte session is evidence the refusal TEXT starved
   it, not grounds for another round;
5. **shape gates** — the strategy is validated before the emit (nothing unlawful is ever
   queued) and re-validated after. The strategy file is not a repair session's to
   amend; unlawful mutations are rolled back to the phase-1 snapshot at the boundary.

**Why:** the expensive part of planning is the transcript, not the judgment. Every join
a machine can do is done before/after the sessions; every refusal carries its own
pointer and remedy, so a repair is an EDIT of named objects, never a regeneration.

### 5. Refusal tiers: one minimal law, three doors

Lint, claim and emit judge the SAME minimal set — record schema, safe paths, unique
ids, a resolvable acyclic graph — so a draft is never stamped clean at one door only
to be refused at the next for a law the first door never ran:

* **lint** (in-session, single file): the session sees the deterministic refusal before
  any repair is billed; undrafted `ast_hints` pins are `[advice]`;
* **claim** (post-session, single file): the same checks plus the engine's free
  bookkeeping (renumbering, hydration, mirroring, triples), so arithmetic never costs
  a session;
* **emit** (batch authority): the same checks over every file at once, plus the two
  joins only the whole batch can answer — every sibling anchor resolves to an export, and
  every owned authorization row has a typed `test_rows` cross-owner entry. The
  security-claim check is printed as advice.

Refusals are `ERR [pointer]: reason` lines; structured `Refusal`s carry the pointer
explicitly. Everything that rests on what a unit SAYS — security duty coverage, a prose
literal — is advice: a verdict that flips on a paraphrase is a guess, and meaning is
judged where it is executable (the drain's compile/test gates). The batch joins above
compare typed fields only.

**Every refusal is evidence.** `board_ledger` records one `plan-refusal` line per
refusal of a domain that has a strategy on this board: the refusal text, the context,
the tier (lint / claim / batch) and the repair round the wave was in (`validate` lines
carry their law tag; a re-spelled line keeps it via `retag`). Read these lines before
changing a law — they show which refusals actually cost repair rounds.

### 6. The record contract: queue integrity, not meaning

`tasks.validate` is deliberately minimal: required keys present (unknown extra keys
are tolerated), ids match their stage, `targetAgent` matches the stage roster, `kind`
matches the stage's vocabulary, paths stay inside the project, the project is a slug,
`dependsOn` resolves and never cycles, and stages 1–2 carry `ast_hints` — the ONE
interface table the T1/T2 twins share identically (package, implements, dependencies
pinned to producer ids, exact method signatures; the engine mirrors the code side onto
the test side). `intent` is free text — an unchecked comment no plan law reads.

**Why:** the plan gate refuses only what would break the QUEUE. What a plan means —
naming, layering, duty coverage, wiring — cannot be settled by regex over prose
without billing repairs for paraphrases; it is settled by the execution gates that
compile and run the plan, where every verdict is typed and every failure is
attributable. The minimal gate is the end of the plan-law treadmill: a new
architecture needs zero engine edits and zero new gate tests.

### 7. Sealed red: the judged can never edit the judge

`red_guard` is the engine's proof that stage 1 produced a LEGITIMATE red:

1. **scope** — a byte snapshot before the session; every non-test change is reverted;
2. **vacuity lint** — skipped tests, always-true assertions, missing test cases or
   assertions are refused (per-ecosystem pattern tables, no toolchain parsing);
3. **the engine re-runs the test itself** and accepts only `compile_error` /
   `assertion_failure` that fail for the UNIT's own missing behavior (a compile error
   about a stranger's symbols is not this unit's red);
4. **seal** — `engine_verified`, `test_sha256`, and a byte copy under
   `snapshots/frozen-tests/`. Before every later gate, a tampered test is restored from
   the frozen copy.

**Why:** a tester that edits production to make its test compile, or a coder that edits
the test to go green, would make every downstream verdict a lie. The freeze makes the
judge immutable for the unit's whole life.

### 8. Stage 2 is event-driven, with single writers

The green phase is not a loop inside one process: each step is an artifact with its own
watcher — coder writes `coder-changes/<T2>.json` (the only paid step); the weaver wakes
on a payload whose sha has no result; the green gate wakes on a woven payload with no
verdict. `tdd_stage2` holds the predicates and the **single-writer discipline**:

* `complete_unit` — the `complete/` move — is called ONLY by the green gate;
* `charge_failure` / `write_verdict` are the one writer each of the attempt charge and
  the verdict, called by whichever role DETECTS the failure (gate red vs coder's own
  no-payload session — disjoint, never charged twice).

The attempt semantics: budget is per CONTRACT (`MAX_TDD_RETRIES = 3`; a contract move
resets it), a digit-normalized failure signature repeating a recorded one quarantines
early (no third paid session for the same defect), weave-reject bounces are free but
capped (2), and a restored unit's first session starts INFORMED with the last failure —
unless that failure was already shown on an unmoved world (`fed`), in which case capped
informed grants (3) are the only way forward. Weaver identity (jar + dispatcher bytes)
is part of staleness: a rebuilt tool re-judges old refusals. **Why:** every step is
claimed, tracked and billed alone; no process calls another; and the board, not any
process's memory, is the record.

### 9. The green gate: one build per tree state

Surefire/pytest/jest compile the WHOLE module, so N scoped runs prove nothing more than
one suite run + per-class verdicts. `test_gate.wave_gate_verdict`:

* fingerprints the tree's source bytes; a cached wave verdict for the same fingerprint
  is reused (a sibling re-weave costs exactly one rebuild that refreshes every unit);
* runs a cheap compile probe first — while the module does not compile, every unit's
  verdict is the SAME compile error, shared verbatim (`_tree_wide_failure`);
* only a compiling module earns the expensive per-class run; the selector→class join is
  the TOOL's typed `unit_match`, never engine-side fuzzy matching — ambiguity falls back
  to the unit's own scoped build (costs a compile, never a wrong attribution);
* verdicts must be typed (schema-version door); a killed build's corrupted fork output
  is detected and healed by the scoped path, never laundered into every unit's verdict.

**Why:** per-unit rebuild storms were a real cost class; the engine reads only the
runner's normalized fields (`status`, `missing_symbols`, `member_demands`, `classes`,
`blamed_files`) and never parses toolchain text — that grammar lives in the run-test-tool
and the adapters.

### 10. Attribution: who answers for a failure

A module-wide compile error is not automatically the current unit's fault.
`tdd_engine._attribution` decides from TYPED evidence:

* own-file structural blame / a demand on MY exported type → **charge** me;
* a demand owned by a pending peer (its type is queued, its payload pending) → **defer**
  (charging the victim for the peer's absence is the storm class);
* an unresolvable missing type nobody owns → a **scheduling hole** (fatal, names the
  gap) — unless it is demand-attached (conditional, not a hole);
* a completed unit's file that no longer compiles under a moved binding → a **reopen
  REQUEST** to its owner (`request_reopen`, capped by `MAX_REOPENS`); gates ask, they
  never reach into another role's state;
* quarantine rolls the poison weave back — unless the payload is proven harmless
  (compiles, suite completes with it), where reverting would hole every importer;
  dependents cascade to `error/` with their reason, and rollback holes are surfaced.

**Why:** every misattribution either bills an innocent session or freezes a domain.
The decisions rest on typed fields and board facts, never on prose scraping.

### 11. Finiteness: no path loops forever

| Guard | Scope | Cap |
|---|---|---|
| `attempt_ledger` | stage-2 attempts per contract | `MAX_TDD_RETRIES = 3`, 2 free bounces, signature short-circuit |
| informed grants | restored units at budget | `MAX_INFORMED_GRANTS = 3`, enforced in ONE place so no restore path bypasses it |
| `lifecycle` | the TASK's whole life, never reset | 8 billed sessions, 2 reopens, 2 restores, 1 tool rerun per input hash → terminal `exhausted` |
| `plan_wave` | repair rounds | 2 per bucket + zero-byte fingerprint starvation |
| `plan_drafts` | re-drafts of a refused context | `MAX_REDRAFTS = 2` |
| session budgets | tool calls per session | registry in `settings`; hard kill at `max(budget+4, 2×budget)`; overshoot logged |
| `session_policy` | per-call allowlist + per-unit tool caps | violation kills the session at once |
| `locks` | one session per (role, key) | O_EXCL + heartbeat (30s beat, 90s grace); a live holder is never stolen; takeover only via the marker for the exact observed generation |
| drain watch | zero-progress blocked passes | `STUCK_PASSES_FATAL = 4` → stop loudly with the operator remedy |
| crash strikes | session deaths per (role, key) | `MAX_CRASHES = 3`; a stop signal is `interrupted` (no strike), an exception is a named `crashed`, SIGKILL/power loss still count |

**Why:** a session's cost is its number of turns (each re-sends the transcript), so an
unbounded loop is the burn. Every cap is persisted on the board, survives restarts, and
only an explicit operator override (`board.py retry --override-budget`) grants more.

**A death is classified, not guessed.** The attempt file carries an `inflight` marker
from claim time; a marker still set at the next claim means the holder died without an
outcome — that is a crash strike, never a spent attempt. The witness supplies the
classification seam: `agent_runners.on_death(hook)` runs registered hooks with the signal
number before the process dies (and SIGHUP joins SIGTERM/SIGINT unless nohup ignored it —
the operator asked to survive the terminal). The watcher's `_holding` wrapper uses it: a
stop signal clears the inflight marker, releases the lock and ledgers `interrupted` with
the signal name — the operator's choice costs no strike; an exception ledgers `crashed`
with its repr and re-raises, leaving the marker for the next claim to count. SIGKILL and
a power loss leave no line and still count, because the marker survives them.

### 12. Assembly: the boot is the proof

Every scoped gate proves ONE unit; none boots the application. A class the framework
container cannot supply passes every unit gate and still cannot start. `assembly`
detects the scaffold's own smoke test (per-stack data rows) and re-runs it after every
assembly session, plus structural probes: exactly one launchable composition root; the
hollow-boot guard (an entry outside the code root boots green over NONE of the
application — and context-discovering tests search UPWARDS, which no scan directive
fixes); migrations must be APPLIED by something. **Why:** a boot claim is never trusted;
completion is the green boot itself, evaluated by the engine.

### 13. Wave review: bounded outcome, no permanent inspector

After a converged wave, `wave_review` asks the one question structure cannot declare:
did the board deliver what the plan and the seed PROMISED? Strategy self-consistency
and the seed's `## Acceptance` names present (no acceptance section = opted out).
Architecture style is never a finding.
Routing is deliberately finite: first sighting triggers the remedy the finding itself
names (`replan_domain` — the correction rides the board, watchers re-fire by predicate);
the same finding surviving its replan quarantines to ONE `error/` record; every sighting
after is silence. **Why:** an inspector that can re-trigger forever is a treadmill; either
the swarm closed the gap or a human reads one file.

### 14. Neutrality: shape in the engine, words in the data

Three data planes keep the law stack-agnostic:

* **`stacks/`** — toolchain facts keyed by build markers (how to build/test/typecheck a
  tree, import-gap grammar, corrupt-output healing). Adapters are discovered by file;
  every method defaults to "not applicable", so an unknown stack is silent, never
  treated as another one. Engine modules ask the registry; naming a build manifest in
  an engine file fails the gauntlet's stack-isolation pin.
* **`stack-profile.json`** (per tech-stack skill) — the law's vocabulary: config-document
  tails, assembly rows, source roots, language resolution. A missing key makes the
  reading SILENT for that stack — the documented absence, never a Java default.
* **`vocab.json`** (per strategy skill) — the closed capability tokens, loaded once;
  Python constants and rendered carriers are derived from it.

`law_fingerprint` hashes exactly these law surfaces (gate modules + profiles + vocab),
so a law edit re-opens parked work and a prompt edit never does. Prose-derived
verdicts stay advisory. **Why:** words hardcoded in engine regexes make rules
silently dormant on every other stack — the treadmill this design ends. A new seed with
a new architecture needs zero engine edits and zero new gauntlet tests: the minimal
gate refuses no shape, so there is no per-convention pin left to write.

### 15. Sessions: one launcher, policy before billing

Everything that starts a billed session goes through `backends/launch.launch()`:
profile resolved from the filesystem-derived registry (refusing with the exact path
BEFORE billing), model choice read from the environment (`SWARM_SUPERVISOR_MODEL` /
`SWARM_MODEL` — a prompt must never know which model runs it) with a deny-list veto on
explicit overrides, argv from the backend's own builder, the ONE kill-ceiling policy,
and the post-check that judges the artifact. The copilot path mirrors the authored
profile's deny rules into `--deny-tool` (its `--allow-all-tools` would otherwise make
them advice) and runs `session_policy` on the live tool-call stream. `agent_profiles`
parses each profile ONCE and answers many needs — preflight, write grants, ownership —
because two readers of one frontmatter is how they start disagreeing.

---

## Implementation conventions

* **Families with stable roots.** `tasks.py`, `task_queue.py`, `ddd/__init__.py`,
  `test_gate/__init__.py`, `tdd_engine/__init__.py` re-export their family's surface;
  callers never import the inner modules directly. Inner cross-references are wired by
  the `_SIB` late-binding pass at package import (the flat file's single-namespace
  semantics, without the eager import cycle).
* **`_vocab` leaves.** Verbatim constants (regexes, templates, tables) live in a
  dependency-free leaf module per family — constants have no sibling dependencies.
* **Verdict shapes.** Gates return `None` (lawful) or a reason string; the security
  check returns advisory lines; refusals render as ERR-pointer lines (or `Refusal`
  tuples that are still strings). One record's problems ride ONE message; a batch's
  problems ride ONE verdict. Nothing stops at the first error — a hidden second defect
  would exhaust the repair ladder.
* **Atomic durable writes.** Board records are written tmp-then-`os.replace`; ledger
  mutations are `flock`-guarded read-modify-writes; locks are O_EXCL with generation
  tokens. A crash never leaves a half-record another watcher can read.
* **One ledger writer.** `board_ledger.append` is the sole writer of `ledger/swarm.jsonl`
  for the engine and the watchers alike (`watchers/_lib/_records.ledger` delegates to
  it). Its nested-write guard recognizes the thread already holding the flock, so a
  signal handler can record an interruption mid-write without deadlocking on itself.
* **Pure functions over board bytes.** Gates read files and return verdicts; they spawn
  no sessions and move no records except through their single-writer functions.
  Reporting (`drain_report`, `status`, `board_view`) never schedules or bills.
* **Stdlib only.** No pip dependency is load-bearing; the schema validator is an
  auditable subset, the YAML preflight degrades to a colon heuristic.
* **Docstrings state the law.** Each module's docstring is its design contract — the
  failure class it exists to kill. A hygiene pin forbids calendar dates and seed numbers
  in engine/suite prose: history belongs in the process reports, not the law.

---

## Extending the factory

| You want to add | You write | You never touch |
|---|---|---|
| A new tech stack | one `stacks/` adapter + `tech-stack/<stack>/stack-profile.json` + the skills | any engine module |
| A new spec architect | one `SpecContract` entry + its ddd trio + one gauntlet fixture | the generic spec suite, the obligation predicate |
| A new architecture / seed | the seed description + its strategy | the plan gate (it refuses no shape — only schema, ids, graph) |
| A new advisory check | one pure function in `plan_laws` printed as `[advice]` + its gauntlet case | the refusal grounds (deliberately minimal) |
| A new agent role | its profile (the roster is a directory listing; ownership derives from its grants) | `agent_profiles`, the launcher |

## Proving a change

The gauntlet is the record: `python3 gauntlet/run_gauntlet.py --deep` re-proves every
law on throwaway boards (the planner/security suites live in `test_plan_gates`, the
drain suites in `test_tdd_attribution` and `test_ledger_and_waves`). Two rules: **no
merge without a case**, and every new law ships **mutation-proven** — revert the fix
and exactly its pins go red. Operator surfaces while a run is live: `python3
witness/status.py` (board truth), `watchers/doctor.py` (every watcher's own wake/gate
answer), `witness/session_audit.py` (what sessions cost), and the `plan-refusal` lines
of `<board>/ledger/swarm.jsonl` (which refusal, which context, at which tier and repair
round). See `gauntlet/README.md` for the full pre-flight design.
