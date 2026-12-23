# backends — the CLI adapter family

The stage watchers (`watchers/_stage_agent.py`, `watchers/agent-coder.py`) drive the
drain through a backend module chosen by `SWARM_BACKEND`. Each backend supplies the
same seam: `invoke_for(args)` (the one-task session closure), `run_pass(args)` (drains
via `tdd_engine.drain_queue`), `run_planner` / `run_planner_repair` (the wave's
sessions), and its own `build_command`. Nothing else in the engine names a CLI.

| Module | Adapter |
|---|---|
| `copilot_backend.py` | GitHub Copilot CLI headless sessions: profile resolution from `.github/agents/`, JSON event stream, hard tool-budget kill, per-call budget watchdog, deny-rule mirroring from the authored `.opencode` profile |
| `opencode_backend.py` | OpenCode CLI sessions (`opencode run`) over the `.opencode/agents/` profiles |
| `launch.py` | The ONE session launcher both backends and both entry points share: profile resolution before billing, argv, kill ceiling, budget, overshoot line, post-check |

Both adapters are thin: phase post-checks call the gates (`ddd.validate_*`,
`task_queue.draft_reason`); agent subprocess plumbing lives in `../agent_runners.py`
(shared, with the death-shim that orphans nothing — it group-kills the CLI wrapper and
its billed child, runs registered `on_death` hooks so a stopped session is recorded as
`interrupted`, and honors nohup's SIGHUP ignore). Every billed session goes through
`launch()`, so the entry points cannot drift.
