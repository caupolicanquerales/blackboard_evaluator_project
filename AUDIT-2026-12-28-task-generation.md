# Audit — task generation (`agent-planner-architect`): problems, bottlenecks, token consumption

**Date:** 2026-12-28
**Scope:** the witness task-generation path (`witness/task_creation/*`, `witness/prompts.py` planner
briefs, `witness/plan_obligations.py`, `watchers/agent-planner-architect.py`) and its gauntlet coverage,
after the generic refactor `a05f56e` ("deep refactor … to become the task generation generic") and the
subsequent fixes recorded in `ANALYSIS-2026-12-28-stage0-flow.md`.
**Method:** read-only. Code read end-to-end; one live run's artifacts measured; gauntlet coverage delta
reconstructed from `git show a05f56e`. No code changed, nothing relaunched.
**Golden rule checked:** everything generic and agnostic — no stack/seed/model value baked into the law.

---

## 0. Executive summary

The first tier (discovery → mapping → strategy → specs) is now correct, cheap, and board-local. The
cost and the fragility have concentrated in the **planner wave**, and the audit finds three distinct
classes of issue:

1. **Token consumption is dominated by a huge per-session context that is re-sent every turn.** Each
   bounded-context session reads a **14,000–20,000-token** bundle (measured), and a session may take up
   to **22 tool-call turns**, each re-sending that bundle. Five contexts + repair/redraft rounds
   multiply this into the "huge amount of tokens" observed. This is structural, not a one-off.
2. **Bottlenecks:** the wave **emits nothing until the very end** (queue empty for the whole wave),
   runs a **deep repair ladder** (per-context repair + redraft + per-bucket domain rounds), and has
   **no ceiling on units-per-context or intent size** (the planning token/intent gate was deleted), so
   one context can draft 40 units and dominate the run.
3. **The regression net was gutted.** The refactor deleted ~19 plan-gate test modules (~17k lines).
   ~70% of their subject was deliberately abolished (the new "minimal gate" doctrine), but **eight
   engine laws that are still live lost their only mutation-proven pin** — including the repair-round
   caps themselves. This violates the gauntlet's own "no merge without a case / every law the README
   describes still holds, proven" rule and is why this part "has been too complicated to fix": there is
   no deterministic safety net under the changes.

Genericity itself is **healthy**: the law carries no stack words; vocabulary lives in skills/data. The
problems are cost, latency, boundedness, and coverage — not hardcoding.

---

## 1. Token consumption — measured, with the multiplier

### 1.1 The per-session input is enormous (measured from the last live run)

`prompts.write_planner_context` (`witness/prompts.py:151`) concatenates, into ONE file the session
reads in full: STRATEGY SLICE + DIGEST SLICE + CROSS-BOUNDARY FLOWS + SYMBOL TABLE + CONTRACT QUICKREF
+ **two full stack skills** (`java-springboot3/SKILL.md` and its architect counterpart
`java-reactive-patterns/SKILL.md`, minus `{planner-skip}` sections). Measured sizes:

| context file (`/tmp/planner-context-ai-chat-agent-*.md`) | bytes | ≈ tokens |
|---|---|---|
| root-infrastructure | 78,992 | **19,748** |
| turn-orchestration | 69,965 | **17,491** |
| conversation-memory | 62,592 | **15,648** |
| chat-history | 58,267 | **14,566** |
| chat-session-access | 56,184 | **14,046** |

On top of that, the prompt itself (`build_planner_prompt`, `prompts.py:294`) injects the
`ARCHITECT_PLANNER_PROMPT` template (~2.2 KB), a full **worked draft example**
(`worked_draft_example`, `prompts.py:255`), and **every stage-0 task's verbatim intent**
(`{db_ids}` = `task_queue.stage_task_summary(0)` — the scaffold intent alone is ~1.5 KB, plus four
migrations and the build manifest). So the cold input per session is roughly **15–22K tokens**.

### 1.2 The multiplier: turns × sessions × rounds

- **Turns:** `AGENT_CALL_BUDGETS[ARCHITECT_PLANNER_AGENT] = 22` (`settings.py:215`). The observed
  turn-orchestration session reached **15 calls / 4m42s / +248 lines**. Each turn re-sends the whole
  transcript, so the ~15–20K-token context is paid again per turn. A 15-turn session ≈ **225K+ input
  tokens** for one context.
