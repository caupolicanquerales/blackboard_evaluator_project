# TDD AUDIT REPORT — the green→refactor→assembly TDD machine and its five agents

**Verdict: the process is correct, bounded and event-driven — the design is sound.** One medium
diagnosability gap and one low-severity invariant drift (below); nothing that corrupts code,
loops forever, or bills unbounded.

Method: re-read the five execution watchers (`agent-tester`, `agent-coder`, `code-weaver`,
`agent-evaluator`, `agent-assembly`) plus their two deterministic peers (`ast-extractor`,
`green-gate`), the shared engines they stand on (`_stage_agent`, `_tool_agent`, `tdd_stage2`,
`tdd_engine`, `red_guard`, `attempt_ledger`, `lifecycle`, `test_gate`), and the skills each loads
(coder/tester/assembly frameworks + the three writer scripts). All claims below are from the
current code; **[V]** = traced to a specific line. Test state: `./mvnw` gauntlet pins green.

## 0. Short answers

- **Is the TDD loop real TDD?** Yes — a strict red→green→refactor per unit. The red is *proved*
  (engine re-runs the frozen test), the green is *gated* (the frozen test re-run on the woven
  tree), the refactor is *re-greened both sides*. The judged never edits the judge: the coder
  cannot touch the test that gates it.
- **Can it loop forever?** No. Every path is capped (attempts 3, informed grants 3, sessions 8,
  reopens 2, free weave-bounces 2), and a repeated failure signature ends a unit early.
- **Is it event-driven (no orchestrator)?** Yes. Nothing calls anything. Each artifact
  (payload → weave → verdict) wakes its own watcher; the tools are watchers too.
- **Problems?** Two worth noting: (P1) a healthy unit can be held *indefinitely and silently*
  beside a quarantined sibling, and (P2) the "green-gate is the only writer" invariant is
  technically breached by the coder's no-payload path. Neither loses work or bills unbounded.

## 1. The process as implemented

One business obligation = a **triple** of tasks pinned to ONE `ast_hints` contract table —
stage 1 (test), stage 2 (code), stage 3 (refactor) — then stage 4 (assembly). The green phase is
event-driven; each step is a board artifact with its own watcher.

```mermaid
flowchart TD
  T1["<b>agent-tester</b> (LLM, s1)<br/>writes the failing test"] --> SEAL["<b>engine red_guard</b> ($0)<br/>scope-enforced · vacuity-linted<br/>re-run · sealed test_sha256"]
  SEAL --> AST["<b>ast-extractor</b> (tool)<br/>ast-context/T1.json from real tree<br/>+ the test read as AST"]
  AST --> T2["<b>agent-coder</b> (LLM, s2)<br/>writes coder-changes/T2.json ONLY<br/>— never touches source"]
  T2 --> WEAVE["<b>code-weaver</b> (tool)<br/>splices payload → tree<br/>weave-results/T2.json"]
  WEAVE -->|"payload_invalid<br/>(≤2 free bounces)"| T2
  WEAVE --> GATE["<b>green-gate</b> (tool)<br/>frozen test on the woven tree<br/>green-verdicts/T2.json"]
  GATE -->|"red (budget left)"| T2
  GATE -->|"green"| DONE[("complete/")]
  DONE --> T3["<b>agent-evaluator</b> (LLM, s3)<br/>refactor, re-greened both sides"]
  T3 --> T4["<b>agent-assembly</b> (LLM, s4)<br/>boot gate + structural probes"]
  T4 --> TERM["terminal suite at every exit<br/>[tree] GREEN · RED · NEVER-BOOTED"]
```

The step-by-step guarantees:

- **Red is the engine's proof, not the tester's.** `red_guard` confines the tester to test files,
  rejects vacuous tests (no-assert / always-true / skipped), re-runs the suite itself, and freezes
  a copy of the test under `snapshots/frozen-tests/`. A lost red is re-derived at $0.
- **The coder is session-only and writes a payload, never source.** It is the only *paid* step of
  the green phase. The weaver owns the tree; the coder's `coder-changes/<T2>.json` is a request.
