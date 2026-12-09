# 02b — Control plane audit: ADR-002 watchers vs. the transitional orchestration/drain drivers

Read-only audit, 2026-12-09. Everything below was verified by reading the cited code and the live ledger (`blackboard/ledger/swarm.jsonl`, 109 events) unless marked **(by inspection)**, which means the path is evident in the code but I did not reproduce it. No code, skill, agent or board file was changed.

## 0. What the two planes actually are

```text
 WATCHER PLANE (ADR-002, per role, one process each)             TRANSITIONAL PLANE (one process, ordered)
 watchers/<role>.py -> _lib.Agent.run_once                       witness/drain_{github,opencode}.py
   wake -> park_state -> claim(O_EXCL lock) -> attempts_bump         -> orchestration/pipeline.run
   -> brief -> _session -> gate -> done|refused|park                    entry -> specs_and_tasks -> drain
   state: locks/ parked/ swarm-attempts/ ledger/swarm.jsonl            state: queue/ complete/ error/ attempts/ (per task id)
                         \                                           /
                          +----------- both import the same law ----+
                          ddd/, task_creation/, plan_laws/, prompts.py, backends/*
                          (flat sys.path: _lib._law_paths() / family_paths.install())
```

The split is **not** "watchers vs. a dead orchestrator". Of nine role watchers, only the planner is wired *into* the orchestration package (`watchers/agent-planner-architect.py:216` imports `plan_flow._plan_domain_tasks`; line 100 pulls `plan_gates._migration_files`; line 91 documents a re-implementation of `plan_gates._application_tasks_queued`). Stages 1–4 (tester, coder, evaluator, assembly) have no watcher; they run only through `drain_flow.drain`. `docs/adr/002-distributed-watchers.md` lines 93-125 still lists `planner.py`, `emitter.py` and the drain watchers as open work and a repair folder design that was never built, while a planner watcher already exists. The ADR describes a different cutover than the one the code took.

## 1. Dual implementation and split-brain inventory

