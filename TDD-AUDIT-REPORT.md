# TDD AUDIT REPORT — event-driven stage watchers, the two JAR tools, and the loop bound

Date: 2026-12-14. Replaces the previous report in full (its findings were written against a tree that no longer exists:
e.g. "the frozen test is a convention" is now answered by `witness/red_guard.py::restore_frozen_test`, and the
orchestrator it described was deleted).

Scope: `watchers/` (`_lib/`, `_stage_agent.py`, `agent-{tester,coder,evaluator,assembly}.py`), the engine
(`witness/tdd_engine/`, `witness/dispatchers.py`, `witness/attempt_ledger.py`, `witness/test_gate/`, `witness/red_guard.py`,
`witness/assembly.py`), the skill scripts (`.opencode/skills/ast-dispatcher`, `.opencode/skills/code-weaver-dispatcher`),
and the two tools: `ast_tools/ast_extrator_java` (**ast_extractor**) and `ast_weaver_tools/ast_weaver_java` (**ast_weaver**,
the code-weaver, rebuilt in four phases in this session).

Method: static reading of the code, plus the weaver's own test suite (128 tests green). The board (`blackboard/`) is empty, so
**no live run was executed**. Findings cite `file:line`; anything that depends on runtime behaviour is marked *(inferred)*.

---

## 0. Short answers

| Question | Answer |
|---|---|
| Is the process activated by events, with no orchestrator? | **Mostly.** Every agent is an independent polling watcher over `blackboard/` (`_lib/_agent.py` `watch()`, default 10 s). Wake = a pure predicate over board files; claim = `O_EXCL` lock; park = bytes on disk. `run_phases.py`/`pipeline.py` are gone (pinned by `test_dw6`). **But** the engine that each stage watcher calls (`tdd_engine.drain_queue`) still carries orchestrator behaviour (§3). |
| Are there watchers for the tools? | **No.** `ast_extractor` and `ast_weaver` have no watcher, no wake predicate, no lock, no attempt counter, no ledger line of their own. They are subprocesses started *synchronously inside* an agent watcher's session (§2). |
| Do all tasks have a concrete attempt cap? | **Per layer yes, end-to-end no.** Every automatic retry path has a number (§5), but three paths are unbounded or unwired: completed units can be **reopened without a counter**, `autogrant_progressing()` is **orphaned** (no caller), and stage 1/3/4 keep **no cross-pass memory**. Plus one *(inferred)* re-emission loop for stage 4. |

---

## 1. The process as implemented today

```text
planning watchers (9)  ──►  blackboard/queue/T0..T4-nnn.json        (plan tier, out of scope here)

agent-tester   (stage 1) ┐ watchers/_stage_agent.StageAgent (_lib.Agent): poll 10 s
agent-coder    (stage 2) ├ wake  = queued record of MY stage, every dependsOn in complete/, domain root not held by container
agent-evaluator(stage 3) ┤ claim = blackboard/locks/<role>.<id>.lock   park = blackboard/parked/<role>.<id>.json
agent-assembly (stage 4) ┘ work  = impl.run_pass(args(stage, only=<id>, limit=1)) → tdd_engine.drain_queue → execute_with_tdd
                                    │
                                    ├─ invoke  : LLM session (copilot/opencode) with the unit brief (+ feedback)
                                    └─ verify  : engine-side gates, TOOLS INCLUDED (below)
```

Per stage, what the engine does around the session (and where the tools run):

| Stage | Before session | After session = the gate | Tool calls (synchronous subprocess) | Completion |
|---|---|---|---|---|
| 1 tester | `red_guard.snapshot` | `_tester_close_out` (`tdd_engine/_grants.py:236`): `enforce_scope`, `lint_test`, **engine re-runs the test** (`derive_red_phase`), `stamp_record` (seals `test_sha256`, copy in `snapshots/frozen-tests/`), classpath-gap check | **ast_extractor** via `dispatchers.run_ast_dispatcher` (`_grants.py:278`) → `ast-context/<T1>.json` | `T1` moved to `complete/` only after the AST contract exists |
| 2 coder | `ast_context_problem` gate; `red_guard.snapshot`; batch of ≥4 payload-less peers (`_vocab.py:21-23`) | `red_guard.enforce_scope(strict)` undoes any non-payload edit; then `verify()`: `restore_frozen_test` → **weave** → defer while sibling payloads pending → `test_gate.green_test_result` (one suite run per tree fingerprint) | **ast_weaver** via `dispatchers.run_code_weaver_dispatcher` (`dispatchers.py:542`) → `weave-results/<T2>.json` | `T2` moved to `complete/` on green |
| 3 evaluator | `refactor_audit.snapshot_sources` | build gate + **engine re-runs the frozen test** on the refactored tree; failure → `_undo_refactor` | none | `T3` complete on green |
| 4 assembly | `assembly.ensure_tasks()` queues the task (zero sessions) | `assembly.gate`: boots the app via `run-test-tool`, no LLM verdict trusted | none | complete on boot |

