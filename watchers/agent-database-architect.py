#!/usr/bin/env python3
"""agent-database-architect - obligation: every domain whose strategy declares persistence
drivers has stage-0 storage tasks queued (migration scripts included).

A domain WITHOUT drivers never wakes this watcher: the skip decision is this
agent's own obligation, not a scheduler branch. The database agent itself calls
`python3 watchers/board.py --emit` for its task array (the writer CLI is law, the
wake is here).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
import task_queue  # noqa: E402
import workspace  # noqa: E402





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(slug, runner=None):
    r = settings.COMPLETE_DIR.relative_to(settings.ROOT)
    return ("DOMAIN: {s}\n"
            "PROJECT ROOT: {pr}\n"
            "STRATEGY: {r}/execution-strategy-{s}.json\n"
            "SCAFFOLD TASK (pin it): {sc}\n"
            "NEXT FREE T0 ID: {nid}\n"
            "DRAFT (one array, all tasks): /tmp/tasks/{s}-db-tasks.json\n"
            "QUEUE: python3 watchers/board.py --emit /tmp/tasks/{s}-db-tasks.json\n").format(
        s=slug, r=r, pr=workspace.project_root_for(slug),
        sc=task_queue.scaffold_task_id(slug), nid=task_queue.next_task_id(0))


class Database(_lib.Agent):
    role = 'agent-database-architect'
    target_agent = settings.DATABASE_AGENT
    max_calls = 12
    timeout = 900
    RUNNER = f"python3 {Path(__file__).resolve().parent / 'board.py'}"

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _slugs(self):
        import settings
        return sorted(f.stem.removeprefix("domain-boundary-")
                      for f in Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))

    def _needs(self):
        _lib._law_paths()
        import ddd, json, settings, task_queue
        index = task_queue.load_index()
        need = []
        for slug in self._slugs():
            path = ddd.strategy_path(slug)
            if not path.is_file():
                continue
            try:
                strategy = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            persistence = strategy.get("persistence") or {}
            drivers = persistence.get("drivers") or persistence.get("stores") or []
            if not drivers:
                continue
            has = any(str(t.get("project", "")) == slug
                      and int(t.get("stage") or 0) == 0
                      and str(t.get("export", "")) not in (settings.SCAFFOLD_EXPORT,
                                                           settings.BUILD_MANIFEST_EXPORT)
                      for t in index.values())
            if not has:
                need.append(slug)
        return need

    def wake(self):
        import settings
        _lib._law_paths()
        return self._needs()

    def facts(self, key):
        _lib._law_paths()
        import ddd
        return {str(ddd.strategy_path(key)): _lib.sha256(ddd.strategy_path(key))}

    def brief(self, key):
        return build_brief(key, self.RUNNER)

    def gate(self, key):
        # the emit gate IS the law for these tasks (contract + scaffold deps); a
        # session that queued nothing lawful leaves this slug still on _needs()
        return (f"stage-0 storage tasks for {key} still missing"
                if key in self._needs() else None)


if __name__ == "__main__":
    sys.exit(Database().main())
