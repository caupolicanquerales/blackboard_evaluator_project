# Audit — generated tasks (seed 004, `ai-chat-agent`, Python/FastAPI)

**Date:** 2026-12-29
**Scope:** the queue emitted by `agent-planner-architect` for `seed/004_description.md`
(Python 3.11+ / FastAPI / LangChain-LangGraph deep-agent), domain `ai-chat-agent`.
**Board at analysis time:** queue **183** (T1×61, T2×61, T3×61) · complete T0×6 + strategy +
security/perf/AI specs · error 0 · parked 0 · red-phase 0 · green-verdicts 0.
**Method:** read-only machine cross-join of every queue record against the strategy, context map,
security/performance/AI specs, the seed 004 rules, and the engine's own schema law
(`witness/task_contract/task_identity.py`), plus the ledger (`blackboard/ledger/swarm.jsonl`) and the
scaffolded `projects/ai-chat-agent-service/.../requirements.txt`. No task or code was modified.

> This is the **first run on the new Python/FastAPI planner skills** (commit `f3fddd9`), so it is a
> different artifact from the seed-003 Java queue covered by `AUDIT-2026-12-28-generated-tasks.md`.
> The queue is **structurally sound** (it passes every hard engine gate), but the audit finds a
> **reproducibility hole and two concretization gaps** that the gate does not catch — because in one
> case the gate law was relaxed to let the wave pass. They share a single root cause (§4).

---

## 0. Executive summary

| area | verdict | evidence |
|---|---|---|
| Queue graph legality | **CLEAN** | 0 dangling deps, 0 cycles, 0 self-deps, 0 stage-order violations, 0 unbound sibling anchors |
| Record schema / typed tables | **CLEAN** (as emitted) | 0 illegal `ast_hints` keys in the final queue; all typed tables well-shaped |
| stage/agent/kind + twin pairing | **CLEAN** | 61/61/61 tester/coder/evaluator; every T2 has a T3; T1↔T2 twins carry one interface table |
| Seed-rule functional coverage | **CLEAN** | 5-tool cap, 30 s deadline, 12-msg / 16 000-token window, SSE, cancellation, append-only, redaction, summary — each owned by named units; config values seeded |
| Offline-model-port invariant | **CLEAN** | stub + real adapter drafted (`OfflineChatPort` T2-028, `OfflineSummaryStub` T2-042, ports T2-041) |
| **Concrete dependencies** | **BROKEN** 🔴 | JWT / AEAD / password-hash / LLM-provider SDKs are planned as code but named by **no artifact**; `requirements.txt` omits them |
| **Planner stability** | **DEGRADED** 🟠 | **46 plan-refusals** across two waves, one **SIGTERM**; ~22 unit-pairs emitted illegal `ast_hints` keys before being forced out |
| **Security claim tables** | **INCOMPLETE** 🟠 | SI-03 / SI-09 / SI-16 carried in prose only, absent from `ast_hints.security`; `installs`/`files` tables unused (0 records) |

The queue will drain *mechanically*; it will **not** build reproducibly, and three security proofs and
the runtime dependency set are under-determined.

---

## 1. What is clean (so the problems are precisely bounded)

Measured against the engine's own minimal gate and cross-joined to the specs:

- **Graph:** all 183 `dependsOn` refs resolve in queue∪complete; acyclic; every stage-1 test depends
  only on stage ≤1 (so the red-first ordering is executable); no unit depends on its own twin upward.
- **Schema:** the emitted records contain **only** keys in
  `{package,implements,dependencies,methods}` ∪ `{meters,routes,config,test_rows,files,security,installs}`.
  The `ai` / `performance` / `uses_config` keys seen in the ledger were repaired *before* emission.
- **Shared literals:** each of the 8 meters has exactly **one** stage-2 owner; each of the 3 HTTP
  routes (`POST /chat/sessions`, `POST …/messages`, `GET …/messages`) has exactly **one** `serves`.
- **No ghost citations:** all 28 distinct spec `ref`s cited by units resolve to a real row in
  security/perf/AI specs.
- **AZ cross-owner law:** all 7 owned `owner-and-tenant` authorization rows are carried by a stage-1
  `test_rows` cross-owner case (the two batch-tier refusals AZ-04/AZ-07 were fixed before emit).

This is exactly the surface the minimal gate was designed to certify — and it works.

---

## 2. Problem clusters (symptom → evidence → root cause)

### P1 🔴 — Concrete dependencies are never named; the manifest is placeholders; `requirements.txt` is under-declared (REPRODUCIBILITY BREAK)

