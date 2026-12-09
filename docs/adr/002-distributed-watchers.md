# ADR-002: Distributed-watcher agents (supersedes the control layer of ADR-001)

Date: 2026-12-02
Status: ACCEPTED — replaces ADR-001's `intake` + `pipeline.json` + task-queue layer.
That layer removed the scheduler's hands but kept its head: one dispatcher still
decided when every role wakes, which is the centralization this redesign exists to
end. ADR-001's non-negotiables survive unchanged: the witness (agents publish through
gates, never self-grade), hop ceilings, fact-hash staleness, and the carrier/gate pin
suite.

## Decision

**Each agent is an independent process that owns its own wake condition.** There is
no dispatcher, no task schema, no pipeline file and no order anywhere except inside
each agent's own obligation predicate:

```
watchers/
├── _lib.py        # PURE MECHANICS: O_EXCL lock, attempts, park/unpark, ledger,
│                  # session launch via the backend. Knows no role, no order.
├── board.py       # the writer CLI the carriers speak: --lint / --emit only.
├── discovery.py   # wakes: the board is empty and a seed exists.
├── mapping.py     # wakes: a lawful slice has no lawful map.
├── strategy.py    # wakes: maps complete and (strategy invalid OR scaffold missing).
├── database.py    # wakes: strategy declares persistence drivers and no stage-0
│                  # storage tasks are queued for that domain.
├── security.py    # wakes per slug: strategy valid, not waived by the description,
│                  # spec invalid or open questions unanswered.
├── performance.py # same shape; the floor never waives.
└── ai.py          # wakes per slug: the slice's ai_directive.required and no spec.
```

Run one: `python3 watchers/domain-boundary-discovery-specialist.py --once` or `--watch`. Launch N terminals,
N roles, any host — they coordinate through nothing but the blackboard.

## The mechanics (and where each old orchestrator function went)

| Old function | New home |
| --- | --- |
| phase order, waves, `run_phases.py` | **DELETED.** Order is emergent: each agent's `wake()` reads the board through the real gates (`ddd.validate_*`), so unmet upstream = downstream silence, automatically |
| `--plan-only`, `--watch`, `--retry`, caps | each agent: `--once/--watch`, `max_attempts` (class attr, per-role), parked folder |
| claim/emit (`task_queue`) | agents call `python3 watchers/board.py --emit/--lint` inside their sessions and their `gate()` |
| freshness (FACT/LAW/VERDICT) | `_lib.park_state`: park stores the input fact hashes; moved bytes unpark; unchanged bytes keep the ceiling — the anti-storm rule as file state |
| session launch, hard-kill, profiles | `_lib.Agent._session` reuses `copilot_backend.run_agent` (stream parse, call budget) as a library |
| the witness gates | UNTOUCHED, imported directly by each agent (`ddd`, `task_queue`) |
| skip-if-valid phase checks | they WERE the wake predicates — same `ddd.validate_*` calls, now inside the agent |

## Stigmergy contract

1. **The artifact is the record.** No "done" status files for plan phases: an agent's
   obligation is met when its gate passes on the board. Idempotence is the gate.
2. **The lock is the claim.** `os.open(..., O_CREAT | O_EXCL)` on `blackboard/locks/
   <role>.<key>.lock` with a TTL payload: two instances of the same agent race and
   exactly one session runs; a dead holder's lock is stolen after its own TTL.
3. **The park is the loop guard.** `blackboard/parked/<role>.<key>.json` holds the
   reason AND the input facts; attempts live in `blackboard/swarm-attempts/`. A park
   opens only when the facts move — retry storms are structurally impossible, and the
   ceiling survives process restarts because it is bytes, not memory.
4. **The ledger is the supervisor's ghost.** `blackboard/ledger/swarm.jsonl`: one line
   per claim/done/refused/parked/unparked. `python3 watchers/<role>.py --status` shows
   locks and parks; there is no other state to inspect.
5. **Zero agent-to-agent calls.** Discovery never notifies mapping; it writes a slice
   and mapping's predicate sees it on its next tick.

## Guarded against regression (gauntlet: test_swarm_watchers.py, 14 cases)

- W1–W4: predicates on a temp copy of the live board — lawful board wakes nothing;
  deleting maps wakes ONLY mapping (strategy/security stay silent: dependency
  propagation through predicates, no one told them); slug fan-out per agent; the AI
  directive flip silences/wakes `ai.py` live.
- M1–M3: real thread race — one claim; attempt ceiling — park; fact move — unpark and
  complete.
- G1–G3: no agent imports another; `_lib` carries no role or pipeline vocabulary;
  `watchers/board.py` hosts only `--lint`/`--emit` — the driving flags have no home.

## The backend indication (which profile tree starts the agent)

A watcher's `target_agent` is the agent id; the `backend` decides WHERE that id
resolves, and every watcher FILE declares it (W5 pins the rule):

