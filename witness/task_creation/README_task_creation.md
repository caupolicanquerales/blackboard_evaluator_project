# task_creation — the task_queue family (root: `task_queue.py`)

How tasks GET INTO THE QUEUE: claim, lint, batch emit, refusal routing.
`task_queue.py` is the root: the top flow + the stable `task_queue.X`
re-export surface.

The gate is deliberately MINIMAL: record schema, safe paths, unique ids and a
resolvable acyclic dependency graph — the only facts whose absence breaks the queue.
Everything else (security-claim findings, unbound sibling anchors, undrafted pins) is
printed as `[advice]` and never refuses; what a plan MEANS is judged by the execution
gates that compile and run it.

| Module | One-line failure home |
|---|---|
| `task_queue.py` | top flow: `claim_draft`, `lint_draft`, `emit_tasks`, `route_refusals`, re-exports; lint/claim/emit judge the SAME minimal set; every refusal ledgered with its tier |
| `plan_drafts.py` | THE TASK-CREATION CONTRACT: FACT/LAW/VERDICT state machine, sidecars, plan-input snapshots; the drafts channel (`planner_draft_dir`) |
| `plan_board.py` | queue records: index, ids, quarantine/retry, stage-0 discovery & recovery, replan/retask, reopen requests, symbol table, the drafting "world" |
| `plan_wiring.py` | deterministic rewrites: expansion, triple synthesis, T1/T2 mirroring, hydration, pin + manifest edge wiring, SIBLING-ANCHOR resolution (unbound anchors are advice) |
| `plan_laws/` | the security claim check, ADVISORY ONLY: findings printed at emit, never a refusal; the hard gate is `tasks.validate` |
| `plan_wave.py` | the phase-2 loop: one session per bounded context, engine claim, routed bounded repair, ONE batch emit, strategy shape gates; stamps the ledger's `repair_round` |

DAG (no cycles): drafts → board → wiring → laws → task_queue; wave drives the family.

Drafts are paid-for work: by default they live ON the board (`<board>/drafts/`, via
`planner_draft_dir`) so they survive a reboot and a relaunch re-validates them for free;
a redirected scratch channel (`BLACKBOARD_TMP_BASE` ≠ `/tmp`) keeps them off it. The
symbol tables, the drafting "world", the planner brief and `--replan` archival all read
that one directory (replan archives both channels; `--retask` keeps the drafts).

Every lint, claim and batch refusal of a planned domain is one `plan-refusal` line in
`<board>/ledger/swarm.jsonl` (`rule`, `context`, `tier`, `repair_round`). Read it before
changing a law: it shows which refusals cost repair rounds.
