# 02a — Drift map: duplicated contracts, enums, keys and vocabularies

Read-only audit, 2026-12-09. Method: every `ddd.*` constant and `stack-profile.json` key was loaded and string-matched against `.opencode/` (skills, agents), `.github/agents/`, `witness/`, `watchers/` and `gauntlet/`. A file counts as a mirror when it contains at least 60% of a constant's values (and at least 2). The schema-vs-Python comparisons were computed, not eyeballed. File counts are lower bounds: they exclude fixtures unless noted, and `node_modules` hits were discarded.

**Current state of parity: no value drift exists today.** Every enum and key set compared equal across Python, schemas, SKILL.md and mapping tables, and all 13 agent body pairs are byte-identical. The problem is that almost nothing keeps it that way. Most parities are held by convention, or by a pin that compares a Python constant against another Python constant derived from it.

## 1. Duplication matrix

"Files to edit" counts the canonical file plus every hand-maintained mirror (agent mirrors count twice). Pin legend: **Yes** = a gauntlet check fails on divergence between the two hand-kept copies; **Partial** = a check exists but does not compare the copies; **NO** = nothing fails.

| # | Concept | Canonical source (`file:symbol`) | Hand-maintained mirrors | Files to edit | Parity pin |
|---|---|---|---|---|---|
| 1 | AI capability tokens (14) | `witness/ddd/_vocab.py:242 AI_CAPABILITY_TOKENS` | `ai-strategy/SKILL.md`, `ai-strategy/references/ai-spec.schema.json`, `tech-stack-architect/spring-ai-architect/SKILL.md` (mapping table), `agent-ai-architect.md` + `.agent.md` (all 14 quoted in the body), fixture `ai-spec-ai-chat-agent.json` | 6 (+1 fixture) | **NO — UNPINNED RISK.** Only a runtime digest `gaps` list reports a token with no table row. |
| 2 | AI unit kinds (14) | `_vocab.py:230 AI_UNIT_KINDS` | ai SKILL, ai schema, `spring-ai-architect/SKILL.md` | 4 | **NO — UNPINNED RISK** |
| 3 | AI memory techniques (3) | `_vocab.py:266 AI_MEMORY_TECHNIQUES` | ai SKILL, ai schema, `spring-ai-architect/SKILL.md`, `tech-stack/spring-ai/SKILL.md`, `agent-ai-architect` ×2 | 7 | **NO** (`test_pg_pg_perfai.py` exercises the value behaviourally, not parity) |
| 4 | AI statefulness (3) and measurement kinds (6) | `_vocab.py:257 AI_STATEFULNESS`, `:222 AI_MEASUREMENT_KINDS` | ai SKILL + schema, `spring-ai` SKILL, `agent-ai-architect` ×2, `agent-performance-architect` ×2, perf SKILL + schema (4 of 6 shared) | 9–10 | **NO** |
| 5 | Performance measurement kinds (6) | `_vocab.py:219 PERFORMANCE_MEASUREMENT_KINDS` | perf SKILL + schema, `tech-stack/spring-performance/SKILL.md`, ai SKILL + schema (4 shared), 4 profile files (perf and ai ×2) | 10 | **NO — UNPINNED RISK.** The same list lives in two specs. |
| 6 | Performance unit kinds (10) | `_vocab.py:225 PERFORMANCE_UNIT_KINDS` | perf SKILL, perf schema, `spring-performance-architect/SKILL.md` | 4 | **NO** |
| 7 | Performance capability tokens (17) | **No Python constant.** Regex-parsed live from `performance-strategy/SKILL.md` by `ddd/_specs.py:40 _performance_capability_tokens` (`"A budget bounds one thing:(.*?)Each names its token"`) | `spring-performance-architect/SKILL.md` (all 17 present), `agent-performance-architect` ×2 (only 1 of 17 quoted) | 2 (+parser anchor) | **Partial.** `test_pg_pg_perfai.py:68` reads the parsed set; nothing asserts the parser returns non-empty, and it fails open to an empty set. |
| 8 | Security capability tokens (25) | **No Python constant.** Parsed from a markdown table after the anchor `"Capability tokens: lowercase kebab"` by `ddd/_security.py:283` | `spring-security-architect/SKILL.md` (all 25 present) | 2 (+parser anchor) | **Partial.** `test_pg_s_security.py:34` reads the parsed set; same fail-open. |
| 9 | Security unit kinds (9) | `_vocab.py:64 SECURITY_UNIT_KINDS` | security schema, `spring-security-architect/SKILL.md`; absent from `security-strategy/SKILL.md` (6 kinds never named there) | 3 | **NO** |
| 10 | Security/perf/AI spec top-level keys | `_vocab.py:46/208/212 *_SPEC_KEYS` (15/11/11) | 3 `references/*.schema.json`, `agent-{security,performance,ai}-architect` ×2 (8–9 keys quoted), `writer_file.py` (7), `witness/artifact_schemas.py:81` (derived) | 5 per spec | **Partial.** `test_ac_drivers.py:155-159` compares `artifact_schemas.spec_contract()` (built *from* `ddd`) with `ddd`: a tautology. The on-disk `references/*.schema.json` and profile prose are never compared. (They are equal today; computed.) |
| 11 | Strategy contract keys (5) | `_vocab.py:35 STRATEGY_CONTRACT_KEYS` | `agent-strategy-architect` ×2 (5/5), ai/perf/security profiles ×2 (3/5 each), `performance-strategy/SKILL.md` (4/5), `writer_architect_file.py` (3/5; its docstring lines 14-17 cite `witness/ddd::validate_strategy`) | 10–11 | **Yes [K14, `test_ac_drivers.py:350`]** for the producer profile in both mirrors; **NO** for the other consumers. |
| 12 | Surface keys/kinds/optional keys | `_vocab.py:19/23/21 SURFACE_KEYS, SURFACE_KINDS, SURFACE_OPTIONAL_KEYS` | strategy profile ×2, 6+ other profile pairs (3 of 4 keys), ai/perf/security SKILL + schemas, `task-decomposition-dag/{SKILL,QUICKREF,DECISIONS}.md`, tester/coder/evaluator profiles | 20+ | **NO — UNPINNED RISK** (widest fan-out in the repo) |
| 13 | Layer words (interface/application/domain/infrastructure) | `_vocab.py:62 SECURITY_LAYER_WORDS` (legacy default); the real set is the strategy's declared `layers` | security schema, `writer_architect_file.py`, `domain-driven-architecture`, `software-layering-patterns`, `java-reactive-patterns`, 3 `spring-*-architect`, `tech-stack/{java-springboot3,python-fastapi,typescript-nestjs,spring-security,concrete-database-migration}`, `assembly-framework/java-springboot`, `agent-evaluator` | 16+ | **NO.** This is the incident class behind `AZ-01 layer 'interface' not declared`. |
| 14 | Security ID sections (7) | `_vocab.py:51 SECURITY_ID_SECTIONS` | security schema, **second Python copy** `witness/task_creation/plan_laws/_vocab.py` | 3 | **NO** (Python-to-Python duplicate) |
| 15 | Slice duty keys (19) / join keys (8) | `_vocab.py:169/175 SLICE_DUTY_*KEYS` | security schema (13/6), `task-decomposition-dag/QUICKREF.md` (13/5), `witness/prompts.py` | 4 | **Partial** (`test_pg_dg_digest.py` behavioural) |
| 16 | Risk-accepted prefixes (5) | `_vocab.py:72 RISK_ACCEPTED_PREFIXES` | 3 schemas (3–4 each), security profile ×2, `witness/prompts.py`, `settings.py` | 8 | **Partial** (`test_pg_sf_literals.py`, `test_pg_z_join.py` behavioural) |
| 17 | Spec→mapping-table path | `_vocab.py:139-141 PHASE2_TABLES` **and** `spec_contracts.py:118,132,145 closed_token_skill_path` (two Python registries) | 6 `SKILL.md` paths | 2 Python + stack-specific skills | **Yes [`test_ac_drivers.py:116-123`]** (paths exist). Only `spring-*` tables exist: no mapping tables for Python/Node stacks. |
| 18 | Tool budgets (13 roles) | `settings.py:135 AGENT_CALL_BUDGETS` | `Budget <=N` line in 10 profiles ×2 (container 14, coder 6, evaluator 12, assembly 12, DB 14, sec/perf/ai 8, discovery 10, mapping 10); planner and strategy defer to the printed brief | 11 files per budget edit (1 + 2 per profile row) | **NO — UNPINNED RISK.** `_shared.py:11-14` records that budget-prose parity was *deleted* 2026-12-03. Values match today (computed). The three 12-04 budget kills (25/24, 29/28) are this class. |
| 19 | Write grants (13 roles) | `.opencode/agents/*.md` `permission.edit` (read by `agent_profiles.py:144 grants`) | `gauntlet/test_agent_contracts/_shared.py:59 ROLE_WRITES` (test registry), `.github` `tools:` (path-unscoped), `settings.py:CLI_DENY_SHELL_COMMANDS` | 3 per role | **Yes [`test_ac_registry.py:22` test_write_permissions_match_role_contracts]** for `.opencode` only. Copilot cannot express path scopes, so grants are **unpinned and unenforced** on the `.github` side (§2). |
| 20 | Skill allow-lists per profile | `permission.skill` in `agent-{strategy,planner,database}-architect.md` (each lists `java-springboot3`, `python-fastapi`, `typescript-nestjs`, plus `spring-*-architect` for planner) | none on `.github` side | 3 profiles per new stack | **NO** |
| 21 | Stack identity (which stacks exist) | `.opencode/skills/tech-stack/*/stack-profile.json` (`languages`) | `witness/stacks.py:112 ROWS` (8 toolchain keys: java-maven, java-gradle, flutter, angular, node, go, rust, python), `witness/assembly.py:43 STACKS` (3 keys), `PHASE2_TABLES` (spring only), `mcp-server-alternatives/*` (3), `coder-framework/` (java only), `tester-framework/` (java-junit5), `test_gate/_java.py`, `closure.py` | 6–8 per new stack | **Partial.** `stack_profile.profiles_problems()` pins only `languages` + `config_file_tails` for installed profiles. |
| 22 | Profile keys read by the engine | `witness/stack_profile.py:133 REQUIRED_KEYS` (2 keys) | 3 profiles × 14 keys | 3 | **Partial [K8]**, see §2.2 |
| 23 | Security leak words (50) | `_vocab.py:81 SECURITY_LEAK_WORDS` | none (single home) | 1 | n/a (correctly single-sourced) |
| 24 | Agent ids / roles | `settings.STAGE_AGENTS`, `ALLOWED_AGENTS`, watcher filenames, `agent_profiles` stems | 13 profile pairs, 9 watcher files | 3 per new agent | **Yes** (registry suite plus watcher-file==agent-id 1:1 carrier law) |

