# 01 — Root-cause forensics: why editing an agent profile or skill breaks pipeline runs

Scope: `blackboard_evaluator_project`, evidence as of 2026-12-09. Read-only analysis; no engine, skill, agent or board file was modified.

## 1. Empirical evidence

### 1.1 Git history

`git log -n 20 --stat` and `git log -- .opencode/skills .github/agents .opencode/agents` show that the last 11 commits are "fix a gate/vocabulary class" commits, and most cite a live-run failure in their message.

| Commit | What broke live | Files touched |
|---|---|---|
| `465ae49` | `plan_consistency` lowercased owned paths but not the intent token, so every `V4__x.sql` looked unowned; repair rounds were billed against a phantom. | `task_contract/task_rules.py` |
| `72894d3` | Failure-meter words (`drop/fail/reject…`) did not match the board's `chat.session.denied`; 9 repair rounds. | `task_rules.py`, `task_signals.py` |
| `0f6480b` | Brief rendered `python3 python3 watchers/board.py`; the root session spent its lint budget on it. | `prompts.py`, `plan_flow.py`, 2 watchers |
| `b18a8e3` → `2949c07` → `ab34843` | Stack vocabulary moved from Python into per-skill `stack-profile.json` in three stages. | 3 profiles, `stack_profile.py`, `task_identity.py`, `task_rules.py`, `_vocab.py`, gauntlet |
| `fdd4af9` | T2-046↔T2-048 mutual pin passed every per-record gate, then would deadlock the drain. | `task_rules.py`, `plan_laws/_claims.py` |
| `9464a06` | A batch emitted under yesterday's law could not be healed; new `--retask` / `--replan` operator verbs. | `plan_board.py`, planner watcher |
| `24ba2c0` | Park/echo filtered refusal lines by `ERR` prefix, so a park note ended `--replan ai-chat-agent - ` (empty verdict). | `watchers/_lib/_park.py`, `plan_flow.py`, `prompts.py` |
| `a46ca88` (12-04) | Package split of 4 modules required edits to 6 agent profiles (3 mirror pairs), `security-strategy/SKILL.md` and the writer script, because carriers cited module paths. | 8 carrier files plus engine |
| `65649b5`, `cfed4b5`, `5c09b58`, `ce8dbd2` (12-04) | One vocabulary change (`services/`→`projects/`, layer spelling, discovery guard) edited both agent mirrors plus the skill each time. | `.github/agents/*` and `.opencode/agents/*` in lockstep |

No commit changes a skill or profile alone. Each one pairs a carrier edit with `witness/` code and a gauntlet pin.

### 1.2 Run artifacts

`blackboard/parked/` has only stale `assembly-*` entries and `blackboard/error/` is empty. `blackboard/ledger/swarm.jsonl` has 109 events: 37 claim, 37 launch, 20 done, 8 refused, 3 parked, 3 unparked, 1 retasked. `/tmp/opencode/R10–R13-planner-evidence.log` and `watcher-logs/` hold the `ERR […]` records.

Refused and parked events, in order:

1. 12-04 12:28 strategy-architect: killed at the hard tool budget (29 calls, cap 28).
2. 12-04 12:29 performance-architect: `risks[0].risk: names 'stage 1', a REALIZATION`.
3. 12-04 12:29, 12:30, 14:30 database-architect: killed at the tool budget (25 calls, cap 24), three times.
4. 12-04 14:31 agent-container: `T0-001: projects/ai-chat-agent/pom.xml still missing` after the scaffold reported success.
5. 12-04 14:31 security-architect: `AZ-01: decision_point.layer 'interface' is not a layer this plan declares`.
6. 12-09 11:25 PARK planner after 7 repair rounds: `ERR [T1-049]: … file artifact 'db/migration/V4__create_running_summaries.sql' but no task path owns it`.
7. 12-09 11:40 PARK planner after 9 repair rounds, with an empty verdict.
8. 12-09 13:13 REFUSED planner: `ERR [dependency cycle T2-046 -> T2-048 -> T2-046]`.
9. 12-09 13:16 PARK planner with an empty verdict again.
10. 12-09 13:25 operator UNPARK, then `done` in 57 s. It worked only because the repair prompt had gained the "mutual-edge law" in `24ba2c0`.

