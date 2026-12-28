# Audit — the TDD drain: session-policy false-positive kills and the uniform-quarantine amplifier

**Date:** 2026-12-28
**Status:** DIAGNOSIS ONLY — no code changed, process stopped, no billing.
**Scope:** first execution of Part 2 (the TDD machine) against the regenerated 231-task queue
(`seed/003_description.md`, domain `ai-chat-agent`, github backend).
**Board at stop:** queue 199 · complete 14 · **error 28** · parked 4 · red-phase 6 · ast-context 5 ·
coder-changes 2 · weave-results 1 · green-verdicts 0.

> Headline: **the TDD machinery works** — testers sealed reds, the AST extractor produced contracts,
> a coder payload wove into the tree — but the session-policy enforcer killed 4 billed sessions on
> shell forms that execute **no forbidden capability**, and the drain's blast-radius law turned those
> 4 false positives into **28 quarantined records**. Two laws, one each in the matcher and in the
> cascade, are the roots. Neither involves the model's competence, the seed, or the stack.

---

## 1. What the run proved works (before the failures)

- Full stage pipeline executed end-over-stage within 5 minutes: 6 sealed red records, 5 AST
  contracts extracted, 2 coder payloads, 1 tree weave — the `tester → red_guard → ast-extractor →
  coder → weaver` chain is live and interacting with the real jar tooling.
- Designed guard behaviours observed working: the tester reported a **plan hole**
  (`ast_hints … names no accessors`) instead of inventing one; `_ensure_task_parent` pre-created
  test package folders; role parks recorded `blocked until …` on quarantined units (no spin).
- The queue itself caused zero failures: no refusal came from record schema, ids, graph, or the
  contract tables. All 28 errors trace to the four events below.

---

## 2. The failure inventory: 28 = 4 root kills + 24 transitive cascade victims

### The four roots (verbatim `error/` records)

| unit | killed command (reason, verbatim) | what it was doing |
|---|---|---|
| `T1-001` | `command outside the agent-tester allowlist: R=/home/…/blackboard_evaluator_project` | assigning a **shell variable** (executes nothing; the next segment `python3 $R/…run-test-tool.py` does match the allowlist) |
| `T1-012` | `command outside the agent-tester allowlist: python3 - <<'E'` | a **heredoc** — `_segments` splits on newlines, so every body line became its own "segment" and none can match; a heredoc is a guaranteed kill |
| `T2-003` | `command outside the agent-coder allowlist: rm /tmp/T2-003.json` | deleting **its own scratch file in `/tmp/`** — the same path that `>` and `mkdir` are blanked for via `_write_allowed` |
| `T2-004` | `agent-coder may not write /home/…/.copilot/session-state/<id>/files/T2-004.json` | touching the **Copilot CLI's own session-state store** — runtime plumbing, not a project capability |

### The cascade

`quarantine_dependents` (`witness/tdd_engine/_grants.py:73`) sends **every transitive dependent** of
an errored unit to `error/` with `dependsOn <source> not resolvable in queue or complete`
(`:85`), iterating through victims as new sources. Measured victim counts by root subtree:
`T2-004→4, T2-011→3, T2-025→2, T2-013→2, T2-008→2, T1-001→2, T1-012→2`, the rest 1 each —
**24 victims, 0 of them failed anything of their own.**

---

## 3. Root A — `witness/session_policy.py`: a syntax jail where a capability law was intended

The module's own contract (`:1-8`): decide "whether the stage agent **may do it**" per tool call.
But the matcher (`_shell`, `:138`) requires every top-level segment (`_segments`, `:46`) to
`fullmatch` one of three regex families (`_SHELL_ALLOW`, `:26`: read-only verbs, the two or three
engine scripts). Anything shaped differently — assignment, heredoc body, delete, CLI state — is
refused **form over function**.

This is a known, twice-acknowledged bug family **inside this very file**: the `cd` comment
(`:29-33`) and the quote-aware `_segments` docstring (`:49-57`) both describe the exact same
consequence — *"the session is killed for doing nothing the law forbids, and the quarantine cascades
every dependsOn descendant of the unit into error/"*. The quoting case was fixed; the **assignment,
heredoc, delete, and CLI-state cases were not**, and they are what drained the first four units of
this run.

Why each root class grants **no capability** (the security argument for tolerating it):

1. **Pure `NAME=value` segments** execute nothing. An *inline* prefix (`PATH=… python3 …`) can
   change execution semantics — the fix must distinguish, see §5.
2. **Heredoc bodies** are arguments to the command head; if the head (`python3 <allowed script>`)
   is allowed, the payload text is data — exactly the same way a quoted `grep -E 'a|b'` argument is
   data after the quoting fix.
3. **`rm` inside `_write_allowed` scope** — `/tmp/` scratch, the unit's own sealed-red area. The
   module already declares shell-write is *"one predicate with the write-tool law"* (`:84-87`);
   delete was simply never wired to that predicate.
4. **`~/.copilot/session-state/`** is the backend CLI's private store; permitting it cannot touch
   the tree, the board, or the tests — it is the same reasoning that already whitelists `/tmp/`.

