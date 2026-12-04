#!/usr/bin/env python3
"""agent-database-architect - obligation: every domain whose strategy declares persistence
drivers has stage-0 storage tasks queued (migration scripts included).

A domain WITHOUT drivers never wakes this watcher: the skip decision is this
agent's own obligation, not a scheduler branch. The database agent itself calls
`python3 watchers/board.py --emit` for its task array (the writer CLI is law, the
wake is here).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
import ddd  # noqa: E402
import prompts  # noqa: E402  (the law tree is on sys.path from _lib's import)
import task_queue  # noqa: E402
import workspace  # noqa: E402





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(slug, runner=None):
    r = settings.COMPLETE_DIR.relative_to(settings.ROOT)
    root = workspace.project_root_for(slug)
    queued = sorted(task_queue.database_task_ids(slug))
    on_disk = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()) \
        if root.is_dir() else []
    draft = Path(ddd.tmp_base()) / "tasks" / f"{slug}-db-tasks.json"
    if queued and on_disk:
        state = f"tasks queued ({len(queued)}) and {len(on_disk)} file(s) on disk"
    elif on_disk:
        state = (f"{len(on_disk)} storage file(s) exist under the project root but NO task "
                 "is queued: the queue record is the deliverable, the file alone is invisible "
                 "to the board")
    elif queued:
        state = f"{len(queued)} task(s) queued, no script on disk yet"
    else:
        state = "nothing queued and nothing on disk: the whole phase is this session's work"
    _scaffold = task_queue.scaffold_task_id(slug)
    # T0-000 is the SENTINEL for "no scaffold record exists", not an id to pin: printing it
    # as "SCAFFOLD TASK (pin it)" invited exactly the dangling dependsOn the emit refuses.
    _sc_line = (_scaffold if _scaffold != settings.SCAFFOLD_NONE else
                "none yet (T0-000 is the sentinel: phase 1 has not minted the scaffold - "
                "pin nothing, and let the batch resolve the edge)")
    head = ("DOMAIN: {s}\n"
            "PROJECT ROOT: {pr}\n"
            "STRATEGY: {r}/execution-strategy-{s}.json\n"
            "SCAFFOLD TASK ON THE BOARD: {sc}\n"
            "NEXT FREE T0 ID: {nid}\n"
            "TASKS ALREADY QUEUED: {queued}\n"
            "FILES ALREADY UNDER THE PROJECT ROOT: {disk}\n"
            f"STATE OF THIS RUN: {state}\n"
            "DRAFT (one array, all tasks): {dd}/{s}-db-tasks.json\n"
            "DRAFT ALREADY IN THE CHANNEL: {draft}\n"
            "QUEUE: python3 watchers/board.py --emit {dd}/{s}-db-tasks.json\n").format(
        s=slug, r=r, dd=str(Path(ddd.tmp_base()) / "tasks"),
        pr=root,
        queued=", ".join(queued) or "none",
        disk=", ".join(on_disk[:8]) + (f" (+{len(on_disk) - 8} more)" if len(on_disk) > 8 else "")
        if on_disk else "none",
        draft=draft if draft.is_file() else "none",
        sc=_sc_line, nid=task_queue.next_task_id(0))
    return head + ("SKILL TIERS (engine-resolved - read these paths, never glob "
                     "or list a skills folder):\n" + prompts.skill_tier_map() + "\n")


class Database(_lib.Agent):
    role = 'agent-database-architect'
    target_agent = settings.DATABASE_AGENT
    max_calls = settings.call_budget(settings.DATABASE_AGENT)  # derived from the one registry number
    timeout = 900
    RUNNER = f"python3 {Path(__file__).resolve().parent / 'board.py'}"

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _slugs(self):
        return sorted(f.stem.removeprefix("domain-boundary-")
                      for f in Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))

    def _needs(self):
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
        return self._needs()

    def facts(self, key):
        # the obligation is a JOIN of the strategy and the queue: a park caused
        # by a missing scaffold/task is only healed when a human (or another
        # agent) moves the queue state itself - hashing the strategy alone would
        # leave such a park shut even after the board was fixed by hand
        cur = _lib.facts_of((ddd.strategy_path(key), ddd.domain_path(key),
                             ddd.context_map_path(key)))
        stage0 = sorted(str(t.get("id")) for t in task_queue.load_index().values()
                        if str(t.get("project", "")) == key
                        and int(t.get("stage") or 0) == 0)
        cur[f"queue:{key}"] = _lib.sha256_text(json.dumps(
            {"scaffold": task_queue.scaffold_task_id(key), "stage0": stage0}))
        return cur

    def brief(self, key):
        return build_brief(key, self.RUNNER)

    def gate(self, key):
        # the emit gate IS the law for these tasks (contract + scaffold deps); a
        # session that queued nothing lawful leaves this slug still on _needs()
        return (f"stage-0 storage tasks for {key} still missing"
                if key in self._needs() else None)


if __name__ == "__main__":
    sys.exit(Database().main())