- **Sessions:** one per context (`plan_wave.py:24`), root first then bounded contexts. Seed 003 =
  root + 4 = **5 drafting sessions**, run with `PLAN_PARALLEL = 4` (`settings.py:120`) — parallelism
  cuts **wall time, not tokens**; four concurrent sessions each carry the full bundle.
- **Rounds:** per context, `_claim_and_repair` bills up to `PLANNER_REPAIR_ROUNDS = 2` repair sessions
  (`plan_wave.py:18,153`); a rejected draft escalates to up to `MAX_REDRAFTS = 2` re-draft sessions
  (`plan_drafts.py:138`); after the single batch emit, the domain sweep bills up to
  `PLANNER_REPAIR_ROUNDS × (len(drafted)+1)` rounds (`plan_wave.py:276`), i.e. **2 × 6 = 12** for this
  seed. Repair prompts add `cited_rows` up to a 6,000-char budget (`prompts.py:393`).

**Worst-case billed planner sessions ≈ 5×(1 draft + 2 repair + 2 redraft) + 12 domain = 37**, each
re-sending a 15–20K-token context. Even a clean run is 5 large sessions; the observed run was well
above clean. This is the token sink, and it is inherent to the current brief shape.

### 1.3 Redundancy across sessions

The **two stack skills + CONTRACT QUICKREF are identical in every context file** — ~5–8K tokens of
the bundle are duplicated across all five sessions (and again in every repair round). The digest
slice and symbol table are the only genuinely per-context parts. There is no shared/summarized
representation of the common material.

---

## 2. Bottlenecks (with locations)

| # | Bottleneck | Where | Effect |
|---|---|---|---|
| B1 | **Emit-only-at-end.** `T1–T4` land in `queue/` only after every context is drafted + claimed + wired + the batch passes; `_batch()` runs once at `plan_wave.py:255-272`, then a repair sweep. | `plan_wave.py:255-345` | Queue empty for the entire wave → cost and visible progress maximally out of phase; reads as "nothing happens." A stopped wave leaves a useless partial. |
| B2 | **Deep repair ladder.** per-context ≤2 repair + ≤2 redraft + per-bucket domain ≤2, global cap `2×(N+1)`. | `plan_wave.py:148-179,276-332`; `plan_drafts.py:138,261` | A stubborn plan bills many large sessions before parking; each round re-sends the full context. |
| B3 | **No units-per-context / intent-size ceiling.** The planning intent-wall / token-budget gate was deleted in `a05f56e` (only "intent economy" prose remains, `prompts.py:770`). | doctrine flip; `tasks.py` minimal gate | One context drafted **40** task records (measured) with nothing bounding it; intent is "an unchecked comment," so length is unbounded. |
| B4 | **Huge re-sent context per turn** (§1). | `prompts.py:151,294`; `settings.py:215` | Dominant token cost; grows with symbol table as contexts accumulate. |
| B5 | **Parallelism without token reduction.** `PLAN_PARALLEL=4` runs 4 full-brief sessions at once. | `plan_wave.py:181-243`; `settings.py:120` | Faster wall-clock, same (or higher peak) token spend; 4 concurrent large transcripts. |
| B6 | **Repair fingerprint starvation still bills before it starves.** A bucket that cannot move is exhausted only after a no-op repair session is billed. | `plan_wave.py:162-170,318-327` | One unroutable line costs ≥1 billed session per bucket before the guard trips. |

None of these is a deadlock — given uninterrupted runtime the batch emits — but together they make the
planner the expensive, opaque, hard-to-fix stage the operator is experiencing.

---

## 3. Correctness / robustness observations

- **C1 — claim renumbering is sound but the rename fan-out is intricate.** `_claim_draft`
  (`task_queue.py:372-467`) renumbers colliding ids and rewrites `dependsOn`, `pairs`, and
  `ast_hints.dependencies[].task_id` with a name-attribution heuristic (`:446-451`). This is exactly
  the "machine does the arithmetic" intent, but the heuristic (own-export match vs world id) is subtle
  and **has no dedicated pin** after `test_pi_identity`/`test_pg_ty_bind` were deleted (only SP1
  acceptance remains). A mis-attribution would silently mis-wire a pin.
