# Task analysis — the regenerated queue under the new refusal laws

**Date:** 2026-12-28
**Process:** stopped after `agent-planner-architect` `done 13:18:18`; watchers and billed sessions
verified zero; queue stable at 231 records.
**Queue:** `blackboard/queue/` — T1×77, T2×77, T3×77 for domain `ai-chat-agent` (seed 003).
**Method:** machine cross-join of every queue record against the strategy, context map, security /
performance / AI specs, and the twin-table invariant; read-only. No code or task was modified.

> This report replaces the previous audit of the FIRST generated queue. The fixes that the
> previous report demanded were implemented (anchor refusal + blame text, typed cross-owner row
> refusal, planning-block handling) and this run RE-GENERATED the whole queue under them. Verdict:
> **all three problem families from the first audit are closed.** Three minor residues remain,
> none of them drain-blockers.

---

## 1. The wave itself (evidence the process behaved)

| fact | value |
|---|---|
| planner claim → done | `13:14:08` → `13:18:18` — **4 minutes, 5 sessions** (root + 4 contexts, parallel) |
| parks / refusals / redrafts | **0 / 0 / 0** — every draft claimed clean under the new laws the first time |
| emitted records | 231; stage/agent map (tester/coder/evaluator) 77/77/77 consistent; `project` = slug 231/231 |
| drafts kept on the board | `blackboard/drafts/` + symbol tables (board-scoped channel working) |
| upstream silence | discovery/mapping/strategy/specs never re-billed (all paid earlier, `SILENCE`) |

---

## 2. The first audit's problems — now closed, with measured proof

### F1 — unbound sibling anchors in the queue: **FIXED (0)**

The engine now refuses an anchor that binds to no provider (`plan_wave._batch` passes `unbound`
into `emit_draft_batch` as refusals) and the refusal text enumerates the provider's REAL stage-2
exports verbatim. Measured:

- `0` records carry a `{type, context}` dependency without a resolved `task_id`.
- The exact units that broke last time now resolve honestly: `T2-073` pins
  `HistoryOwnershipPredicate → T2-067` (a real unit), and `T2-075` no longer claims an ownership
  collaborator it cannot name.
- All spec ids cited by any record exist in the three specs — **0 ghosts** (60+ citations checked).

### F2 — spec rows unspoken by units: **FIXED (20/20)**

- **Every** security invariant (`SI-01…20`) is now cited by at least one unit — previously `SI-15`
  and `SI-19` had no claimant and `SI-13` was only inferable.
- All security `duties` rows have claiming units; all performance budget meters have exactly one
  owner (8 owned meters, no multi-owner, none unowned).

### F3 — cross-owner test cases: **FIXED (typed, enforced at emit)**

- `test_rows` exist: **12 typed `case: "cross-owner"` rows** across the 77 test records (the first
  queue had **zero** test_rows anywhere).
- Cross-joined against the authorization matrix: every owned row (ownership_rule ∉ `none|public`)
  has its cross-owner case carried by a stage-1 record — **missing rows: 0**. The law is a
  table-against-table refusal (`_cross_owner_row_errors`), no prose regex.

---

## 3. Queue inventory (what the 77 units actually are)

### 3.1 Contexts × layers (stage-2 records)

| context | units | domain | application | interface | infrastructure |
|---|---|---|---|---|---|
| Turn Orchestration | **31** | 6 | 12 | 7 | 7 | 
| Conversation Memory | **19** | 3 | 9 | 1 | 7 | 
| Chat History Log | **12** | 1 | 5 | 2 | 3 | 
| Chat Session Access | **12** | 3 | 3 | 2 | 4 | 
| Shared kernel (root pass) | **3** | 0 | 0 | 2 | 1 | 
| **total** | **77** | 13 | 27 | 14 | 23 |

Surface serving is exactly right — three HTTP surfaces, one interface controller each:
`serves POST /chat/sessions` (T2-015 ChatSessionOpenController), `serves POST …/messages`
(T2-033 TurnController), `serves GET …/history` (T2-076 ChatHistoryController); guards/filters/jwt
carry `uses` edges, and the root admission gate (T2-002) tables all three (`uses`, engine y4).