- **The weaver fails closed and routes by typed `errorCode`** (never prose): a bad payload bounces
  the coder free (capped), an environment fault parks as `blocked` and charges nobody.
- **The green gate is the arbiter.** One frozen-test run per tree fingerprint decides; verdicts are
  memoized in `gate-cache/`. It is the only writer of the `complete/` move.
- **Refactor keeps the contract.** The evaluator may not touch tests/manifests; the engine
  re-runs the frozen test on the refactored tree and reverts the refactor if red.
- **Assembly is gate-only.** A boot claim is never trusted; the engine re-runs the scaffold smoke
  test with structural probes (composition-root visibility, request-path evidence, config shape).

## 2. The seven watchers and their skills

| Watcher | Kind | Stage | Session writes | Its skill(s) | Verification |
|---|---|---|---|---|---|
| `agent-tester` | LLM | 1 | the failing test (+ red record) | `tester-framework/<lang>-<fw>` e.g. `java-junit5`; writer `writer-red-phase` | `red_guard` re-runs & seals |
| `ast-extractor` | tool | — | `ast-context/<T1>.json` | — (deterministic) | input-sha gated |
| `agent-coder` | LLM | 2 | `coder-changes/<T2>.json` **only** | `coder-framework/<lang>-standard-best-practices` then `<lang>-<fw>`; writer `writer-coder-changes` | schema-validated; weaver+gate |
| `code-weaver` | tool | 2 | `weave-results/<T2>.json` | — (the Java weaver jar) | typed outcome; fail-closed |
| `green-gate` | tool | 2 | `green-verdicts/<T2>.json` + `complete/` | — (deterministic) | frozen test re-run |
| `agent-evaluator` | LLM | 3 | `evaluate-results/<T3>.json` | `coder-framework/<lang>-<fw>`; writer `writer-evaluate-results` | engine re-greens both sides |
| `agent-assembly` | LLM | 4 | (report only) | `assembly-framework/<key>` (springboot/fastapi/nestjs) | `assembly.gate` boot gate |

**Skills, one home each.** Framework knowledge lives only in `SKILL.md` files (`coder-framework`,
`tester-framework`, `assembly-framework`); the three `writer-*` entries are bare scripts invoked by
the exact path given in the agent's TOOL PATHS block (they need no SKILL.md — the profile names
them). Stack words live in `tech-stack/*`. The agents never browse for skills; a missing
`<lang>-<fw>` overlay degrades to the language-only skill or reports and stops.

**Two execution paths, by design.** Stages 1, 3, 4 run one claimed unit through
`tdd_engine.drain_queue` (restricted to `args.stage` + `args.only`, one session under a per-project
lock). Stage 2 is **event-driven**: `agent-coder` bypasses `drain_queue` and calls the backend
`invoke` directly, because its downstream (weave, green) are separate tool watchers, not in-process
calls. The paths share the same safety (`lifecycle.session_block/record_session`,
`red_guard.enforce_scope`, per-project `stage-project` lock) — the coder's bespoke `_session` is a
faithful subset of the engine's, scoped to "produce a payload."

**The attempt ledger (`tdd_stage2.charge_failure`)** is the loop bound in one place: attempts are
per **contract** (a moved contract resets the memory), a failure whose digit-normalized signature
repeats a recorded one ends the unit early, and informed grants are capped and enforced at charge
time so no restore path bypasses them.

## 3. What makes it trustworthy

- **The judged can't edit the judge.** The coder/evaluator are scope-checked; any non-test edit is
  reverted, any test tamper is restored from the frozen copy. The frozen test is the single gate.
- **Typed, not prose.** Weaver outcomes (`applied|no_op|payload_invalid|rejected_charged|blocked`)
  and gate verdicts (`green|red|deferred|quarantined`) are machine fields that route the next wake;
  nothing parses English to decide.
- **Fail-closed and $0 arithmetic.** Ids, red re-runs, AST contracts, seam analysis, caps: done
  between sessions at no cost. A tool crash parks the key; it never kills the watch loop.
- **Quarantine never holes the tree.** A proven-harmless payload stays woven (with a disclosed
  note) so peers' imports don't dangle; a revert that would hole a file names its consumers and
  reopens their owners.