Matrix summary: of 24 concepts, 3 are fully pinned (K14, `ROLE_WRITES`, ids), 7 partially, and 14 have no parity enforcement.

## 2. Mirror and front-matter drift check

### 2.1 `.opencode/agents/*.md` vs `.github/agents/*.agent.md` (13 pairs)

- `agent_profiles.mirror_drift()` returns `{}`; my own comparison agrees: **all 13 bodies are byte-identical.** The pin for this is `test_mirrors_are_one_profile` (`test_ac_registry.py:59`).
- **Front matter is structurally different by design:** `.opencode` has `description, mode, temperature, permission` (path-scoped edit grants, shell allow-lists, skill allow-lists); `.github` has `name, description, tools` (a coarse tool list). `settings.PROFILE_REQUIRED_KEYS` (line ~190) pins only that those keys exist.
- **`description:` drifted in 4 of 13 pairs** (not pinned):
  - `agent-container`: "loading" vs "injecting" (cosmetic).
  - `agent-planner-architect`: materially different. The `.opencode` text says the agent reads "the context's duty-digest slice … and the symbol table"; the `.github` text adds "or the reserved ROOT pass for the domain's shared singletons (PHASE 1.5)… engine-prepared context file". Copilot resolves agents by this metadata, so the two backends describe different jobs.
  - `domain-boundary-discovery-specialist`, `domain-context-mapping-specialist`: `.opencode` is prefixed with the role title; `.github` is not.
