#!/usr/bin/env python3
"""agent-container - obligation: every domain whose stage-0 SCAFFOLD record is on the board
has the build marker that record names, on disk, under that domain's project root.

The record alone never wakes it: `plan_obligations.stage0_ready` must hold first (lawful
context maps and strategy), so no project folder is built from a plan the gates have not
accepted.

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
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import ddd  # noqa: E402  (the law tree is on sys.path from _lib's import)
import plan_obligations  # noqa: E402
import prompts  # noqa: E402
import settings  # noqa: E402
import stacks  # noqa: E402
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
    resume guard uses).

    The declared name wins when that file exists. For the two records whose `path` IS "the
    project's build file" - the scaffold and the build-manifest that patches it - a scaffold is
    DELIVERED when the project owns a buildable tree, and WHICH marker the stack's generator
    emits is the adapter's fact: the same marker set `_is_application` already treats as the
    buildable root, the very set its comment promises "the stage-0 gates scan". A plan that names
    one valid marker while the generator writes another of the same stack is the SAME buildable
    root, not a missing artifact - reading it as missing parks stage 0 and starves every unit
    downstream. Every other stage-0 record (a migration, a self-emitted file) is the session's own
    delivery promise for the EXACT file it names, so no other marker may ever stand in for it.
    """
    project = str(task.get("project", ""))
    declared = workspace.task_path(project, str(task.get("path", "")).strip("/"))
    if declared.is_file():
        return declared
    if str(task.get("export", "")).strip() not in (settings.SCAFFOLD_EXPORT,
                                                   settings.BUILD_MANIFEST_EXPORT):
        return declared
    root = workspace.task_path(project, "")
    eco = stacks.detect(root)
    for marker in (tuple(getattr(eco, "markers", ())) if eco else ()):
        candidate = root / marker
        if candidate.is_file():
            return candidate
    return declared


def record_file(tid):
    """The queue file of a still-open record, or None once it has been completed."""
    return next(iter(sorted(Path(settings.QUEUE_DIR).glob(f"{tid}-*.json"))), None)


def _manifest_rows(task):
    """The (coordinate, scope) rows a build-manifest record promises: its TYPED
    `build_coordinates` field, adjudicated by the engine at mint. Never scraped from prose.
    Rows that are strategy CHOICES expressed in words (placeholders, templates, punctuation-joined cells) are not literals and are not deliverable - the same predicate that filters the
    manifest at mint, re-applied here so an earlier record self-heals after the law fix."""
    typed = task.get("build_coordinates")
    return [(str(row.get("coordinate", "")).strip(), str(row.get("scope", "")).strip())
            for row in typed
            if isinstance(row, dict) and str(row.get("coordinate", "")).strip()
            and ddd.is_buildable_coordinate(row.get("coordinate"))] \
        if isinstance(typed, list) else []


def _names(coordinate, text):
    """A coordinate is present when spelled whole, or when every `:`-separated part is
    (a build file may carry the group and the artifact on separate tags)."""
    def spelled(token):  # whole identifier: `x` is not declared by `x-extra`
        return bool(token) and re.search(rf"(?<![\w.\-]){re.escape(token)}(?![\w.\-])", text)
    return bool(spelled(coordinate)) or all(spelled(part) for part in coordinate.split(":"))


def _all_declared(rows, path):
    """Every promised coordinate is DECLARED where it takes effect, as the stack adapter
    reads the build file; the textual test serves only formats no adapter can read."""
    declared = stacks.declared_dependencies(path)
    if declared is None:
        text = path.read_text(encoding="utf-8", errors="ignore")
        return all(_names(coordinate, text) for coordinate, _scope in rows)
    effective, imported = declared
    return all(coordinate in (imported if scope == "import" else effective)
               for coordinate, scope in rows)


def delivered(tid, task):
    """Delivery is proven PER FAMILY, never by one timestamp law:
    - scaffold: the marker exists and is not older than its record (a different process
      writes it after the record - an older marker is a previous run's tree);
    - build-manifest: the build file declares EVERY promised coordinate (a classpath change,
      never an existence or mtime test: the file pre-exists from the scaffold);
    - every other stage-0 record (self-emitted by a session that wrote the file first):
      the declared file exists - the record is the session's own delivery promise."""
    path = artifact_of(task)
    if not path.is_file():
        return False
    export = str(task.get("export", "")).strip()
    if export == settings.BUILD_MANIFEST_EXPORT:
        rows = _manifest_rows(task)
        return bool(rows) and _all_declared(rows, path)
    if export == settings.SCAFFOLD_EXPORT:
        rec = record_file(tid)
        return rec is None or path.stat().st_mtime >= rec.stat().st_mtime
    return True


def manifest_record(slug, index=None):
    board = task_queue.load_index() if index is None else index
    for tid in sorted(board):
        task = board[tid]
        if (str(task.get("project", "")) == slug and int(task.get("stage") or 0) == 0
                and str(task.get("export", "")).strip() == settings.BUILD_MANIFEST_EXPORT):
            return tid, task
    return None, None


def open_record(slug):
    """The stage-0 record this agent owes for the domain NOW: the scaffold first, then the
    build manifest once the scaffold is delivered; (None, None) when nothing is owed."""
    tid, task = scaffold_record(slug)
    if task is None:
        return None, None
    if not delivered(tid, task):
        return tid, task
    mtid, mtask = manifest_record(slug)
    if mtask is not None and not delivered(mtid, mtask):
        return mtid, mtask
    return None, None