| # | Mechanism | Implementation A | Implementation B | Divergence today |
|---|---|---|---|---|
| 1 | **Readiness / wake ladder** for plan roles | Planner `blockers()` + `wake()` (`agent-planner-architect.py:100-170`) and each spec watcher's `_needs()` | `run_phases.specs_and_tasks` (`run_phases.py:75-175`) | Same `ddd.validate_*` calls, different order and strictness (see H6). The drain prints `[fatal]` for a missing DB task then `continue`s (does not stop) and still reaches the planner wave. The watcher blocks. |
| 2 | **"Is the domain planned?"** | `Planner._planned(slug)`, per domain (`:91`) | `plan_gates._application_tasks_queued()` (`plan_gates.py:106`), global across domains | A board with domain A planned and B not: the drain says `[skip] application tasks already queued`; the watcher still wakes for B. |
| 3 | **Attempt counters** (4 stores) | `swarm-attempts/<role>.<key>.json` (`_lib/_board.py:attempts_dir`, `_records.attempts_bump`) | `attempts/<task-id>.json` (`settings.ATTEMPTS_DIR`, `attempt_ledger.py`); draft sidecar `*.draft-meta.json` redraft counter (`plan_drafts.py:146`, `MAX_REDRAFTS=2`); in-flow `PLANNER_REPAIR_ROUNDS=2` per bucket (`plan_flow.py:14`) | Different directories, key shapes, reset rules and ceilings. The planner stacks three ceilings: watcher `max_attempts=2` × redraft 2 × repair rounds `2·(contexts+1)`. Only the first one is visible to `_lib` and to the park. |
| 4 | **Park / quarantine** | `parked/<role>.<key>.json` + `park_state` (`_park.py`) | Drain quarantine `error/<id>.json` + `--retry` restore + `attempt_ledger` "LOCKED" state; draft `exhausted/rejected` sidecar state (`plan_flow.py:118`) | Three unrelated "stuck" encodings. A key can be unparked in one and still stuck in another (H3). |
| 5 | **Lock / claim** | `_lib._locks.claim`, O_EXCL + takeover marker (`_locks.py:53`) | **None.** `grep` for locks/`O_EXCL` in `witness/` returns nothing. The drain and the container watcher both execute the stage-0 scaffold; the drain's planner wave (`run_phases.py:166`) and the planner watcher can run at once. | No mutual exclusion between planes (H5). |
| 6 | **Board root resolution** | `_lib.board_root()` reads `SWARM_BOARD_DIR` at access time (`_board.py:67`) | `settings.BLACKBOARD = ROOT / "blackboard"` frozen at import (`settings.py:18`); `QUEUE_DIR`, `COMPLETE_DIR`, `ERROR_DIR`, `DOMAIN_DIR`, `ATTEMPTS_DIR` derive from it | With `SWARM_BOARD_DIR` set, locks/parks/ledger move and the queue/domain dirs do not. `doctor.py` mixes both (`:87` vs `:154`). |
| 7 | **Brief construction** | Watcher `build_brief()` per role, e.g. planner `:40` (data header) and the base `Agent.brief` | `prompts.build_planner_prompt` (`prompts.py:186`), `build_task_message` (`:537`), `spec_state_lines` (`:375`), `skill_tier_map` (`:64`) | The planner watcher's `brief()` is only a header for the ledger; the real message is built inside `plan_flow`. The container watcher reuses `prompts.build_task_message` (correct). Security/strategy briefs are watcher-local copies of the board-path lines. |
| 8 | **Backend CLI invocation** | `_lib/_agent.py:_session` (`:200-250`) builds the command via `copilot_backend.build_copilot_command` / `opencode_backend.build_command` and calls `run_agent` directly | `copilot_backend._run_phase` (`:380`) / `opencode_backend._run_phase` (`:33`), reached through `run_planner`, `run_planner_repair`, `invoke_agent*`, `run_pass` | Two launch paths for the same CLI. `hard_kill_ceiling`'s docstring (`copilot_backend.py:97-110`) records the incident this caused (watcher armed raw `max_calls`, drain armed `max(budget+4, 2×)`; every 12-03 watcher session died one call past cap). The shared function fixed the number, not the duplication. |
| 9 | **Planner session post-check** | `copilot_backend._draft_reason` (`:426`) | `opencode_backend._draft_reason` (`:72`) | Byte-identical copies in two backends. |
| 10 | **Call-budget number** | `Agent.max_calls`: `call_budget(...)` in container/DB/planner watchers, **literals** in security 8 (`:45`), performance 8 (`:41`), AI 8 (`:50`), strategy 14 (`:90`), discovery 10 (`:46`), mapping 10 (`:35`) | `settings.AGENT_CALL_BUDGETS` (`settings.py:135`) used by `_run_phase` | Same value today; six restatements, no pin (`02a` row 18). |
| 11 | **Profile resolution** | `_lib/_backend.py` (`PROFILE_TREES`, `_frontmatter_name`, `_lib/_agent.py:profile_source`) | `copilot_backend.read_profile_name/list_profiles/resolve_profile` (`:41-94`), `agent_profiles.PROFILE_DIRS` (`agent_profiles.py:31`) | Three profile-tree resolvers. `_lib` re-reads front matter itself "so settings.ROOT relocations never hide a real profile" (`_backend.py`), i.e. a deliberate copy. |
| 12 | **CLI verb / runner string** | `settings.BOARD_CLI = "watchers/board.py"` (`settings.py:324`) | Previously `RUNNER_SCRIPT` in `drain_github.py` (commits `9f59b00`, `0f6480b`) | Fixed to one constant; the watcher briefs and `plan_flow` now both read it. Listed because it was a live incident. |
| 13 | **Operator verbs** | Planner `--replan` / `--retask` (`agent-planner-architect.py:main`), implemented by `task_queue.replan_domain/retask_domain` | `cli_args.py` docstring says `--replan` was removed; `plan_flow` messages still say "relaunch with --replan <slug>"; `drain_*.py` has `--retry` only | The verbs an operator is told to run live in the watcher, but the refusals are produced in a module the drain also drives. A drain-side failure prints a `--replan` hint the drain cannot execute. |
| 14 | **Observability** | `ledger/swarm.jsonl` via `_records.ledger` (flock) | `status.py` (reads `queue/complete/error` + `attempt_ledger`), drain prints, `telemetry` | `status.py` never opens `swarm.jsonl`, `parked/`, `locks/` or `swarm-attempts/`. The planner wave run by the drain writes no ledger line. |
| 15 | **Stage-0 identity** | `agent-container.scaffold_record/artifact_of` (export marker + `workspace.task_path`) | `tdd_engine` stage-0 resume guard | The watcher says its rule is "the identical rule the drain applies" (docstring); there are two copies of it. |
| 16 | **Module path bootstrap** | `_lib._law_paths()` (`_board.py:96-108`, five `sys.path.insert`s) | `family_paths.install()` (`family_paths.py`), imported by `settings` | Two path bootstraps for the same four family folders; module names are global (flat imports). |
| 17 | **Docs of the split** | `docs/adr/002-distributed-watchers.md` | `drain_opencode.py` docstring lists `watchers/discovery.py`, `mapping.py`, `strategy.py`, `database.py`, `security.py`, `performance.py`, `ai.py`; the real files are `agent-*.py` / `domain-*.py` | The module docstring points operators at files that do not exist. |