- **Permission drift (grant strength differs by tree, not pinned):**

| Role | `.opencode` edit grant | `.github` `tools` |
|---|---|---|
| `agent-container` | `"*": deny` (no edit at all) | `read, edit, search, execute` — **edit granted** |
| `agent-coder` | only `**/blackboard/coder-changes/**` | `read, write, search, execute` (unscoped write) |
| `agent-assembly`, `agent-evaluator` | scoped source paths with test dirs denied | `edit, write` (unscoped) |
| `agent-tester` | test paths only | `edit` (unscoped) |
| security / performance / AI | one `blackboard/complete/<kind>-spec-*.json` | `edit` (unscoped) |
| `domain-context-mapping-specialist` | `edit: deny`, shell allow `python3 -c*json.load*` | no edit (consistent) |

  `settings.py` (comment above `CLI_DENY_SHELL_COMMANDS`) confirms path-scoped rules are "accepted by the CLI but NOT enforced", so on the Copilot backend every write grant is prose plus the post-session audit, not a gate. This is a design limit, but nothing records it per role, and `agent-container` is a strict privilege difference.
- `domain-context-mapping-specialist.agent.md` carries YAML comments inside the front matter (they parse as extra top-level lines in naive scans, and `agent_profiles._walk` is a hand parser, not a YAML reader).
- Skill allow-lists exist only on the `.opencode` side; the `.github` profile cannot restrict skills at all.

