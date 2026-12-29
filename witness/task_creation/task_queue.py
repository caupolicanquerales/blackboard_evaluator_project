"""task_queue - the task-creation engine top layer: claim, lint, batch emit,
refusal routing. The content lives in four modules: plan_drafts (state
machine), plan_board (queue records), plan_wiring (deterministic rewrites),
plan_laws (validators). This module keeps the public surface: ``task_queue.X``
callers work unchanged.
"""

import json
import re
from pathlib import Path
import settings
import tasks
import telemetry
import typed_fields
import ddd
import workspace
import board_ledger

# stable public API
from plan_drafts import planner_draft_dir
from plan_drafts import LAW_VERSION, draft_dir, MAX_REDRAFTS, PLAN_SNAPSHOT_VERSION, _INPUT_VALIDATORS, _input_hashes, _plan_input_paths, _shape, _snapshot_input_files, apply_coordinate_gaps, clear_drafts, draft_is_fresh, draft_meta_path, draft_path, draft_reason, draft_state, record_redraft_attempt, refusal_reasons, restamp_inputs, snapshot_plan_inputs, stamp_draft_meta, verify_plan_inputs
from plan_board import BUILD_MANIFEST_EXPORT, DB_TASKS_SUFFIX, SCAFFOLD_EXPORT, ScaffoldUnresolved, _quarantined_scaffold_reasons, complete_task_ids, database_task_ids, draft_symbol_table, draft_world, load_index, load_valid_tasks, next_task_id, read_queue, apply_reopen_requests, reopen_completed, request_reopen, replan_domain, retask_domain, retry_error_tasks, scaffold_task_id, send_to_error, stage_task_summary
from plan_wiring import SHORTHAND_KEYS, _wire_manifest_edges, complete_board_draft, expand_unit_draft, hydrate_batch, mirror_pair_tables, synthesize_triples, wire_pin_edges
from plan_laws import _cross_owner_row_errors, _security_claim_errors, _type_security_claims


def _hydrate(batch, slug, world):
    """Expand shorthand references. What cannot be resolved is dropped and reported,
    never refused. Returns the notes."""
    problems, notes = hydrate_batch(batch, slug, world)
    for record in batch:
        if isinstance(record, dict):
            for key in SHORTHAND_KEYS:
                if key != "root_gate":  # stays as the machine marker on the record
                    record.pop(key, None)
    for line in problems:
        print(f"[advice] {line}")
    return notes


def _security_advice(staged, index):
    try:
        lines = _security_claim_errors(staged, index)
    except Exception as exc:  # noqa: BLE001 - advice must never stop an emit
        lines = [f"security claim check could not run: {type(exc).__name__}: {exc}"]
    for line in lines:
        print(f"[advice] {line}")