**Symptom.** The build manifest task **T0-006** (`export: build-manifest`, `complete/`) carries
`build_coordinates` whose values are **prose placeholders and malformed cells**, not packages:

```
"langchain-<provider>"                      ← provider SDK never chosen
"declared deep-agent package"               ← placeholder
"declared LangGraph checkpoint-store package"
"JWT/OAuth package explicitly selected by strategy"   ← strategy never selected one
"password-hashing package explicitly selected by strategy"
"AEAD/encryption package explicitly selected by strategy"
"pydantic` / `pydantic-settings"            ← two packages + backticks in ONE coordinate cell
"pytest`, `pytest-asyncio`, `httpx"         ← same
```

**Evidence — downstream consequences.**
- The scaffolded `projects/ai-chat-agent-service/projects/ai-chat-agent/requirements.txt` contains
  `pytest fastapi uvicorn pydantic pydantic-settings sqlalchemy aiosqlite alembic langchain langgraph
  sse-starlette pytest-asyncio pytest-timeout httpx` — but **no JWT library, no AEAD/encryption library,
  no password-hash library, no `langchain-<provider>` SDK** (verified by token scan: zero hits).
- Code units nonetheless require them: `BearerTokenVerifier` (**T2-008**, **T2-023**, **T2-058**) must
  "verify signature, issuer, audience, expiry, algorithm and clock skew"; **T2-020/T2-021** audit +
  custody units; **T2-041** "one LangChain **provider** adapter"; security spec secrets **SD-01/02/03**
  and invariant **SI-20 credential-rotation** presume crypto primitives.
- The structured `ast_hints.installs` field — the machine's *only* lawful home for "mechanism this unit
  installs" (settings.py:368) — is **empty on all 183 records**, so the gap is invisible to the typed tables.

**Process trace (ledger).** T0-006 was `refused` at 17:56:28 — *"the promised build coordinates are not
all in the build file … the session reported success without delivering it"* → `parked` 17:57:00 →
`unparked` 18:07:53 with the note *"defect was in the code: the manifest law promised word-shaped table
cells as literal coordinates; queue+gate now judge by shape (MB1/MB2 pinned)."* The container was
re-run and the queue re-emitted.