Cross-stage ordering is emergent: `T2` wakes only when `T1` is in `complete/`, `T3` when `T2` is, `T4` when all upstream units are.
The "[next] tester done; agent-coder notified" line in `run_ast_dispatcher` is narration, not a notification.

---

## 2. How the two tools are called (and why they are not event participants)

### 2.1 ast_extractor — `ast_tools/ast_extrator_java`

* Called by `ast-dispatcher.py` (a CLI), which `dispatchers.run_ast_dispatcher` (`dispatchers.py:338`) starts with
  `subprocess.run(..., timeout=AST_DISPATCH_TIMEOUT=1800)` **inside the tester watcher's claimed session**, from
  `_tester_close_out`. Nobody else can start it; nothing wakes on `red-phase/<T1>.json`.
* Output: `ast-context/<T1>.json` (`status` ∈ ok | test_contract | unsupported | error). The return value of `run_ast_dispatcher`
  is **ignored**; success is re-derived from the artifact (`ast_file_problem`, `_grants.py:283`), and tooling faults
  (`"JAR"`, `"--tool-root"`, `"could not run"`, `"crashed"`) are recognised by **substring** to raise `FatalPipeline`.
* Real role: reads an **existing** production class/method (`{class, method, methodSource, fields}`). For a greenfield unit it
  does nothing; the contract then comes from a **regex** over the test text (`ast-dispatcher/builders/java.py::extract_java_contract`).
* Tool health: same shape as the weaver *before* this session's work — Spring Boot + picocli for 111 lines of logic,
  `StaticJavaParser` global state, ~15 MB fat jar, ~3 s start, no typed exit codes, no JSON error contract, no `--verbose`.

### 2.2 ast_weaver (code-weaver) — `ast_weaver_tools/ast_weaver_java`

* Called by `code-weaver-dispatcher.py` → `builders/java_weaver.py` → `java -jar … --root … --changes-json …`, started by
  `run_code_weaver_dispatcher` inside the coder watcher's `verify()` (`_drain.py` stage-2 branch), after `restore_frozen_test`.
* Weaver contract now (after the four phases): one JSON `WeaveResult` on stdout; exit `0` applied, `2` no-op, `3` PAYLOAD_INVALID,
  `4` TARGET_UNPARSEABLE, `5` GATE_FAILED, `6` IO_ERROR, `1` usage/internal; atomic write; per-file lock; optional
  `--classpath` semantic gate. The dispatcher was updated only to **accept exit 2** (`ok_exit_codes`, `java_weaver.py:61`).
* **Gap:** the dispatcher/engine still judge failures by *prose*. `_PAYLOAD_REJECT_MARKERS = ("does not parse", "no builder matched",
  "payload", "unsupported", "not parseable", "cannot derive")` (`dispatchers.py:390`) decide whether a failure is a free
  `weave-reject:` bounce. Consequences with the new typed errors:
  * `TARGET_UNPARSEABLE` ("Existing target file does not parse") and a syntax-gate failure both contain `does not parse` → bounced to
    the **coder** although the fault may be the file on disk or the environment;
  * `GATE_FAILED` from a missing JDK compiler is an **environment** fault but reads as a coder fault;
  * `errorCode` is never read; `weave-results/<id>.json` stores raw stdout only.
  The typed `errorCode` already exists precisely to remove this guessing.

### 2.3 What "no watcher for the tools" costs

1. **No decoupling.** The tester watcher cannot finish until the extractor returns; the coder watcher blocks on the weaver *and* the
   whole green gate inside one `execute_with_tdd` call. A tool hang holds the agent's lock (TTL `timeout+180` = 3780 s) and the
   per-project `stage-project` lock (`_stage_agent.py:110`, polling wait up to 1800 s).
2. **No tool-level idempotence or attempts.** Reruns are decided by mtimes (`_weave_up_to_date`) and the dispatcher's `_cached_success`,
   not by a content-keyed artifact.
3. **No observability.** `blackboard/ledger/swarm.jsonl` has `claim/done/refused/parked` for agents only; tool runs appear only as
   telemetry spans.
4. **Tool faults are fatal for the *agent*.** `FatalPipeline` (tool missing, gate not runnable) aborts the agent pass; the watcher
   parks the task on the board's own state.

---

## 3. Orchestrator remnants inside the "no orchestrator" design

`drain_queue` was restricted to `stage`+`only`, but it still performs global orchestration on **every** wake of **every** stage watcher:

