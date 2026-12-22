# PROCESS REPORT — 2026-12-21 (verifying the planner, then the deep root: the process had no authoritative identifier space)

> Task from the operator: the planner task-generation had been fixed since
> `PROCESS-REPORT-2026-12-17`; relaunch the watchers and **check that agent-planner and
> the witness create the tasks**, using the `.github` agents and seed `003_description.md`.
> Constraints held all day: the process stays **generic and agnostic**, **no hardcoded or
> stack-specific solution**, **no date/seed/incident identifier in code** (those live here).
> When a problem appeared: **stop, find the root, fix it generically, relaunch.**

Everything below is re-adjudicated with the engine's own judges, not hand opinions.

---

## 0. Where the day landed (state at writing)

| thing | state |
|---|---|
| watchers / copilot sessions | **0 / 0** (operator stopped the run to protect tokens) |
| last fresh run — plan tier | discovery, mapping, strategy, security, performance, ai **all DONE**; security **did not park** (open questions resolved); container **DONE** |
| container deliverable | `pom.xml` = Boot **3.5.16**, **spring-ai-bom 1.1.8** (`dependencyManagement` import), **spring-boot-starter-oauth2-resource-server** — **stable releases only, no milestone/RC/beta** |
| planner wave | drafting clean (small root draft), **stopped by the operator on a token/performance concern before the batch emit** — NOT a correctness failure |
| board | empty of queue at stop (batch not reached); no parks; the earlier **emitted-board proof** (157 records) is in §1 |
| gauntlet | **ALL GREEN — 454/454 checks, 177 tests, 0 failed** (deep + shuffle) |
| git | ~76 files changed vs HEAD, **+2406 / −894** (net +1512 incl. pins; the engine law files are largely net-neutral because the day was **subtraction**). **Uncommitted** — needs review + commit. |

---

## 1. The planner DID create the tasks, and the witness accepted them

On a clean board the planner emitted a full batch and the witness (emit/batch laws) accepted it:
**52×T1 + 52×T2 + 52×T3 + 1×T4**, and re-adjudicating the **whole** emitted set (163 records incl.
stage-0) through every engine judge:

```
tasks.validate(planning=True)      0 / 163   _product_identity_errors   0
_plan_laws: config/steplog/security/shared-literal/manifest  0 each
layout (namespace == path)         0         dependsOn dangling         0
```

The earlier **park** was traced, not guessed: the product-identity join was wired at the
**single-file claim tier**, so one context minting several shared names (parallel drafting) got a
many-file join with a one-file, budget-bounded repair → exhaust → park. **Fix:** the join moved to
the **batch/emit authority** (`task_queue.emit_tasks`), where `route_refusals` opens **both**
colliding drafts. Pinned: the emitted queue has **0 cross-family name collisions**, and the
mutation (stub the rung) proves a colliding batch is refused at the authority.

---

## 2. A guard was killing compliant sessions (drain), fixed generically