### 2.2 `stack-profile.json` vs what `stack_profile.py` and its consumers read

| Key read by engine | Reader | java-springboot3 | python-fastapi | typescript-nestjs |
|---|---|---|---|---|
| `languages`, `config_file_tails` | `REQUIRED_KEYS` (`stack_profile.py:133`) | ok | ok | ok |
| `handler.surface_pattern`, `handler.marker_hint` | `task_rules.py:368-369` | present | **MISSING** (`handler` key absent) | present |
| `packaged_schema.script_name_pattern`, `runner_vocabulary_pattern` | `task_rules.py` | present | present | present |
| `packaged_schema.cwd_relative_location_pattern`, `packaged_location_prefix`, `packaged_location_hint` | `task_rules.py` / `stack_profile.text` | present | **MISSING** | **MISSING** |
| `publisher_forms`, `signal_forms`, `request_stream_types`, `request_array_types`, `substrate_pattern`, `type_name_pattern`, `self_registration_pattern`, `config_trigger_pattern`, `reserved_name_segments` | `task_identity.py`, `task_rules.py` | present | present | present |

None of the three profiles has an empty list or value in the keys they declare. The gaps are *omitted* keys, which the engine reads as "declared absence → rule silent". The pin cannot tell an intentional omission from a forgotten key, because `REQUIRED_KEYS` lists only 2 of the 15 keys. `python-fastapi` therefore has no handler-surface rule at all, and the typed difference (Python has no `packaged_location_*` rules) is not stated anywhere.

Also: `tech-stack/` has no `*-architect` mapping tables for Python or Node (`PHASE2_TABLES` is Spring only, and its comment says "the spring stack is the only one today"), so a non-Java strategy produces digest `gaps` for every capability token.

## 3. Code-generation candidates (top 5)

Ranked by files-to-change × incident history × how mechanical the content is.