| # | Remnant | Evidence | Effect |
|---|---|---|---|
| R1 | Whole-board scans and repairs per wake | `_drain.py:63-130`: `load_valid_tasks()`, `_ensure_task_parent` for all tasks, `scan_red_phase_gaps()` + `rerecord_red_phase` for **every project** | A coder wake can rewrite tester records of other domains. |
| R2 | Cross-role mutation | `reopen_completed()` (`plan_board.py:201`) moves *completed* units back to `queue/`; `quarantine_dependents` rewrites dependents' files; called from the coder/evaluator gate (`_drain.py:337-345`, `_terminal.py`) | A role changes another role's state without any wake predicate of the owner. |
| R3 | Batching across unclaimed units | `invoke()` batches ≥ `BATCH_MIN_PEERS=4` (up to `BATCH_MAX=4`) payload-less/testless peers into one session (`_drain.py:164-218`) | Work for units B..D happens under A's lock; B..D never claimed. |
| R4 | Sequencing in code, not on the board | the tool call order (`close_out → ast`, `weave → defer → gate`) lives in Python control flow | The artifact chain is not visible or resumable by another process. |
| R5 | Orphaned convergence logic | `autogrant_progressing`, `wait_snapshot`, `STUCK_PASSES_FATAL` were the old watch loop; `grep` finds **no production caller** of `autogrant_progressing` (only gauntlet), `terminal_suite_gate` is called only from `agent-assembly.before_wake` | Retry grants that the ledger design relies on never run (§5, G2). |

---

## 4. Target design: tools as first-class watchers

Principle (ADR-002): *the artifact is the record; the lock is the claim; the park is the loop guard; the ledger is the supervisor's ghost.*
A tool is a **deterministic agent without an LLM**: same `_lib.Agent` loop, `_session` = subprocess. It owns an obligation predicate,
writes one artifact, and downstream predicates read that artifact. Nothing calls anything.

### 4.1 Artifact chain (events = file states)

```text
tester session writes test            ┐
engine re-runs it, stamps red-phase/<T1>.json (test_sha256, status)   ← T1 COMPLETE here (red is valid)
                                       │  wakes
ast-extractor watcher ─► ast-context/<T1>.json   {inputs_sha, status, tool_sha, attempt}
                                       │  wakes (coder predicate: deps complete AND ast-context valid for the T1)
coder session writes coder-changes/<T2>.json     {payload_sha}
                                       │  wakes
code-weaver watcher ───► weave-results/<T2>.json {payload_sha, tree_before, tree_after, status, errorCode, diagnostics, warnings}
                          ├─ applied|no_op ──────────────────────► wakes green-gate watcher
                          └─ error PAYLOAD_INVALID ──────────────► wakes coder (bounded by bounces)
                                                                     error TARGET_UNPARSEABLE|IO|GATE(env) ► park on blocker, NOT charged to coder
green-gate watcher ────► green-verdicts/<T2>.json {tree_fp, status, signature}
                          ├─ green ──► T2 → complete/ (single writer) ► wakes evaluator
                          └─ red   ──► ledger.consumed += 1 ► wakes coder with the verdict as feedback (if cap not reached)
```

### 4.2 `ast-extractor` watcher (`watchers/ast-extractor.py`, role `tool-ast-extractor`)

| Item | Design |
|---|---|
| Keys | every `T1` id with a valid engine-stamped `red-phase/<T1>.json` |
| Obligation | `ast-context/<T1>.json` missing **or** its `inputs_sha` ≠ sha256(test bytes ‖ red record ‖ production file bytes ‖ jar sha) |
| Claim / lock | `tool-ast-extractor.<T1>` (TTL = timeout+60; timeout **120 s**, not 1800) |
| Work | run `ast-dispatcher.py` (unchanged), no LLM, no backend, no profile |
| Artifact | `ast-context/<T1>.json` (+ `inputs_sha`, `tool_sha`, `attempt`); failure → `ast-context/<T1>.error.json` with a **typed** class: `unsupported` (not a failure), `tool_missing`, `crash`, `timeout` |
| Attempts | `max_attempts = 2` (deterministic: an identical rerun gives an identical result; the 2nd covers an infra flake only) |
| Facts / park | `inputs_sha` + jar sha: parks until test/record/source/jar bytes move; a tool rebuild un-parks it |
| Downstream | coder predicate adds `ast_context_valid(T1)`; today's `ast_context_problem` gate in `invoke()` becomes the predicate |
| Ledger | `tool-run` line per run (key, exit, duration, sha) in `swarm.jsonl` |

### 4.3 `code-weaver` watcher (`watchers/code-weaver.py`, role `tool-code-weaver`)