`error/` held 40 quarantines: 37 were a **cascade** (dependents of dead units report "dependsOn not
resolvable"); 3 were primary. The one **engine defect**: `session_policy._segments` split shell
commands on `|`/`&&`/`;` **inside quotes**, so a legal read-only `grep -E 'junit|assertj' pom.xml`
was torn into `["grep -E 'junit", "assertj' pom.xml"]` → the bogus segment matched no allowlist →
the tester session was killed → cascade. **Fix:** the splitter is **quote-aware** (split only on
top-level metacharacters); the teeth stand (`grep x && ./mvnw test` still dies at the build
segment). Pinned two-sided (`L8b`). Verified live post-relaunch: **zero `assertj`-class kills.**

The other two primaries were **not** engine defects and were **not** patched with code:
- tester "finished but file not created" → a thin `ast_hints` (no SUT type); the tester **correctly
  refused to invent** a type it was not shown. Fix is `--retask`/re-earn, not an engine change.
- the single **configuration-document unit** (`application.yml`, export `application`) → AST
  extraction has no class to read; the 2026-12-17 report already logged this as an operator/schema
  decision, not a plan defect.

---

## 3. The genuine, repeated root: no authoritative identifier space (the day's main finding)

The operator's push-back was correct: *"the process cannot be made robust by adding rules."*
Re-read against the code, **every** fix since 2026-12-17 is one *join-law* for a pair of artifacts
that state a fact the pipeline resolves from another artifact — `A1` identity, `A2` namespace↔path,
`A3` prose-key↔table, `B1` anchor↔export, `B3` install↔statement, `B4` duty↔owner, `B8` floor↔gate —
and the gauntlet grew 166→454 as the pile accumulated. That growth **is the fragility**.

The concrete trigger today: a consumer pinned a cross-boundary type as `{type: "TurnCompleted",
context: "…"}` and the producer exported the bundle `TurnEvents` (empty table). The context map
**already** names the provider→product contract in its `context_map` relationships, but the planner
brief rendered only the **narrative** `cross_boundary_flows` and **hid** that contract, so both sides
**re-guessed** a name the engine already had — and a pile of candidate/refusal/repair machinery
existed to recover the guess.

### Option A — consolidate onto the authoritative fact, judged by NET rule deletion
Implemented, **not** a new law:
1. **The map POSTS the boundary products as data.** The mapping role writes `products` (the
   published-language identifiers) per relationship; the context-map **writer** accepts and validates
   it as an **optional** structured list (older prose-only maps still validate). The engine derives
   one canonical vocabulary off that single posted fact (`ddd.boundary_products`).
2. **The producer PUBLISH obligation lives at its own lint tier.** A context that fails to export a
   product its own map edges name is refused **in its own draft file** (cheap, single-file), instead
   of surfacing as a cross-context anchor refusal the batch must reconcile at cost.
3. **One identifier projection** (`canonical_product`) so the business term (`Chat Session`) and the
   type (`ChatSession`) are the **same join key** — this closes the category error that produced the
   recurring 26→18→10→park churn.
4. **Deleted** the machinery that only existed to recover a guess: the `_contract` dump +
   "candidates with their contracts" + the guessed-name hedge in `resolve_sibling_anchors`.

Acceptance = a rule family collapses, not grows. Pinned; suite green.

### The config-key gate was manufacturing an unanswerable line (fixed by tightening, not adding)
`_config_claim_errors` matched the **Java package** `reactor.core.publisher` (from prose "imports
reactor.core.publisher and java only") as an untabled runtime key. No session can table a package →
unanswerable → burns repair rounds → parks. **Fix (generic):** a bare dotted run is a key only if it
is **hyphen-delimited** (relaxed property) **or** rooted in a **configuration namespace** = the
tech-stack profile's `config_roots` (**profile data, not a law literal**) ∪ the leading segment of
the project's own tabled keys. A library root (`reactor`, `io`, `com`, `java`) is a namespace, never
a key. K4 stack-word sweep passes; verified: packages silent, a real untabled key still caught.

### Stigmergy hygiene (agreed + enforced)
Confirmed the control loop has **no orchestrator** (`witness/orchestration/` deleted; only
`DRAIN_MODES=("watchers",)`). Replaced misleading "orchestrator" **comments/strings** (the OTel
tracer scope, operator help, ~20 docstrings) with accurate terms. Kept the **deletion-proofs**
(`test_dw6_the_orchestrator_is_gone`, the non-existence assertion, migration docs). **Removed
14 provably-dead functions** (each referenced only at its own `def`), incl. a whole unreachable
OTel setup in `telemetry.py` (never wired — `init_telemetry` had no caller anywhere in git). Compile
+ gauntlet green.

---

## 4. Honest correction of my own method today
My first read of several stalls was wrong: I said "model authoring," then "the description," then
"the context map," then "a skill." Each time I stopped at a symptom. The discipline that worked —
and that the codebase's own doctrine demands — is to **re-adjudicate with the actual judge**
(`_property_path`, `_digest_build_coordinates`, `boundary_products`, the live manifest) **before**
naming a root. I under-inspected at least twice before doing that.

The operator was also right that **clarifying the seed is not always the answer**: seed `003` genuinely
underspecifies the credential *source* (fixed by a **business-level** sentence — "people sign in; how
is the system to decide" — no technique named), and the agents then **chose** the mechanism (the
OAuth2-JWT resource-server chain). That one was an input gap. The auth, retention, **anchor-name**,
**package-as-key**, and **planner-performance** stalls were **not** — they were in the engine/skills.

---

## 5. Files changed today (names only — rule statements live in the code)

**engine law / wiring (substance):**
- `witness/task_creation/task_queue.py` — product-identity join moved **claim → emit authority**;
  publish-obligation helper at the **lint** tier.
- `witness/task_creation/plan_wiring.py` — `resolve_sibling_anchors` binds via
  `canonical_product`; **deleted** `_contract` + candidate-contract dump.
- `witness/task_creation/plan_laws/_claims.py` — config-key candidate requires a **configuration
  root** (profile `config_roots` ∪ tabled-key roots) so packages are never flagged.
- `witness/ddd/_planning.py` — `boundary_products` / `canonical_product` / `relationship_products`
  / `published_products_for_stem` (authoritative projection; prose fallback for older maps).
- `witness/ddd/_security.py` — carrier read through **one** resolver (`correlation_declaration`).
- `witness/task_contract/task_rules.py` — install-duty join reads the same canonical carrier.
- `witness/session_policy.py` — **quote-aware** command segmentation.
- `witness/prompts.py` — `_flows_text` renders the **authoritative provider→product contract**;
  engine conventions (`WORKED_EXAMPLE_HEADING`, `STACK_SKILL_SECTION_PREFIX`) **centralized**.
- `witness/stack_profile.py` — `config_roots` registered in `READ_KEYS`.
- `witness/telemetry.py` — no-op tracing shim (unreachable OTel setup removed).

**skills / carriers (data, not law):** mapping `SKILL.md` (post `products`); context-map writer
(`products` optional + validated); `security-strategy`/`strategy` carriers (decide-vs-defer mandate);
`mcp-server-springboot` (`--bom` **stable-only**, oauth2 4→3 coordinate, augmentation route).

**subtraction:** `spec_contracts.py`, `artifact_schemas.py`, `verification.py`, `agent_profiles.py`,
`dispatchers.py`, `closure.py`, `drain_report.py`, `test_gate/_index.py`, `session_policy.py` —
14 dead defs removed.

**gauntlet:** `test_pi_identity.py`, `test_pg_pl_flow.py`, `test_pg_dg_digest.py`,
`test_pg_y_refusals.py`, `test_ta_charge_runner.py`, `test_pg_k_profile.py`, `sec_p.py` — pins for
batch-authority identity, boundary contract, canonical bind, publish obligation, config-key root,
`L8b` segmentation, `--bom`/oauth2/parse. Two fixtures corrected to the twin-number invariant.

**seed:** `seed/003_description.md` — one business-level "People Sign In Before They Chat" rule
(no technique named).

---

## 6. What to do tomorrow (ordered; the performance root is the priority)

### 6.1 Fix the planner PERFORMANCE bottleneck (root-caused today, NOT yet fixed) — the top item
Measured on the live run: each context session re-sends a **~70–87 KB** always-read input **on every
turn**, dominated by **DIGEST SLICE ~35 KB** + bundled **STACK SKILL ~22 KB** (the `Worked draft
example` is embedded in the stack file **and** injected again as `{worked_example}` → rides every
turn **twice**) + **QUICKREF ~11 KB**; one session ran **25 calls > 22 budget** ("each extra call
re-sends the whole transcript"). Fixes are judged by **deleting work, not adding rules**:
1. **Lint must not refuse what emit injects.** The build-manifest `dependsOn` is wired automatically
   by `_wire_manifest_edges` at emit — yet lint refused it → a full rewrite of a 20–43 KB draft.
   Drop that refusal from lint (it stays enforced at the batch); same for hydration-normalized claim
   nesting. This is the biggest latency win.
2. **Stop re-sending identical bytes every turn.** The `context_map` provider→product section renders
   tiny (`167 B`) yet the flows it depends on are the ~35 KB slice — trim the always-read **digest
   slice** to the identifiers a single-file draft needs (leave the full digest as the *repair*
   input), and **stop double-embedding** `Worked draft example` (already centralized — actually skip
   it in the bundled stack file).
3. Re-measure: calls/session and context-file bytes must go **down**; add a bench pin.

### 6.2 Then prove it end to end
Wipe (`blackboard/` + `projects/*` via the root-docker removal + `/tmp/tasks`), relaunch all 16
(`github`, `claude-haiku-5.5`, seed 003), and watch: **specs complete without parks → container
delivers a stable Boot-3+Spring-AI pom → planner batch emits with anchors binding by construction →
TDD drain (no assertj kill, no package-as-key line) → `complete/` grows**. Inspect every task on the
emitted queue; only stop+root-fix on a real defect.

### 6.3 Retire what the boundary contract now subsumes (continue the subtraction)
With `products` authoritative, audit which downstream heuristics became unreachable and **delete**
them (e.g. parts of the anchor candidate/repair routing, the A1 identity-at-claim double count). The
acceptance test for **any** future change stays: *does it delete a rule/round-family or bind an
existing fact — never merely add a predicate.*

### 6.4 Housekeeping / known-open (do not silently "fix" with code)
- **Commit** the working tree after review (`git add -A && git commit`) — board + skills + engine.
- **Seed `003` still underspecifies** (legitimately, for the operator): data **retention/deletion**,
  **backup/restore**, **credential rotation cadence**. The security gate parks on these by design.
  Either add **business-level** sentences (like auth), or accept the park as the honest stop.
- `python-fastapi` / `typescript-nestjs`: `config_roots` is `declared_absent`. Both stacks DO encode
  a module path and have property conventions — worth declaring `source_roots`/`config_roots` once
  the profile owners decide the canonical form (do NOT invent a Python/JS default in the engine).
- **Do not re-derive the boot-class package** question: the strategy set `base_package =
  com.example.chat` and the container honored it — consistent, not a defect.
- Verify `tools/render_agents.py --check` / `tools/render_carriers.py --check` stay in sync after
  any carrier edit (mirror regenerated today).

### 6.5 Standing rule to keep from relapsing
Before naming a root, **run the engine's own judge** on the live artifact (`_property_path`,
`boundary_products`, `emit_tasks`, the emitted-queue collision check). If a gate refuses something a
session cannot lawfully fix, that is a **gate** bug (tighten or move it), not a **description**
problem and not a reason to add another law.