Emit refusals in the R10–R13 evidence logs (`grep "ERR \["`): dependency cycle ×4; meter promise with no `ast_hints.meters` owner ×6; AZ-0x "paired stage-1 test never carries the cross-owner case" ×8 (5 distinct units); `pins 'HistoryReadPort' … exports no such unit` ×2; empty `ast_hints.methods` ×2; V4 owner ×2. Each is a rule the agent was not given in a form it could satisfy before it was billed for violating it.

### 1.3 Intended design vs observed behaviour (README)

- **Principle 4** (agents agnostic, skills generic, witnesses generic; four tiers): only partly true. Stack words remain in the engine (§3.2 #5).
- **Principle 5** (three homes: prose, gate, pin; fourth condition "a gate may only refuse on a rule the agent was given"): the three homes are hand-maintained copies. The fourth condition is exactly what the cycle, meter, AZ-row and V4 incidents violated.
- **Principle 8** (bounded repair ladder): fires as designed in the ledger. `--retask` exists only because law fixes do not invalidate emitted batches (§3.1 #3).
- **Gauntlet section**: a full `python3 gauntlet/run_gauntlet.py` run during this audit returned `GAUNTLET: ALL GREEN` (SWARM-WATCHERS 67/67) while the live runs above were refused or parked. That is Seam D.

## 2. Classification by seam

| # | Breakage | Seam | Chain of files |
|---|---|---|---|
| 1 | `V4__` file-artifact join case-fold (`465ae49`) | A | planner agent + `task-decomposition-dag/SKILL.md` tell the agent to name files → `task_rules.py` join → drafts |
| 2 | Failure-word blindness (`72894d3`) | A | skill/board spelling → `task_signals.py` FAIL_ANSWER → `task_rules.py` pairing law |
| 3 | Performance spec "stage 1" realization leak | A | `performance-strategy/SKILL.md` → `ddd/_specs.py:40` → `ddd/_vocab.py:95 SECURITY_LEAK_RE` |
| 4 | `AZ-01 layer 'interface'` | A | `security-strategy/SKILL.md` legacy layer words vs `ddd/_vocab.py:62 SECURITY_LAYER_WORDS` vs strategy `layers` |
| 5 | `services/`→`projects/`, layer spelling (`cfed4b5`, `65649b5`) | A | 2 agent mirrors + SKILL.md + `settings.PROJECTS_SUBDIR` + `prompts.py` |
| 6 | Package split (`a46ca88`) | A | 8 carrier files cited module paths |
| 7 | Tool-budget kills (strategy 29/28, DB 25/24 ×3) | A | profile/skill size vs session caps in `settings.py` |
| 8 | `python3 python3` brief (`0f6480b`, `9f59b00`) | B | watchers + `prompts.py` + `plan_flow.py` + `drain_github.py` rendered the CLI independently |
| 9 | `ERR`-prefix verdict loss (`24ba2c0`) | B | `plan_flow.py` batch loop vs `watchers/_lib/_park.py` |
| 10 | Stale-batch → `--retask` (`9464a06`) | B + A | `plan_board.py`, planner watcher, frozen `LAW_VERSION` |
| 11 | Cycle emitted clean (`fdd4af9`) | C | per-record `tasks.py` validation blind to wiring-derived edges; check now at `task_rules.py:742` |
| 12 | Mutual-edge repair loop (`24ba2c0`) | C | repair brief in `prompts.py` lacked the "move the enforcement" rule |
| 13 | `pom.xml` missing after scaffold success | C | `agent-container` profile vs `assembly.py:43 STACKS` |
| 14 | Meter-claim and AZ cross-owner refusals | C | skill idiom vs `plan_laws/_claims.py`, `ddd/_security.py` |
| 15 | Publisher/signal forms hard-coded (`ab34843`) | C | `task_identity.py:55 PUBLISHER_FORMS`, `:57 SIGNAL_FORMS` |
| 16 | Green gauntlet vs failing live runs | D | `gauntlet/fixtures/*-ai-chat-agent.json` (one slug) |

Seams A and C dominate. B is a secondary source. D explains why none of it was caught before a billed run.

## 3. Root cause

### 3.1 Primary bottleneck: one law, N hand-synchronised textual projections, with prose parsed as data

A "law" (a closed vocabulary, a key set, a layer set, a path coordinate, a refusal rule) has no single typed definition. It exists as several projections that must be kept equal by hand:

```text
 SKILL.md prose ──regex-parsed at runtime──► ddd/_specs.py:40    _performance_capability_tokens
  (tables, anchor sentences,                 ddd/_security.py:283 _security_capability_tokens
   headings)                                 ddd/_vocab.py:144    BUILD_COORDINATES_RE
      │                                                │
      ├── *.schema.json (security/performance/ai)      ├── ddd/_vocab.py constants (STRATEGY_CONTRACT_KEYS, SECURITY_*, AI_* …)
      ├── stack-profile.json (3)                       ├── spec_contracts.py:118,132,145 closed_token_skill_path
      ├── .github/agents/X.agent.md ┐ bodies must      ├── witness/prompts.py (852 lines of agent-facing law, ERR taxonomy)
      ├── .opencode/agents/X.md     ┘ be identical     └── gauntlet pins (test_skill_scripts, test_agent_contracts)
      └── writer_architect_file.py docstring cites witness paths (lines 14-17)
```

1. **Prose is parsed as data and fails open.** `ddd/_specs.py:40-60` extracts the performance token set with `re.search(r"A budget bounds one thing:(.*?)Each names its token", …)`. `ddd/_security.py:283-310` does `text.find("Capability tokens: lowercase kebab")` and walks markdown table rows. `ddd/_vocab.py:144` matches a `# Build coordinates` heading. Rewording one sentence empties the set, and the docstrings say the check "FAILS OPEN" (`except OSError → frozenset()`), so the gate goes dormant instead of refusing. This is Seam C's "silently dormant vocabulary" in its purest form.
2. **Mirrored agent profiles.** `witness/agent_profiles.py:31 PROFILE_DIRS` names two trees whose bodies must match. `mirror_drift()` (line 264) only detects divergence. There are 13 roles × 2 files, hand-edited; the 12-04 commits touch both trees every time.
3. **The law fingerprint is frozen.** `plan_drafts.py:108` `LAW_VERSION = "2026-11-26.1"` was last set in `32cace2` (2026-12-02). The comment at `plan_board.py:488-496` says to bump it whenever a law's verdicts change, yet at least six verdict-changing commits landed since (`465ae49`, `72894d3`, `b18a8e3`, `2949c07`, `fdd4af9`, `ab34843`). Drafts and batches from the old law therefore look current to `draft_is_fresh` (`plan_drafts.py:195`) and are repairable only by the manual `--retask`. SKILL.md bytes are deliberately not hashed (`plan_drafts.py:114`), so a skill edit that changes what agents write is invisible until the next emit.
4. **Agent-facing law is rendered in Python.** `witness/prompts.py` holds the ERR taxonomy (~line 712), repair rules, mutual-edge law and the CLI string. Four fix commits edited it. It is a third carrier with no schema, whose wording must agree with `task_rules.py` and with the skill.

Common shape: the agent learns a rule only through free text, the gate enforces it in different code, and nothing ties the two. Edit either side and the agent writes bytes the gate refuses (Seam A) or a plan passes `--emit` and fails later (Seam C). The README states the principle ("a gate may only refuse on a rule the agent was given") but implements it with test pins instead of one generated definition.

### 3.2 Coupling hotspots (top 5)

| # | File / registry | Why it is a hub |
|---|---|---|
| 1 | `witness/task_contract/task_rules.py` (759 lines; cycle check `:742`) | Edited by 6 of the last 11 commits; holds join rules, ERR strings and stack lookups. `stack_profile.py:25-33` lazily imports back `strategy_language` from it (a runtime import cycle). |
| 2 | `witness/prompts.py` (852 lines) | Brief builders and law prose; carries CLI token, ERR pointers, repair doctrine. Edited in `0f6480b`, `24ba2c0`, `9f59b00`, `2ce141a`. |
| 3 | `witness/ddd/_vocab.py` + `witness/spec_contracts.py` + the parsers in `ddd/_specs.py:40` / `ddd/_security.py:283` | The closed-set registry. `_vocab.py:139-141` hard-wires one `spring-*-architect/SKILL.md` per spec prefix; `spec_contracts.py:118-145` hard-wires three SKILL.md paths. |
| 4 | `.opencode/skills/tech-stack/*/stack-profile.json` + `witness/stack_profile.py` | The new vocabulary home, still incomplete: `python-fastapi` lacks the `handler` key that java and typescript declare; `task_identity.py:55-57` keeps `PUBLISHER_FORMS`/`SIGNAL_FORMS` as legacy fallbacks (the one K4 exemption); `REQUIRED_KEYS` (`stack_profile.py:133`) checks only `languages` and `config_file_tails` out of 14 keys. |
| 5 | `witness/assembly.py:43 STACKS`, `witness/stacks.py:112 BY_KEY`, `witness/test_gate/_java.py` + `_vocab.py`, `witness/closure.py` | Drain-side stack facts in a second and third registry (java/spring/maven mentions: assembly 30, test_gate/_vocab 23, stacks 23, closure 20, test_gate/_java 19). Principle 4 calls `stacks.py` "the ONE toolchain registry"; in practice there are three (`stacks.py`, `assembly.STACKS`, `stack-profile.json`) plus per-language builders under `.opencode/skills/{ast,code-weaver}-dispatcher/builders/`. |

Runner-up: the 13×2 agent mirror set.

### 3.3 Seam D: why the gauntlet does not catch this

- It tests each gate against its own fixtures. `gauntlet/fixtures/` holds one domain (`*-ai-chat-agent.json`, 13 files) and `SpecContract.fixture_slug` defaults to `"ai-chat-agent"`. Python/node stacks, board-spelled counters (`chat.session.denied`) and uppercase file names (`V4__…`) were absent until they failed live.
- Many pins assert prose equality across carriers (README: "PF14/Q20b one-law-one-home", "the 26-letter restatement ban"). They lock wording, not semantics, which is why `a46ca88` needed 8 carrier edits for a package rename.
- Nothing replays what a model actually wrote after reading the SKILL.md. Every incident above is "the model followed the prose, wrote X, the gate wanted Y".

### 3.4 Seam B: the control-plane split is shallower than the README implies

`watchers/agent-planner-architect.py:216` does `from plan_flow import _plan_domain_tasks`, and `watchers/_lib/_board.py:96-104` (`_law_paths`) injects `witness/`, `orchestration/`, `task_contract/`, `task_creation/`, `backends/` into `sys.path`. The watchers are thin wakers over the same orchestration module the legacy drain uses (`drain_github.py` is 34 lines importing `pipeline`). Only plan-phase roles (nine watchers) exist; tester/coder/evaluator/assembly still run through `orchestration/drain_flow.py` and `tdd_engine/`. A change to `plan_flow.py` or `prompts.py` therefore hits both planes, and the flat `sys.path` namespace makes module names global (hence "patch identity" and "`__file__` anchors shifted" in `a46ca88`).

## 4. Concrete architectural fix

Goal: one typed definition per law; every carrier generated or derived, so no one edits two files to change one fact.

**Phase 1 — stop silent dormancy (small, low risk)**
1. Make the prose parsers fail loud: `ddd/_specs.py:40`, `ddd/_security.py:283` and the build-coordinates parser raise (or refuse the spec) on an empty parse. Add a registration-time check, like `stack_profile.profiles_problems()`, that every `closed_token_skill_path` parses non-empty.
2. Extend `stack_profile.REQUIRED_KEYS` (`stack_profile.py:133`) to every key the engine reads; add the missing `handler` to `python-fastapi/stack-profile.json`.
3. Derive `LAW_VERSION` (`plan_drafts.py:108`) as a hash of the law modules (`task_rules.py`, `plan_laws/*.py`, `tasks.py`, `task_signals.py`). By the existing design a bump only re-validates (free), so automating it cannot re-bill sessions, and it removes the stale-batch class behind `--retask`.

**Phase 2 — one vocabulary file per closed set (fixes Seam A)**
4. Make `.opencode/skills/architect-practices/<skill>/references/*.schema.json` (already present for security/performance/ai) or a sibling `vocab.json` the only home of capability tokens, unit kinds, measurement kinds, layer words and leak words. `ddd/_vocab.py` constants and `SpecContract` load from it; the regex parsers are deleted; the token tables inside SKILL.md are rendered from it between marker comments by a small `render_carriers.py`.
5. Remove `_vocab.py:139-141` and `spec_contracts.py:118-145` path literals by deriving them from the strategy's `tech_stack` via `stack_profile.for_slug`.

**Phase 3 — one source for agent text**
6. Make `.opencode/agents/*.md` the source and generate `.github/agents/*.agent.md` (body copy plus front-matter translation, which `agent_profiles._walk/permissions` already parses). `mirror_drift()` becomes a `--check` in the gauntlet.
7. Move agent-facing law text from `prompts.py` into data templates keyed by ERR class (id, statement, remedy). `task_rules.py` emits ERR lines from the same table, so a rule's refusal and its teaching are one record.

**Phase 4 — one stack registry (fixes Seam C)**
8. Fold `assembly.STACKS`, `stacks.ROWS` and the java fragments of `test_gate/_java.py` and `closure.py` into `stack-profile.json` (`toolchain`, `assembly`, `test_runner` sections) read only by `stack_profile.py`; delete `PUBLISHER_FORMS`/`SIGNAL_FORMS` fallbacks once every profile declares them.

**Phase 5 — close the gauntlet gap (Seam D)**
9. Add replay pins: store each ledger `refused`/`parked` draft and the `/tmp/opencode/R*` evidence as `gauntlet/fixtures/replay/`; the current gates must refuse known-bad and accept last-green sets. Every new live incident adds a row.
10. Parametrise `fixture_slug` over a python and a node stack and run plan-gate suites per profile; replace prose-equality pins with checks against the generated source.

**Seam B**
11. Move `_plan_domain_tasks`, `_batch`, `_repair_fingerprint` and verdict recording out of `orchestration/plan_flow.py` into a package imported explicitly by both watchers and drain, drop the `sys.path` mutation in `watchers/_lib/_board.py:99`, and keep `settings.BOARD_CLI` as the only renderer of the board command.

Expected effect: a vocabulary change is one data edit plus a render; an agent change is one file; a law change re-fingerprints automatically. The incident classes in §2 become unrepresentable instead of test-pinned.

## 5. Limits

- `blackboard/parked/` and `blackboard/error/` hold no current failure records; evidence is the ledger, git messages and `/tmp/opencode` logs.
- No live drain artifacts exist for `tdd_engine/`/`test_gate/`, so Seam C evidence there is structural (registries, stack-word counts), not a recorded failure.
- Line numbers are from the current working tree. The README claims about commit rationale are taken from commit messages and were not independently re-run.