### 3.2 Shape of the dependency graph

- **Hubs (fan-in):** `T2-035` ×8, `T2-066` ×8, `T2-036` ×6, then 4× (`TurnCompleted`,
  `ModelCompletionChunk`, `TurnCancelled`, `ChatHistoryStore`, `HistoryRedactionPort`).
- **Longest code chain:** 7 levels — deep but acyclic (emit gate).
- The config artifact (`application.yml` twin family) is a central pin for 9 units; migration pins
  (`T0-002…005`) are listed where stores are built.
- 80 config rows across units; 8 owned meters cover the floor steps; 12 cross-owner test rows.

### 3.3 Contract quality (sampled + measured)

- Signatures are typed and framework-shaped (`Mono<String> execute(...)`, `boolean
  withinLimit(long)`); the AI port has BOTH an offline stub (`StubChatPort`, T2-030;
  `StubSummarizationPort`, T2-058) and the real adapter (`OpenAiChatAdapter`, T2-029;
  `ChatClientSummarizationAdapter`, T2-057) — the offline-port invariant is drafted as units.
- Governance units exist for every seed rule: loop governor + tool-call guard (5 calls),
  deadline (30 s), concurrency guard, payload limit, stream buffer, cancellation (`TurnCancelled`),
  window (12 msgs / 16,000 tokens) with rolling summary, append-only history with idempotent key.
- `test_rows`/`meters`/`routes` all live in the typed `ast_hints` tables; 10 of 12 cross-owner
  rows were placed in the code-side table (the compact form the refusal suggests) and mirrored.

---

## 4. Residues (minor — none blocks the drain)

1. **`test_rows` twin asymmetry (2 of 12).** `T1-014`/`T1-077` carry `test_rows` on the TEST side
   only; the code-side twin has `null`. The 10 others place it in `code.ast_hints` and the engine
   mirrors it down. Consequence: a future reopen/re-mirror of those two pairs could wipe the row
   (the mirror copies code→test). Cheap fix at drafting (or at mirror: union-keep test-side-only
   typed rows).
2. **Package-style divergence between contexts.** Chat Session Access nests layers
   (`…session.domain/.application/.infrastructure/.interfaces`), while turn/memory/history use a
   flat per-context package (`…turn`, `…memory`, `…history`) — both internally consistent
   (path↔package 0 mismatches across all 154 java records), but the domain now has two package
   idioms, and `interfaces` (plural) differs from the layer token `interface`. A naming convention
   (one clause in the decomposition skill or a strategy `module_layout` rule) would make the tree
   uniform.
3. **Doc drift:** the README example task shows `"kind": "implementation"` while the engine stamps
   `kind: "code"` for stage 2 (77/77). The queue is self-consistent; only the documentation example
   is stale.

Also noted as BY DESIGN (not a defect): stage-3 records carry `ast_hints: null` — the refactor
task is derived, never typed; its contract joins happen through its T2 twin.

---

## 5. Drain readiness

- Ready NOW: all 77 `T1` tests (deps are complete `T0`s); `T2`s unlock per chain as their tests seal
  red; `T3`s follow their `T2`s. Zero quarantines, zero parks, zero unresolvable pins.
- The queue is exactly what the refactor was for: 77 machine-checked triples, one shared table per
  triple, the seed's rules (ownership 403, 5-tool cap, 30 s deadline, cancellation, 12/16k window,
  append-only history, non-blocking) each owned by named, cited, tested units.
- **Action required before any stop/reboot: commit the board** (`blackboard/` is the only recoverable
  record; per the project's own rule a parked or lost board without a commit cannot be rebuilt).

## 6. Process state at report time

Watchers 0, billed sessions 0 (verified), queue stable at 231 across repeated samples, `parks 0`,
`error/ 0`. First run this session in which the full path
**seed → discovery → mapping → strategy → specs → scaffold → planner wave → 231-task queue**
completed with no park, no leaked billed session, and every problem class from the earlier audits
closed by measurement rather than by opinion.
