# PROCESS REPORT — 2026-12-16 (seed 003, github backend)

Task: launch the full swarm on `seed/003_description.md` via the `github` backend,
inspect the process, stop at any problem, find the root, fix it generically, relaunch.
The swarm was launched, stopped twice, diagnosed, repaired, and is currently **stopped**
awaiting the operator's go for a relaunch.

> Superseded below by the SECOND RUN of the same day (16:24-18:30): relaunched,
> ran the whole plan tier to the batch emit and the TDD drain until a final
> operator stop. New sections P9-P14 follow the first-report content; the
> board-state and verification tables at the END of this file are authoritative.

---


Every fix below is engine-level and stack-neutral in shape: no seed names, no role
special cases, no dates or incident identifiers in code (this file is where they live).

---

## P1 — One seed fact, two resolvers (latent split-brain)

**Symptom (would have hit the plan tier):** `agent-strategy-architect.brief()` resolved
the project root via `resolve_seed(None)`, which ignored the board's recorded run seed
and fell back to `sorted(seed/*_description.md)[0]`. With three descriptions on disk and
discovery launched with `--seed …/003_description.md`, the strategy would have derived
the run's project root from seed **001** while every slice cited 003.

**Root:** the run seed is a board fact (`blackboard/seed.txt`, written by discovery,
read as the authority by the `_wrong_seed` gate), but the generic resolver never
consulted it.

**Fix (`witness/workspace.py`):** `resolve_seed(None)` now resolves
flag/env → recorded board seed fact → disk default, in that order. One fact, one
resolver; the WATCHERS.txt caveat that documented the old split was rewritten.

## P2 — Scaffold re-pin ignored companion BOM versions (stage 0 halt)

**Symptom:** `agent-container` refused T0-001: Initializr retired Boot 3, the REPIN CASE
applied, the parent moved to 3.5.16 — and the Spring AI BOM stayed on its Boot-4 line
(2.x). `test-compile` passes; the application dies at **runtime** on an API the pinned
framework lacks. The agent behaved correctly: it found the root, refused to hand-edit
the manifest, and stopped.

**Root:** `repin-parent.py` handles the framework's own cross-major catalog drift but
had no notion of a *companion* library whose release must track the framework major.

**Fix:**
- `repin-parent.py`: generalized the live Maven Central lookup (any coordinates) and
  added `--companion NAME=groupId:artifactId:major`, repeatable: the named version
  property is re-set to the newest release of that BOM on the given line, verified by
  the existing whole-pom gate and self-reverting. The script names **no library and no
  version** — coordinates and the compatible line are caller-supplied plan data.
