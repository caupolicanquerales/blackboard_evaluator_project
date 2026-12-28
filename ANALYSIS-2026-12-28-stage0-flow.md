# Analysis — the planner wave stalls on a huge draft-all-then-emit budget, and a stop leaks billed sessions

**Date:** 2026-12-28
**Status:** DIAGNOSIS ONLY — no fix applied.
**Seed under test:** `seed/003_description.md` (AI Chat Agent Service).
**Backend:** github (Copilot CLI 1.0.129). Live board: the repo `blackboard/` (in-tree default root).

> Progression this session, all re-confirmed GREEN on this fresh run (so they are **not** the issue now):
> stage-0 premature activation (**W0b/W0c**), first-tier carrier churn, the external-board `--add-dir`
> gap (**W0d**), the strategy prose-regex stall (block removed), and the stage-0 draft channel leaking
> to `/tmp/tasks` (`draft_dir()` now board-scoped to `blackboard/drafts/tasks`). On this run discovery
> and mapping each did **one session, zero refusals**, wrote into `blackboard/domain/` and
> `blackboard/context-map/`, `/tmp/tasks` stayed absent, and the strategy recorded DONE with no park.
> The cost has correctly migrated to the **planner** — which is where the two problems below live.

---

## 1. Symptom

The plan tier runs cleanly until the **planner**. Then a long stretch of very expensive sessions
bills while `blackboard/queue/` stays **empty** — the operator reads it as "huge tokens, nothing
happens, a bottleneck again." Separately, issuing a stop (`pkill` of the watchers) does **not** stop
the spend: the in-flight `copilot` agent sessions keep running and had to be killed by hand.

---

## 2. Problem A — a "stop" leaks billed sessions (the group-kill misses the real child)

After killing every `watchers/*.py` process, `pgrep` still found live headless sessions:

```
node  .../bin/copilot  -p "<planner prompt>" ... --output-format json
      .../copilot-linux-x64/copilot  -p "<planner prompt>" ... --output-format json
```

i.e. the billed `copilot` sessions **outlived the watcher stop** and kept consuming premium requests.

### Why the reaper does not reach them

The stop path relies on a death shim (`witness/agent_runners.py`):

- `adopt_child(process)` (line 35) registers the spawned CLI; on `SIGTERM/SIGINT/SIGHUP` the shim
  `_dying` loops the live children and calls `kill_child` (lines 65-67).
- `kill_child` (line 50) does a **process-group** kill: `os.killpg(os.getpgid(process.pid), SIGKILL)`
  (line 56) — "the CLI wrapper AND its native child".

The premise is that the wrapper and its native child share one process group. The copilot session is
launched with `start_new_session=True` (`witness/backends/copilot_backend.py` `_run_agent`), giving the
**adopted** pid its own group — and the `node bin/copilot` wrapper then spawns the native
`copilot-linux-x64/copilot` (the process that actually holds the API session) which lands in a
**different group**. A single `killpg(getpgid(adopted))` therefore kills the wrapper but not the native
child, which survives and keeps billing. The operator-facing consequence: the documented "STOP ALL
(`pkill -f "python3 watchers/"`)" (`WATCHERS.txt` §6) is not actually a stop; `doctor.py`'s
"billed sessions still running" line is the only warning, and nothing reaps them automatically.

This is generic: no seed/stack/model is involved — it is a process-tree lifecycle gap in the github
backend's stop path.

---

## 3. Problem B — the planner drafts everything before emitting anything

`blackboard/drafts/` held valid, board-scoped task drafts (so the draft channel works), but the batch
had not emitted, and the drafts are **large**:

| context | drafted task records |
|---|---|
| `turn-orchestration` | **40** |
| `conversation-memory` | 29 |
| `chat-session-access` | 12 |
| `chat-history` | 10 |
| `root-infrastructure` | claimed `clean` (draft-meta: `claim:"clean"`, `attempts:0`) |

Each context is one billed drafting session, and they are heavy:

```
"Blackboard Planning Architect" — turn 14, 15 tool calls, 4m42s, +248 lines (one context)
premium requests for the planner so far: 4 (one per context) and rising; queue: still empty
```