## 2. State-transition and deadlock hazards

Each item gives the trigger, the exact mechanism, and the evidence. "Edit" means changing an agent profile, a skill, or a gate module.

### H1 — A gate/skill/agent fix never unparks a wedged key (confirmed in the live ledger)
- `park_state` opens a park only when the recorded **fact hashes** move (`_park.py:park_state`). `Planner.facts` (`agent-planner-architect.py:172`) hashes strategy, slice, context map, spec files and the queue ids. It does **not** hash gate code, `LAW_VERSION` (`plan_drafts.py:108`, last changed 2026-12-02), SKILL.md or the agent profile.
- After fixing a law, a parked planner stays parked. The ledger shows the operator did this by hand **three times in two hours** (11:32, 11:51, 13:25): each `unparked` event is an *operator* note ("the park's two ERR lines were the case-join phantom (465ae49 fixes it)…"), not an engine event. There is no unpark verb in `watchers/` or `witness/` (`grep -i unpark` finds only `_park.py` and the schema enum), so these were hand edits to `parked/` and the ledger.
- Fix class: add a law fingerprint to every `facts()` (see §3).

### H2 — A refusal can unpark itself and re-bill the same wave (by inspection)
- `run_once` computes `cur = self.facts(key)` **before** the session (`_agent.py:80`) and passes that to `park()` after it (`:150`). `plan_flow` lets a repair session amend strategy text (`plan_flow.py:318-330`, `verify_plan_inputs` → "carries a lawful rule (t)/(k) text amendment") and mutates draft/queue state.
- If a failed wave changed any hashed input (the strategy, or the `queue:` digest), the park file records pre-session bytes that no longer match. On the next tick `park_state` sees "facts moved", deletes the park, resets attempts (`_park.py`: `attempts_reset`) and the wave is billed again. The ceiling is reset by the very session that hit it.

### H3 — Draft-sidecar `exhausted` outlives the park: a free no-op loop and a wedge
- `_state_gate` returns `(False, False, "...escalation ladder is spent... --replan")` when `draft_state == "exhausted"` (`plan_flow.py:118`). That decision lives in the sidecar, not in `parked/`.
- Moving the facts unparks and resets `swarm-attempts/`, the next wave re-enters `_state_gate`, returns the same refusal in zero sessions, the watcher counts 2 attempts and parks again. Cheap (no billing) but permanent until `--replan`, which clears drafts. Two stores disagree about whether the key is stuck.