| Item | Design |
|---|---|
| Keys | every `T2` id with a schema-valid `coder-changes/<T2>.json` |
| Obligation | `weave-results/<T2>.json` missing **or** `payload_sha` ≠ sha256(payload bytes) (replaces mtime heuristics) |
| Claim / lock | `tool-code-weaver.<T2>` **and** the existing `stage-project.<project>` lock (serialises tree mutation, shared with the coder/gate) |
| Work | `restore_frozen_test` → `_reset_stale_weave` → `java -jar code-weaver.jar …`; store the jar's JSON **verbatim** + `tree_before/after` |
| Outcome routing | by **`errorCode`**, never by prose: `PAYLOAD_INVALID` → coder bounce (counts in `bounces ≤ 2`); `TARGET_UNPARSEABLE`, `IO_ERROR`, `GATE_FAILED` (env) → park on a blocker, **not** charged to the coder; semantic-gate rejection (`--classpath`) → counts as a coder attempt |
| Attempts | `max_attempts = 1` **per `(payload_sha, tree_before)`**: same bytes ⇒ same result ⇒ never rerun |
| Facts / park | `payload_sha` + tree fingerprint + jar sha |
| Options | `--classpath` / `--semantic-mode` from `settings` (default off; `warn` while sibling units are missing, `fail` for the wave gate) |

### 4.4 `green-gate` watcher (verifier; same shape)

Keys: `T2` with `weave-results` applied/no-op **and** no queued sibling payload (today `_sibling_payloads_pending`). Work:
`test_gate.green_test_result` (one suite run per tree fingerprint already exists). Writes `green-verdicts/<T2>.json`; it is the **only**
writer of `complete/` for stage 2 and of the attempt-ledger charge. A red verdict wakes the coder; a green one wakes the evaluator.
This removes `execute_with_tdd`'s `invoke→verify` loop: each iteration becomes a board state.

### 4.5 What shrinks in the existing watchers

* `agent-tester`: session + red proof only; `_tester_close_out` stops calling the extractor and ends at `stamp_record`.
* `agent-coder`: session only (payload write). Wake predicate = `deps complete ∧ ast_context_valid ∧ (no payload ∨ open rejection with budget)`.
* `drain_queue` global scans (R1), cascades (R2) and batching (R3) move to explicit repair watchers or are deleted; `reopen_completed` becomes a
  *request artifact* (`reopen/<T2>.json`) that the owner's predicate consumes, counted by the lifecycle ledger (§5.3).

### 4.6 Launch, status and pins

* `WATCHERS.txt`: add the three tool watchers to the launch list (today only the planning nine are listed; the stage watchers are a footnote).
* `--status` for tools: locks, parks, wake list, jar sha, last `tool-run`.
* Gauntlet pins to add: *tool watchers import no agent and start no LLM session*; *identical inputs ⇒ no second run*; *a tool fault never charges a
  coder attempt*; *coder predicate is silent without a valid ast-context*; *every typed `errorCode` has a routing row*.

### 4.7 Migration order (each step shippable and reversible)

0. Loop safety first: §5.3 fixes (lifecycle ledger, reopen cap, wire or delete `autogrant`, stage-4 re-emission).
1. Route weave outcomes by `errorCode` in the dispatcher (small, removes the prose markers).
2. `ast-extractor` watcher + coder predicate.
3. `code-weaver` watcher.
4. `green-gate` watcher; retire the `invoke/verify` loop and the R1–R3 remnants.
5. Lean-out `ast_extrator_java` like the weaver (drop Spring Boot/picocli, JSON result, exit codes, `--verbose`, shaded jar).

---

## 5. Attempt caps — is there a concrete number, and can anything loop forever?

### 5.1 Caps that exist (verified in code)

| Layer | Cap | Where | Behaviour at the cap |
|---|---|---|---|
| Watcher claim | `max_attempts = 1` for every stage watcher | `_stage_agent.py:35` | first refusal/quarantine/deferral **parks** the key (`_lib/_agent.py:202`) |
| Same refusal twice | parks at attempt ≥ 2 | `repeated_refusal`, `_agent.py:202` | n/a for stage watchers (cap already 1) |
| Crashed sessions | `MAX_CRASHES = 3` | `_agent.py:17` | parks with `stale-lock-crashes` |
| Coder TDD attempts | `MAX_TDD_RETRIES = 3` charged attempts per **contract lifetime** | `settings.py:417`, `_execute.py:97`, ledger `blackboard/attempts/<id>.json` | quarantine to `error/` |
| Weaver bounces | `MAX_WEAVE_REJECT_BOUNCES = 2` (billed session, uncharged attempt) | `settings.py:434`, `_execute.py:176` | afterwards charges like any failure |
| Same failure signature | short-circuit | `_failure_signature`, `_execute.py:188` | stops remaining attempts |
| Informed grants | `MAX_INFORMED_GRANTS = 3` per contract | `settings.py:431`, `_grants.py:107` | **only enforced inside `autogrant_progressing` (no caller)** |
| Contract move | ledger resets when task/red/AST bytes change | `attempt_ledger.contract_hash` | fresh budget (intended) |
| Tester / evaluator | `attempts = 1` per pass | `_execute.py:97` | quarantine; **no ledger** |
| Assembly | `attempts = 3` per pass | `_execute.py:97` | quarantine; **no ledger** (`is_tdd` is stage 2 only) |
| Session size | call budgets 8 / 6 / 12 / 12 (stage 1-4); timeouts 900 s session, 3600 s watcher | `settings.py:197-201`, `_stage_agent.py:34,99` | hard kill |
| Park release | only when facts move (and blockers clear) | `_park.py::park_state` | unpark ⇒ one more attempt |
| Law fingerprint release | at most once per law change | `_park.py::_law_gate` | re-parks if it fails again |