## 4. Problems found

### Medium

| # | Problem | Evidence | Direction |
|---|---|---|---|
| P1 | **A healthy unit can be held indefinitely and *silently* beside a quarantined sibling.** `green-gate` defers (obligation `None`, not even a wake) while any same-domain sibling is unwoven *or* quarantined with its payload discarded (`_sibling_payloads_pending` counts `error/` T2s too). The hold is semantically right — the quarantined sibling's frozen test keeps the module uncompilable — but `green-gate` defines **no `blockers` override**, so the healthy unit surfaces no reason: it just stays "queued". If the sibling is `exhausted` (8 sessions spent), the hold is permanent and no bounded rung lifts it. | **[V]** `watchers/green-gate.py` obligation returns `None` on `_sibling_payloads_pending`; `grep -c "def blockers"` → 0. `_pending.py` `error/` loop adds quarantined payloadless ids. | Add a `blockers(key)` naming the pending/quarantined sibling(s) so the unit parks *with a reason* (`awaiting sibling T2-x (quarantined)`), and let `status.py`/`doctor.py` surface it. Consider an operator verb to release a domain once a sibling is terminally `exhausted`. |

### Low

| # | Problem | Evidence | Direction |
|---|---|---|---|
| P2 | **The "green-gate is the only writer" invariant is technically breached.** The documented invariant (`green-gate.py:12–13`, `tdd_stage2.py:10`) is "the only writer of the `complete/` move and of the attempt charge." But when a coder session writes no payload (or re-submits an unchanged one), `agent-coder` calls `charge_failure` (which writes `consumed` + `lifecycle.record_charge`) and `write_verdict("red")`. Two writers now touch the attempt ledger / green verdicts for stage 2. No double-charge in practice (they charge *different* failures), but the invariant is stated and violated. | **[V]** `watchers/agent-coder.py:120,124` vs `green-gate.py:13`. | Either scope the claim to "only writer of the `complete/` move" (accurate), or move the coder's no-payload charge behind `green-gate` so one role owns the ledger. Document which. |
| P3 | **Skill / writer packaging is uneven.** `coder/tester/assembly-framework` have `SKILL.md`; the three `writer-*` "skills" are bare scripts with no `SKILL.md`. Consistent with the design (writers are path-invoked), but a reader expecting a uniform skill folder will be surprised. | **[V]** `.opencode/skills/read-write-file-ddd/writer-*/` contain only `*.py`. | Cosmetic: note in the profile that writer-* are scripts, or give them a one-line `SKILL.md`. |

## 5. What is solid (keep as-is)

- **The event chain** (coder→weaver→green-gate) with typed routing and free bounce caps.
- **The red guard** — scope confinement, vacuity lint, engine re-run, frozen copies.
- **The attempt ledger + lifecycle caps** — per-contract attempts, repeated-signature early exit,
  informed grants enforced at charge time, `MAX_SESSIONS_PER_TASK` lifetime ceiling. Everything is
  bounded; a retry storm is structurally impossible.
- **The wave gate** — one gate run per tree fingerprint, verdicts memoized, deferral until the
  domain is woven (correct: Surefire compiles the whole module).
- **The tool isolation** — `code-weaver`/`ast-extractor`/`green-gate` are model-free `ToolAgent`s;
  one claim = one unit; a tool crash parks, never propagates.
- **Refactor/assembly audited by the engine**, not self-reported; both re-gate before accepting.

## 6. Bottom line

The TDD process is genuinely TDD, genuinely event-driven, and genuinely bounded. Across the five
agents and their skills there is **no correctness defect**: no step trusts a self-report, the judged
never edits the judge, and no path can loop or over-bill. The two issues are operational polish:
**P1** (surface *why* a unit is held beside a quarantined sibling, and give the operator a bounded
release when that sibling is exhausted) and **P2** (reconcile the "only writer" invariant with the
coder's no-payload charge). Neither blocks a release; P1 is the one worth fixing before a long
unattended run, because today it is the single way a healthy unit can look "stuck" with no
diagnostic pointing at the real cause.