def close_delivered():
    """Stage 0 has no drain in watcher mode: move every open stage-0 record whose own
    delivery proof holds to complete/, so dependents become stage-ready."""
    closed = []
    reconcile_build_file_paths()
    for tid, task in sorted(task_queue.load_index().items()):
        rec = record_file(tid)
        if rec is None or int(task.get("stage") or 0) != 0 or not delivered(tid, task):
            continue
        rec.replace(Path(settings.COMPLETE_DIR) / rec.name)
        closed.append(tid)
    return closed


def _resolved_build_rel(task):
    """The build marker the generator actually emitted, as a project-relative path, when the
    record names one that is absent but the stack owns another. None when the declared name is
    already right, when no marker exists yet (a scaffold not generated), or when the record is
    not one of the two 'project build file' families - a migration names a specific file and is
    never re-routed."""
    if str(task.get("export", "")).strip() not in (settings.SCAFFOLD_EXPORT,
                                                   settings.BUILD_MANIFEST_EXPORT):
        return None
    project = str(task.get("project", ""))
    root = workspace.task_path(project, "")
    declared = workspace.task_path(project, str(task.get("path", "")).strip("/"))
    if declared.is_file():
        return None
    resolved = artifact_of(task)
    if resolved == declared or not resolved.is_file():
        return None
    try:
        return resolved.relative_to(root).as_posix()
    except (ValueError, OSError):
        return None


def reconcile_build_file_paths():
    """Point a scaffold/build-manifest record at the build file its stack's generator produced.

    The plan names 'the build file'; which concrete marker a generator writes is a stack fact the
    adapter owns - the same nameless set the delivery gate and `_is_application` already scan. A
    record left naming a file that will never appear sends the container session to edit a phantom
    while the gate reads the file that exists: an unbreakable park that starves every unit under
    stage 0. Rewriting the one path field is a filesystem-truth correction - dependents pin the
    scaffold by its export marker, never by this path - so it heals the run without re-billing a
    session or re-earning a plan.
    """
    changed = []
    board = task_queue.load_index()
    for tid, task in sorted(board.items()):
        if int(task.get("stage") or 0) != 0:
            continue
        rel = _resolved_build_rel(task)
        if not rel:
            continue
        rec = record_file(tid)
        if rec is None:
            continue
        try:
            before = rec.stat().st_mtime
            data = json.loads(rec.read_text(encoding="utf-8"))
            if str(data.get("path", "")).strip("/") == rel:
                continue
            data["path"] = rel
            rec.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            # The rewrite must not reset the record's clock: the scaffold's delivery proof is
            # "the marker is not older than its record," and a fresh mtime here would claim the
            # marker predates the record and re-park the very record this heals.
            try:
                os.utime(rec, (before, before))
            except OSError:
                pass
            changed.append(tid)
        except (OSError, json.JSONDecodeError):
            continue
    return changed


class Container(_lib.Agent):
    role = 'agent-container'
    target_agent = settings.STAGE_AGENTS[0]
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
            if not plan_obligations.stage0_ready(slug):
                continue             # upstream not accepted yet: silence, nothing billed
            tid, task = open_record(slug)
            if task is not None:
                need.append(slug)    # nothing owed = no record yet, or every duty delivered
        return need

    def finish(self, key, ok, reason):
        for tid in close_delivered():
            print(f"[{self.role}] {tid} complete")

    def wake(self):
        close_delivered()
        pending = self._pending()
        if not pending:
            return []
        # only the scaffold needs the generator image; a manifest patch is plain file work
        needs_docker = [k for k in pending if str(open_record(k)[1].get("export", "")).strip()
                        == settings.SCAFFOLD_EXPORT]
        ok, reason = verification.docker_access() if needs_docker else (True, "")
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
        tid, task = open_record(key)
        cur = _lib.facts_of((ddd.strategy_path(key), ddd.domain_path(key)))
        cur[f"scaffold:{key}"] = _lib.sha256_text(json.dumps(
            {"record": task or {}, "artifact": delivered(tid, task) if task else False},
            sort_keys=True))
        return cur

    def brief(self, key):
        tid, task = open_record(key)
        if task is None:
            raise RuntimeError(f"{key}: no stage-0 record owed on the board")
        self._given = getattr(self, "_given", {})
        self._given[key] = tid       # the gate judges the record THIS session was handed
        root = workspace.board_project_root()
        if root:                     # first moment the tree may exist: name the run that owns it
            workspace.stamp_project_tree(root)
        return prompts.build_task_message(task)

    def gate(self, key):
        tid = getattr(self, "_given", {}).get(key)
        task = task_queue.load_index().get(tid) if tid else None
        if task is None:
            tid, task = open_record(key)
            if task is None:
                return None          # nothing owed: every stage-0 duty is delivered
        if not delivered(tid, task):
            what = ("the promised build coordinates are not all in the build file"
                    if str(task.get("export", "")).strip() == settings.BUILD_MANIFEST_EXPORT
                    else "the declared artifact is still missing or older than its record")
            return (f"{tid}: {what} ({artifact_of(task)}) - the session reported success "
                    f"without delivering it")
        return None


if __name__ == "__main__":
    sys.exit(Container().main())