- `mcp-server-springboot/SKILL.md` Step 4: documented the companion route and the
  Spring AI↔Boot line pairing (that pairing is stack data, and this skill is the
  Spring-Boot stack's own vocabulary layer).

**Proven live:** delivered pom after relaunch carried parent 3.5.16 + Spring AI 1.1.8;
T0-001…T0-005 all complete.

## P3 — Planner wave token storm: a fully-specified remedy billed as a plan defect

**Symptom (the user's stop):** ~13 billed planner repair sessions, nothing emitted.
All contexts drafted and passed the per-context claim gate (`claim: clean`), yet the
**batch emit** refused every bucket over one class: the y3 security law demands the
paired stage-1 test carry `ast_hints.test_rows [{ref: AZ-nn, case: cross-owner}]`, and
**0 of 234** drafted units had it. Each round fixed a few units, the next round exposed
the class the previous failures masked, rounds per bucket starved (cap 2), and the wave
consumed its total budget without the batch ever landing.

**Root:** the law's own refusal text contains the complete remedy (ref, case, paired
tester — all computed inside the law loop), yet that remedy was routed to repair
*sessions*. Judgment belongs to the law; copying a fully-specified table entry is
bookkeeping — exactly what `plan_wiring` exists to do "so no session pays tokens for it".

**Fix (single-source, the law stays the only judge):**
- `plan_laws/_security_laws.py`: the y3 loop additionally reports its seedable gaps
  through `security_cross_owner_seeds` — the same detection code, never a second rule.
  Gaps with no paired tester are real defects and still ERR to the repair rounds.
- `plan_wiring.bind_cross_owner_test_rows`: applies the remedy onto **both** stages of
  the unit number (the taught T1/T2 table identity survives), writes only dirty files,
  idempotent.
- `task_creation/plan_wave._batch`: the bind runs after sibling-anchor resolution and
  before `emit_draft_batch`, printing `[wire] … (engine binding - cross-owner test row)`.

**Proven:** two mutation-pinned gauntlet tests (`test_pg_ty_bind.py`: the seed list
equals the law's own refusal; bind → emit passes; idempotent) + live `[wire] T1-024 +=
test_row AZ-07` in the relaunched wave.

## P4 — The (q) ingress law judged at emit but never taught to phase 1

**Symptom:** after P3's fix the batch still refused one "domain" bucket line: the
strategy carried no `ingress` block while the plan had at-least-once inbound over an
append-only chain. The one lawful fix — adding a strategy schema key — is forbidden to
planning sessions, so the engine `heal`ed the session's strategy edit back and burned
the round on an unanswerable refusal, then (correctly) pointed the operator to
`--replan`.

**Root:** the strategy schema carries `ingress{delivery, dedup_key, correction_policy}`
as phase 1's own field, but the strategy profile enumerated every other key and never
this one. Phase 1 decided the dedup identity **in prose**; prose is invisible to the
typed-field law — and "the schema is yours" was stated for `tech_stack` but never bound
to `ingress`.

**Fix:** the strategy profile (`.opencode/agents/agent-strategy-architect.md`, mirror
regenerated via `tools/render_agents.py`) now teaches the obligation in the same
stack-neutral voice as the rest of the file: retryable inbound over an append-only /
revision store MUST type the posture (`delivery`, with `dedup_key` from the
description's own identity when at-least-once, `correction_policy` when corrections are
distinct); absence is lawful only when no surface fits the trigger; never invent.

**Proven live:** the relaunched strategy's attempt 1 was refused by the schema gate for
an empty `dedup_key`, attempt 2 emitted a lawful typed `ingress` — the posture now lands
where it is decided, before any planning session bills.

## P5 — "Two Spring Boot projects": run identity never bound to the tree (the mess)

**Evidence:** `projects/ai-chat-agent-service/projects/` holds
`conversational-agent` (this run, delivered by the container 13:32–13:34) and
`ai-chat-assistance` (mtime **Dec 10 16:26** — a previous seed-002 run; the ledger shows
zero container claims after 13:34, so no relaunch generated it). The tree's
`.swarm-run.json` stamp named only the *board path* — identical for both runs — so the
orphan was invisible to `foreign_trees()`.

**Root:** two distinct defects.
1. The project root name is derived from the description's **title**; different seeds can
   slug to the same root, so runs share a tree directory across seeds.
2. The documented law "a board never inherits another run's tree" was **not enforced**:
   nothing compared the tree to the adopting run's identity, and the strategy happily
   stamped a tree holding a previous run's domain projects as its own.

Secondary observation (not engine state): every *aborted* container generation leaves
its `mcp_workspace/projects/<name>-<stamp>` scratch tree behind (skill rule: the source
is removed only after a successful move), and a stopped-and-relaunched plan regenerates.
So repeated stop/relaunch cycles pile up scratch siblings — cosmetic, external to the
board, listed here because it feeds the "many projects" impression.

**Fix:**
- `workspace.stamp_project_tree`: the stamp now records **board + run seed** + moment.
- `workspace.root_adoption_conflict(root, slugs)`: adoption is refused when the stamp
  names a different seed, or the tree holds domain directories with no board slice (both
  checks from board facts alone — no names baked anywhere).
- `watchers/agent-strategy-architect.brief`: refuses adoption BEFORE pinning/stamping —
  the base loop refuses the role every tick with the verdict text ("waiting (nothing
  billed)") and parks it at the attempt ceiling; **zero sessions billed** at any point.
- `watchers/doctor.py`: a new read-only `== project trees` section prints the pinned
  root and the adoption verdict on every inspection (covers the state where the strategy
  is already DONE and would never re-check).

**Proven at the stop (before the orphan was removed):** doctor reported, verbatim:
"adoption: …the tree carries domain projects this board has no slice for
(ai-chat-assistance) - leftovers of an earlier run sharing the root name; retire them
(retire_tree -> projects/_retired/) or relaunch with a root this run owns". After the
tree's removal the same section reports "adoption: lawful (stamped for this run, no
orphans)" — the law closes the case rather than resting on the artifact being cleaned up.

## P6 — Why "nothing happened with the planner"

The planner wave is a **wave**, not a turn: it drafts every bounded context, claims
each draft, runs bounded repair rounds, and emits the queue in ONE batch at the very
end. Between the last draft and the emit the queue legitimately shows only T0 while
sessions burn — which looks exactly like inactivity. In both episodes here it was NOT
idle (draft files and billed sessions prove progress); it was storming (P3/P4) or
killed mid-wave (the 14:06 wave died at my stop). Operational note: watcher logs appear
empty until the process flushes (Python block-buffers redirected stdout) — the storm was
read from `/tmp/tasks` mtimes, the claim sidecars, and the copilot session store, not
from the log.

---

## P7 — First-error-only validators starve the bounded repair ladder

**Symptom (the recurring "cannot generate tasks"):** repair rounds kept "exposing" a
new defect class every round, and a record carrying several small defects could never
clear the ladder before the per-bucket cap (2) was spent on the first two problems.

**Root:** `task_contract/tasks.validate` and `task_contract/task_identity.
validate_ast_hints` returned only the **first** problem per record/table, while every
other judge in the batch aggregates (the module's own stated law: "stopping at the
first error makes the agent re-emit, re-fail, re-emit"). The drafting session's
`--lint` loop inherits the same one-problem-per-pass masking.

**Fix:** both validators now report EVERY problem of the record/table in ONE message,
with inputs-gated branches (a missing key keeps the dependent checks behind that one
gate, so a single root problem never doubles into several lines). Message texts are
byte-identical to the pinned ones; per-entry loops now name every bad entry at once.

**Proven:** mutation-pinned (`test_pl_validate_reports_every_problem_of_the_record_at_once`
fails the moment validate reverts to first-error) + live behavior (3 defects → one
message).

## P8 — The parallel-sibling anchor demanded a name nobody could know

**Symptom:** every wave, a consumer context invented a sibling product name (a
plausible type name the producer never used), the batch refused it, and each consumer
bucket billed a repair round to rename — with three bare candidate names and no
contracts shown, the repair could also silently pick the WRONG product (wrong
collaborator wiring, a green plan and a broken TDD stage).

**Root:** under parallel drafting the sibling's exported name exists in no transcript
and no shared fact (that is why anchors exist at all), yet the anchor law demanded
exactly that name. The one artifact that states the contract in the description's own
vocabulary — the context map's `cross_boundary_flows` ("X reads the *product* from Y")
— was absent from the session context file, and the refusal listed names without their
contracts.

**Fix (three generic layers, no names or cases baked in):**
- `ddd.context_map_flows` + a `CROSS-BOUNDARY FLOWS` section in the planner context
  file: the naming source, joined from the map the engine already owns.
- The anchor teaching (prompt + `task-decomposition-dag/QUICKREF.md`) now states where
  the product name comes from and what the engine's binding does.
- `plan_wiring.resolve_sibling_anchors`: exact/simple-name match first; then the named
  context's SINGLE product (uniqueness is not a guess); an ambiguous anchor is refused
  with each candidate's contract (`export -> returns` of its tabled methods + the
  intent's opening clause), so the bounded repair chooses a product, never a spelling.

**Proven:** three mutation-pinned tests (`test_pg_pl_flow.py`): validator aggregation,
unique-product binding + contract-carrying refusal, flows section in the context file —
each one fails under its own mutation (bind rung disabled; flows withheld; validator
reverted).

---

## Board state at stop (seed 003, all lawful unless noted)

| artifact | state |
|---|---|
| domain slice, context map | DONE (seed 003, gates pass) |
| strategy | DONE — carries the typed `ingress` |
| security / performance / AI specs | DONE (replanned) |
| T0-001…T0-005 (scaffold + migrations + build manifest) | COMPLETE, delivered, pom verified (Boot 3.5.16 + Spring AI 1.1.8) |
| planner | killed mid-wave; draft sidecars + claim state survive for free re-adjudication (only unfinished contexts will re-draft) |
| locks | one dead planner lock, doctor reports STEALABLE NOW (auto-reclaimed) |
| parks / errors | none |
| orphan on disk | removed by the operator after the stop (deleted directly, not retired); adoption verdict now "lawful (stamped for this run, no orphans)" |

## Implementation verification (re-checked after the stop)

- **P1** resolver precedence verified behaviorally: implicit → board fact (003),
  explicit flag/env → wins (001/002), disk default only with no recorded fact.
- **P2** `--companion` verified end-to-end: live Central resolution (newest 1.x = 1.1.8),
  property rewrite in `transform()`, malformed `--companion` refused with
  `expected NAME=groupId:artifactId:major`; the script greps clean of library/version
  literals (generic mechanism only).
- **P3** single-source verified in code (the seeds come from the same loop that emits the
  ERR), and **mutation-proven**: neutering `bind_cross_owner_test_rows` fails
  `test_ty_bind_seeds_the_pair_and_the_batch_lands`; neutering
  `security_cross_owner_seeds` fails both pins. Restored; 68/68 plan-gate tests green
  (including the P7/P8 flow pins).
- **P4** mirrors in sync (`render_agents.py --check`), the typed `ingress` obligation
  present in both trees.
- **P5** `root_adoption_conflict` verified on five behavioral cases: seed mismatch →
  conflict; orphan domain dir → conflict; same-run tree → lawful; fresh root → lawful;
  repo fallback → lawful. Brief ordering confirmed (refuse before pin/stamp; the base
  loop bills nothing on a brief failure).
- **Full gauntlet re-run:** `run_gauntlet.py --deep` — **448/448 checks, 160 tests passed**
  (identical to the figure recorded above).
- Note: the tree's `.swarm-run.json` still carries the pre-fix stamp (no `seed` key) — it
  was written before this fix; the next strategy re-run re-stamps it with the seed. Until
  then the orphan-directory check is the active guard for this tree (it is the check that
  caught the incident).

## Changed files

- `witness/workspace.py` — seed-fact-first resolver; run-stamped trees; adoption law.
- `watchers/agent-strategy-architect.py` — pre-adoption refusal (park, zero billing).
- `watchers/doctor.py` — project-tree inspection section.
- `witness/task_creation/plan_laws/_security_laws.py` — y3 loop shares its remedy
  (seedable-gap reporting); judgment unchanged.
- `witness/task_creation/plan_laws/__init__.py` — re-export of `security_cross_owner_seeds`.
- `witness/task_creation/plan_wiring.py` — `bind_cross_owner_test_rows`.
- `witness/task_creation/plan_wave.py` — binding runs inside `_batch` before emit.
- `witness/task_contract/tasks.py` — record validator reports every problem in one
  message (inputs-gated); messages unchanged.
- `witness/task_contract/task_identity.py` — `ast_hints` validator reports every
  problem in one message, per-entry; messages unchanged.
- `witness/ddd/_planning.py` + `witness/ddd/__init__.py` — `context_map_flows`, the
  map's contract flows joined by context.
- `witness/prompts.py` — CROSS-BOUNDARY FLOWS section in the planner context file;
  anchor teaching states the product name's source and the engine's binding rungs.
- `.opencode/skills/architect-practices/task-decomposition-dag/QUICKREF.md` — anchor
  paragraph synced to the same law.
- `gauntlet/test_plan_gates/test_pg_pl_flow.py` — three mutation-pinned flow tests.
- `.opencode/agents/agent-strategy-architect.md` (+ regenerated mirror) — typed
  `ingress` obligation taught to phase 1.
- `.opencode/skills/mcp-server-alternatives/mcp-server-springboot/repin-parent.py`
  (+ `SKILL.md`) — generic companion version re-pin.
- `gauntlet/test_plan_gates/test_pg_ty_bind.py` — new law-bound pins.
- `WATCHERS.txt` — seed note rewritten to the single-resolver law.

## Verification

- `gauntlet/run_gauntlet.py --deep`: **ALL GREEN — 448/448 checks, 163 tests passed**
  (160 + the three P7/P8 flow pins).
- Mutation-proven pins: the P3 bind pair, and P7/P8's three (validator aggregation,
  unique-product binding + contract-carrying refusal, flows section) — each pin fails
  under its own mutation and passes clean.
- Live: P1…P5 each proven by board/disk/doctor evidence above during the two relaunched
  phases; no further relaunch was performed after the stop.

## Open decisions for the operator

1. ~~**Orphan tree**~~ — resolved: the `ai-chat-assistance` leftover was removed after the
   stop (direct deletion, not `retire_tree`; noted for provenance). The adoption law now
   makes such trees impossible to inherit silently either way.
2. **Relaunch**: approve before I start the watchers again (the wave resumes drafts via
   the claim-sidecar state machine; expect only the unfinished contexts to bill).
3. Optional hygiene (pre-existing, out of scope): scratch trees under
   `mcp_workspace/projects/` accumulate from aborted generations; operator cleanup when
   convenient.

================================================================================
SECOND RUN — 2026-12-16 16:24-18:30 (-03), fresh board, github backend, seed 003
================================================================================

Operator go: relaunch on the wiped board (all blackboard dirs empty, no seed fact,
no project trees). Sixteen watchers started per WATCHERS.txt 1)+2b) with
`--backend github`; the 18:0x-era model env story is in P14. The plan tier completed
in minutes (discovery 42 s, map, strategy, specs — security self-healed one
principals-source gate refusal exactly as the gate is meant to), the container
delivered T0-001…T0-006, the planner emitted the queue, and the TDD drain ran until
the operator's end-of-day stop. Four new engine defects (P9-P12) were caught,
root-caused and fixed generically; P13-P14 are the consumption audit and the model
law correction. Every fix below is engine-level: no seed names, no role special
cases, no dates or incident identifiers in code — they live here.

## P9 — T0-006 build-manifest augmentation had no sanctioned delivery surface

**Symptom:** `agent-container` PARKED `conversational-agent` after two refusals of
the engine-queued manifest duty: "T0-006: the promised build coordinates are not
all in the build file … the session reported success without delivering it" — 3 of
the 4 rows (security, oauth2-resource-server, spring-security-test) absent; only
`validation` was there from generation. The two sessions' final texts showed honest
refusals, not lies: one ruled "a manifest edit isn't Stage 0 work"; the other found
the destination manifest and stopped per its skill rule.

**Root:** a CONTRACT GAP, not a session fault. The PHASE 1.5 root pass mints a
build-manifest record whose whole point is to EDIT the delivered manifest ("never a
second manifest"), while the container contract only knew generation: role law
"Existing manifest at destination => report+stop" + "never hand-edit the manifest",
and the one sanctioned pom editor (`repin-parent.py`) had `--require` (fixed table,
test-scope only) and `--companion` (property re-pin) — no general coordinate-append.
The class had already bitten once (the `spring-security-test` table entry was a
point-patch of the same hole; it only ever carried test-scope rows).

**Fix (mechanism, not names):**
- `repin-parent.py`: `--add groupId:artifactId[:scope]` (repeatable) — validates
  SHAPE only, appends version-less parent/BOM-managed blocks, idempotent on present
  artifacts, judged by the existing whole-pom `test-compile` gate, self-reverting on
  any failure. The script still names no library and no version; rows are plan data.
- `mcp-server-springboot/SKILL.md`: a BUILD-MANIFEST AUGMENTATION paragraph — for an
  augmentation duty the existing manifest is the TARGET, run the script ON THE
  DELIVERED TREE with one `--add` per owed row; regeneration and hand edits stay
  forbidden; the stop rule is scoped to the generation duty.
- `agent-container.md` (+ mirror): the stop sentence now distinguishes the two
  duties; augmentation routes through the skill's verified script.

**Proven:** pure-`transform()` checks on the real pom (3 added, present row skipped,
no version tags, malformed shapes refused); full script run on a tree COPY
(`status ok, verified: true`); live: after `unpark`, T0-006 **DONE attempt 1** —
session verbatim: "I ran its repin-parent.py on the existing tree with one --add per
owed coordinate… did not regenerate… did not edit the pom by hand". Pom verified:
all four coordinates present exactly once. Pins `test_skill_scripts/sec_p.py` P5/P5b/P5c.

## P10 — Planner token storm, second shape: two laws judged at the batch that NO session could answer

**Symptom:** all five drafts landed (root claimed clean; 4 contexts drafted), but the
one batch-emit refused the same two lines through 7 repair rounds, refused attempt 1
("the batch still refuses after 7 repair round(s)"), and began re-billing attempt 2
on the identical verdict. Watcher logs looked dead (block buffering — the P6 trap;
this time `PYTHONUNBUFFERED=1` and the copilot usage store made the wave visible).

**Root:** two judge defects, both the P4/P8 class (judged downstream, taught nowhere,
or joining on a shape that has no lawful answer):
- (s) VALUE-AXIS triggered on ANY rule-(q) exemption — including
  `delivery: at-most-once`, under which no dedup identity exists and the posture IS
  the value-axis decision; the refusal even asserted "dedups an at-least-once
  inbound", a statement the strategy denies. Satisfaction (`_value_axis_decided`)
  reads a STRATEGY field the planning sessions may not restructure — the remedy
  routed to repair sessions was unanswerable BY CONSTRUCTION.
- y2 REACH matched inbound units by TEXT MENTION of the defended surface. A guard
  that merely names its defended surface in its intent was charged as a surface
  ENTRY and ordered to pin the enforcing unit BACK — the adapter already depends on
  that guard, so the only compliant fix was a dependency CYCLE.

**Fix (one law, one phase, single-source vocabulary):**
- (s) now fires only when `ingress.dedup_key` is typed (the identity creates the
  question; at-most-once closes it). The strategy SCHEMA gate gained the implication:
  dedup_key + correction vocabulary in the strategy's own text ⇒
  `correction_policy` required — the decision lands at phase 1, where it is typeable,
  refused by `validate_strategy` BEFORE any planning session bills (the wave's
  pre-batch `validate_strategy` parks it for free otherwise).
- Both judges read ONE pattern: `settings.CORRECTION_VOCAB_RE` (rule (s)'s scraper
  constant now aliases it — one detection, one rule).
- y2 COVERAGE: an unwired matched entry that is REACHED from a wired entry — along
  the exact edges the drain and tester use (its dependsOn graph or a wired entry's
  collaborator table, ids and exported types) — rides that entry's guard. No cycle is
  ever demanded; a genuinely unreachable entry still refuses (the law's teeth).

**Proven:** pins `test_pg_typed.py` TY10b (at-most-once silent / dedup_key still
judged) + TY10c (gate implication, incl. the no-correction-vocabulary exemption and
the policy-set release); `test_pg_z_join.py` Z11b (downstream collaborator lands the
batch) + Z11c (unreachable peer still refused — reach, not prose); existing Z9 island
refusal unchanged. Live: the relaunched wave re-adjudicated all five drafts at ZERO
billed sessions (claim→done in 1 s) and EMITTED the queue — 193 records. The two
storm lines vanished with the law fixes, as they must: they were never plan defects.
Side observations: the P7/P8 aggregation and anchor-binding fixes worked as designed
through this wave (first batch refused 11 routed lines, not one-at-a-time; `[wire]`
bindings ran pre-emit). The 17:57-era park→unpark same-second flip on a tester key
was the fact-change heal working (facts moved between the two events), not churn.

## P11 — session_policy killed the whole tester cohort for a navigation word

**Symptom:** the drain's first pass billed 27 stage-1 sessions; every one died at its
FIRST bash with "command outside the agent-tester allowlist: cd /home/…/conversation…"
— 120-char truncation made it read like a nonexistent-path typo (`conversation`); it
is `conversational-agent` clipped by the reason formatter. 163 more records then
quarantined as `dependsOn` cascades. The planner queue never reached the TDD tools.

**Root:** the shell allowlist FULL-MATCHES every segment against
read-only-tools + the two engine scripts; `cd` (navigation) is not in the list, and
the model habitually prepends `cd <project> && ` to the sanctioned run-test-tool
line. The law polices capabilities: after `&&`-splitting, every later segment is
STILL judged, so `cd x && ./mvnw test` still dies at `./mvnw`. Refusing the bare
navigation bought nothing and cascaded a whole domain.

**Fix:** `cd` joined the shared read-only list in `witness/session_policy.py` — one
word, law-reasoning comment, no incident text.

**Proven:** pin L3b (cd+ls allowed; cd+build refused; cd+runner allowed); live:
post-fix tester sessions ran full pipelines (write → run → pipe → seal).

## P12 — unsealed test pairs from killed sessions poisoned every sibling's red evidence

**Symptom:** after the P11 relaunch, sessions COMPLETED (files written, runs piped)
yet units kept quarantining: "red-phase compile_error is not about the unit under
test: missing ['AesGcmPayloadCipher','TurnPermitGuard'] …" — foreign symbols, twice
the mtime window of the killed cohort.

**Root:** a policy-kill reverts the KILLING call, not the session's EARLIER
successful writes: killed sessions left test files whose units had no red record
(the pair's other half never existed). Maven compiles the WHOLE test tree, and a
legitimate red fails precisely on not-yet-existing symbols — so each orphan's
missing production symbols were reported instead of, or ahead of, the unit under
test's own. `validate_red` refused the contaminated evidence correctly; there was
no surface that dropped the half-pair, so every sibling re-billed and re-refused.

**Fix:** `watchers/agent-tester.py` — stage 1 owns the pair, so the watcher heals it
deterministically `before_wake`, zero sessions, board facts only: for QUEUED T1
records only, drop a test file with no red record, and drop an UNVERIFIED record
together with its file; VERIFIED pairs and completed units' frozen tests are never
touched; only the exact paths records name (production sources can't be hit —
records of stage 1 name test paths). Same class as the weaver's stale-reset:
mechanical state, not judgment.

**Proven:** pins W11/W11b/W11c/W11d/W11e (mutation: neutering the heal fails three of
them); live: on relaunch the heal fired on its own (the orphans' directory emptied,
the verified seals stayed), 10 T1 units completed with sealed reds.

## P13 — Consumption audit: the loop is cache-disciplined; the bleed was laws and shapes

Measured from the copilot usage store (one row per API call), for the sessions that
WORKED: healthy stage sessions run 3-4 calls; request N's `cache_read` ≈ request
N-1's `input` (~72% reuse); net-new input per turn 2-5 K; ~7-10 AIU per unit. The
agents are NOT burning tokens in repeat loops — the fixed ~18.1 K first-request
floor (CLI preamble + profile + task message) is paid once per session, and the day's
real waste was the killed/poisoned cohorts around P11-P12 (~1.2 M input tokens before
the fixes). Two concrete further waste sources found and closed:
- **run-test-tool `--cmd` quoting contradiction:** the tester profile spelled the
  runner line `--cmd <argv>` while the engine brief (and the evaluator profile)
  required `--cmd "<argv>"`; argv carries spaces, so a profile-following session
  burned its first runner call per unit ("The first run failed because I passed
  --cmd unquoted"). Profile aligned and mirrored (`.opencode` + `.github`).
- **Initializr catalog read raw:** Step 2 had the container read
  `start.spring.io/metadata/client` whole — 78,471 bytes re-ridden on every later
  turn (the one 254 K-input session). The skill now commands a single filtered
  selector (verified live against the real catalog shape: nested category lists;
  output 8,050 bytes, ids+names complete). The command runs only where the profile
  has no shell policy (container/curl allowed), which is the intended split.

## P14 — Model law: the chat model is the normal path; the veto guards explicit overrides only

First cut (same day, WRONG, reverted the same hour): a fail-closed veto refusing
launches when `SWARM_MODEL`/`SWARM_SUPERVISOR_MODEL` were unset, treating the CLI
default as an unseen choice. Operator correction: on the github backend an agent
INHERITS the model selected in the Copilot chat (VS Code) — unset env is the
intended workflow, and the engine must not second-guess the operator's chat choice.

Final law (`settings.model_veto` + the pre-argv/pre-billing gate in
`launch.launch`): unset ⇒ NO flag, chat model applies, never vetoed; set ⇒ the
explicit value is refused (nothing billed) when it matches `SWARM_MODEL_DENY`
(comma list, case-insensitive substrings; default: `sonnet`). WATCHERS.txt §3
rewritten to this. Pin LA5 covers the four shapes (unset passes without a flag;
denied explicit refuses with zero runner calls; allowed explicit passes WITH the
flag; the list widens and clears by env). Mutation: disabling the gate fails LA5.

Operator decisions RECORDED FOR THE NEXT LAUNCH: never `claude-sonnet*`; never
`claude-haiku-4.5`; the drain/planning model of choice is **`claude-haiku-5.5`** —
set it in the chat (no flag, by design) or pin it via the env override; availability
of an id can be verified WITHOUT billing (an unknown id fails at premiumRequests 0).

## Board state at the end-of-day stop (all lawful)

| artifact | state |
|---|---|
| domain / map / strategy / specs | DONE (gates passed; security self-healed once) |
| T0-001…T0-006 | COMPLETE; pom carries all four promised coordinates, verified |
| planner | DONE — 193 records emitted in one batch; resume economics proved (5 drafts re-judged at zero sessions) |
| TDD drain (stopped mid-run) | 13 T1 complete with verified seals; 8 ast-context; queue 180; **error 0, parked 0, locks 0** (dead locks from the stop released) after `retry` (3 keys with `--override-budget` — the budgets were spent by the P11/P12 law bugs, not by the units) |
| watchers | STOPPED by operator instruction |
| models | env-based override available and veto-guarded; chat-inheritance is the default path |

## Verification (second run)

- `gauntlet/run_gauntlet.py --deep`: **ALL GREEN — 453/453 checks, 166 tests**
  (448 → 453 with P5/P5b/P5c, Z11b, Z11c; plus the W11 section, L3b/L3c/L3d, LA5,
  TY10b/TY10c in the layers above).
- Mutation pins: P5 (neutered --add loop), W11 (neutered heal → 3 fail), LA5
  (neutered gate → fail), TY10b/c + Z11b/c (each pin fails its own removal); the
  Z11b scenario also caught (and fixed) a shared-constant mutation leak in MY test
  (`Z_ENTRY_PINNED` aliased into `gtask`) — now deep-copied at use.
- Live proofs: P9 (T0-006 DONE, pom grep 4×1); P10 (batch emitted 193 records after
  the law fixes, zero sessions billed on resume); P11 (post-fix sessions completed);
  P12 (heal dropped the orphans by itself on the next wake; 13 seals at the stop);
  P13 (per-turn cache reuse read back from the usage store); P14 (launch line read
  back: `--model claude-haiku-5.5`).
- Code hygiene: no dates, incident ids or report references in any of today's code
  or profile comments (they live in this file); `render_agents.py --check` in sync.

## Changed files (second run, on top of the morning list)

- `.opencode/skills/mcp-server-alternatives/mcp-server-springboot/repin-parent.py`
  — `--add` coordinate-append (generic, verified, self-reverting).
- `.opencode/skills/mcp-server-alternatives/mcp-server-springboot/SKILL.md`
  — augmentation duty + filtered catalog read.
- `.opencode/agents/agent-container.md` (+ mirror) — stop scoped to generation;
  augmentation duty named.
- `.opencode/agents/agent-tester.md` (+ mirror) — `--cmd "<argv>"` quoting aligned
  with the brief and the evaluator profile.
- `witness/task_contract/task_rules.py` — rule (s) trigger: the typed dedup identity
  only; single-source CORRECTION_RE (settings).
- `witness/settings.py` — `CORRECTION_VOCAB_RE`; `model_deny()`/`model_veto()`;
  `DEFAULT_MODEL_DENY`.
- `witness/ddd/_security.py` — strategy-schema implication dedup_key ⇒ correction_policy.
- `witness/task_creation/plan_laws/_security_laws.py` — y2 reach COVERAGE (graph join).
- `witness/session_policy.py` — `cd` as navigation; mkdir/redirect unified with the
  write-tool predicate (`_allowed_targets`).
- `witness/backends/launch.py` — model veto gate before argv/banner/billing.
- `watchers/agent-tester.py` — before-wake incomplete-pair heal.
- `gauntlet/…`: `sec_p.py` (P5×3), `test_pg_typed.py` (TY10b/c), `test_pg_z_join.py`
  (Z11b/c + `_shared.py` `Z_PERMIT_HINTS`), `test_pg_z_join/suite` registration,
  `sec_w11.py` (new section), `test_ta_charge_runner.py` (L3b/L3c/L3d),
  `test_ac_launch.py` (LA5).
- `WATCHERS.txt` §3 — model section rewritten to the chat-inheritance law.

## Open decisions for the operator (end of day)

1. **Next launch**: the board is healed (queue 180, zero errors/parks/locks) — simply
   start the 16 watchers again; nothing upstream needs re-running.
2. **Model**: choose in the Copilot chat (engine passes no flag), or pin
   `export SWARM_MODEL=claude-haiku-5.5 SWARM_SUPERVISOR_MODEL=claude-haiku-5.5`
   (both pass the deny guard). Never sonnet; never haiku-4.5 (recorded above).
3. Unfixed by choice, not oversight: the ~18 K CLI-side per-session floor is the
   copilot CLI's own preamble (engine can only trim profile/brief, and they are
   ~4 K); the P11 reason formatter truncates segments at 120 chars (a whole path
   clips mid-name — cosmetic, but it misled one inspection here — worth widening
   if it bites again).