- **C2 — refusal routing depends on id-pointer text shape.** `route_refusals`
  (`task_queue.py:233-300`) buckets by `T\d-\d{3}` in the first 120 chars and an `ERR` prefix; a rule
  that phrases a refusal without an id pointer falls to "domain" (whole-batch repair, the most
  expensive bucket). The code comments acknowledge past bugs here ("filtering for an ERR prefix
  silently dropped verdicts"). The routing is **only pinned for the clean/anchor cases**
  (`test_pg_pl_flow.py`), not for the mis-routing classes.
- **C3 — parallel drafting shares `next_free` computed once.** `plan_wave.py:221` computes
  `next_free` before launching workers; siblings are told to use anchors, not ids, and claim
  renumbers — correct by design, but it relies entirely on the anchor-binding + renumber path being
  right (C1), which is under-pinned.
- **C4 — context files live in `/tmp` scratch.** `write_planner_context` writes to
  `ddd.tmp_base()` (`prompts.py:165`) = `/tmp/planner-context-*.md`. These are engine-generated briefs
  (free, regenerable), so this is acceptable, but they do not survive a reboot and are not
  board-scoped — the same scratch-isolation theme as the earlier `/tmp/tasks` defect, one layer up.
- **C5 — the advisory channel is unverified.** Security/perf duty-claim findings are now `[advice]`
  (`task_queue.py:41-47`), and **no gauntlet check asserts the advice is even printed** — a silent
  regression could drop the operator's only signal that a duty is unclaimed.

---

## 4. Genericity / agnosticity assessment (the golden rule)

**Pass.** A scan of `witness/task_creation/*.py`, `witness/task_contract/*.py`, and
`witness/plan_obligations.py` for stack words (`spring|webflux|r2dbc|flyway|java|maven|fastapi|nestjs|
pytest|junit|reactor`) in law code returns **nothing** — vocabulary lives in the skills/stack profiles
and is injected as data (`build_stack_skills_line`, `_resolved_stack_skills`). The minimal gate
(`tasks.py`) judges only schema/ids/graph, never stack shape. The worked example is explicitly
stack-flavored data lifted from the skill, not law.

**Minor residues (not violations, worth noting):**
- `prompts.py:390` `_CITED_ID_RE` hardcodes the spec-row id prefixes
  (`AZ|SI|SD|P|R|AS|DC|PB|PI|WB|PA|AC|AM|AA|AR`). These are spec-vocabulary tokens, but they are a
  closed list in Python rather than derived from the spec schemas — a new spec family would need a
  code edit to be cited in repair briefs.
- The `CITED_ROW_FIELDS` tuple (`prompts.py:383`) is likewise a fixed field-name list; generic across
  stacks but not derived from the artifacts' own schemas.

---

## 5. Gauntlet coverage regression (the structural risk)

`a05f56e` deleted **17 whole test modules** and trimmed checks from 5 more (~17,472 lines removed).
Much was legitimately abolished with the engine laws (the new doctrine: "the task gate refuses only
what the queue cannot execute"; "text-derived verdicts do not block", `README_gauntlet.md:274-281`).
**But measured against the gauntlet's own rules — "no merge without a case" (`README_gauntlet.md:25-27`,
`run_gauntlet.py:28-29`) and "a green gauntlet … every law the README describes still holds, proven"
(`:20-21`) — eight LIVE engine laws lost their only mutation-proven pin:**

| # | Live law (still enforced) | Location | Pin status |
|---|---|---|---|
| G1 | Strategy surface-join refusal classes (surfaces table, exemptions, http method/path, context coverage) | `witness/ddd/_security.py:193+` | only lawful-acceptance (SP18b) + live bench G1; **every refusal class unpinned** |
| G2 | Observability floor / step-log meter laws (`floor_presence_problems`, `floor_step_meter_problems`, `strategy_floor_problems`) | `witness/task_contract/task_rules.py:116-160`, used by `plan_obligations.py:58` | **zero gauntlet checks** |
| G3 | Correlation carrier "declared not inferred" | `ddd/_security.py:139-190`, `task_rules.correlation_declaration:163` | **no deterministic pin** |
| G4 | Language resolution / reserved-segment gate (`strategy_language`) | `task_rules.py` | **unpinned** (K15/K20/V10–V12 deleted) |
| G5 | `lint_draft` refusal paths | `task_queue.py:305-354` | only lint-clean acceptance (SH1); **refusal paths unpinned** |
| G6 | **Repair-ladder caps** `PLANNER_REPAIR_ROUNDS=2`, per-bucket caps, `MAX_REDRAFTS` exhaustion | `plan_wave.py:18,153,276,293,322`; `plan_drafts.py:138,261` | **zero hits in all of `gauntlet/`** — the bounded-repair guarantee itself is unproven |
| G7 | Claim/lint single-file defect reporting with reason | `task_queue.py:365-483` | only the duplicate-id case (`sec_m815`); **reason-reporting unpinned** |
| G8 | `--replan`/`--retask` archive scopes + risk-register laws | `plan_board.py`, `ddd/_security.py` | **no case** (Z15/Z16/SA deleted) |

Plus the **advisory security-claim channel has no pin proving it speaks** (§3 C5), and the deleted
`test_pg_sd_budget` removed the only planning-time **intent/token-budget** assertions (the gate itself
was abolished — B3).

**Why this matters for "too complicated to fix":** every change to this stage now lands without a
deterministic case that goes red on regression. The repair caps, the renumbering fan-out, the refusal
routing, and the floor laws can all silently drift, and the only feedback is a billed live run — the
exact failure mode the gauntlet exists to prevent.

---

## 6. Prioritized recommendations (generic; no hardcoded values)

**P0 — restore the safety net (this is what makes the stage fixable):**
1. Re-pin the eight live laws (G1–G8) at the lowest layer that holds them, each **mutation-proven**.
   Highest value first: **G6 repair caps** (assert a bucket bills ≤2 rounds, a no-op repair starves the
   bucket, `MAX_REDRAFTS` exhaustion stops loudly), **G2 floor**, **G5 lint refusals**, **G7 claim
   reason**. These are pure-engine, hermetic, zero-billed.
2. Pin the advisory channel prints (C5) and the renumbering fan-out (C1) with a constructed collision.

**P1 — cut the token sink (B4/§1):**
3. Stop duplicating the two full stack skills + QUICKREF in every context bundle. Deliver the common
   material once (a shared, summarized reference) and keep only the per-context digest slice + symbol
   table + flows in the re-sent transcript; or move the stack-skill detail behind a read-on-demand
   path the session opens only if a duty is unmapped.
4. Trim `{db_ids}`: the verbatim stage-0 intents are repeated in every brief; a compact id→export→path
   table suffices for pinning (the full intent is already on the board).

**P2 — remove the bottlenecks (B1/B3):**
5. **Emit incrementally at the join:** once a context's draft is claimed clean and its sibling anchors
   bind, move its `T1–T4` to the queue instead of holding the whole batch — preserving the single
   acyclic-graph guarantee the emit gate enforces (bind/renumber before each incremental emit).
6. **Bound units-per-context and intent size as shape** (a count/length ceiling, not prose), restoring
   a planning-time budget gate so one context cannot draft 40 units unbounded. Judge it as structure,
   consistent with the minimal-gate doctrine (a ceiling is a queue-executability fact, not a wording
   law).

**P3 — hygiene:**
7. Derive `_CITED_ID_RE`/`CITED_ROW_FIELDS` from the spec schemas (data) rather than a fixed Python
   list, so a new spec family needs no code edit (§4).
8. Board-scope or clearly mark the `/tmp` planner-context scratch (C4) so a reboot/resume regenerates
   deterministically (it already does; make the isolation explicit).

---

## 7. What is NOT a problem (validated this session)

- First tier: discovery + mapping each one session, zero refusals, reports in `blackboard/`.
- Draft channel: stage-0 task drafts now board-scoped (`blackboard/drafts/tasks`); `/tmp/tasks` absent.
- Strategy: no prose-regex park; the null-`dedup_key` and correction-vocab gates are resolved.
- Container gating: `stage0_ready` holds; no premature `projects/` tree.
- Genericity of the law: no stack words in `witness/` task-generation code.

The remaining work is **cost, latency, boundedness, and coverage of the planner wave** — not the
generic/agnostic principle, which the refactor preserved.