**Root cause.** The strategy's `tech_stack` block names **only** `language: python 3.11+` and
`framework: fastapi`. It *does* concretely resolve persistence (drivers → SQLAlchemy 2.x / aiosqlite /
alembic, and those **are** in requirements.txt) and the agent *framework* (`GAP:agent-framework →
LangGraph`). But it **never resolves the security mechanism or the LLM provider** — the security spec
correctly defers the mechanism ("*how* the service recognizes a signed-in person is for the system to
design"), and **no downstream artifact performs that concretization step**. The manifest builder then
copied the strategy's prose table cells verbatim as `build_coordinates`, and when the gate caught the
resulting mismatch, the **law was relaxed to tolerate placeholders** instead of forcing the strategy to
name the packages. Net effect: the plan is *build-ambiguous*. When the drain implements
`BearerTokenVerifier`, the coder must invent a JWT dependency the manifest never sanctioned — the
"pair no payload can satisfy" failure mode that rule (z) exists to prevent, relocated one layer up to
the manifest.

**Fix direction.** (a) Give the strategy a `tech_stack.dependencies` set resolved by the architect to
*concrete, named* packages for every declared capability (bearer proof, AEAD custody, hashing, provider
SDK), reusing the same resolution path that already names SQLAlchemy. (b) Require every unit that
discharges a crypto/credential/AI-provider capability to populate `ast_hints.installs` with the named
mechanism, and add an emit gate: **an `installs` token must exist in the manifest coordinates.**
(c) Reverse the shape-judging relaxation for placeholder cells — a word-shaped cell is a *refusal to
concretize*, which is precisely what the gate should catch, not excuse. (d) Reject multi-package /
backtick-mangled coordinate cells at manifest build (one package per row).

---

### P2 🟠 — Planner repeatedly invented illegal `ast_hints` keys (46 refusals, one SIGTERM)

**Symptom / evidence (ledger).** 44 of the 46 `plan-refusal` events are schema `validate` failures of the
form *"ast_hints keys must be from […], got ['ai'] / ['ai','uses_config'] / ['performance']"*, on
~22 unit-pairs (e.g. T1-006/008/010/011/012/013/014/015, and in the re-run T1-040/042/043/044/045/046/047/048/049)
concentrated in the **conversation-memory** and **chat-history-log** contexts. The first wave was then
`interrupted` (SIGTERM, 17:58:07); the whole first tier was relaunched (18:07:53) and the second wave
repeated the same three illegal keys before finally emitting clean drafts.

**Root cause.** A **model-schema mismatch amplified by brand-new skills.** The planner brief hands the
agent three conceptual domains (security / performance / AI) with rich capability + dependency tables, but
the engine's task schema is a *closed, flat* `ast_hints` with no `ai`/`performance` keys — AI and perf
duties must ride inside the existing `config` / `meters` / `installs` tables. The model, mirroring the
domain vocabulary, invents top-level buckets (`ai`, `performance`) and an invented relation (`uses_config`).
The commit that introduced the Python skills (`f3fddd9`) is the same generation, and the skill/brief does
not carry the closed-key constraint sharply enough (or negatively: "there is no `ai` key — AI duties go in
`config`/`installs`"). Cost: a doubled wave, ~46 repair-refusals, and a billed SIGTERM for what the Java
queue already got right.

**Fix direction.** State the closed key set as a hard invariant in the planner skill with a *counter-example*
("never emit `ai`/`performance`/`uses_config`; express an AI duty as a `config` row + an `installs` token"),
and surface the three illegal-key classes with a fix-recipe in the refusal text (as the seed-003 fixes did
for anchors). This is a data/brief fix, not an engine change.

---

### P3 🟠 — Security claim tables are under-populated (prose/typed dual-write drifts silently)

**Evidence.** The security spec has 20 invariants (SI-01…20). 17 are cited by a unit's structured
`ast_hints.security` table; **SI-03 (bearer-jwt-proof), SI-09 (Conversation Memory log-redaction),
SI-16 (Chat History log-redaction) are cited in prose only** — e.g. T2-008 intent says *"capability
bearer-jwt-proof … SI-03"* and T2-055 says *"covers SI-16"*, but their `security` tables omit the ref.
Separately, `test_rows` carries `case:"cross-owner"` against **SI** refs (SI-01, SI-15) and **AZ** refs
interchangeably, while the cross-owner law is defined over the AZ matrix only.

**Root cause.** The typed fields were introduced to *replace* prose, and the code comment says the gates
"read it FIRST, the prose regex second" — but the **invariant-claim channel is advisory**: `_security_advice`
(`witness/task_creation/task_queue.py:41-47`) only prints `[advice] …` and its guard reads *"advice must
never stop an emit"*. Only the AZ cross-owner rule is a hard emit refusal. So a unit that dual-writes inconsistently passes:
the table quietly loses three proofs, and any future invariant→unit join done on the table (not prose)
falsely reports them unenforced — contradicting the seed-003 audit's own "20/20 claimed" bar. The mixed
SI/AZ `test_rows` spelling is the same missing-canonical-form issue.

**Fix direction.** Promote the SI/duty claim channel from `[advice]` to at least a loud, pinned signal, or
add a batch-tier check: every security invariant whose `owner_context` matches a context that emitted
units must be table-claimed by ≥1 unit in that context. Pick one canonical `test_rows.ref` form (AZ for
the cross-owner law; SI separately if it means something) and refuse the other.

---

### P4 (governance meta-finding) — refusals are being resolved by *relaxing laws*, not by *fixing sources*

**Evidence.** The T0-006 park was cleared by rewriting the manifest gate to "judge by shape" so
placeholder cells no longer fail (§P1). The planner wave spent ~46 refusals and a full re-run to force
out schema violations the brief should have prevented at the source (§P2). This is the same failure mode
the prior audits named ("too complicated to fix," "no merge without a case"): a hard, cheap, early signal
is converted into a soft, late, or silent condition rather than pushing correctness upstream. The
`gauntlet`-coverage gaps recorded in `AUDIT-2026-12-28-task-generation.md` §5 (G1–G8) mean several of
these relaxations now land **without a mutation-proven pin** that would go red if the underlying law is
wrong — so the relaxation can hide a real defect rather than a mere format mismatch.

---

## 3. Per-context inventory (for orientation)

| context | stage-2 units | seed rules anchored |
|---|---|---|
| Turn Orchestration | 24 | 5-tool cap (T2-032), 30 s deadline, SSE send route (T2-025), cancellation (T2-016/017), offline port (T2-028) |
| Conversation Memory | 13 | 12-msg window, 16 000-token limit, rolling summary (T2-048/049) |
| Chat History Log | 12 | append-only + dedup (T2-052/060), reload GET (T2-061), redaction (T2-055) |
| Chat Session Ownership | 10 | open POST (T2-012), bearer verify (T2-008), ownership verdict (T2-010), 403 |
| root/shared (settings, app) | 2 | config seeding (T2-001), composition root (T2-002) |
| **total** | **61** | |

---

## 4. The single root of the problem

> **The pipeline systematically fails to *concretize* the architect's rich domain concepts into the
> engine's closed machine-readable vocabulary — and it compensates for that failure by relaxing the gate
> laws instead of performing the missing concretization step.**

Every cluster is one facet of that:

- **P1** — capabilities (bearer proof, AEAD, hashing, provider) and packages are left as *unbound tokens*;
  the concretization step (strategy → named package → manifest coordinate → `requirements.txt` → `installs`
  table) is skipped for the security/provider libraries, then the gate is loosened so the skipped step no
  longer fails. Framework/persistence prove the step *can* work; security/provider prove it isn't *required*.
- **P2** — the model tries to express domain *concepts* (`ai`, `performance`) that the schema cannot
  represent, because the brief does not force those concepts into the closed slots (`config`/`meters`/`installs`).
- **P3** — a concept carried in prose (`SI-xx`) is not forced into its typed table, because the table is
  advisory; concretization into the machine field is optional.

The queue is legal *by construction of the minimal gate*, but the minimal gate deliberately refuses to
judge *meaning*. Meaning lives in the strategy/specs and in the concretization step — and that step is
where these defects originate.

---

## 5. Prioritized recommendations (generic; no seed/stack values baked in)

**P0 — close the reproducibility hole (P1).**
1. Add `tech_stack.dependencies[]` to the strategy schema, **resolved by the architect to named packages**
   for every capability token that presumes an external mechanism (bearer proof, AEAD custody, hashing,
   provider SDK), mirroring the path that already names the persistence driver. Refuse a capability whose
   mechanism remains a "to-be-selected" placeholder.
2. Populate `ast_hints.installs` on every unit discharging such a capability, and add an emit gate joining
   `installs` token ↔ manifest `build_coordinates` ↔ `requirements.txt` (one package per coordinate cell;
   reject multi-token / backtick-mangled cells at manifest build).
3. Re-tighten the manifest law for *placeholder-shaped* coordinates ("package explicitly selected by…",
   `<provider>`), while keeping the shape fix for genuinely stack-shaped cells.
4. Re-seed `requirements.txt` so it declares the resolved set before the drain starts.

**P1 — stop the planner inventing keys (P2).**
5. Put the closed `ast_hints` key set in the planner skill as a hard invariant **with negative examples**
   and the redirect for each domain (AI/perf duties → `config`/`meters`/`installs`); emit a fix-recipe in
   the refusal text. Re-run once; expect zero `ast_hints keys must be from` refusals.

**P2 — make claim tables authoritative (P3).**
6. Promote the SI/duty invariant-claim check from advisory to a pinned signal (or a batch-tier refusal
   scoped to `owner_context`), so a proof cannot live only in prose.
7. Canonicalize `test_rows.ref` (AZ for the cross-owner law) and refuse the mixed SI/AZ spelling.

**P3 — restore the net (P4).**
8. Re-pin the laws touched by the shape-judging relaxation (manifest gate MB1/MB2, claim-table joins) with
   mutation-proven gauntlet cases, per the project's own "no merge without a case" rule — otherwise the
   P0 fixes land unguarded.

---

## 6. Bottom line

The generated queue is **structurally correct and drainable**: graph, schema, typed tables, twin pairing,
meter/route ownership, no ghosts, and the seed 004 rules are each owned by named, tested units. The gate
that guarantees this is working as designed.

The defects are all in what that gate *deliberately does not judge* — **meaning and concretization**:
the build is **not reproducible** because the security and LLM-provider libraries were never named by any
artifact and the manifest still carries their placeholders (P1, 🔴); the planner burned two waves and a
SIGTERM emitting concepts the schema cannot hold (P2, 🟠); and three security proofs plus every unit's
`installs` set are under-specified because the typed claim tables are advisory (P3, 🟠). All three trace to
one root: **the pipeline skips the concretization step from domain concept to closed machine vocabulary, and
has been absorbing the fallout by loosening gate laws rather than by doing the step (P4).** Fix the
concretization step (strategy dependency resolution + mandatory `installs` + a manifest join that refuses
placeholders), re-pin the relaxed laws, and the same queue will be not just legal but *buildable*.