Worst-case **billed sessions per unit per contract**, as the code stands:

| Stage | Automatic | With operator `board.py retry` |
|---|---|---|
| 1 tester | 1 (+ free resume-closes) | unbounded (no ledger) |
| 2 coder | **5** = 3 charged + 2 bounces; **8** if `autogrant` were wired (+3 grants) | each restore adds one informed attempt; `execute_with_tdd` does **not** check `MAX_INFORMED_GRANTS` |
| 3 evaluator | 1 | unbounded (no ledger) |
| 4 assembly | 3 per pass | unbounded (no ledger) |

So a bounded number exists **for the coder inside one contract**. The process as a whole is bounded only if the gaps below are closed.

### 5.2 Loop and budget gaps (ordered by risk)

| ID | Gap | Evidence | Risk |
|---|---|---|---|
| **G1** | **Reopen has no counter.** A green unit's ledger is cleared (`_execute.py:128,174`), so `reopen_completed` (`plan_board.py:201`, callers `_drain.py:337,341`, `_terminal.py:186-209,274`) gives it a **fresh 3-attempt budget every time**. Two units that keep breaking each other's binding can ping-pong indefinitely, each cycle billing sessions. | no `reopen` count anywhere (`grep`) | **High** — the only true unbounded cycle |
| **G2** | **`autogrant_progressing()` is orphaned.** The design (grants capped at 3, collateral unwinding) depended on the deleted watch loop; no watcher calls it. Today the only restore path is manual `retry`, which bypasses the grant cap. | callers: gauntlet only | Medium — cap is documentation, not behaviour |
| **G3** | **Stage 4 re-emission** *(inferred)*: `assembly.ensure_tasks()` runs on every assembly tick (`agent-assembly.py:34`) and de-duplicates with `load_index()` which **ignores `error/`** (`plan_board.py:41-53`, `assembly.py:526-529`). After a quarantine it can emit a new stage-4 task (the id allocator also ignores `error/`, so it can reuse the same id). The park's blocker (error file still present) probably holds it, but a queued zombie T4 keeps `QUEUE_DIR` non-empty, which **disables the terminal suite gate** (`agent-assembly.py:36`). | `assembly.py:519-569` | Medium |
| **G4** | **No lifetime budget across stages and reopens.** Budgets are per stage/contract; nothing says "this task may cost N sessions in total, then stop". | no such counter | Medium |
| **G5** | **Park facts omit the artifacts the wake depends on.** `StageAgent.facts` = contract hash + digest of queue/complete ids (`_stage_agent.py:71`). A sibling's payload or weave result changes neither, so a deferred coder stays parked until some task *completes or is quarantined*. It cannot loop (nothing changes), but it can stall behind a silent peer. | `_stage_agent.py:71-75`, `_pending.py:155` | Low-Medium (stall, not loop) |
| **G6** | **Fatal/deferred tasks un-park on any board movement.** The `board` fact digests every queue/complete id, so unrelated progress re-wakes every parked unit once (zero billing while deferred, one verify pass each). Bounded by the number of board changes; noisy. | `_stage_agent.py:73` | Low |
| **G7** | **Tester/evaluator/assembly restores are unmetered.** No ledger (`is_tdd` only for stage 2), so `board.py retry` can re-bill them indefinitely. Human-gated, not automatic. | `_execute.py:96-101` | Low |
| **G8** | **Batching bypasses the claim** (R3): sessions bill for units whose own lock/attempt state was never touched, so their per-unit counters under-report spend. | `_drain.py:164-218` | Low |

`watch()` itself is an infinite poll by design (`--ticks N` bounds it); that is a daemon, not a retry loop. All the gaps above are about **billed work**.

### 5.3 Required rule set (what "cannot be an infinite loop" means concretely)