### H4 — `max_attempts` burns on crashes; unbounded ledger on brief errors
- `attempts_bump` runs at claim, **before** the session (`_agent.py:107`). A kill/Ctrl-C leaves the lock and a bumped counter with no outcome. The planner ledger shows claims with attempt 1 (12-04), 2 (12-09 10:41) and 3 (11:18) and no `refused`/`parked` for the first two, even though `max_attempts = 2` (`agent-planner-architect.py:79`). The third claim happened because the park check only fires on `attempt >= max_attempts` after a session outcome (`:149`).
- If `brief()` raises (`:113-122`) the lock is released, one `refused` line is written, and the loop `continue`s **without** the park check. The next tick re-claims, bumps the counter, writes another `refused` line, forever, one line per `--watch` interval. A profile/skill/path rename that makes a brief builder throw (the container brief raises `RuntimeError` on a missing record) produces an unbounded ledger storm and no park.

### H5 — Lock TTL steals a live holder; no cross-plane exclusion
- `claim` steals any lock older than `ttl` regardless of whether the holder PID is alive (`_locks.py:74`, `rec[2] <= ttl`); there is no heartbeat. The planner's lock TTL is `timeout + 180 = 3780s` (`agent-planner-architect.py:75`, `_agent.py:84`) for a wave that is *N* sessions of up to 900 s plus up to `2·(contexts+1)` repair sessions. A long wave (after a skill/agent edit makes drafts stale and every context is re-billed) can exceed it; a second watcher instance then runs the same wave on the same draft files.
- `doctor.py` reports "holder alive (pid …)" for such a lock (`_pid_alive`), so it disagrees with `claim`.
- The drain takes no locks at all, so `watchers/agent-planner-architect.py` and `drain_*.py` can both run the planner wave (`run_phases.py:166`) and both scaffold stage 0.