The wave shape is by design: the planner drafts **every** bounded context, then the engine
**claims each, wires the cross-context sibling anchors, runs bounded repair rounds, and emits the
whole batch once** at the very end (`README` "the wave"; `WATCHERS.txt` "the queue legitimately shows
only T0 while sessions bill"). Two facts make it feel like a bottleneck:

1. **All-or-nothing emit.** `T1–T4` appear only after the *last* context is drafted and the batch is
   clean. Until then `blackboard/queue/` is empty no matter how much has been billed — cost and
   visible progress are maximally out of phase. The one context already claimed clean
   (`root-infrastructure`) still emits nothing, because emission is a single batch gate.
2. **Very large per-context drafts.** A single bounded context drafting 40 task units (and its test/code
   twins) is the dominant token sink. Whether `turn-orchestration` genuinely decomposes into 40
   machine-checked units, or the planner is over-splitting under the (newly generic) contract shapes,
   is unbounded here — there is no per-context unit ceiling in the plan tier analogous to the TDD
   budgets, so one big context can inflate the whole wave's cost.

Neither is a deadlock — given uninterrupted runtime the batch would emit — but the combination (40+29
+12+10 units, each a multi-minute session, with nothing landing in the queue until the end) is exactly
"huge tokens + a bottleneck," and it is worse than it needs to be on both axes.

---

## 4. Why this matters (against the project's own laws)

- **"Kill the swarm at any moment and relaunch."** Problem A breaks the *kill* half: stopping leaves
  paid sessions running, so "stop it" is not trustworthy and burns tokens the operator believes are
  halted.
- **"The board is the record; order emerges from wake predicates over those files."** Problem B makes
  the record (the queue) silent for the entire planner wave, so the board cannot tell the operator
  whether progress is happening — the one thing stigmergy is supposed to make observable.

---

## 5. Coverage gap

- The death-shim reaping is **not** exercised: hermetic tests patch `run_agent`/never spawn a real
  CLI, so a two-process-tree (wrapper + re-sessioned native child) is never killed and tested. There
  is no pin asserting a `SIGTERM` to the watcher reaps the entire descendant tree.
- The planner cost is only in the live benchmark (`gauntlet/bench_live.py`, the "other leg"), and that
  excludes stage 0; there is no per-phase envelope (sessions billed, units drafted per context) that a
  regression like "one context drafts 40 units" or "queue empty for the whole wave" would trip.

---

## 6. Shape of the eventual fix (NOT applied — direction only, generic)

Problem A (stop leaks sessions):
1. **Reap the whole descendant tree, not one group.** In `agent_runners.kill_child`, kill the adopted
   pid *and* all its descendants (walk `/proc/<pid>/task/*/children` or use a process-group that
   **every** spawned copilot native child inherits), so `start_new_session` cannot strand a child.
2. **Share one group deliberately.** Launch the native child in the wrapper's group (or `killpg` the
   session leader's whole group tree) so the existing single `killpg` reaches the API-holding process.
3. **Pin (mutation-proven):** spawn a fake "session" that itself forks a detached grandchild, `SIGTERM`
   the parent, assert both die; reverting the descendant-walk leaves the grandchild alive → red.

Problem B (planner wave):
4. **Emit incrementally at the join.** Once a context's draft is claimed `clean` and its sibling
   anchors can be bound, move its `T1–T4` to the queue instead of holding the entire batch until every
   context is drafted — so the queue reflects progress and a stopped wave leaves a useful partial.
   (Careful: sibling-anchor binding and id renumbering are engine-batch steps; the increment must keep
   the single acyclic-graph guarantee the emit gate enforces, not emit half-wired ids.)
5. **Bound units per context.** Add a plan-level ceiling (or a shape that merges trivial units) so one
   bounded context cannot silently draft 40 units and dominate the run; judge it as shape (a count),
   not prose.
6. **Pin in the live benchmark:** record sessions-billed and units-drafted per phase and fail the cost
   regression if the pre-emit window exceeds its envelope, so "huge tokens, empty queue" is caught at
   benchmark time.

---

## 7. Current state

- All `watchers/*.py` stopped **and** the two orphaned headless `copilot -p … --output-format json`
  sessions killed (verified `pgrep -f '[c]opilot -p'` empty) — no billing remains.
- Board resumable: `domain`, `context-map`, `execution-strategy`, all four specs, six stage-0 records
  (scaffold + manifest + four migrations) are on disk and `SILENCE`; the five planner drafts
  (`root-infrastructure` + four contexts) are on the board; the `T1–T4` batch had **not** emitted when
  stopped.
- No change to any law, runner, or gate has been made in this analysis pass.