| backend | profile file | CLI + `--agent` label |
| --- | --- | --- |
| `github` | `.github/agents/<agent-id>.agent.md` | `copilot -s --agent "<frontmatter name>"` |
| `opencode` | `.opencode/agents/<agent-id>.md` | `opencode run --agent <agent-id>` |

Precedence: `--backend` flag > `SWARM_BACKEND` env > the watcher's declaration.
`profile_source()` preflights the exact file before the session starts and the
ledger's `launch` line records backend + profile path — a missing or unparseable
profile refuses the attempt with the path it tried, never letting the CLI fail
anonymously mid-billing. `--status` prints `launches github:Domain Boundary
Discovery Specialist (.github/agents/domain-boundary-discovery-specialist.agent.md)`.

## Remaining migrations (honest open work)

- [ ] `planner.py` — obligation: for each slug, specs valid and context drafts absent;
      it fans per context by reading the strategy's `bounded_contexts` and builds each
      brief with `ddd.write_planner_context` (existing law, called directly). Root pass
      first is INSIDE planner.py's predicate (root draft missing → wake only root),
      not a scheduler rule.
- [ ] `emitter.py` — obligation: all drafts present → run the batch claim (`--emit`
      semantics); refusals fan out as `blackboard/repair/<slug>.<context>.json` files
      (err lines carried) that planner.py also wakes on. MAX rounds = the repair
      folder's own hop ceiling via the same park mechanics.
- [ ] drain agents (`tester`, `coder`, `evaluator`, `assembly`) — the T0–T4 queue
      folders already ARE a stigmergy state machine (queue→complete/error);
      each becomes a watcher over `blackboard/queue/` filtered by stage + dependsOn
      satisfaction; `attempt_ledger` and `gate-cache` are reused as-is.
- [x] deletion pass, part 1 (2026-12-02): every plan-role BRIEF moved out of the
      central `prompts.py` INTO its agent script (the watcher is its own caller -
      editing a brief can no longer touch a module the drain shares). The backends
      lost all seven `run_<role>` drivers; `run_phases.py` lost the plan ladder,
      `--force`, `--lint/--emit` (watchers/board.py hosts both); `cli_args.py` keeps
      drain verbs only. What survives in `witness/` is the LAW library the
      agents import - audited by consumer, not by name:

| Module | Verdict | Who still calls it |
| --- | --- | --- |
| `ddd.py`, `task_contract/*`, `task_creation/*` | LAW - keep | agents (gates), board.py, writers, gauntlet |
| `settings.py`, `stacks.py`, `workspace.py`, `family_paths.py` | LAW/layout - keep | everything, by design |
| `session_audit.py`, `telemetry.py`, `agent_runners.py` | witness plumbing - keep | agents' session layer, gates |
| `tdd_engine.py`, `test_gate.py`, `verification.py`, `dispatchers.py`, `attempt_ledger.py`, `refactor_audit.py`, `assembly.py`, `closure.py`, `status.py` | drain LAW - keep | drain entry; drain watchers import them next |
| `backends/*` | session mechanics - keep, TRIMMED | `_lib` (profiles, command, run_agent); the seven role wrappers DELETED |
| `orchestration/pipeline.py`, `run_phases.py`, `cli_args.py`, `plan_flow.py`, `plan_gates.py`, `drain_flow.py`, `drain_github.py`, `drain_opencode.py` | **DELETED (M5).** The planner wave is `task_creation/plan_wave.py` (driven by the planner watcher); the drain is the four stage watchers; reports are `drain_report.py` | - |
| `prompts.py` | SPLIT: plan-role briefs DELETED (live in agents); planner + drain briefs + `_discipline` remain | planner transition, drain; emptied further at deletion part 3 |

- [ ] supervisor conveniences to rebuild AFTER the above: a one-command launcher
      (starts N watcher processes) and a richer `status` reading the ledger.


## Status (M5, final architecture)

The migration is complete. Every role - discovery, mapping, strategy, database, security,
performance, AI, planner, container **and tester, coder, evaluator, assembly** - is a watcher
over the board with one predicate (`plan_obligations.obligation` for the plan roles; the
stage-ready queue record for stages 1-4). `witness/orchestration/`, `drain_github.py` and
`drain_opencode.py` are deleted; `settings.DRAIN_MODE` is "watchers" (`SWARM_DRAIN_MODE`).
Typed task/strategy fields are law (`STRICT_TYPED_FIELDS`), the legacy prose regexes are gone, and
`STRICT_STACK_RESOLUTION` refuses a strategy whose language has no tech-stack profile. Active pins:
AS1-AS4 (assembly rows in each `stack-profile.json`), DW1-DW6 (the drain watchers), TY1-TY13,
OB1-OB6, BR1-BR4, LA1-LA4, AG1-AG5, QR1, DOC1.