### H6 — wake and gate disagree (watcher vs gate, and watcher vs drain)
- **Strategy watcher (by inspection):** `wake` includes `spec_contracts.unrouted_gaps(slug)` (`agent-strategy-architect.py:123`), but `gate` (`:173`) does not. If a strategy session leaves the gap unrouted, the gate returns `None`, `run_once` calls `attempts_reset` and logs `done`, and `wake` fires again next tick. The comment in the security watcher gate warns about exactly this loop ("would fire again on the next tick forever, bypassing the park ceiling") and the strategy gate does not apply it. Each loop is a billed session.
- **Planner:** `wake` (`blockers()`) never evaluates what `plan_flow` evaluates first: `ddd.write_phase2_digest`, `plan_build_manifest`, `write_phase2_digest_slice` (`plan_flow.py:41-110`). An edit to a `spring-*-architect` mapping table or to `PHASE2_TABLES` makes those return problems, so the planner wakes, refuses at zero billing, burns 2 attempts and parks with no `await` clause (H1 then keeps it parked, because SKILL.md is not in the facts).
- **Planner gate:** `gate()` returns `None` as soon as *any* stage 1..3 record exists for the slug (`:190`, `_planned`). `plan_flow` can emit the batch and then fail the post-amendment `validate_strategy` (`plan_flow.py:367`), returning `False`. The board holds a batch, the ledger says `refused`, `_planned` is true so `wake` is silent forever, and `attempts` is never reset or parked. The same shape applies to a partial batch.
- **Drain vs watcher:** `specs_and_tasks` re-states the ladder with different early exits (inventory #1 and #2).

### H7 — `doctor.py` and `status.py` misreport
- `doctor._laws` (`doctor.py:140`) calls `agent.gate(key)` for every key in `wake()`. By construction a woken key has an unmet gate, so every woken key prints `wake[key] refuses until: …`. For the planner that text is "the planner wave left no stage 1..3 task… inspect the drafts and the claim-gate refusals above": a post-session message shown as a pre-session verdict.
- `doctor` prints park reasons but never evaluates `park_state(…)` against current facts, so it cannot say whether a park is wedged, about to open, or about to open spuriously (H1/H2). It does not read `swarm-attempts/`, so a key one attempt from its ceiling looks the same as a fresh one.
- `doctor._tasks` (`:154`) uses `task_queue.load_index()` (frozen `settings` paths) while `_locks_and_parks` uses `_lib.board_root()` (`:87`): inconsistent under `SWARM_BOARD_DIR`.
- `doctor` reports silence for roles whose wake predicate hides upstream state (the strategy `wake` returns `[]` when `ddd.validate_context_maps()` fails, `:134`); only the planner prints its reason.
- `status.py` (`witness/status.py`) never reads `swarm.jsonl`, `parked/`, `locks/` or `swarm-attempts/`. It can show "queue 0 / complete N / quarantined 0" and "watcher processes: running" while the planner is parked. It only knows drain state: `attempt_ledger` "LOCKED / advance-ready" for quarantined tasks.
- `status._token_rollup` finds its cutoff by looking for a `drain_*` process; with watchers only, it falls back to the last hour.

### H8 — Park note truncation defeats the 24ba2c0 fix (confirmed)
- Commit `24ba2c0` raised the park cap to 1800 in `_park.py` and `plan_flow.py` composes up to five lines. `run_once` truncates the reason first: `reason = str(gate_reason or note or "refused")[:600]` (`_agent.py:135`), then appends the route tail and `[blocked until …]` and passes it to `park()`. The effective cap is 600 + suffixes. The K11 pin asserts on `park()` directly (`stored_len`), not through `run_once`, so it cannot see this. The 13:16 park carried `--replan ai-chat-agent - ` with an empty tail, the symptom the commit set out to cure.

### H9 — Budget and backend asymmetry when a profile or skill changes
- Six watchers hard-code `max_calls` while `settings.AGENT_CALL_BUDGETS` and `_run_phase` use the registry. A recalibration (the 12-04 25/24 and 29/28 kills) edited `settings.py` and profile text, and a watcher literal can silently keep the old ceiling. The kill ceiling is shared (`hard_kill_ceiling`), the input is not.

### H10 — Documentation drift as an operational hazard
- The ADR's open-work list and `drain_opencode.py` docstring name files and designs (`planner.py`, `emitter.py`, `blackboard/repair/…`, `watchers/discovery.py`) that do not exist. An operator following them launches the wrong thing.

## 3. Migration cutover plan

Principle: delete `orchestration/` by *moving what is law into `witness/` and what is mechanics into `watchers/_lib/`*, and by turning the drain stages into watchers over the existing queue folders (the ADR's own plan). Order matters: remove the duplicated state first (steps 1–4), then the duplicated code, then the entry points.

### Step 1: one fingerprint for law, one unpark path (fixes H1, H2, H8)
1. `watchers/_lib/_facts.py`: add `law_fingerprint(paths)` hashing the gate modules a role depends on (planner: `task_rules.py`, `plan_laws/*`, `tasks.py`, `ddd/*`, `PHASE2_TABLES` skill files; spec roles: `spec_contracts.py` + their `ddd` module), and have `Agent.run_once` append it to `cur`. Replace the hand-set `plan_drafts.LAW_VERSION` with the same hash. A gate edit then unparks exactly the keys whose law moved.
2. `_agent.py:80/149`: compute facts **after** the session for the park record (or store both) to kill H2; remove the `[:600]` at `:135` (H8).
3. Add `Agent.unpark(key)` and a `watchers/board.py unpark <role> <key>` verb that writes the ledger line itself, replacing hand edits.

### Step 2: collapse the attempt counters (H3, H4)
1. Keep `swarm-attempts/` as the single role/key counter. Bump it **after** the session outcome is known (and record `claimed` separately), and apply the `max_attempts` check on the `brief-error` path.
2. Move the draft `exhausted` state into the same park record (`await` = the exhausted verdict) so `park_state` and `_state_gate` can no longer disagree.
3. `attempts/<task-id>.json` stays as the per-unit TDD memory (it is keyed differently on purpose) but is read through one `_lib.records` accessor so `doctor` and `status` can show both.

### Step 3: one board resolver and one lock policy (H5, inventory #5, #6, #16)
1. `settings.BLACKBOARD` and `ATTEMPTS_DIR` etc. become `_lib.board`-style accessors (or `_lib._board.board_root()` moves down into `witness/settings.py` and `_lib` re-exports it), so every path honours `SWARM_BOARD_DIR`.
2. Add a lock heartbeat (touch mtime during the session) and make `claim` refuse to steal while the holder PID is alive; keep ttl-only stealing for dead PIDs. Align `doctor`'s wording with `claim`.
3. Give the drain the same `claim("drain", slug)` before it executes a queued stage record or the planner wave, until step 6 removes it.
4. Delete `_lib._law_paths()` and use `family_paths.install()` only.

### Step 4: one session launcher (inventory #8, #9, #11)
1. Move `_session`'s command building and `_run_phase`'s budget/post-check logic into one function in `witness/backends/` (`launch(agent, message, *, timeout, units, post_check)`); both `_lib.Agent._session` and the drain call it. Delete the duplicated `_draft_reason` from `opencode_backend.py` (keep one copy in `task_creation`, since it reads `task_queue.draft_path`).
2. `Agent.max_calls` defaults to `settings.call_budget(self.target_agent)` and the six literals are deleted.
3. Collapse profile-tree resolution onto `agent_profiles.profiles()`; `_lib/_backend._frontmatter_name` and `copilot_backend.read_profile_name` call it.

### Step 5: make `wake` and `gate` one predicate (H6, inventory #1, #2)
1. Each role exposes one `obligation(key) -> None | reason` in the law layer (`witness/spec_contracts.py` for specs, a new `witness/plan_obligations.py` for strategy/DB/planner). `wake()` = keys where it is not `None`; `gate()` = the same call. Strategy then includes `unrouted_gaps`, the planner's `_planned` becomes "batch complete" (every context drafted AND emitted), and the digest/manifest checks join `blockers()`.
2. Replace `plan_gates._application_tasks_queued` and `Planner._planned` by this one function, per slug.
3. Make `doctor` consume `obligation()`: show `wake[...]` with the unmet reason only for pre-session predicates, show `park_state` evaluation and attempts, and use `_lib.board_root()` for all reads.

### Step 6: delete the orchestration package
Function-level verdicts (consumers from `grep` over `watchers/`, `witness/`, `gauntlet/`):

| Function (file) | Used by | Action |
|---|---|---|
| `plan_flow._plan_domain_tasks`, `_repair_fingerprint`, `_next_free_for`, `PLANNER_REPAIR_ROUNDS` | planner watcher, gauntlet (`sec_w7`, `test_pg_plw_message`, `test_pg_k_profile`, `_shared`), `plan_wiring.py` (`_next_free_for`) | **Move** to `witness/task_creation/plan_wave.py` (law-adjacent, imported by the planner watcher); rename imports; keep behaviour. `_next_free_for` goes to `task_queue`. |
| `plan_gates._migration_files` | planner watcher, `run_phases` | **Move** to `task_queue`/`workspace` (it is a board fact). |
| `plan_gates._application_tasks_queued` | `run_phases`; duplicated by `Planner._planned` | **Delete**; replaced by Step 5's per-slug obligation. |
| `plan_gates._database_reason`, `_security_reason`, `_strategy_phase_gaps` | imported by `run_phases`/`pipeline` but not called there; `_strategy_phase_gaps` has one gauntlet pin | **Delete** (dead after ADR-002); port the pin to the obligation function. |
| `plan_gates._surface_security_risks`, `_surface_spec_risks` | `run_phases` only | **Move** to a `watchers/_lib` printer called from each spec watcher's `finish()` (the risk-disclosure contract currently exists only on the drain path). |
| `run_phases.specs_and_tasks` | `pipeline.run`, gauntlet `_shared` (two harnesses) | **Delete** after Step 5; re-point the two gauntlet harnesses at the watcher `run_once`. |
| `run_phases.entry`, `docker_gate` | `pipeline.run`, `drain_flow.drain`, `spec_contracts.py` (comment), 2 gauntlet files | **Keep** until drain watchers exist, then split: preflight → `witness/verification`, seed/root → `workspace`. |
| `drain_flow.drain`, `_closure_blockers`, `_stuck_report`, `_terminal_tree_report`, `_pass_summary` | `pipeline.run`; `_terminal_tree_report` by `test_ta_schedule` | **Convert** to drain watchers (Step 7), then delete. |
| `cli_args.build_parser` | `drain_github.py`, `drain_opencode.py` | **Keep** with the drain entries; delete with them. |
| `pipeline.py` (stamped `print` monkey-patch, `run`) | the two drain entries | **Delete** with the drain entries; move `_stamp_print` to `_lib` as an explicit `log()` (the `builtins.print` patch is a global side effect on every importer, including the watchers). |

### Step 7: drain watchers (the actual removal of the second plane)
Create `watchers/agent-tester.py`, `agent-coder.py`, `agent-evaluator.py`, `agent-assembly.py` as `_lib.Agent` subclasses over `blackboard/queue/`: `wake` = ready records of the role's stage (`dependsOn` satisfied, per `doctor._tasks`'s join), `gate` = the tdd_engine verdict, `facts` = `attempt_ledger.contract_hash`, `blockers` = the closure/quarantine verdict. Reuse `tdd_engine`, `test_gate`, `attempt_ledger`, `assembly` unchanged (the ADR's own statement). Then `drain_flow.py`, `pipeline.py`, `run_phases.py`, `plan_gates.py`, `drain_github.py`, `drain_opencode.py` and `cli_args.py` have no callers and are removed, and `status.py` becomes a reader of the same `swarm.jsonl` + `parked/` + `locks/`.

### Pins to add with each step
- K-pin: `run_once` with a 1,000-character reason stores ≥ 1,000 characters in `parked/` (H8).
- Park pin: a session that moves a hashed fact still leaves the key parked (H2); a law-module byte change opens exactly the parks of roles that import it (H1).
- Brief-error pin: three consecutive `brief()` exceptions park the key (H4).
- Obligation pin: for every role, `wake(key) ⇔ gate(key) is not None` across the fixture board and the mutation set (H6).
- Planner partial-batch pin: batch emitted + `validate_strategy` failing still reports parked/needs-operator and not "silent" (H6).
- Lock pin: a live-PID lock older than ttl is not stolen (H5).
- Board-redirect pin: with `SWARM_BOARD_DIR` set, no module in `watchers/` or `witness/` reads `settings.BLACKBOARD` (inventory #6).

## 4. Limits

- H2, H4 (brief-error), H5 (TTL steal) and H6 (strategy loop, planner partial batch) are by code reading, not reproduced on a live board. H1, H4 (crash-burned attempts) and H8 are directly supported by the ledger and code.
- I did not read the discovery/mapping/AI/performance watchers beyond their `max_calls` lines, and did not inspect `tdd_engine` internals for lock-free races; Step 7 assumes the ADR's statement that the queue folders already behave as a state machine.
- Function usage counts come from filename-level grep and can miss dynamic use (e.g. `getattr`), so treat "delete" rows as "delete after the gauntlet is green with the symbol removed".