1. **Closed vocabularies → one JSON registry, rendered into schema, SKILL.md tables, and profile quotes** (matrix rows 1–9, 13). Define `vocab/{security,performance,ai}.json` (tokens, unit kinds, measurement kinds, memory techniques, statefulness). Generate: the `references/*.schema.json` enums, the "Capability tokens" / "A budget bounds one thing" paragraphs in each `*-strategy/SKILL.md` (replacing the regex parsers at `ddd/_specs.py:40`, `ddd/_security.py:283`), the token rows skeleton in each `spring-*-architect/SKILL.md`, and the quoted token lists in `agent-ai-architect` (14 tokens in the body today). Removes about 20 hand-edits per vocabulary change.
2. **Spec key sets and surface/strategy key lists** (rows 10–12, 15). Generate the key lines in the 3 spec schemas, the 4 architect profiles' "required keys" sentences, `writer_file.py`/`writer_architect_file.py` constants and the `task-decomposition-dag/QUICKREF.md` tables from `ddd/_vocab.py` (or the reverse, with `_vocab.py` loading a JSON). Row 12 alone touches 20+ files.
3. **`.github/agents/*.agent.md` from `.opencode/agents/*.md`**. Body copy plus a `tools:` list derived from the permission block (edit allow-list non-empty → `edit`; shell allow-list → `execute`; `webfetch` deny → omit). Descriptions come from one place, which would fix the 4 drifted descriptions and make the `agent-container` edit privilege a visible mismatch instead of a silent one. `mirror_drift()` becomes a `--check` of generated output.
4. **Budget lines**: render `Budget <=N` into each profile from `settings.AGENT_CALL_BUDGETS` (and `call_budget` for batches). Removes the deleted-pin gap (matrix row 18) and the 12-04 style recalibration edits to 11 files.
5. **Stack registry and its fan-out** (rows 17, 20, 21): one `stack-profile.json` per stack declaring toolchain, assembly skill, mapping-table path and allowed-skill name. Generate `stacks.ROWS`, `assembly.STACKS`, `PHASE2_TABLES`, `spec_contracts.closed_token_skill_path`, and the `permission.skill` allow-lists in the three architect profiles. Adding a stack becomes one folder instead of 6–8 files.

Not recommended for generation: security leak words (single home), prose rules in the profiles (they are the authored law, not a table).

## 4. Pins that are claimed but missing or weaker than described

- README (`gauntlet/` section, `test_skill_scripts` row) describes SE/PF/Q-series pins ("every capability token mapped", "reference schema keys equal to `ddd.SECURITY_SPEC_KEYS`", "26-letter restatement ban", PF14/Q20b/Q17). In the tree, `gauntlet/test_skill_scripts/sec_*.py` contain 2–151 lines each, and a search for `SECURITY_SPEC_KEYS`, `AI_CAPABILITY_TOKENS`, `*_UNIT_KINDS`, `*_MEASUREMENT_KINDS`, `schema.json` finds **no check that compares a Python constant with a `references/*.schema.json` or SKILL.md table**. The only constant-vs-file pins are K14 (strategy keys in profiles) and the `PHASE2_TABLES` path-exists check.
- `test_ac_drivers.py:155-159` is the closest to a schema pin and is a tautology (schema built from the same constant).
- `gauntlet/test_agent_contracts/_shared.py:11` states budget parity "was HERE; deleted 2026-12-03".
- Because the one parser-based vocabulary (rows 7–8) fails open, an empty parse leaves `test_pg_pg_perfai.py:68` and `test_pg_s_security.py:34` checking against an empty set.

## 5. Quick wins (no design change)

1. Add one static pin that every `references/*.schema.json` key list and enum equals its `ddd` constant (rows 2, 4–6, 9, 10); the equality holds today, so it is green on day one.
2. Add a pin that `_performance_capability_tokens()` and `_security_capability_tokens()` return ≥ 1 token and that every token has a row in its `spring-*-architect` table.
3. Extend `stack_profile.REQUIRED_KEYS` or add an explicit `declared_absent: [...]` list per profile, so a forgotten `python-fastapi.handler` fails loudly.
4. Add a mirror pin for `description:` and a documented `tools` ↔ `permission` mapping check (catches `agent-container` edit).
5. Restore a budget pin that compares `Budget <=N` in each profile with `settings.call_budget`.

## 6. Limits

- String containment can overcount generic words (e.g. `interface`, `application`, `domain` in row 13) and undercount paraphrased copies; counts are therefore lower bounds for tables and upper bounds for generic words.
- `SECURITY_LEAK_WORDS`, `*_FORMS` and other regex-shaped vocabularies were checked only for duplicate homes, not for semantic equivalence.
- Nothing in `blackboard/`, skills, agents or engine code was modified.