## 4. Root B — `witness/tdd_engine/_grants.py`: uniform blast-radius for heterogeneous failures

Subtree quarantine is a *good* design: doomed dependents must not burn sessions. The defect is that
it does not classify **why** the root errored. The module already contains half of the classifier —
`_source_is_proven_poison` (`:53`) distinguishes `WOVEN-CLEAN` reverts and `dependsOn`-victims from
real tree poison before deciding rollbacks — but `quarantine_dependents` applies the same
transitive-amnesty-none rule for every `error/` arrival, including a **policy false positive**: an
engine-side kill that says nothing about the unit's plan.

Consequence measured: one matcher miss on one config unit (`T1-001`) vaporized 5 units; on one
test unit (`T1-012`), 3 — 28 records that a single retry after a law fix would bring back whole.
A blocker that was *killed by the guard* is recoverable (retry the root, hold the subtree meanwhile);
a blocker that *exhausted its TDD budget or produced a red verdict* is not — those deserve the
current cascade. Today both classes detonate identically.

## 5. Contributing (data side, not the root)

- The tester/coder briefs carry **long literal commands** (full repo paths repeated); the natural
  model reaction is to abbreviate (`R=…`, heredocs, scratch files) — the improvisation walks straight
  into the matcher. One profile line ("run the given commands verbatim; no shell variables, no
  heredocs") shrinks the surface, but it treats the symptom: the law must not kill capability-free
  forms even when agents do improvise.
- The stage-1 twin mirrors test-side `dependsOn` edges (T1→T1), which is correct for ordering but
  makes stage-1 subtrees wider — amplifying any single root kill's blast radius.

## 6. Impact accounting

- 4 killed sessions (≈4 premium requests) + up to 4 role parks holding the subtree chains.
- 28/231 records quarantined **without ever executing their obligation** — 12% of the drain's
  first day, all of it recoverable.
- The green-verdict counter never reached 0→1 before the stop: the one unit that made it through
  weave (`weave-results 1`) was not yet gated; no evidence any gate verdict would fail — the loop
  died upstream of the judges.

## 7. Fix directions (generic; mutation-proven pins to accompany)

**A. `session_policy.py` — judge capability, not syntax (the matcher keeps every tooth):**
1. Treat a segment consisting **only** of `NAME=value` tokens as a no-op (allow); for inline
   prefixes (`VAR=v cmd…`), allow only with an **exec-semantics deny-list** (`PATH`, `LD_PRELOAD`,
   `LD_LIBRARY_PATH`, `PYTHONPATH`) and then judge the remaining command against the same
   allowlist — no command ever passes that `python3 watchers/board.py --emit` style strings could
   not already pass.
2. Make `_segments` **heredoc-aware**: mask the body between `<<[-]DELIM … DELIM` (the head still
   must fullmatch), exactly as it already masks quoted arguments.
3. Wire `rm [-f] <paths>` to the existing single write predicate: allowed iff every target passes
   `_write_allowed(agent, path)` — the same sentence that governs `>` and `mkdir`.
4. Exempt the backend's own state root (`~/.copilot/…`, and the opencode equivalent) from
   `_write_allowed` refusals — runtime plumbing, like `/tmp/`.

**B. `_grants.py` — classify before cascading:** when the blocker's recorded error starts with
`agent killed by the session policy` (an engine-side verdict, already a stable prefix in the
record), dependents are **held/blocked, not quarantined**; `board.py retry <root>` then re-admits
the whole subtree. Reserve transitive quarantine for plan/verdict/budget failures (the class it was
designed for).

**C. Pins (repo rule: no merge without a case):** extend the session-policy layer with
mutation-proven cases per class — assignment-only segment passes, `PATH=…` prefix refuses, heredoc
into an allowed script passes / into an unallowed command refuses, `rm /tmp/…` passes /
`rm blackboard/queue/…` refuses, session-state write passes / project-source write still refuses;
and a `_grants` pin: a policy-kill root leaves its dependents blocked (not in `error/`), a budget
failure root still cascades. Reverting any clause must turn exactly its pins red.

**D. Recovery runbook (after A+B):** `python3 watchers/board.py retry <the 28 ids>` (no
`--override-budget` — the cascades burned none), `unpark` the 4 role parks with a note, relaunch
the 7 drain watchers; the 199 queued units are untouched and the on-disk tree is clean of the killed
sessions' effects (the engine's scope guards reverted what the killed calls changed).

---

## 8. What is NOT the problem

- Not the models: all four killed agents attempted lawful, in-scope work.
- Not the regenerated queue: zero errors from schema/ids/graph/anchors/test_rows after the
  planner-side fixes.
- Not the tool watchers: `ast-extractor`, `code-weaver` produced correct artifacts on every unit
  they received (5 contracts, 1 weave).
- Not budget or attempt caps: nothing exhausted a lifecycle budget; the 28 quarantines are
  recoverable, not terminal.

The TDD process is **mechanically sound and one guarded-law refinement away from flowing**: fix the
matcher's four blind spots, teach the cascade the difference between *the guard was wrong* and
*the plan was wrong*, pin both, retry the 28 — and the loop closes to its first green verdicts.