1. **Lifecycle ledger** `blackboard/lifecycle/<task-id>.json`: `{sessions_billed, charged, bounces, grants, reopens, state}`; one writer per field.
2. **Hard numbers** in `settings.py` (names suggested): `MAX_SESSIONS_PER_TASK = 8` (all stages, all contracts), `MAX_REOPENS = 2`,
   `MAX_TOOL_RERUNS = 1` per input hash, `MAX_RESTORES = 2` (operator `retry`).
3. **Terminal state `exhausted`**: reaching any hard number moves the task to `error/` with `exhausted: true`; `retry` refuses unless the
   operator passes an explicit budget override (written to the ledger). No automatic path can leave `exhausted`.
4. **Reopen as a request**, not a move: `reopen/<T2>.json` consumed by the owner's predicate, rejected when `reopens ≥ MAX_REOPENS`
   (the requester is then charged instead: its own unit quarantines with the cause).
5. **Wire or delete `autogrant_progressing`**; if kept, it becomes a watcher whose predicate is its own docstring, and `execute_with_tdd`
   enforces `MAX_INFORMED_GRANTS` itself.
6. **Stage-4**: `ensure_tasks` uses `load_index(include_error=True)`; the id allocator reserves ids seen in `error/`.
7. **Park facts** include the digests of every artifact the predicate reads (payload, ast-context, weave-result, verdict).
8. **Tools carry their own ledger line and cap** (§4.2-4.4), so a tool fault can never consume a coder attempt.

---

## 6. Other defects found (not loop-related)

