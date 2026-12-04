#!/usr/bin/env python3
"""agent-container - obligation: every domain whose stage-0 SCAFFOLD record is on the board
has the build marker that record names, on disk, under that domain's project root.

The record is the trigger and the file is the verdict, so this watcher is correct in both
worlds it lives in: beside the drain (which executes the same stage-0 record and leaves the
same file) and alone (which is the point of the swarm - no dispatcher hands out stage 0, the
board does). A domain with no scaffold record never wakes it: minting that record is the
strategy architect's obligation, and a domain whose marker already exists never wakes it
either - the resume guard is `artifact on disk = done`, the identical rule the drain applies
before it skips a session (tdd_engine's stage-0 guard).

Stage-0 identity is the EXPORT MARKER, never the path shape: the build-manifest duty shares
the scaffold's marker path and MODIFIES a file that already exists, so existence proves
nothing for it (the 2026-11-18 skip-agent incident). This watcher selects on
`settings.SCAFFOLD_EXPORT` and only ever judges the record that creates the file.

Docker is preflighted BEFORE the claim, not after: a scaffold that cannot reach its
generator image bills a session whose only possible outcome is failure, and the pipeline's
own `docker_gate` states that rule already - refusing here is the same law on the swarm path,
never a silent skip (the reason prints).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import ddd  # noqa: E402  (the law tree is on sys.path from _lib's import)
import prompts  # noqa: E402
import settings  # noqa: E402
import task_queue  # noqa: E402
import verification  # noqa: E402
import workspace  # noqa: E402


# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. The header below is therefore NOT
# restated here: `prompts.build_task_message` is what the drain sends for the
# same record, and a watcher that wrote its own copy would make the two paths
# drift - the swarm and the pipeline brief the same agent with byte-identical
# data (repository root, project root, stage instruction, the task JSON).


def scaffold_record(slug, index=None):
    """(task_id, record) of the domain's stage-0 scaffold, found by its export marker.

    Returns (None, None) when the domain has no scaffold yet - which is the strategy
    architect's gap, not this agent's work."""
    board = task_queue.load_index() if index is None else index
    for tid in sorted(board):
        task = board[tid]
        if (str(task.get("project", "")) == slug
                and int(task.get("stage") or 0) == 0
                and str(task.get("export", "")).strip() == settings.SCAFFOLD_EXPORT):
            return tid, task
    return None, None


def artifact_of(task):
    """Where the scaffold's own record says its build marker lands: task `path` resolves
    against the domain root through the single accessor (the same join the drain's
    resume guard uses)."""
    return workspace.task_path(str(task.get("project", "")),
                               str(task.get("path", "")).strip("/"))


class Container(_lib.Agent):
    role = 'agent-container'
    target_agent = settings.STAGE_AGENTS[0]
    max_calls = settings.call_budget(settings.STAGE_AGENTS[0])  # the ONE registry number
                               # (2026-12-04: was a duplicated literal; drift of exactly
                               # this kind — watcher 12 vs registry 22 for the planner —
                               # is why the number is now DERIVED, never restated)
    timeout = 1200               # a generator run waits on Docker, not on tokens
    max_attempts = 3

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)

    def _slugs(self):
        """Every domain this agent can act on: a scaffold record exists on the board."""
        return sorted({str(t.get("project", "")) for t in task_queue.load_index().values()
                       if int(t.get("stage") or 0) == 0
                       and str(t.get("export", "")).strip() == settings.SCAFFOLD_EXPORT
                       and t.get("project")})

    def _pending(self):
        need = []
        for slug in self._slugs():
            _tid, task = scaffold_record(slug)
            if task is None or artifact_of(task).is_file():
                continue     # no record (phase 1 owes it) or already scaffolded (resume guard)
            need.append(slug)
        return need

    def wake(self):
        pending = self._pending()
        if not pending:
            return []
        ok, reason = verification.docker_access()
        if not ok:
            # loud, and NOTHING claimed: an unreachable generator is an environment
            # condition that heals on its own, so it must not spend an attempt or a park.
            # Printed once per changed reason - --watch polls every interval, and a wall of
            # identical lines hides the moment the daemon comes back.
            note = f"docker: {reason}"
            if note != getattr(self, "_last_wait", None):
                self._last_wait = note
                print(f"[{self.role}] waiting (nothing billed) - {len(pending)} domain(s) "
                      f"need a scaffold, {note}; no claim, no session")
            return []
        if getattr(self, "_last_wait", None):
            self._last_wait = None
            print(f"[{self.role}] generator reachable again - waking {pending}")
        return pending

    def facts(self, key):
        # the obligation joins the board record to the filesystem, so the park's facts carry
        # BOTH: a human who scaffolds by hand, or a renumbered record, moves this hash and
        # heals the park (hashing the strategy alone would leave it shut over a fixed board)
        _tid, task = scaffold_record(key)
        cur = _lib.facts_of((ddd.strategy_path(key), ddd.domain_path(key)))
        cur[f"scaffold:{key}"] = _lib.sha256_text(json.dumps(
            {"record": task or {}, "artifact": artifact_of(task).is_file() if task else False},
            sort_keys=True))
        return cur

    def brief(self, key):
        _tid, task = scaffold_record(key)
        if task is None:
            raise RuntimeError(f"{key}: no stage-0 scaffold record on the board")
        return prompts.build_task_message(task)

    def gate(self, key):
        tid, task = scaffold_record(key)
        if task is None:
            return (f"{key}: the scaffold record vanished from the board - nothing was "
                    f"built and nothing to build (phase 1 must mint T0)")
        path = artifact_of(task)
        if not path.is_file():
            return (f"{tid}: {path.relative_to(workspace.get_project_root())} still missing - "
                    f"the scaffold session reported success without delivering the build marker")
        return None


if __name__ == "__main__":
    sys.exit(Container().main())
