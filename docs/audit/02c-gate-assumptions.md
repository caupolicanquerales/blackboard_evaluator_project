# 02c — Gate assumptions: what the Python gates assume about skill-generated artifacts

Read-only audit, 2026-12-09. Scope: `witness/task_contract/` (`tasks.py`, `task_identity.py`, `task_signals.py`, `task_rules.py`), `witness/task_creation/` (`plan_laws/*`, `plan_wiring.py`, `plan_board.py`, `plan_drafts.py`, `task_queue.py`), `witness/stack_profile.py`, `witness/assembly.py`, compared with the skills under `.opencode/skills/`. Items marked **[verified]** were executed against the real modules during this audit; everything else is from reading the code.

Reading guide: "type" is **P** = regex over free-text `intent`/strategy prose, **V** = vocabulary or marker hard-coded in Python that is not in `stack-profile.json`, **N** = implicit file/class/id naming convention. Hardening codes: **(a)** promote to a typed field in `ast_hints`/task schema, **(b)** move vocabulary to `stack-profile.json` plus a required-key check in `profiles_problems()`, **(c)** simplify or merge.

## 1. Prose-regex and implicit-assumption catalog

### 1.1 `task_signals.py`

| # | Location | Type | What it assumes | Fragility | Fix |
|---|---|---|---|---|---|
| 1 | `task_signals.py:12` `FILE_ARTIFACT_RE`; used by `task_rules.py:215` | P, V, N | Any token ending in `.yaml/.yml/.properties/.sql/.json/.xml/.conf/.ini/.toml/.env` in an intent is a file duty that a task `path` must own. Ownership test is `token == own or token in p or p.endswith(token)` (`:218`), a substring match. | The extension list is fixed English-tool vocabulary (Flyway `.sql`, Spring `.properties`). A `.py` or `.ts` file, a `Dockerfile` or `.cfg` mentioned in prose is invisible. A token like `a.json` matches any path containing it. The V4 case-fold incident (`465ae49`) lived exactly here. | (a) typed `ast_hints.files: [path]` (owner = the unit that lists it); then delete the regex. |
| 2 | `task_signals.py:14` `CONFIG_TRIGGER_RE` + profile `config_trigger_pattern` | P | "externalized-config" in contract English, plus per-stack spellings. | Fine as a hybrid, but the trigger only exists as prose; a unit that tables `ast_hints.config` is already the typed signal. | (a) trigger = non-empty `ast_hints.config` on any unit, regex as legacy fallback only. |
| 3 | `:18` `NULL_REJECT_RE` (used at `tasks.py:137`) | P | `rejects … null`, `non-null`, `null-intolerant` in an intent obliges every `ast_hints.methods` entry to have `semantics`. | English-only; a Python plan saying "raises on None" is invisible, so the rule is dormant there by wording, not by profile. | (a) typed `ast_hints.methods[].nullable: false`; the gate demands `semantics` from the field. |
| 4 | `:32` `CONSTRUCTOR_CLAIM_RE` (`tasks.py:153`) | P, N | `Name(>= 1 …)` in an intent means constructor invariants; constructor table entry is found by `signature.startswith(product + "(")` (`tasks.py:156`). | Assumes `Name(` is the constructor spelling (Java/TS). Python `__init__`, Go `NewX(` and Rust `X::new(` never match, so the check silently passes. | (b) profile key `constructor_signature_pattern`; or (a) typed `ast_hints.invariants`. |
| 5 | `:33-35` `MECHANISM_PROMISE_RE`, `VIA_TOKEN_RE`, `via_token` (`:67`), `_mechanism_claimed` (`:106`), used at `task_rules.py:645-669` | P | The strategy promises a mechanism with the words `via` + `propagat…`; the token is the 1-3 words after `via`, trimmed by a connective list (`VIA_CONNECTIVES`); a unit "claims" it when those words appear in some stage-2 intent unnegated within a 28-character lookbehind. | Pure English. The raw strategy JSON text is split on `[.;\n]` (`:645`), so keys and values mix. Any rewording of the strategy sentence ("propagated through") silently drops the rule; a unit intent that lists the token inside a negation-free sentence satisfies it without scheduling any dependency. The live 12-03 incident (`Reactor Context and`) was this. | (a) typed `observability.correlation.mechanism` in the strategy and a unit field `ast_hints.installs: [token]`; (c) delete the regexes. |
| 6 | `:45-49` `FAIL_OUTCOME_RE`, `FAIL_ANSWER_WORDS`, `FAIL_ANSWER_RE`, `METER_CLAIM_RE`; used `task_rules.py:704-722` | P, V | A tabled `semantics` that says drop/fail/reject/swallow/overflow must be answered by a meter whose name/tags contain one of 12 failure words (`deni…`, `stopp…`, `expir…`). | The word list is the board's own spelling at one incident date; "denied" and "stopped" were added after a 9-round wall. Any new spelling (`aborted`, `blocked`) is the next wall. Which word list is "the trigger" and which "the answer" is itself a calibration. | (a) typed `semantics_outcome: "loss"` per method, plus `ast_hints.meters[].answers: <method>`; the join becomes id-to-id. (b) at minimum, move both lists into a profile-independent `witness/vocab/outcomes.json`. |
| 7 | `:80-103` `_step_tokens`, `_meter_pairs` | P | A step log "pairs" with a metric when any 4+ letter lowercase word of the step and of `name + tags + counts` match, with a 5-character prefix fuzzy match (`a.startswith(b[:5])`). | English; high false-pair rate ("stopped"/"stopping", "request"/"requested"); `[a-z]{4,}` drops non-Latin names. | (a) strategy `step_logs` entries carry a `meter` id; (c) remove fuzzy pairing. |
| 8 | `:138-143` `_path_is_config_artifact` | V, N | A config file is any path whose suffix equals a **union** of every installed profile's `config_file_tails`. | Union semantics: a Java project `settings.py` is "a config file". Silent if a profile forgets tails (guarded by `REQUIRED_KEYS`). | Keep; (b) resolve by the planned stack first. |
| 9 | `:154-174` `per_record_signal_problems` | P | Signal (bool/status) methods must state both outcomes in `semantics`, classified through `signal_forms`. | Depends on `_returns_signal` form lists (see #20). | (b) already data-driven; add the key to the required set. |

### 1.2 `task_rules.py`

| # | Location | Type | What it assumes | Fragility | Fix |
|---|---|---|---|---|---|
| 10 | `:19-20` `ARRAY_BODY_RE`, `STREAM_BODY_RE`; use `:283-310` | P | The paired **test intent** mandates "JSON array" or "ndjson / streamed documents", and the pinned parameter type (profile `request_*_types`) must agree. | Both sides are text matches. The whole rule is skipped when the profile declares neither type list (`:286`). | (a) typed `ast_hints.routes[].body: array|stream`. |
| 11 | `:27` `DML_CLAIM_RE` (`:504`) | P, V | A stage-2 intent containing `INSERT INTO`, `UPDATE x SET`, `DELETE FROM`, `SELECT … FROM` executes SQL. | SQL-text only; ORM-based persistence (`repository.save`, SQLAlchemy `session.add`, TypeORM `repo.save`) never triggers. For non-SQL-prose plans the substrate rule is dormant. | (a) typed `ast_hints.persists: true` / `store` field. |
| 12 | `:31-35` `REAL_SUBSTRATE_RE` + profile `substrate_pattern` (`:510`) | P, V | The paired tester intent must say "real database/DDL/embedded substitute" or name the profile's substitute (`h2|testcontainers`, `sqlite`, `better-sqlite|testcontainers`). | `REAL_SUBSTRATE_RE` itself contains `ddl|migration ddl|substitute` (SQL-migration vocabulary) in the engine file. | (a) `ast_hints.test_substrate: real|mock` (the README already schedules this as "STAGE-3"). |
| 13 | `:36` `INTEGRATION_MARK_RE` (`:533`) **and a duplicate inline copy** at `plan_laws/_closure_laws.py:89` | P | A stage-1 intent contains "end-to-end", "integration slice" or "request-path". | Two copies of one regex, no pin tying them (02a-type drift). | (c) merge to one constant; (a) typed `kind: integration`. |
| 14 | `:38` `INBOUND_RE` (`:377`, `:530-534`, `:564`) | P, V | An inbound unit is one whose intent contains `@PostMapping/@GetMapping/@PutMapping/@RequestMapping`, `/api/`, `routes … POST|GET`, `POST … body|endpoint|packet`, `inbound http|request`; or layer is literally `interface`, `api` or `entry`. | **Spring annotations are hard-coded in the "stack-neutral" law** (`:38`), and `("interface","api","entry")` at `:530` is a fixed layer vocabulary although layers are declared by the strategy (`strategy_layers`). A plan using layer `adapters`/`http` and no `/api/` string has no inbound units, so rules (p), (q), (s) silently never run. | (a) typed `ast_hints.routes` non-empty ⇒ inbound; (b) layer role flag in the strategy `layers` entry (`role: inbound`). |
| 15 | `:37` `APPEND_CHAIN_RE`, `:40` `DEDUP_RE`, `:73` `CORRECTION_RE`, `:74-89` `VALUE_AXIS_RE`; rules at `:565-640` | P | An "ingress chain" over an append-only revision chain must say idempotency/dedup, and a plan that speaks of corrections must state the value-axis decision in prose segments split on `[.;\n]`. | The largest prose-regex cluster (`VALUE_AXIS_RE` has 6 alternations accreted from incidents). Every phrasing change is a new refusal or a new silent pass. Strategy prose is scanned as raw JSON text (`:566`, `:618`). | (a) typed strategy field `ingress: {delivery: at-least-once|at-most-once, dedup_key: …, correction_policy: …}`; delete (q)/(s) regexes. |
| 16 | `:90` `BOUNDARY_MARKER_RE` (`:426-436`) | P | A source is exempt from the "pinned stream" rule if its **own intent** says `out-of-process`/`external subscribers`/`downstream subscribers`, or a strategy text segment (split on `[;\n]|","`) names the unit's product next to those words. | A free-text exemption: wording is the contract. | (a) typed `ast_hints.boundary: external`. |
| 17 | `:95` `GENERIC_SELF_REGISTRATION_RE`; `:437-440` `self_reg` | P, V | Fallback for stacks without `self_registration_pattern`: `self-registers`/`registers itself`. | Dormant-by-wording for stacks with no stereotype concept. | (b) keep; require key. |
| 18 | `:356-361` `no_marker_re` | P, **V** | An intent forbidding the handler marker says `no stereotype`, `scanning-registration`, `registration annotation`, `never annotated`, `registered only by the wiring`. | Spring vocabulary (`stereotype`, `annotation`) inline in `task_rules.py`; the K4 sweep does not catch it. Only evaluated for stacks that declare `handler` (see §2). | (b) move to `handler.forbid_marker_pattern`. |
| 19 | `:314-330` `STATIC_CALL_RE` (`task_identity.py:35`) | P, N | `Receiver.member(` with CamelCase receiver is a static call whose owner is found by `exported_product`. | Java/TS naming; `module.function(` in Python or `Type::method` in Rust never matches. | (a) `ast_hints.calls: [{unit, member, form}]`. |
| 20 | `task_identity.py:55-57` `PUBLISHER_FORMS`, `SIGNAL_FORMS` | V | Legacy fallback lists used when a profile declares nothing. | Declared as expiring ("stage 3"); contain Java/TS/C# spellings (`flux<`, `task<bool>`). A stack with no profile gets the Java-flavoured legacy set instead of silence, inconsistent with every other law. | (b) delete the fallback once profiles carry the keys. |
| 21 | `task_identity.py:33` `UNCONSTRUCTIBLE_RE` (`tasks.py:169`) | P, V | `private constructor`, `utility class`, `non-instantiable` in an intent. | Java idiom. | (b) or (a) `ast_hints.instantiable: false`. |
| 22 | `task_identity.py:297-330` `is_database_task` | N, V | A stage-0 task is database-family when a path segment is exactly `migration`/`migrations`, or its filename matches the profile `script_name_pattern`, or it is a bootstrap hanging off the scaffold/manifest. | The segment words are English/Flyway; a stack that names the folder `alembic/versions` or `schema/` is only recognised through the filename pattern. `V\d+__` (java) / hex-prefix (python) / 13-digit timestamp (ts) must match the skill's naming exactly. | (b) profile key `migration_dir_segments`; add to required keys. |
| 23 | `:206-231`, `:263` and `_unit_family` (`plan_wiring.py:432`), `by_num` (`:497-502`) | N | A T1 test and T2 unit are "a pair" because their ids share the numeric suffix after the last `-` (`T1-049`/`T2-049`). | Id arithmetic is a hidden contract; `claim_draft` renumbering (`task_queue.py`) must preserve it, and the planner is told so only in prose. The security cross-owner law (§1.3) uses the same pairing. | (a) typed `pairs: "T1-049"` on the stage-2 record; derive the id convention from it. |
| 24 | `:292` / `:645` / `:566` `_strategy_text` + `re.split(r"[.;\n]")` | P | The strategy is judged by regexes over its **serialised JSON text**. | Key names, quotes and brackets participate in the sentence match; any pretty-printer change (`indent`) changes segments. | (a) read typed fields; never regex the dump. |
| 25 | `:673-696` observability pairing | N | `observability.step_logs`, `metrics` (list), `uncounted_steps` and `uncounted_failures` exist with exactly those names; the whole check is skipped unless `steps and metrics` are both non-empty lists (`:674-677`). | A strategy that spells `metrics` as an object, or names it `meters`, skips layers 1 and 2 (the floor check elsewhere demands the surface unconditionally, `_claims.py:56`, but only for what it recognises). | (a) strategy schema + validator that refuses unknown spellings (see §2). |

### 1.3 `plan_laws/`

| # | Location | Type | What it assumes | Fragility | Fix |
|---|---|---|---|---|---|
| 26 | `_claims.py:16` `PROSE_METER_RE`, used `:267` | P | An intent says `counts|increments <dotted.name>`; the dotted name must equal a registered meter. | Taught by no file in `task-decomposition-dag/` (0 of 3, checked) and appears only in the three tech-stack skills; 6 refusals in the R10-R13 evidence (`chat.history.dropped/rejected`). | (a) forbid meter names in prose; the typed `ast_hints.meters` is already the home. |
| 27 | `_vocab.py:20` `SECURITY_REF_RE` `\b(?:TB|P|DC|AZ|SI|SD|R|AS)-\d{2}\b`, uses `_security_laws.py:277` | P, N | Security spec row ids are exactly two-digit with those prefixes. | A spec with `AZ-100` or a new prefix is not recognised (the regex and `security-spec.schema.json` id pattern must agree; no pin). | (b) derive from the schema id pattern. |
| 28 | `_vocab.py:25` `SECURITY_TRACE_FIELDS = ("intent",)` and `_security_laws.py:69` | P | Security traceability is a mention of `spec_ref` + capability token inside the unit's **intent text**. | Prose again, and capped by the 180-word intent ceiling (`tasks.py:123`): the demand to cite refs in prose competes with the demand for brevity. | (a) typed `ast_hints.security: [{ref, capability}]`. |
| 29 | `_vocab.py:27` `CROSS_OWNER_RE`, `_security_laws.py:198` | P | The paired stage-1 intent contains `cross-owner|other tenant|another tenant|foreign owner|someone else` **and** the row id. | The 8 `AZ-0x … CROSS-OWNER case` refusals in the R10-R13 logs. The spec already carries a typed `test_duty`. | (a) `ast_hints.test_rows: [{ref, case: "cross-owner"}]` on the tester unit; gate compares typed ids. |
| 30 | `_closure_laws.py:89-90` `marker`, `choice` | P | Perf/AI budget closure requires the integration test to say `unique|baseline|delta|cleanup|isolat|its own (device|id|key)`. | Inline, unnamed, un-pinned vocabulary. | (a)/(c) |
| 31 | `_structural.py:70-90` `_writable_channel_errors` | V, N | A stage-1/2 `path` must end in `test_gate.SOURCE_SUFFIXES` (`test_gate/_vocab.py:94`) **or** `.yml/.yaml/.properties` (`_structural.py:~83`). **[verified]** with the real function: `app/.env`, `alembic.ini`, `pyproject.toml`, `ormconfig.json`, `config.json` and `Dockerfile` are all REFUSED, `application.yml` and `application.properties` pass. | Contradicts the profiles: `python-fastapi` declares `.env`, `typescript-nestjs` declares `config.json`/`config.yaml`/`.env` as `config_file_tails`, and rule (a)/(config-duty) demands a unit targeting a config tail. The two laws can be unsatisfiable together for those stacks. The refusal text also teaches a Java answer ("a Java type whose five members…"). | (b) `writable_suffixes` per profile plus the config tails; test: every declared tail is accepted. |
| 32 | `_structural.py:92-125` `_reserved_segment_errors` | V | Segments of `ast_hints.package`, dotted `export`, and path directories are checked against the profile's `reserved_name_segments`; the repair hint says "a driver layer is 'api' or 'adapters', never 'interface'". | Silent for any stack without the key (Kotlin, Go, Rust: no profile at all). `export` is only split when it contains `.`. | (b) required key; hint from profile. |
| 33 | `_structural.py:30-68` `_manifest_order_errors` | N | Stage-0 families are recognised by export markers `project_scaffold` / `build-manifest` (`settings.py:98-99`). | Safe (export-keyed), but the marker strings are repeated in watchers and `assembly.ensure_tasks`. | Keep; (c) single constant. |

### 1.4 `plan_wiring.py`, `tasks.py`, `plan_board.py`, `plan_drafts.py`

| # | Location | Type | Assumption | Fix |
|---|---|---|---|---|
| 34 | `plan_wiring.py:112-129` `ROUTE_PROSE_RE`, `_route_prose` | P | A route is a leading-slash literal of ≥ 2 segments; "file-ish" last segments (`\.\w{1,5}$`) are excluded (`:363`). | (a) `ast_hints.routes` is already typed; drop prose detection. |
| 35 | `plan_wiring.py:117-120` `_config_canon` | V | Config keys are compared after camelCase → kebab-case (Spring relaxed binding). | (b) profile `config_key_normalization`; today applies to every stack. |
| 36 | `tasks.py:78-82` layer check | V | Layer must be a `strategy.layers` entry or `root/features`; legacy `settings.LAYERS` default when none declared. | OK; document. |
| 37 | `tasks.py:123` `INTENT_WORD_CEILING = 180` (`task_signals.py:~29`) | N | Word-count ceiling counts the very prose the gates require (see #28, #5). | (a) typed fields reduce the pressure. |
| 38 | `plan_drafts.py:108` `LAW_VERSION = "2026-11-26.1"` | N | Hand-set law fingerprint; unchanged since 2026-12-02 across ≥ 6 verdict-changing commits (02b H1). | Hash the law modules. |
| 39 | `task_queue.py:236`, `:242`, `:292`, `:314` | P | Refusals are routed by parsing the **refusal text**: `^([^\n:]{1,110}):`, `\bT\d-\d{3}\b`. | A rule whose message does not start `ERR [id]` or mentions two ids is routed wrongly (the `24ba2c0` park incident was the same family). | (a) rules return `(pointer, message)` tuples, not strings. |

### 1.5 `assembly.py`

| # | Location | Type | Assumption | Fix |
|---|---|---|---|---|
| 40 | `assembly.py:43-143` `STACKS` rows (3) | V | Per-stack data (entry markers, schema markers, slice markers, base-config globs). Good as data, but it is a **fourth stack registry** next to `stacks.ROWS`, `stack-profile.json` and the assembly SKILLs. | (b) fold into the profile. |
| 41 | `assembly.py:362-440` `_detect_java/_detect_nestjs/_detect_fastapi` (`DETECTORS`) | V, N | The stack is discovered **on the filesystem** by class names and files: `@SpringBootTest` in `src/test/java/**/*Test*.java` plus `@SpringBootApplication` plus `src/main/java`; for Nest `NestFactory.create`, for FastAPI `FastAPI(`. | A Java plan on Quarkus/Micronaut passes planning with the Java **profile** (language `java`) and finds no assembly probe, so `detect` returns `None` and no assembly contract is evaluated (`detect`, `:441-469`). The plan-time stack identity (language) and the drain-time identity (framework by probe) are different keys with no join. | (b) one `framework` key in the profile that selects the assembly row. |
| 42 | `assembly.py:~190-230` `_migration_alignment_problems`, `_configured_location_tokens` | V | Configured migration locations are read via `locations_keys` (`spring.flyway.locations`…) in `application*.yml/properties`. | Only rows with keys do it; TS row has `locations_keys: ()`. |
| 43 | `assembly.py:~482-575` `_base_config_problems`, `_config_format_problems` | V | Embedded-substitute URL schemes `h2:mem`, `hsqldb:mem`, `derby:mem` in the base config; YAML root keys must be namespaces. | Java only (see §2.3). |

## 2. Silent dormancy risks

A "silent skip" below means the gate returns `[]`/`False`/`None`, or `continue`s, and emits nothing to the operator. Planning then passes, and the failure surfaces later in `tdd_engine/`, `test_gate/` or `assembly.py` (or never).

### 2.1 Language token to profile (verified by running `stack_terms` + `for_language`)

`strategy_language` takes the **first whitespace token** of `tech_stack.language` (`task_rules.py:138-147`), lower-cased, and `stack_profile.for_language` demands an exact match against a declared language (`stack_profile.py:65-77`). **[verified]**

| `tech_stack.language` as written | token | profile found? |
|---|---|---|
| `Java 21`, `TypeScript 5`, `Python 3.12` | `java`, `typescript`, `python` | yes |
| `java21`, `python3`, `Java/Kotlin`, `Kotlin`, `Node.js 22`, `NodeJS`, `Go 1.22`, `C#` | `java21`, `python3`, `java/kotlin`, `kotlin`, `node.js`, `nodejs`, `go`, `c#` | **no: every profile-driven law is silent** |

`node` is declared in the TS profile but `Node.js` normalises to `node.js`. A strategy wording change by the strategy architect (or an edit to the strategy skill's example) therefore turns off 14 profile-keyed rules without any refusal. Rules that go silent: (r) packaged schema (`task_rules.py:587`), (x) substrate (`:510`), (c) request encoding (`:286`), handler marker (`:371`), reserved segments (`_structural.py:99`), `is_database_task` script-name trigger (`task_identity.py:318-322`), config trigger (`:232`), self-registration (`:437`), publisher/signal classification (falls back to the Java-flavoured legacy sets).
**Fix:** (b) normalise through an alias table in the profile (`language_aliases`), and refuse a strategy whose language resolves to no profile unless it declares `profile: none` explicitly; add to `profiles_problems()` a check that every alias resolves.

### 2.2 Profile keys: present, absent and what happens

Computed from the three installed `stack-profile.json` files:

| Key | java-springboot3 | python-fastapi | typescript-nestjs | Consumer and behaviour when absent |
|---|---|---|---|---|
| `handler` (`surface_pattern`, `marker_hint`) | yes | **absent** | yes | `task_rules.py:371` `continue`: the "handler forbids its own marker" refusal never fires for Python. |
| `packaged_schema.cwd_relative_location_pattern`, `packaged_location_prefix`, `packaged_location_hint` | yes | **absent** | **absent** | `task_rules.py:587` requires `_script_re and _runner_re and _cwdrel_re and _packaged`: **all four**, so rule (r) is entirely off for Python and Node even though they declare the other two keys. |
| `request_stream_types` / `request_array_types` | yes | yes | yes | If both empty the rule is skipped (`:286`). |
| `substrate_pattern` | yes | yes | yes | Falls back to the engine `REAL_SUBSTRATE_RE`. |
| `reserved_name_segments` | yes | yes | yes | Absent ⇒ rule skipped (`_structural.py:99`). Any stack without a profile: skipped. |
| `signal_forms`, `publisher_forms` | yes | python `["bool"]`; no `Optional[bool]`/`Awaitable[bool]` | yes | Absent ⇒ **legacy Java-flavoured fallback** (not silence). |
| `self_registration_pattern` | yes | yes | yes | Absent ⇒ `GENERIC_SELF_REGISTRATION_RE`. |
| `config_trigger_pattern`, `config_file_tails` | yes | yes | yes | Tails are required; trigger absent ⇒ rule uses only the generic phrase. |

`profiles_problems()` (`stack_profile.py:136`) checks only `languages` and `config_file_tails` (`REQUIRED_KEYS`, line 133). No key above is validated for presence, type or compilable regex. An invalid regex in a profile is not checked either: `stack_profile.pattern` is built lazily (`:93`) with a cache, so a bad pattern is discovered at the first plan that reads it.

### 2.3 Assembly rows (computed matrix, `assembly.STACKS`)

| Row key | java-springboot | typescript-nestjs | python-fastapi | Gate that goes dormant when absent |
|---|---|---|---|---|
| `package_regex`, `coverage_markers` | yes | - | - | `_coverage_problems` returns `[]` (`assembly.py`, "stacks without package grammar skip it"): the vacuous-boot (F3) check is Java-only. |
| `test_globs`, `slice_markers`, `slice_exempt_regex` | yes | - | - | slice-test ancestor-package rule never evaluated. |
| `base_config_globs`, `substitute_value_markers` | yes | - | - | `_base_config_problems` returns `[]`: an embedded substitute left in the base config document of a Nest/FastAPI service is invisible. |
| `config_doc_globs` | yes | - | - | `_config_format_problems` (plan rule (v) machine half) is Java-only. |
| `entry_launch` | yes | `""` | `""` | "can start the application" check skipped. |
| `locations_keys` | yes | `()` | yes | Migration-location alignment skipped for Nest. |
| `entry_excludes` | yes | yes | `()` | A Python test file with `FastAPI(` counts as a composition root. |

Plan-time rules (r), (v) and (x) say they protect every stack; the drain-time half exists for one. For Python/TS a plan can pass emit and drain, and `assembly` returns green only because its checks do not exist.

Also dormant at drain time: `stacks.ROWS` has `scoped: None` for `java-gradle`, `flutter`, `angular`, `rust` and `closure: None` for all but java/ts/python (`stacks.py`, printed); `go` has no closure row. A plan on those stacks has no scoped test gate or import-closure audit.

### 2.4 Strategy/spec key names the gates read by exact spelling

| Reader | Key | Behaviour on a renamed/missing key |
|---|---|---|
| `task_rules.stack_table` (`:101`) | `tech_stack` / `tech stack` / `stack` | `{}` ⇒ language `""` ⇒ every language-keyed rule skips (documented as "legacy-safe"). |
| `strategy_layers` (`:150`) | `layers` | Empty ⇒ `settings.LAYERS` default; the gate stops refusing unknown layer names. |
| `task_rules.py:673-677` | `observability.step_logs`, `metrics`, `uncounted_steps`, `uncounted_failures` | Layers 1 and 2 of the meter pairing skipped unless both are non-empty lists; `metrics` as dict skips. |
| `_claims.py:56` | `observability` | Floor demands the surface unconditionally; unknown spellings are ignored. |
| `_plan_input_paths` (`plan_drafts.py:112-120`) | `security-spec-`, `performance-spec-`, `ai-spec-` | A new spec prefix is not hashed into draft freshness. |
| `ddd._security_capability_tokens` / `_performance_capability_tokens` (`ddd/_security.py:283`, `ddd/_specs.py:40`) | prose anchors | Return `frozenset()` on mismatch (02a rows 7-8): the closed-set check passes everything. |

### 2.5 Gate-vs-skill contradictions that surface only at drain time

1. **Writable-channel vs profile config tails** (#31, verified): declared config tails `.env`, `config.json`, `config.yaml` (`typescript-nestjs`), `.env` (`python-fastapi`) are refused by `_writable_channel_errors`. The plan can only comply by planning those units as `.ts/.py` files, which the tails never match, so the config-duty rule then reports "no unit targets the runtime configuration document".
2. **Inbound detection vs declared layers** (#14): a plan with layers `[http, usecase, store]` and no `/api/` in intents has zero "inbound" units, so end-to-end slice (p) and dedup (q) never trigger; the first signal is a drain-time boot failure.
3. **Config key normalisation** (#35): `_config_canon` treats `secretHash` and `secret-hash` as one key for every stack; for Python settings classes (`secret_hash`) the equality is false, so a plan that cites the snake-case literal fails the coverage join, and one that cites kebab-case compiles to a field name the coder cannot use.
4. **Plan-time language vs drain-time framework** (#41): profile by `language`, assembly by filesystem probe; a Java service on another framework has Spring-specific plan laws and no assembly contract.
5. **Skill reachability**: the planner receives `QUICKREF.md` in its context file (`prompts.py:105-130`) and must open `SKILL.md` itself (profile lines 56-57). Vocabulary needed by gates that appears only in SKILL.md/DECISIONS.md (checked): `uncounted_steps`/`uncounted_failures` (SKILL.md only), the real-substrate wording (SKILL.md only), the "propagat… via" promise (DECISIONS.md only), `counts <dotted>` (no dag file). Principle 5's fourth condition ("a gate may only refuse on a rule the agent was given") holds only if the session spends a call to open SKILL.md.

## 3. Hardening recommendations (ranked)

| Rank | Change | Rules | Kind |
|---|---|---|---|
| 1 | **Typed ids instead of prose joins.** Add to the task schema (`settings.AST_HINT_KEYS`, `artifact_schemas.py`): `ast_hints.files` (#1), `ast_hints.security` and `ast_hints.test_rows` (#28-29), `ast_hints.persists`/`test_substrate` (#11-12), `ast_hints.boundary` (#16), `ast_hints.installs` (#5), `ast_hints.calls` (#19), `pairs` (#23); and strategy fields `ingress{delivery,dedup_key,correction_policy}` (#15) and `observability.correlation.mechanism` (#5). Gates compare ids; regexes are deleted (or kept as `legacy`, silent, behind a per-board flag). | #1, 3, 5, 11-12, 15-16, 19, 23, 26, 28-29 | (a) |
| 2 | **Close dormancy by data.** Extend `profiles_problems()` to a full schema: required keys (all 15), regex compilability, `handler` or an explicit `handler: null` (declared absence), `packaged_schema` all-or-none, `writable_suffixes`, `migration_dir_segments`, `language_aliases`, `constructor_signature_pattern`. Add a pin that for each installed profile every key the engine reads is either present or declared absent. | #4, 8, 17-18, 20-22, 31-32, 35; §2.1-2.2 | (b) |
| 3 | **Language resolution.** `language_aliases` in profiles + a strategy-time refusal when the language does not resolve (unless `profile: none`). | §2.1 | (b) |
| 4 | **Writable-channel law derived from the profile**: allowed suffixes = `SOURCE_SUFFIXES` ∪ profile `config_file_tails` suffixes; hint text from the profile. Pin: each declared tail passes. | #31, §2.5.1 | (b) |
| 5 | **Assembly rows into the profile.** Move `assembly.STACKS` fields into `stack-profile.json` (`assembly.{entry,schema,slice,config_doc,...}`); make the missing groups explicit declarations (`assembly.slice: null`) and report "check not applicable for <stack>" in the gate output instead of `[]`. Replace the filesystem probe selection by the profile's `framework`. | #40-43, §2.3, §2.5.4 | (b) |
| 6 | **Merge duplicates**: `INTEGRATION_MARK_RE` (task_rules vs `_closure_laws.py:89`), `PUBLISHER_FORMS`/`SIGNAL_FORMS` legacy vs profile, `SCAFFOLD_EXPORT` literals, the Spring annotations in `INBOUND_RE` and `no_marker_re`, and the three stack registries. | #13, 14, 18, 20, 33 | (c) |
| 7 | **Structured refusals.** Rules return `(pointer, message)`; `route_refusals` stops parsing text (`task_queue.py:236-314`). | #39 | (a) |
| 8 | **Law fingerprint.** Replace the hand-set `LAW_VERSION` (`plan_drafts.py:108`) with a hash of the law modules (02b step 1). | #38 | (c) |
| 9 | **Prose-vs-skill pin**: for each remaining regex, a gauntlet case that feeds the sentence the skill teaches (extracted from SKILL.md/QUICKREF) and requires acceptance, so a skill rewording fails the suite instead of the board. | all P rows | pin |

Suggested order: 2 and 3 first (cheap, removes silent classes), then 4 (verified contradiction), then 1 in the order of live refusal counts (AZ cross-owner 8, meter promises 6, cycle/pin edges 4, V4 owner 2), then 5-9.

## 4. Limits

- I verified by execution: the writable-channel behaviour (#31), language-token resolution (§2.1), assembly row coverage (§2.3) and which skill files carry each gate's vocabulary (§2.5.5). The remaining dormancy items are by code reading.
- The catalog lists every regex/vocabulary I found in the named modules; it does not include `ddd/` (covered in 02a) or `test_gate/`/`tdd_engine/` internals beyond the points where they consume planning outputs.
- The suggested typed fields are proposals; each needs a schema change in `settings.AST_HINT_KEYS` and in the four architect carriers (02a rows 10-12 describe the fan-out).
