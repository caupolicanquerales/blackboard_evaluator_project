# 00 — Remediation Plan (M0–M5)

**Inputs:** `01-root-cause-forensics.md` (R), `02a-drift-map.md` (D), `02b-control-plane.md` (C, hazards H1–H10), `02c-gate-assumptions.md` (G, catalog #1–43, dormancy §2). Hazard and row IDs below refer to those documents.

**Baseline measured:** `python3 gauntlet/run_gauntlet.py --deep --shuffle` → `CHECKS: 401/401 TESTS: 84 passed, SKILL-SCRIPTS 50/50, SWARM-WATCHERS 67/67, GAUNTLET: ALL GREEN` (~12 s). Every milestone must end at that command green, with a check count ≥ the previous milestone's count plus its new pins.

---

## 0. Ground Rules for Every Milestone

1. **Ship order by risk and dependency.** Hygiene and ratchet pins (M0) precede single-source vocabularies and profile schemas (M1), which precede control-plane safety and deterministic law fingerprints (M2–M3), which precede generated agent mirrors and typed task/strategy fields (M4), which precede assembly profile consolidation and drain-watcher cutover (M5).
2. **Ratchet, not wish.** Any parity pin that cannot be green on day one ships with an explicit, committed known-gap allowlist (`gauntlet/fixtures/known_gaps.json`) that may only shrink. The pin fails both when a new gap appears and when an existing gap is resolved without removing its allowlist entry.
3. **Dual-read before delete.** A typed field or generated source is introduced next to the legacy prose/regex/literal; the gate accepts either (logging `[legacy-prose]` when satisfied via fallback), and a pin proves both give the same verdict on the fixture and replay corpora. Legacy paths are deleted only in M5 after live board verification.
4. **New refusals start as warnings.** Any phase that could refuse a previously accepted board first prints `[warn ]` and writes a ledger line (`event: "warned"`), flipping to hard refusal behind `settings.STRICT_TYPED_FIELDS` and `settings.STRICT_STACK_RESOLUTION` only in M5.
5. **Zero-billing guarantee.** No milestone may add a code path that starts a billed LLM session as a consequence of a deploy. Law fingerprints (`law_fp`) only reset kept drafts to `unjudged` (evaluated for free by `claim_draft`) and release parked keys at most once per `law_fp` (`carrier_fp` / `SKILL.md` edits never auto-unpark; operators use `board.py unpark`). A session is billed only when the updated gate actually refuses the kept bytes.
6. **Raw-byte `law_fp` hashing (no AST stripping, no `probe_batch`).** `law_fp` hashes raw normalized bytes (UTF-8, trailing whitespace stripped) of gate modules, `stack-profile.json`, and `vocab.json`, so semantic docstrings and vocabulary files are always covered. Park release relies directly on `law_fp` change + free `claim_draft` validation — no side-effect-free `probe_batch` dry runner is needed.
7. **Deploy discipline.** Deploy M2, M3, M4, and M5 only with all watchers stopped (`watchers/doctor.py` → `watchers running: 0`) and the drain idle. Rollback is `git revert` of the milestone commit; every new on-disk field (`law_fp`, `heartbeat`, `schema_gen`, `inflight`, `crashes`) is optional on read so an older build still works on a newer board.
8. **4-Tier Principle 4.** Stack specifics live solely in `tech-stack/*/stack-profile.json`; closed domain vocabularies live in per-skill `references/vocab.json`; agents and witnesses remain generic.

## Milestone Dependency Graph

```text
M0 (Hygiene + Description Sync + Ratchet Pins D1–D9)
 └──> M1 (Single-Source vocab.json + Stack Profile Schema + Writable-Channel Fix)
       └──> M2 (Park/Ledger Correctness + Heartbeat Locks + Raw-Byte Law Fingerprint)
             └──> M3 (Unified obligation() + Dynamic Board Root + Single Launcher/Budgets)
                   └──> M4 (Generated Agent Mirrors + Typed ast_hints/Strategy Dual-Read + QUICKREF Pin)
                         └──> M5 (Assembly Rows in Profile + Drain Watchers + Legacy/Orchestration Deletion)
```

---

## M0 — Repository Hygiene, Description Sync & Ratchet Pins (Zero Behavior Change)

### Goal & Risks Eliminated

Untracks 192 `.pyc` files so `git status` is trustworthy; aligns 4 drifted agent descriptions; locks in parity pins D1–D9 so existing parity cannot silently rot while refactoring (D §5 quick wins 1, 2, 4, 5; D rows 2–6, 9, 10, 18; G §2.2 detection).

### File Changes

- **Create** `.gitignore` (`__pycache__/`, `*.pyc`) and run `git rm -r --cached` on the 192 tracked `.pyc` files.
- **Create** `gauntlet/fixtures/known_gaps.json` encoding today's known gaps:
  - `profile_absent`: `python-fastapi.handler`, `python-fastapi`/`typescript-nestjs` `.packaged_schema.{cwd_relative_location_pattern,packaged_location_prefix,packaged_location_hint}`
  - `assembly_absent`: optional groups missing for `typescript-nestjs` and `python-fastapi` (G §2.3)
  - `channel_refused_tails`: `[".env", "config.json", "config.yaml"]`
  - `gh_tool_overgrant`: `["agent-container"]`
- **Sync** the 4 drifted `description:` front-matter entries across `.opencode/agents/` and `.github/agents/`: `agent-container`, `agent-planner-architect` (adopt `.github` text citing the ROOT pass), `domain-boundary-discovery-specialist`, and `domain-context-mapping-specialist`.
- **Create** `gauntlet/test_agent_contracts/test_ac_drift.py` (using `engine_world` from `_shared.py`) with pins D1–D9:

| Pin | Assertion |
|---|---|
| D1 | `references/{security,performance,ai}-spec.schema.json` top-level key tuple equals `ddd.SECURITY_SPEC_KEYS` / `PERFORMANCE_SPEC_KEYS` / `AI_SPEC_KEYS` (on-disk files, not `artifact_schemas`). |
| D2 | Every value of `AI_UNIT_KINDS`, `AI_CAPABILITY_TOKENS`, `AI_MEASUREMENT_KINDS`, `AI_MEMORY_TECHNIQUES`, `PERFORMANCE_UNIT_KINDS`, `PERFORMANCE_MEASUREMENT_KINDS`, `SECURITY_UNIT_KINDS` appears in its spec schema file and `SKILL.md`/mapping table. |
| D3 | `ddd._performance_capability_tokens()` and `ddd._security_capability_tokens()` return ≥ 1 token each, and every token has a row in `PHASE2_TABLES[prefix]`. |
| D4 | All 13 role pairs have identical `description:`; `.opencode` edit-granting roles match `.github` roles with `edit` or `write` in `tools:`, minus `known_gaps["gh_tool_overgrant"]`. |
| D5 | Every profile `Budget <=N` line matches `settings.call_budget(role)` (planner/strategy exempt). |
| D6 | Every stack profile key read by the engine is present or listed in `known_gaps["profile_absent"][profile]`. |
| D7 | Every `assembly.STACKS` optional key is present or listed in `known_gaps["assembly_absent"][row]`. |
| D8 | Every profile `config_file_tails` entry passes `_writable_channel_errors` or is listed in `known_gaps["channel_refused_tails"]`. |
| D9 | Ratchet check — fails if any entry in `known_gaps.json` is no longer an actual gap. |

### Migration / Compatibility

Zero engine bytes change.

### Verification & Exit Criteria

```bash
python3 gauntlet/run_gauntlet.py --deep --shuffle        # CHECKS >= 401+9, ALL GREEN
git status --short | grep -v '^??' | wc -l               # must be 0
```

---

## M1 — Single-Source Vocabularies, Complete Profile Schema & Writable-Channel Fix

### Goal & Risks Eliminated

- Eliminates 7-to-20-file manual edits for closed vocabularies (D rows 1–9, 13, 17).
- Kills fail-open prose regex token scrapers (`ddd/_specs.py:40`, `ddd/_security.py:283`).
- Eliminates silent profile dormancy on language spellings like `Node.js 22` / `Python 3.12` (G §2.1–2.2).
- Resolves the verified writable-channel vs. config-tail contradiction (G §2.5.1).
- Ships before M2 so `law_fp` hashes deterministic JSON files instead of prose scrapers.

### File Changes

#### Closed vocabularies (`vocab.json` + carrier renderer)

- **Create** `references/vocab.json` inside `.opencode/skills/architect-practices/{security,performance,ai}-strategy/` with keys `capability_tokens`, `unit_kinds`, `measurement_kinds`, `memory_techniques`, `statefulness`, `layer_words`, `spec_keys`, and `mapping_table` (seeded from today's `ddd` constants).
- **Create** `witness/vocab_loader.py` (fail-loud reader) and update `witness/ddd/_vocab.py` and `witness/spec_contracts.py` to load constants and `PHASE2_TABLES` / `closed_token_skill_path` directly from `vocab.json` (removing hardcoded lists and the `ddd/_vocab.py:139-141` path literals).
- **Update** `ddd/_specs.py:_performance_capability_tokens` and `ddd/_security.py:_security_capability_tokens` to return the loaded `vocab.json` sets (keep legacy regex parsers inside a gauntlet parity test only until M5).
- **Create** `tools/render_carriers.py` (stdlib only, `--write` and `--check`) to render between `<!-- vocab:begin <set> -->` / `<!-- vocab:end -->` markers:
  - JSON schema enums in `*.schema.json`
  - token paragraphs/tables in `*-strategy/SKILL.md`
  - token row skeletons in `spring-*-architect/SKILL.md`
  - quoted token lists in `agent-ai-architect` profiles
- **Add** the missing `SECURITY_UNIT_KINDS` table to `security-strategy/SKILL.md` (D row 9).

#### Stack profile schema & language aliases

- **Update** `witness/stack_profile.py`: define `READ_KEYS` covering all 15+ engine-read keys with type and `re.compile` validation; update `profiles_problems()` to require every key to be present or explicitly listed in `declared_absent: [...]`.
- **Add** `for_text(language_text)` normalizing case, versions, `.js` → `js`, and `/` splits against a new `language_aliases` list in each `stack-profile.json`; update `task_rules.py:strategy_language` (`:138`) to call it.
- **Populate** `language_aliases`, `declared_absent`, `writable_suffixes`, `writable_hint`, and `migration_dir_segments` across the `java-springboot3`, `python-fastapi`, and `typescript-nestjs` `stack-profile.json` files.
- **Update** `ddd.validate_strategy` to emit `[warn ]` + ledger `warned` event when a declared language resolves to no profile (behind `settings.STRICT_STACK_RESOLUTION = False`).

#### Writable channel & migration dir alignment

- **Update** `witness/task_creation/plan_laws/_structural.py:_writable_channel_errors` (`:70`) to accept `test_gate.SOURCE_SUFFIXES ∪ {".yml", ".yaml", ".properties"} ∪ suffixes(profile.config_file_tails) ∪ profile.writable_suffixes`, reading refusal hints from `profile.writable_hint`.
- **Update** `witness/task_contract/task_identity.py:is_database_task` (`:297`) to read `profile.migration_dir_segments` (with current words as fallback).
- **Shrink** `known_gaps.json`: remove `channel_refused_tails` and `profile_absent` entries now formalized in `declared_absent`.

### Migration / Compatibility

Rendered marker blocks preserve current semantics; `vocab.json` values match today's `ddd` sets; new allowed suffixes are a strict superset of today's set.

### New Gauntlet Pins (`test_ac_drift.py` D10–D14, `test_pg_k_profile.py` K15–K20)

- **D10–D14:** `render_carriers.py --check` exits 0; `vocab.json` matches legacy regex output; AST scan confirms zero hardcoded token lists remain in `ddd/_vocab.py`; deleting a token from `vocab.json` fails D2/D3.
- **K15:** the 11-row language table of G §2.1 (`Java 21`, `java21`, `Java/Kotlin`, `Kotlin`, `Node.js 22`, `NodeJS`, `TypeScript 5`, `Python 3.12`, `python3`, `C#`, `Go 1.22`) resolves as specified (`node.js`/`nodejs`/`python3`/`java21` resolve; `kotlin`/`c#`/`go` warn without refusing).
- **K16–K18:** `profiles_problems()` catches missing keys not in `declared_absent` and uncompilable regexes; every `config_file_tails` entry passes `_writable_channel_errors`.
- **K19–K20:** `is_database_task` recognizes `alembic/versions/*.py` for Python and not Java; an unresolved language emits a warning.

### Verification & Exit Criteria

```bash
python3 tools/render_carriers.py --check && python3 gauntlet/run_gauntlet.py --deep --shuffle
```

---

## M2 — Control-Plane Safety: Park/Ledger Fixes, Heartbeat Locks & Law Fingerprints

### Goal & Risks Eliminated

- Fixes park note `[:600]` truncation (H8), brief-error ledger storms and crash attempt burns (H4), and self-unparking failed waves (H2).
- Fixes stale-TTL lock steals and missing cross-plane locks (H5).
- Fixes wedged parks after law fixes (H1) and exhausted sidecar loops (H3).

### File Changes

#### Park & attempt correctness (H2, H4, H8)

- **`watchers/_lib/_agent.py`:**
  - delete the `[:600]` truncation at line 135 (let `_park.park` enforce the 1,800-char cap; truncate for terminal printing only);
  - compute `facts_after = self.facts(key)` post-session and pass `facts_after` to `park()`;
  - move `attempts_bump` from claim time to outcome time (`attempts_mark_inflight` at claim time);
  - on `brief()` exceptions (`:113-122`), increment attempts and park at `max_attempts` with `brief-error: <exc>`.
- **`watchers/_lib/_records.py` & `witness/artifact_schemas.py`:** add optional `inflight` and `crashes` fields; park after 3 stale-lock crashes.

#### PID + heartbeat locks & cross-plane exclusion (H5)

- **Move** lock primitives into `witness/locks.py` (re-exported by `watchers/_lib/_locks.py`). Add a `heartbeat` timestamp to lock records and a 30 s daemon `touch(lock)` heartbeat thread around `Agent._session`.
- **`claim()`** refuses to steal while the `pid` is alive (`os.kill(pid, 0)`) and the heartbeat is within `HEARTBEAT_GRACE`; TTL-only steal remains for dead PIDs and legacy locks without heartbeat.
- **Wrap** `drain_flow.drain` stage execution and the `run_phases.specs_and_tasks` planner wave in `witness/locks.py` claims (`agent-planner-architect.<slug>`, `agent-container.<slug>`) so drain and watchers cannot collide.
- **Align** `watchers/doctor.py:_locks_and_parks` wording with `claim()`.

#### Deterministic raw-byte law fingerprint & bounded unpark (H1, H3)

- **Create** `witness/law_fingerprint.py`: computes `law_fp(role)` as SHA-256 over raw normalized bytes (UTF-8, trailing whitespace stripped) of the role's gate modules (`task_contract/*`, `task_creation/*`, `ddd/*`, `stack_profile.py`, `spec_contracts.py`) plus `.opencode/skills/tech-stack/*/stack-profile.json` and `.opencode/skills/architect-practices/*/references/vocab.json`.
- **Update** `witness/task_creation/plan_drafts.py`: replace the frozen `LAW_VERSION = "2026-11-26.1"` (`:108`) with `law_fingerprint.current_law("planner")`. A moved `law_fp` resets kept drafts (including `exhausted` sidecars) to `unjudged` for free re-validation.
- **Update** `watchers/_lib/_park.py` & `_agent.py`: store `law_fp` and a `released` counter in park records.
  - Legacy parks without `law_fp` adopt the current `law_fp` on first read (no mass release at deploy).
  - When `law_fp` changes and `released == 0`, release the park once and increment `released`; `claim_draft` re-validates kept drafts for free, and a repeat failure under the same `law_fp` stays parked.
  - No `probe_batch` dry runner; `SKILL.md`/carrier edits never auto-unpark.
- **Add** `watchers/board.py unpark <role> <key> --note "..."` CLI verb to cleanly delete a park, reset attempts, and write an `unparked` ledger event (replacing hand edits).
- **Update** `watchers/doctor.py` to display `law_fp[:8]`, `released`, and park status.

### Migration / Compatibility

Legacy `swarm-attempts/*.json`, `parked/*.json`, and locks without heartbeat remain valid on read; existing `M4*` park pins stay green without edits.

### New Gauntlet Pins (`sec_cp1.py` CP1–CP5, `sec_cp2.py` CP6–CP9, `sec_cp3.py` + `test_pg_law_fp.py` LF1–LF7)

- **CP1–CP5:** a 1,200-char park reason is stored intact; a `brief()` exception loop parks at `max_attempts`; a session mutating hashed inputs stays parked; crashed locks park after 3 takeovers.
- **CP6–CP9:** a live PID + fresh heartbeat lock is never stolen past TTL; a dead PID lock is stolen; the drain wrapper and planner watcher contend cleanly (`busy`); doctor matches `claim`.
- **LF1–LF7:** a raw-byte change in gate/vocab/profile bumps `law_fp`; an `exhausted` sidecar resets to `unjudged`; a legacy park adopts `law_fp`; a changed `law_fp` releases a park once and re-parks on repeat failure with zero billed sessions if `claim_draft` refuses; `board.py unpark` writes a ledger event.

### Verification & Exit Criteria

```bash
python3 gauntlet/run_gauntlet.py --deep --shuffle
for i in $(seq 20); do python3 gauntlet/run_gauntlet.py --shuffle >/dev/null || break; done
```

---

## M3 — Unified Control Plane: Single `obligation()`, Dynamic Board Root & Single Launcher

### Goal & Risks Eliminated

- Eliminates `wake()` vs. `gate()` divergence (H6): strategy `unrouted_gaps` billed loop, planner digest blindness, partial-batch emit silence, and the global `_application_tasks_queued` vs. per-slug `_planned` mismatch.
- Unifies frozen `settings.BLACKBOARD` with `SWARM_BOARD_DIR` (C #6).
- Gives `status.py` full visibility into parks/locks/ledger (H7).
- Consolidates dual session launchers and hardcoded `max_calls` (C #8–#11, H9).

### File Changes

#### Single `obligation(role, key)` predicate (H6, H7)

- **Create** `witness/plan_obligations.py`: `obligation(role, key) -> None | Reason(code, text)` for strategy, database, planner, and spec roles (delegating to `spec_contracts`). The planner obligation includes upstream blockers, dry digest/manifest checks, and per-slug batch completeness (all contexts emitted + `validate_strategy` valid).
- **Update** `watchers/_lib/_agent.py`: default `wake()` = `[k for k in self.keys() if self.obligation(k)]` and `gate(k) = self.obligation(k)`. Simplify `agent-strategy-architect.py` (includes `unrouted_gaps`), `agent-planner-architect.py` (deletes `_planned`), and the spec watchers.
- **Update** `plan_gates._application_tasks_queued` and `run_phases.specs_and_tasks` to call `plan_obligations.planned(slug)`.
- **Update** `plan_flow.py:_plan_domain_tasks` to validate strategy before batch emit and write a park-able verdict on post-emit failure.
- **Update** `watchers/doctor.py:_laws` to print `wake because: <obligation>` instead of the misleading post-session `refuses until` text, and report why silent roles are blocked.

#### Dynamic board root & unified observability (C #6, H7)

- **Move** `board_root()` into `witness/board_paths.py`; update `witness/settings.py` (module `__getattr__` + `set_board` shim) so `BLACKBOARD`, `QUEUE_DIR`, `COMPLETE_DIR`, `ERROR_DIR`, `ATTEMPTS_DIR`, etc. resolve dynamically via `SWARM_BOARD_DIR`.
- **Extract** shared `witness/board_view.py` and update `witness/status.py` and `watchers/doctor.py` to read `swarm.jsonl`, `parked/`, `locks/`, and `swarm-attempts/` uniformly.
- **Relocate** `plan_flow._plan_domain_tasks`, `_repair_fingerprint`, `_next_free_for`, and `PLANNER_REPAIR_ROUNDS` to `witness/task_creation/plan_wave.py` (leaving a 5-line re-export shim in `orchestration/plan_flow.py`) and delete `_lib._law_paths()` in favor of `family_paths.install()`.

#### Single session launcher & budget registry (H9)

- **Create** `witness/backends/launch.py`: unified `launch()` combining command construction, `hard_kill_ceiling`, overshoot logging, and post-checks; remove the duplicate `_run_phase` and duplicate `_draft_reason` (keep one in `plan_drafts.py`).
- **Default** `Agent.max_calls` to `settings.call_budget(self.target_agent)` and delete the 6 integer literals in `watchers/*.py`.
- **Consolidate** profile resolution onto `agent_profiles.profiles()`.

### Migration / Compatibility

Re-export shims keep existing gauntlet imports (`sec_w7`, `test_pg_plw_message`, `test_pg_k_profile`, `_shared`) green; half-emitted boards wake once and finish emit cleanly.

### New Gauntlet Pins (`sec_cp4.py` OB1–OB6, `sec_cp5.py` BR1–BR4, `test_ac_launch.py` LA1–LA4)

- **OB1–OB6:** across all roles and mutated boards, `wake(k) ⇔ obligation(k) is not None` and `gate(k) is obligation(k)`; a strategy with `unrouted_gaps` parks instead of looping; a partial batch keeps the planner awake; doctor prints `wake because:`.
- **BR1–BR4:** with `SWARM_BOARD_DIR` set, zero `settings` paths point at `ROOT/blackboard`; `status.py` and `doctor.py` report identical park/lock counts.
- **LA1–LA4:** watcher and drain paths produce byte-identical CLI argv and kill ceilings; an AST scan confirms zero literal `max_calls = <int>` in `watchers/*.py`.

### Verification & Exit Criteria

```bash
python3 gauntlet/run_gauntlet.py --deep --shuffle
grep -rn "settings.BLACKBOARD\b" watchers witness | grep -v board_paths   # empty
```

---

## M4 — Generated Agent Mirrors & Typed Task/Strategy Fields (Dual-Read)

### Goal & Risks Eliminated

- Eliminates 13×2 manual agent profile edits and hardcoded budgets/skill allow-lists (D rows 18–20, §2.1).
- Replaces the highest-failure prose-regex gates (AZ cross-owner, meter promises, V4 file artifacts, id-suffix pairing, ingress dedup, correlation propagation — G #1–5, #11–16, #19, #23, #26–30) with typed schema fields while keeping legacy prose dual-read compatible.

### File Changes

#### Generated `.github/agents/` & rendered budgets (`tools/render_agents.py`)

- **Create** `tools/render_agents.py` (`--write` / `--check`): treats `.opencode/agents/*.md` as the single authored source and generates `.github/agents/*.agent.md` (copying the body verbatim, mapping `display_name` → `name:`, copying `description:`, and deriving `tools:` from `permission` + an explicit `x-github-tools:` override populated with today's values so Copilot behavior stays byte-identical until explicitly tightened).
- **Render** `Budget <=N` lines from `settings.AGENT_CALL_BUDGETS` (`<!-- budget -->` markers) and architect `permission.skill` lists from installed `stack-profile.json` skills.

#### Typed `ast_hints` & strategy fields (dual-read)

- **Extend** `settings.OPTIONAL_AST_HINT_KEYS`, `tasks.validate_ast_hints`, and `artifact_schemas.PLAN_CONTRACT` with:
  - `ast_hints.test_rows: [{ref, case}]` (`_security_laws.py:198` accepts typed `test_rows` OR `CROSS_OWNER_RE`, logging `[legacy-prose]` on fallback);
  - `ast_hints.files: [path]` (`task_rules.py:215` checks normalized path equality on `files` first, falling back to `FILE_ARTIFACT_RE`);
  - `pairs: "T1-049"` and `kind: "integration"` on task records (`_unit_family` / `by_num` / `claim_draft` renumbering honor `pairs` first, id suffix second);
  - `ast_hints.security: [{ref, capability}]` and `ast_hints.installs: [token]`.
- **Extend** `STRATEGY_CONTRACT_KEYS` (`schema_version: 2`, `validate_strategy` accepts v1 and v2) with optional `ingress: {delivery, dedup_key, correction_policy}` and `observability.correlation.mechanism`; rules (q)/(s)/(t) read typed fields first, prose regexes second.
- **Convert** rule refusals to structured `(pointer, message)` tuples (`task_queue.route_refusals` consumes tuples with string fallback).

#### Reachability sync (G §2.5.5)

- **Document** every new typed field (`test_rows`, `files`, `pairs`, `meters`, `security`, `installs`) in `.opencode/skills/architect-practices/task-decomposition-dag/QUICKREF.md` (the file injected into planner context via `prompts.py:105`).
- **Add** a zero-billing `watchers/board.py migrate-typed <slug> --dry-run|--apply` helper to upgrade gen-1 drafts to gen-2 typed fields (archiving the pre-image).

### Migration / Compatibility

Draft sidecars gain `schema_gen` (1 = prose, 2 = typed); gen-1 drafts continue passing via dual-read; `.github/agents/*.agent.md` stays committed on disk.

### New Gauntlet Pins (`test_ac_registry.py` AG1–AG5, `test_plan_gates/test_pg_typed.py` TY1–TY12 + QR1)

- **AG1–AG5:** `render_agents.py --check` exits 0; rendered budgets and skill allow-lists match `settings` and `stack-profile.json`.
- **TY1–TY12:** dual-read equivalence matrix (typed-only accepted, prose-only accepted with `[legacy-prose]`, neither refused with the exact ERR pointer); R10–R13 replay fixtures pass after `migrate-typed`; `claim_draft` renumbering updates `pairs`.
- **QR1:** every key in `AST_HINT_KEYS` and `OPTIONAL_AST_HINT_KEYS` is documented in `task-decomposition-dag/QUICKREF.md` (closes G §2.5.5).

### Verification & Exit Criteria

```bash
python3 tools/render_agents.py --check && python3 gauntlet/run_gauntlet.py --deep --shuffle
```

---

## M5 — Assembly Profile Consolidation, Drain Watchers & Legacy Deletion

### Goal & Risks Eliminated

- Eliminates the fourth stack registry (`assembly.STACKS`) and Java-only silent dormancy in assembly (G #40–43, §2.3).
- Retires `witness/orchestration/` by promoting stage 1–4 roles to ADR-002 watchers.
- Deletes legacy prose regexes and updates docs (H10).

### File Changes

#### Assembly rows in `stack-profile.json`

- **Move** `assembly.STACKS` fields (`framework`, `entry`, `schema`, `locations`, `request`, `slice`, `base_config`, `config_doc`, `package_regex`) into each `stack-profile.json` under `assembly` (using explicit `null` for inapplicable groups).
- **Update** `witness/assembly.py` to build `STACKS` from `stack_profile.assembly_rows()`, select rows by profile `framework`, and report `null` groups explicitly as `not-applicable` instead of silent `[]`. Clear `assembly_absent` from `known_gaps.json`.

#### Stage 1–4 drain watchers & orchestration deletion

- **Create** `watchers/agent-tester.py`, `agent-coder.py`, `agent-evaluator.py`, and `agent-assembly.py` as `_lib.Agent` subclasses over `blackboard/queue/` (obligation = stage-ready record with `dependsOn` satisfied; facts = `attempt_ledger.contract_hash`; blockers = closure/quarantine verdict), delegating execution to `tdd_engine`, `test_gate`, `attempt_ledger`, and `assembly`.
- **Gate** behind `settings.DRAIN_MODE = "orchestrator" | "watchers"`, validate all E2E smokes in `watchers` mode, then delete `witness/orchestration/` (`pipeline.py`, `run_phases.py`, `plan_gates.py`, `drain_flow.py`, `cli_args.py`), `drain_github.py`, `drain_opencode.py`, and the M3 shims (moving `_stamp_print` to `_lib.log()` without monkey-patching `builtins.print`).

#### Legacy deletion & doc sync

- **Delete** legacy prose token scrapers (`ddd/_specs.py:40`, `ddd/_security.py:283`), `task_identity.PUBLISHER_FORMS`/`SIGNAL_FORMS`, and legacy prose regexes (`CROSS_OWNER_RE`, `PROSE_METER_RE`, `FILE_ARTIFACT_RE`, `MECHANISM_PROMISE_RE`, `VALUE_AXIS_RE`, `DEDUP_RE`).
- **Flip** `settings.STRICT_TYPED_FIELDS = True` and `settings.STRICT_STACK_RESOLUTION = True`.
- **Update** `docs/adr/002-distributed-watchers.md`, `README.md`, and `WATCHERS.txt` to reflect the final architecture and active gauntlet pins.

### Migration / Compatibility

Upgrade any gen-1 drafts with `board.py migrate-typed --apply` before flipping `STRICT_TYPED_FIELDS = True`; `queue/`, `complete/`, `error/`, `attempts/`, `red-phase/`, and `weave-results/` layouts remain unchanged.

### New Gauntlet Pins (`test_ta_assembly_rows.py` AS1–AS4, `test_ta_watchers.py` DW1–DW6, TY13, DOC1)

- **AS1–AS4:** profile-derived assembly rows match legacy rows; `null` groups report `not-applicable`; an unknown framework reports an explicit error instead of `None`.
- **DW1–DW6:** all E2E smokes pass under `SWARM_DRAIN_MODE=watchers`; stage 1–4 events appear in `swarm.jsonl`; `witness/orchestration/` no longer exists.
- **TY13 & DOC1:** all replay fixtures pass under `STRICT_TYPED_FIELDS = True`; every pin ID cited in `README.md` exists in `gauntlet/`.

### Verification & Exit Criteria

```bash
python3 tools/render_carriers.py --check
python3 tools/render_agents.py --check
SWARM_DRAIN_MODE=watchers python3 gauntlet/run_gauntlet.py --deep --shuffle
```

---

## Closing Map: Hazard & Seam to Milestone

| Audit item | Milestone |
|---|---|
| R Seam A (carrier drift) | M1, M4 |
| R Seam B (control-plane split) | M2, M3, M5 |
| R Seam C (plan→drain mismatch) | M1, M4, M5 |
| R Seam D (gauntlet blind spots) | M0 (`known_gaps` ratchet), M2 (ledger incident replay), M4 (equivalence replay + QUICKREF) |
| C H1, H3 (wedged parks, exhausted sidecar) | M2 (raw-byte `law_fp` + single release + `board.py unpark`) |
| C H2, H4, H8 (self-unpark, brief-error storm, `[:600]` cut) | M2 |
| C H5 (TTL steal + cross-plane locks) | M2 |
| C H6, H7 (wake≠gate, doctor/status blindness) | M3 |
| C H9 (dual launchers, hardcoded budgets) | M3, M4 |
| C H10 (stale docs) | M5 |
| D rows 1–9, 13, 17 (closed vocabularies) | M1 (`vocab.json` + `render_carriers.py`) |
| D rows 10–12, 18–20 (schemas, budgets, agent mirrors) | M0, M3, M4 (`render_agents.py`) |
| D rows 21–22 (stack registry & profile schema) | M1, M5 |
| G §2.1, §2.2, §2.5.1 (language aliases, dormancy, writable channel) | M1 |
| G §2.3, §2.5.4 (assembly dormancy & framework identity) | M5 |
| G §2.5.5 (`QUICKREF.md` reachability) | M4 (QR1) |
| G prose-regex catalog (#1–43) | M4 (dual-read), M5 (deletion) |