| # | Finding | Evidence |
|---|---|---|
| D1 | Tool faults are recognised by substring (`"JAR"`, `"could not run"`, `"crashed"`) | `_grants.py:286-287` |
| D2 | `AST_DISPATCH_TIMEOUT` / `WEAVER_DISPATCH_TIMEOUT` = 1800 s for sub-second tools; a hung JVM holds the agent lock ~63 min | `settings.py:439-440` |
| D3 | Extractor returns only the **first overload** and only for an existing class; greenfield contracts rely on a regex over test text | `AstExtractorEngine.java`, `builders/java.py:48` |
| D4 | `ast_extractor` still Spring Boot + picocli + `StaticJavaParser` global config (the weaver's phase-4 work applies 1:1) | `AstExtractorApplication.java`, `pom.xml` |
| D5 | `invoke_agent` hard-codes `"github"` as backend for the copilot path while the watcher resolves `--backend/SWARM_BACKEND` | `copilot_backend.py:335` |
| D6 | `WATCHERS.txt` launch section lists only the nine planning watchers; the four stage watchers (and any tool watcher) have no launch line | `WATCHERS.txt:11-60,151` |
| D7 | The working tree carries 63 uncommitted changes (including the new `red_guard.py`, `session_policy.py`); audit conclusions about the freeze/scope guards hold for that tree, not for `HEAD` | `git status` |

---

## 7. What is solid (kept as-is)

* The board-as-state design: `O_EXCL` claim with TTL, park-on-bytes, ledger lines, attempt files written atomically (`_lib/_records.py::_atomic_write`).
* The judge/judged separation is now enforced by the engine: scope enforcement (`red_guard.enforce_scope`), engine-owned red record with sealed
  `test_sha256` and a frozen copy, `restore_frozen_test` before the green gate, engine re-run of the frozen test after refactor, `_undo_refactor`.
* The coder-side economics: contract-hash ledger, failure-signature short-circuit, free re-verification of restored units, one suite run per tree
  fingerprint (wave gate).
* The weaver as a component: atomic write, fail-closed gate, per-file lock, typed result, idempotent re-weave (golden matrix), optional semantic gate.

## 8. Not verified

No live run (empty board), so G3/G5/G6 are *(inferred)* from code paths; the worst-case session counts in §5.1 are derived from the constants and
`execute_with_tdd`, not measured. The proposed watchers are a design, not an implementation: none of §4 exists yet.

---

## 9. Phase 0 status (loop & budget safety) — implemented 2026-12-14

Gauntlet: default, `--deep` (449 checks / 135 tests) and `--shuffle` all green; 7 new pins in `gauntlet/test_ledger_and_waves/test_lw_lifecycle.py`.

| Gap | Resolution |
|---|---|
| G4 / §5.3 rules 1-3 | `witness/lifecycle.py` + `blackboard/lifecycle/<id>.json` (`sessions_billed, charged, bounces, grants, reopens, restores, tool_failures, state`), locked read-modify-write, one writer module per field. Hard caps in `settings.py`: `MAX_SESSIONS_PER_TASK=8`, `MAX_REOPENS=2`, `MAX_TOOL_RERUNS=1`, `MAX_RESTORES=2`. Hitting one raises `ExhaustedTask`; the task is quarantined with `exhausted: true`; `board.py retry` refuses it unless `--override-budget` (recorded, grants one fresh budget). Sessions are billed in the one place they start (`_drain.invoke`, batches included). |
| G1 | `reopen_completed` is now only the owner-side primitive. Gates call `task_queue.request_reopen` -> `reopen/<id>.json` (takes one of the owner's `MAX_REOPENS`); the owner stage's watcher consumes it in `StageAgent.before_wake` (`apply_reopen_requests`). A refused request raises `ExhaustedTask` in the requester (contract regression, mockability) so it answers for its own failure. The per-contract attempt ledger is still cleared on green; the lifecycle ledger is what bounds the cycle. |
| G2 | `autogrant_progressing` deleted (retired watch-loop model; its cascade-unwinding now needs an explicit `board.py retry`). `MAX_INFORMED_GRANTS` is enforced inside `execute_with_tdd` (per contract, reset when the contract moves), so no restore path bypasses it. |
| G3 | `assembly.ensure_tasks` reads `load_index(include_error=True)`; `next_task_id` reserves ids owned by `error/`. |
| G5 | `StageAgent.facts` adds an `artifacts` digest over `coder-changes/`, `ast-context/`, `weave-results/`, `gate-cache/` (the current verdict memo) and `green-verdicts/` (reserved for the future gate watcher). |
| §4.2-4.3 (early part) | `MAX_TOOL_RERUNS`: the AST and weaver dispatchers refuse to rerun on input bytes they already failed on (`dispatchers.run_ast_dispatcher` / `run_code_weaver_dispatcher` meter the unchanged bodies). Not yet keyed on the tool jar's identity. |

Behaviour changes to know: a reopen now takes one watcher tick (the owner consumes the request); restores of non-cascade quarantines are counted; `next_task_id` skips ids found in `error/`.

## 10. Phase 1 status (weaver routing & tool timeouts) — implemented 2026-12-14

Gauntlet `--deep` and `--shuffle` green (8 new pins in `gauntlet/test_ledger_and_waves/test_lw_tool_routing.py`, one of them driving the real jar); weaver JUnit 128/128.

| Item | Resolution |
|---|---|
| 6. Route by `errorCode` | The jar's `WeaveResult` gained `category` (payload / target / semantic / environment / internal). `builders/java_weaver.py::interpret` parses it; the dispatcher stores it as `weave` (+ typed `fault`) in `weave-results/<id>.json`; `dispatchers._route_weave_failure` decides: `PAYLOAD_INVALID` and payload-category `GATE_FAILED` -> `weave-reject:` bounce (<= `MAX_WEAVE_REJECT_BOUNCES`); semantic `GATE_FAILED` -> ordinary charged failure; `TARGET_UNPARSEABLE`, `IO_ERROR`, `USAGE_ERROR`, `INTERNAL_ERROR`, environment `GATE_FAILED` (no JDK) and dispatcher faults -> `tool-blocker:`, which `_drain.verify` raises as `FatalPipeline` (the stage watcher parks; no coder attempt is charged, and the failure is not counted against the payload's rerun cap). The prose markers survive only for weavers that emit no typed outcome (non-Java builders). Optional `WEAVER_CLASSPATH` / `WEAVER_SEMANTIC_MODE` env turn on the jar's semantic gate. |
| 7. Substring fault checks | `ast-dispatcher` emits `fault` (`tool_missing`, `tool_timeout`, `no_builder`, `builder_crash`); `dispatchers.LAST_AST_FAULT` + `INFRA_FAULTS` replace the `"JAR"/"could not run"/"crashed"` scan in `_tester_close_out`. |
| 8. Timeouts | `AST_DISPATCH_TIMEOUT` = `WEAVER_DISPATCH_TIMEOUT` = 120 s; the dispatcher is handed `timeout-20` and `_dispatch` now runs the dispatcher in its own session and `SIGKILL`s the whole process group on expiry (no orphan JVM). |
| 9. Backend | `StageAgent._args` stamps the resolved backend on the pass; `copilot_backend.backend_of(args)` feeds `invoke_agent`, the batch call and the planner calls (default `github` only when nothing was resolved). |

Known gap: a weave that previously bounced on "no builder matched" (unknown payload `language`) now parks as an infrastructure blocker.

## 11. Phase 2 status (tools & green gate as watchers) — implemented 2026-12-14

Gauntlet `--deep` (448 checks / 152 tests) and `--shuffle` green; 9 new pins in `gauntlet/test_ledger_and_waves/test_lw_stage2_watchers.py`, including the whole chain driven only by `run_once` ticks.

| Item | Resolution |
|---|---|
| 10. `ast-extractor` | `watchers/ast-extractor.py` (`tool-ast-extractor`, on the shared `_tool_agent.py`): wakes on an executed, engine-sealed red record whose `ast-context/<T1>.json` is missing or has another `inputs_sha` = sha256(test ‖ red record ‖ production file ‖ extractor jar); runs `ast-dispatcher`, stamps `inputs_sha`/`tool_sha`, or writes typed `<T1>.error.json`; `max_attempts=2`; `tool-run` ledger lines. `agent-coder` wakes only on `tdd_stage2.ast_context_valid(T1)`. `_tester_close_out` ends at the seal (no synchronous AST call). `attempt_ledger.contract_hash` now hashes only the test-pinned contract, so a refreshed production member does not grant a fresh budget. |
| 11. `code-weaver` | `watchers/code-weaver.py`: wakes on a schema-valid payload whose sha has no result; claims `tool-code-weaver.<T2>` + `stage-project.<project>`; `restore_frozen_test` -> `_reset_stale_weave` -> jar (`settings.WEAVER_CLASSPATH` / `WEAVER_SEMANTIC_MODE`); writes `weave-results/<T2>.json` with `payload_sha`, `tree_before/after`, `attempt_key`, typed `outcome`. |
| 12. `green-gate` + loop retired | `watchers/green-gate.py` + `witness/tdd_stage2.py`: the gate runs the frozen test, writes `green-verdicts/<T2>.json`, is the only writer of the move to `complete/` and of `consumed` (`charge_failure`, `informed_state` carry the old ledger rules: contract-scoped budget, signature short-circuit, capped grants). `agent-coder` is session-only; `execute_with_tdd` now serves stages 0/1/3/4 only and refuses stage 2; `drain_queue` raises on stage 2. Reopen requests invalidate the stale green verdict. |
| 13. Remnants | `drain_queue` no longer runs `scan_red_phase_gaps` / `_ensure_task_parent` over the board (the dependency-gap check is per unit, in the gate) and cross-unit batching (`BATCH_*`, `_testless_peers`, `_payloadless_peers`, `invoke_agent_batch`) is deleted. |

Still open: `task_queue.load_valid_tasks()` (called by `drain_queue` for stages 0/1/3/4) still quarantines invalid queue files board-wide; a blocked weave (`outcome: blocked`) parks until the jar or payload moves (the jar sha is in the watcher's facts); `agent-evaluator` / `agent-assembly` remain drain-based. None of the new watchers has run against a live board.

## 12. Phase 3 status (extractor lean-out & hygiene) — implemented 2026-12-14

Gauntlet `--deep` (448 checks / 157 tests) and `--shuffle` green; extractor JUnit 5/5; weaver JUnit 128/128. The working tree is committed, so `HEAD` matches the audited code (finding D7 closed).

| Item | Resolution |
|---|---|
| 14. Extractor lean-out | `ast_tools/ast_extrator_java`: Spring Boot, picocli and the symbol solver are gone (plain `main`, `javaparser-core` + Jackson, shaded jar 3.8 MB vs ~15 MB, ~0.5 s). One `JavaParser` per invocation (no `StaticJavaParser`). One JSON document on stdout; typed exit codes `0` ok, `2` TARGET_NOT_FOUND, `3` METHOD_NOT_FOUND, `4` SOURCE_UNPARSEABLE, `6` IO_ERROR, `1` usage/internal; `--verbose` prints the stack trace. Parent bumped from a snapshot to `3.5.15` (version management only). |
| 15. Overloads & greenfield | `extract` returns EVERY overload (`overloads[]` with typed parameters, modifiers and source) and keeps the legacy first-overload keys. New `contract` mode (`--test-file`, `--target-type`) reads the unit's own test as AST: constructions, static and instance calls, declared return types, `when/given().thenReturn` stubs, `verify(x).m()` interactions - comments and string literals can no longer produce facts. `builders/java.py` calls it (the regex implementation is deleted); without the jar it falls back to the base class's usage-line contract. |
| 16. Docs, commit, pins | `WATCHERS.txt` section 2b lists all seven TDD watchers (4 LLM, 3 tool) with launch lines and `--status`. Pins in `test_lw_phase3_pins.py`: no LLM import/call in any tool watcher; identical input hashes never rerun (extractor, weaver, gate, lifecycle cap); tool faults charge the coder nothing; the coder is silent without a CURRENT `ast-context`; every errorCode of the weaver AND the extractor must have a routing row (the pin parses both Java enums, so a new code fails the gauntlet until it is routed). |

Note: the agent profiles still describe the AST context as "first overload only"; the context now also carries `overloads[]` (the legacy keys are unchanged, so the pinned `ast_hints` table remains the signature truth).