def emit_tasks(paths, refusals=()):
    """Validate a batch of task files against the schema, then write them to the queue.

    A path may hold one task object or an array of them, and several paths may be passed at
    once: one file per bounded context, validated as ONE batch. Schema, unique ids, the
    dependency graph and an owned authorization row without a typed cross-owner test row
    refuse; the other security findings are printed as advice.

    `refusals` are errors the caller already found: they join this verdict, so nothing is
    written.
    """
    index = load_index()
    board_ids = set(index)
    staged = []
    errors = list(refusals)
    with telemetry.span("blackboard.emit", {"tasks.requested": len(paths)}) as current:
        loaded_batches = []
        for raw in paths:
            source = Path(raw)
            try:
                loaded = json.loads(source.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                reason = f"{source}: unreadable JSON: {exc}"
                telemetry.mark_error(current, reason)
                return reason
            loaded_batches.append((source, loaded if isinstance(loaded, list) else [loaded]))
        # BATCH-FIRST INDEXING: pre-index every id the batch defines, so file order cannot
        # manufacture unresolvable-pin refusals (which cascade into phantom defects).
        batch_ids = {}
        for _source, batch in loaded_batches:
            for task in batch:
                if isinstance(task, dict) and isinstance(task.get("id"), str) and task["id"]:
                    batch_ids.setdefault(task["id"], task)
        index.update(batch_ids)
        mirror_pair_tables([task for _source, batch in loaded_batches for task in batch])
        seen_batch_ids = set()
        next_free = {}

        def _next_free_id(colliding):
            """The next T<stage>-### that no board record, no batch id and no earlier
            suggestion of THIS emit occupies. Briefs compute next_task_id BEFORE the
            session runs, so a concurrent agent can take that id mid-flight; naming
            the replacement in the refusal is what lets the retry proceed in one
            turn instead of re-deriving (and re-colliding on) the same number."""
            match = settings.ID_PATTERN.match(str(colliding))
            if not match:
                return None
            stage = int(match.group(1))
            if stage not in next_free:
                numbers = [int(m.group(2)) for m in
                           (settings.ID_PATTERN.match(tid)
                            for tid in tuple(board_ids) + tuple(seen_batch_ids))
                           if m and int(m.group(1)) == stage]
                next_free[stage] = max(numbers) + 1 if numbers else 1
            free = f"T{stage}-{next_free[stage]:03d}"
            next_free[stage] += 1
            return free

        for source, batch in loaded_batches:
            for position, task in enumerate(batch, start=1):
                # The POINTER is the label: a task id where one exists, else file[entry].
                # The LLM does not have to memorize the contract to heal a plan: the
                # refusal names the exact object and field, and the remedy is an edit.
                label = (task.get("id") if isinstance(task, dict) and task.get("id")
                         else f"{source.name}[{position}]")
                if not isinstance(task, dict):
                    errors.append(f"{label}: task must be a JSON object")
                    continue
                # PATH COORDINATE: the record's `path` is PROJECT-relative
                # (workspace.task_path). A repo-spelled path copied into a draft would
                # double the project directory in every join, so queue it canonically. Arithmetic only: the strip fires when
                # the path opens with the project's OWN directory, never on lookalikes.
                _raw_path = str(task.get("path") or "")
                _canon = workspace.task_path(str(task.get("project", "")), _raw_path)
                try:
                    _rel = str(_canon.relative_to(
                        workspace.project_root_for(str(task.get("project", "")))))
                except ValueError:
                    _rel = None
                if _rel and _rel != _raw_path:
                    print(f"[wire  ] {task.get('id', label)}: path was repo-spelled, "
                          f"queued project-relative ({_rel})")
                    task["path"] = _rel
                reason = tasks.validate(task, index, planning=True)
                if reason:
                    errors.append(f"{label}: {reason}")
                    board_ledger.tag("validate", errors[-1])
                    continue
                if task["id"] in board_ids:
                    free = _next_free_id(task["id"])
                    errors.append(f"{task['id']}: id already exists in queue or complete - "
                                  + (f"renumber this task to {free} and move every "
                                     "dependsOn/ast_hints reference that points at it "
                                     "(another agent took the id the brief named); "
                                     if free else "")
                                  + "ids are never reused")
                    continue
                if task["id"] in seen_batch_ids:
                    errors.append(f"{task['id']}: id already exists in this batch - one "
                                  "id, one task, across every file of this emit")
                    continue
                seen_batch_ids.add(task["id"])
                staged.append(task)
        pin_edge_notes = wire_pin_edges(staged, index)
        manifest_notes = _wire_manifest_edges(staged, index)
        manifest_notes += _type_security_claims(staged)
        if len(errors) == len(refusals):   # a half-staged batch would report phantom rows
            errors += _cross_owner_row_errors(staged, index)
        if errors:
            formatted = [_format_error(e) for e in errors]
            for _slug in sorted({str(t.get("project", "")) for t in staged if t.get("project")}
                                or {""}):
                board_ledger.refusals(_slug, None, "batch", formatted)
            reason = "\n".join(formatted + [
                "Fix EVERY error above by EDITING the named task objects in the draft file that "
                "holds them - never re-emit an unchanged file, never regenerate the whole plan "
                "(a rewrite of a domain plan costs far more than the same fix as an edit) - then "
                "re-emit the same files in ONE command."])
            telemetry.mark_error(current, reason)
            return reason
        for note in manifest_notes + pin_edge_notes:
            print(f"[wire  ] {note}")
        _security_advice(staged, index)
        for task in staged:
            destination = settings.QUEUE_DIR / tasks.task_file_name(task)
            # One id, one record across the whole board. A QUARANTINED sibling of the same
            # id is a zombie: producers keyed with include_error=True would resolve types
            # to a task that is live in the queue, and every consumer would defer forever.
            # Re-issuing an id supersedes its old quarantine.
            zombie = next(iter(settings.ERROR_DIR.glob(
                f"{task['id']}-*.json")), None)
            if zombie is not None:
                zombie.unlink()
                print(f"[emit  ] {task['id']}: superseded stale quarantine record "
                      f"error/{zombie.name}")
            with telemetry.span("blackboard.queue", {"file": destination.name,
                                                     **telemetry.task_attributes(task)}):
                destination.write_text(json.dumps(task, indent=2) + "\n", encoding="utf-8")
            print(f"[emit] {task['id']} -> queue/{destination.name}")
        if current is not None:
            current.set_attribute("tasks.emitted", len(staged))
    return None


def _format_error(line):
    """STRUCTURED refusals first: a rule that states its `(pointer, message)` (a tuple, or an
    explicit `typed_fields.Refusal`) renders as `ERR [pointer]: message`; every other entry is
    the legacy string and takes the pointer heuristics below unchanged."""
    if not isinstance(line, str) or (isinstance(line, typed_fields.Refusal) and line.explicit):
        formatted = typed_fields.as_line(line)
    else:
        formatted = _format_text_error(line)
    board_ledger.retag(line, formatted)
    return formatted


def _format_text_error(line):
    """One refusal = one `ERR [pointer]: reason` line. A line naming a task id (as its
    first token or as the subject of a batch rule) or a file[entry] gets that text as its
    pointer; multi-line details keep their follow-up lines verbatim (they carry the fix
    instruction, not a new error)."""
    if line.startswith(("ERR ", "Fix EVERY", "DEFERRED", "LINT-CLEAN")):
        return line
    match = re.match(r"^([^\n:]{1,110}):([\s\S]*)$", line)
    if not match:
        return line
    pointer = match.group(1).strip()
    head = pointer.split(".", 1)[0].split("/", 1)[0]
    if (settings.ID_PATTERN.match(head)
            or re.search(r"\bT\d-\d{3}\b", pointer)
            or pointer.endswith("]") or ".json" in pointer):
        return f"ERR [{pointer}]:{match.group(2)}"
    return line


# ---------------------------------------------------------------------------
# PER-CONTEXT PLANNING. The planner agent runs ONE session per bounded context: it
# drafts exactly one file and lints it. The engine owns the rest of the lifecycle:
#   claim_draft      - id-collision renumbering after each session (deterministic,
#                      so a mis-numbered context never bills a repair turn)
#   draft_symbol_table - the exported surface of the drafted contexts, the only
#                      lawful pin source for the NEXT context's session
#   emit_draft_batch - the SINGLE batch emit, run in-process after every context:
#                      cross-context pins, provider closure and the claim law each
#                      still see every file, and the price is zero sessions.


def route_refusals(reason, slug, contexts):
    """Route batch refusals by their id pointers.

    Each `ERR` line goes to the ONE context file that defines its first id; lines with
    no id, or ids spanning several files (cross-context laws), go to "domain".
    Returns (buckets, files): buckets maps {"domain": [lines], "<context>": [lines]} -
    empty lists omitted - and files scopes the domain repair to the contexts its lines
    name, or None when a line names none (whole-batch law, all drafts)."""
    import collections
    if not isinstance(reason, str):
        # a list of structured `(pointer, message)` tuples / Refusals, or plain lines
        reason = "\n".join(typed_fields.as_line(e) for e in (reason or []))
    owner = {}
    for context in contexts:
        path = draft_path(slug, context)
        try:
            batch = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for task in (batch if isinstance(batch, list) else [batch]):
            if isinstance(task, dict) and task.get("id"):
                owner.setdefault(str(task["id"]), set()).add(context)
    buckets = collections.defaultdict(list)
    domain_named: set = set()
    domain_scoped = True
    current = None

    def bucket_for(pointer_line):
        nonlocal domain_scoped
        ids = re.findall(r"T\d-\d{3}", pointer_line[:120])
        hits = set()
        for i in ids:
            owners_of_id = owner.get(i)
            if not owners_of_id:
                continue  # queue/complete id or unknown: not a draft-file blame
            hits |= set(owners_of_id)
        if len(hits) == 1:
            return next(iter(hits))
        if hits:
            domain_named.update(hits)
        else:
            domain_scoped = False  # a domain line the files cannot be narrowed to
        return "domain"  # no id, several files blamed, or unresolvable: whole-batch law

    for line in (reason or "").splitlines():
        if line.startswith("ERR"):
            current = line
            buckets[bucket_for(line)].append(line)
        elif current is not None and line.strip():
            # follow-up detail lines belong to the last pointer's bucket
            buckets[bucket_for(current)].append(line)
        elif re.search(r"T\d-\d{3}", line):
            # a batch-JOIN refusal names its units without an ERR prefix; an id-bearing
            # line IS a pointer. Instruction boilerplate has no ids and stays unrouted.
            buckets[bucket_for(line)].append(line)
        elif current is None and f"{slug}:" in line:
            # the join's zero-owner shape has no ids to follow - it is domain law by
            # definition: route it, never silently drop the verdict the loop awaits
            buckets["domain"].append(line)
            domain_scoped = False
        elif not line.strip():
            current = None
    files = {"domain": sorted(domain_named) if (domain_named and domain_scoped) else None}
    return {k: v for k, v in buckets.items() if v}, files


# The plan phase snapshots its binding inputs before ANY session, re-validates them at
# every mutation boundary and RESTORES phase-1 bytes on unlawful mutation, so damage
# never reaches the next launch. A lawful amendment keeps the SAME schema shape and
# passes the input's own gate; restructuring is never an amendment.


def lint_draft(path):
    """The agent-facing single-file check: `python3 <runner> --lint <draft file>`.

    Record schema and the dependency graph only, exactly what the batch emit refuses.
    """
    source = Path(path)
    try:
        loaded = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"ERR [{source.name}]: unreadable JSON: {exc}"
    batch = loaded if isinstance(loaded, list) else [loaded]
    batch, expand_errors = expand_unit_draft(batch)
    errors = list(expand_errors)
    task = batch[0] if isinstance(loaded, dict) else None
    # the slug is the RECORDS' project, not the filename's first dash-segment: project
    # slugs are hyphenated, and a truncated slug silently empties the floor laws.
    # Filename only as the last resort.
    slug = (str((task or {}).get("project") or "")
            or next((str(rec.get("project")) for rec in batch
                     if isinstance(rec, dict) and rec.get("project")), "")
            or source.name.split("-", 1)[0])
    world = draft_world(slug, exclude=source)
    # references resolve exactly as claim will resolve them: the session sees the
    # deterministic refusal at lint, before any of it is ever billed to a repair pass
    _hydrate(batch, slug, world)
    # mechanical completion at BOTH tiers: a board file may omit T1.ast_hints
    # and omit T3 records entirely - lint judges the COMPLETED draft, exactly as claim
    # will persist it, so no session is refused for not typing boilerplate
    complete_board_draft(batch)
    index = dict(world)
    staged = []
    for position, entry in enumerate(batch, start=1):
        label = (entry.get("id") if isinstance(entry, dict) and entry.get("id")
                 else f"{source.name}[{position}]")
        if not isinstance(entry, dict):
            errors.append(f"{label}: task must be a JSON object")
            continue
        reason = tasks.validate(entry, index, planning=True)
        if reason:
            errors.append(f"{label}: {reason}")
            board_ledger.tag("validate", errors[-1])
        if isinstance(entry.get("id"), str) and entry["id"] not in index:
            index[entry["id"]] = entry
        staged.append(entry)
    for entry in staged:
        hints = entry.get("ast_hints")
        for dep in (hints.get("dependencies", []) if isinstance(hints, dict) else []):
            ref = str(dep.get("task_id", "")).strip() if isinstance(dep, dict) else ""
            if ref and ref not in index:
                print(f"[advice] {entry.get('id')}: ast_hints.dependencies pins {ref}, "
                      "which is not drafted yet")
    stem = (source.name[len(slug) + 1:-len(".json")]
            if source.name.startswith(slug + "-") else "")
    if errors:
        formatted = [_format_error(e) for e in errors]
        board_ledger.refusals(slug, stem or None, "lint", formatted)
        return "\n".join(formatted)
    return "LINT-CLEAN (record schema and dependency graph)."


def claim_draft(slug, context):
    """`_claim_draft`, with every refusal recorded in the ledger."""
    problems, renames = _claim_draft(slug, context)
    board_ledger.refusals(slug, ddd.context_stem(context), "claim", problems)
    return problems, renames


def _claim_draft(slug, context):
    """Engine step after one planning session: the draft file joins the domain's id space.

    An id that collides with the queue, complete, or an already-drafted context is
    RENUMBERED here deterministically (the references inside the same file follow), so a
    session that miscounted never burns a repair turn on arithmetic the machine can do.
    Returns (problems, renames): problems are what the session still owns (malformed JSON,
    dangling pins); renames are reported for the symbol table's sake."""
    path = draft_path(slug, context)
    if not path.is_file():
        return [f"draft file missing: {path}"], {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        stamp_draft_meta(slug, context, clean=False, state="broken")
        return [f"{path.name}: unreadable JSON: {exc}"], {}
    batch = loaded if isinstance(loaded, list) else [loaded]
    if not batch or not all(isinstance(task, dict) for task in batch):
        stamp_draft_meta(slug, context, clean=False, state="broken")
        return [f"{path.name}: must be a JSON array of task objects"], {}
    was_compact = any(isinstance(t, dict) and "stage" not in t
                      and ("n" in t or "test" in t or "code" in t) for t in batch)
    batch, expand_errors = expand_unit_draft(batch)
    world = draft_world(slug, exclude=path)
    problems, renames = [], {}
    problems.extend(expand_errors)
    if expand_errors:
        stamp_draft_meta(slug, context, clean=False)
        return problems, {}
    # hydration: references resolve in Python (see hydrate_batch)
    hydrated = any(isinstance(t, dict) and any(k in t for k in SHORTHAND_KEYS)
                   for t in batch)
    for note in _hydrate(batch, slug, world):
        print(f"[wire  ] {slug}: {note}")
    mirrored, synthesized = complete_board_draft(batch)
    if synthesized:
        print(f"[wire  ] {slug}: {synthesized} stage-3 record(s) issued by the engine "
              "(triple completion - the refactor task is derived, never typed)")
    for note in wire_pin_edges(batch, world):
        print(f"[wire  ] {slug}: {note}")
    counters = {}
    originals = []  # (task, old id) recorded BEFORE any rename - the reference pass needs both spaces
    for task in batch:
        stage_match = settings.ID_PATTERN.match(str(task.get("id", "")))
        if not stage_match:
            problems.append(f"ERR [{path.name}]: task without a valid id")
            continue
        stage = int(stage_match.group(1))
        old = task["id"]
        originals.append((task, old))
        if old in world:
            numbers = [int(m.group(2)) for tid in world
                       if (m := settings.ID_PATTERN.match(tid)) and int(m.group(1)) == stage]
            numbers += [int(m.group(2)) for m in (
                settings.ID_PATTERN.match(str(t.get("id", ""))) for t in batch)
                if m and int(m.group(1)) == stage]
            counters.setdefault(stage, max(numbers) + 1)
            new_id = f"T{stage}-{counters[stage]:03d}"
            counters[stage] += 1
            renames[old] = new_id
            task["id"] = new_id
    if renames or was_compact or hydrated or mirrored or synthesized:
        own_export = {old: str(task.get("export") or "") for task, old in originals
                      if old in renames}
        for task, _old in originals:
            task["dependsOn"] = [renames.get(str(dep), str(dep)) for dep in task["dependsOn"]]
            if str(task.get("pairs") or "") in renames:      # the typed twin pointer follows
                task["pairs"] = renames[str(task["pairs"])]
            hints = task.get("ast_hints")
            if isinstance(hints, dict):
                for dep in hints.get("dependencies", []):
                    if not (isinstance(dep, dict) and str(dep.get("task_id", "")) in renames):
                        continue
                    ref = str(dep["task_id"])
                    # A pinned type is attributed by its NAME first: a reference whose type
                    # matches an OWN renamed unit follows the rename; one whose type belongs
                    # to the drafted world (the valid backward pin through the symbol table)
                    # keeps the world id. Only a reference no world task answers stays self.
                    if str(dep.get("type") or "") == own_export.get(ref) or ref not in world:
                        dep["task_id"] = renames[ref]
        path.write_text(json.dumps(batch, indent=1), encoding="utf-8")
    ids_here = {str(task.get("id")) for task in batch if isinstance(task, dict)}
    for task in batch:
        if not isinstance(task, dict):
            continue
        for ref in [str(d) for d in (task.get("dependsOn") or [])]:
            if ref not in world and ref not in ids_here:
                problems.append(f"ERR [{task.get('id')}].dependsOn: dangling reference {ref} "
                                "- not in the queue, the drafted contexts, or this file")
    if not problems:
        problems.extend(_single_file_errors(batch, world))
    # Stamp regardless of rewrites: a changed input flips freshness deterministically.
    # The verdict is stamped too, so a REJECTED draft never relaunches as fresh (only
    # claim=clean skips a session; rejected escalates to a re-draft).
    stamp_draft_meta(slug, context, clean=not problems, reasons=problems)
    return problems, renames


def _single_file_errors(batch, world):
    """The schema and graph checks, so a draft is never stamped clean only to be
    refused for them at the batch."""
    index = dict(world)
    for task in batch:
        index.setdefault(str(task.get("id")), task)
    staged = json.loads(json.dumps(batch))
    errors = []
    for task in staged:
        reason = tasks.validate(task, index, planning=True)
        if reason:
            errors.append(f"{task.get('id')}: {reason}")
            board_ledger.tag("validate", errors[-1])
    return [_format_error(e) for e in errors]


def emit_draft_batch(slug, contexts, refusals=()):
    """The ONE batch emit, run by the ENGINE after every context file is drafted:
    cross-context pins, provider closure and the claim law each see every file, at zero
    sessions. Returns the emit_tasks reason (None on success)."""
    paths = [draft_path(slug, context) for context in contexts]
    return emit_tasks([str(p) for p in paths if p.is_file()], refusals)
