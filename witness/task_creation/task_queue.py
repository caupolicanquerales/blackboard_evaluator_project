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
import shutil
import test_gate
import workspace
from law_policy import text_laws_enforced

# stable public API
from plan_drafts import LAW_VERSION, draft_dir, MAX_REDRAFTS, PLAN_SNAPSHOT_VERSION, _INPUT_VALIDATORS, _input_hashes, _plan_input_paths, _shape, _snapshot_input_files, apply_coordinate_gaps, clear_drafts, draft_is_fresh, draft_meta_path, draft_path, draft_reason, draft_state, record_redraft_attempt, refusal_reasons, restamp_inputs, snapshot_plan_inputs, stamp_draft_meta, verify_plan_inputs
from plan_board import BUILD_MANIFEST_EXPORT, BUILD_MANIFEST_EXPORT, DB_TASKS_SUFFIX, SCAFFOLD_EXPORT, ScaffoldUnresolved, _quarantined_scaffold_reasons, complete_task_ids, database_task_ids, draft_symbol_table, draft_world, load_index, load_valid_tasks, next_task_id, read_queue, recover_lost_scaffold, apply_reopen_requests, reopen_completed, request_reopen, replan_domain, retask_domain, retry_error_tasks, scaffold_task_id, send_to_error, stage_task_summary
from plan_wiring import OBSERVABILITY_SURFACES, ROUTE_PROSE_RE, SHORTHAND_KEYS, _claim_norm, _closest_spelling, _config_canon, _config_entry_shape, _duty_context_probe, _pin_simple, _route_key, _route_prose, _signature_param_text, _strategy_meter_floor, _unit_family, _wire_guard_visibility, _wire_manifest_edges, _z_has_table, _z_tables, complete_board_draft, enforcers_text, expand_unit_draft, hydrate_batch, mirror_pair_tables, pin_provider_errors, synthesize_triples, wire_config_coverage, wire_pin_edges, wire_root_gate
from plan_laws import SECURITY_REF_RE, SECURITY_TOKEN_SECTIONS, SECURITY_TRACE_FIELDS, _config_claim_errors, _inbound_units, _manifest_order_errors, _perf_budget_closure_errors, _pins, _planning_claim_lines, _product_identity_errors, _reserved_segment_errors, _security_claim_errors, _security_declared_ids, _security_reach_errors, _security_secret_inventory, _security_spec, _shared_literal_errors, _slice_coverage_errors, _slice_isolation_problems, _stage0_family_errors, _steplog_claim_errors, _strategy_language, _unit_text, _writable_channel_errors, _z3_prose_problems, planning_claim_gaps, security_claim_gaps




def emit_tasks(paths, refusals=()):
    """Validate a batch of task files against the schema, then write them to the queue.

    A path may hold one task object or an array of them, and several paths may be passed at
    once: one file per bounded context, validated as ONE batch (cross-context pins, provider
    closure and the security reach law see every file) while no single output turn carries
    the whole plan. Every validation error is reported in ONE message, and the remedy asked
    for is an EDIT of the named task objects, never a rewrite of the plan.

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
        # z4 mirror FIRST: a repair edits the code-side table and the twin follows.
        mirror_pair_tables(staged)
        pin_edge_notes = wire_pin_edges(staged, index)
        # z6 closure is MECHANICAL: wire the guard chains before the joins
        # read the tables, exactly as the manifest edges are wired below
        root_gate_notes = wire_root_gate(staged, index)
        wiring_notes = _wire_guard_visibility(staged, index)
        # Cross-task completeness: a unit pinned by anyone as a collaborator must spell
        # the surface its consumers touch - an empty method table there forces two
        # consumers to improvise the same type differently.
        producers: dict = {}
        for source in list(index.values()) + staged:
            if not isinstance(source, dict):
                continue
            for dep in (source.get("ast_hints") or {}).get("dependencies", []):
                if isinstance(dep, dict) and str(dep.get("task_id", "")).strip():
                    producers.setdefault(str(dep["task_id"]), set()).add(
                        f"{source.get('id')}: {dep.get('type')}")
        for producer_id, consumers in producers.items():
            producer = index.get(producer_id)
            if producer is None:
                errors.append(f"{producer_id}: collaborator pin by "
                              f"{sorted(consumers)[:2]} references no task in the batch, "
                              "queue or complete")
                continue
            if int(producer.get("stage") or 0) not in (1, 2):
                continue
            if not (producer.get("ast_hints") or {}).get("methods"):
                line = (f"{producer_id}: pinned as a collaborator by "
                        f"{sorted(consumers)[:3]} but its ast_hints.methods is empty - "
                        "spell the surface (accessors included) every consumer touches")
                # DISCLOSE the dependent per-record law on the line that forces the edit:
                # a null-rejecting intent demands a `semantics` note on every method entry,
                # and that check is silent while the table is empty. Without this sentence
                # the remedy for one verdict manufactures the refusal of another, and the
                # same defect costs two billed repair rounds. Enforcement stays in ONE
                # place (tasks.validate); the verdict merely projects it.
                if (text_laws_enforced()
                        and tasks.NULL_REJECT_RE.search(str(producer.get("intent") or ""))):
                    line += ("; this unit's intent rejects null, so every entry you write "
                             "also carries a required `semantics` note (the initial-state "
                             "encoding) - write it in the same edit")
                errors.append(line)
        # Plan validity across units: unowned file duties, config-less runtime plans and
        # request-encoding contradictions die here, at zero sessions.
        coverage_notes, coverage_errors = wire_config_coverage(staged, index)
        errors.extend(coverage_errors)
        errors.extend(tasks.plan_consistency(staged, index))
        errors.extend(pin_provider_errors(staged, index))
        errors.extend(_steplog_claim_errors(staged, index))
        errors.extend(_config_claim_errors(staged, index))
        errors.extend(_shared_literal_errors(staged, index, board_ids=board_ids))
        errors.extend(_security_claim_errors(staged, index))
        _claim_index = dict(index)
        _claim_index.update({str(t.get("id")): t for t in staged if t.get("id")})
        for _slug in sorted({str(t.get("project", "")) for t in staged if t.get("project")}):
            errors.extend(_planning_claim_lines(_slug, [
                record for record in _claim_index.values()
                if isinstance(record, dict) and str(record.get("project", "")) == _slug]))
        errors.extend(_reserved_segment_errors(staged))
        errors.extend(_writable_channel_errors(staged))
        errors.extend(_stage0_family_errors([], index))
        # One product, one name is judged at the batch authority: an `ERR [a, b]` line spans the
        # two contexts that minted it, and route_refusals narrows the domain repair to BOTH
        # files, so one session renames whichever copy it lawfully owns - the join is decided
        # where an answerer can reach both sides (a single-file claim tier cannot).
        errors.extend(_product_identity_errors(staged, index))
        manifest_notes = _wire_manifest_edges(staged, index)
        errors.extend(_manifest_order_errors(staged, index))
        if errors:
            reason = "\n".join([_format_error(e) for e in errors] + [
                "Fix EVERY error above by EDITING the named task objects in the draft file that "
                "holds them - never re-emit an unchanged file, never regenerate the whole plan "
                "(a rewrite of a domain plan costs far more than the same fix as an edit) - then "
                "re-emit the same files in ONE command."])
            telemetry.mark_error(current, reason)
            return reason
        for note in (manifest_notes + pin_edge_notes + root_gate_notes
                      + coverage_notes + wiring_notes):
            print(f"[wire  ] {note}")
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
        return typed_fields.as_line(line)
    return _format_text_error(line)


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


def _publish_obligation_errors(slug, stem, staged):
    """A context that PUBLISHES a product on a map edge must EXPORT it. The map's provider edges
    name the products (identifiers) consumers anchor; a draft that never exports one leaves that
    anchor unbindable, and the only file that can add it is this one - so it is demanded HERE, at
    the drafting session's own lint, where one edit answers it, not at the batch where a billed
    cross-context repair would. Data read off the board (the map), never a hardcoded vocabulary;
    matched on the canonical identifier so a business term and its type are one. Silence (no
    provider edges) is legitimate - a pure consumer context."""
    required = ddd.published_products_for_stem(slug, stem)
    if not required:
        return []
    have = {ddd.canonical_product(tasks.exported_product(r) or "")
            for r in staged if isinstance(r, dict) and int(r.get("stage") or 0) == 2}
    have.discard("")
    out = []
    for prod in required:
        if ddd.canonical_product(prod) not in have:
            out.append(
                f"the context map schedules {stem!r} to PUBLISH '{prod}', but no stage-2 unit here "
                f"exports it - add the published-language type '{prod}' as a unit (a sibling "
                "context anchors it by exactly this name; a class that merely uses it does not "
                "satisfy the edge). The identifier is the map's, not yours to rename.")
    return out


def lint_draft(path):
    """The agent-facing single-file check: `python3 <runner> --lint <draft file>`.

    Strict where one file can be judged alone - schema, per-task contract, dangling
    pins (a forward pin into an undrafted context is unlawful: the pin source is the
    symbol table), reserved segments, the writable channel - and explicitly DEFERRED
    where the batch is the unit of truth - duty claims, step-log ownership, the cross-unit
    literal join, provider closure across contexts. The batch emit after the last context
    is the authority; the repair session carries its refusals.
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
    hy_problems, _hy_notes = hydrate_batch(batch, slug, world)
    errors.extend(hy_problems)
    # mechanical completion at BOTH tiers: a board file may omit T1.ast_hints
    # and omit T3 records entirely - lint judges the COMPLETED draft, exactly as claim
    # will persist it, so no session is refused for not typing boilerplate
    complete_board_draft(batch)
    index = dict(world)
    staged = []
    reasons = {}
    for position, entry in enumerate(batch, start=1):
        label = (entry.get("id") if isinstance(entry, dict) and entry.get("id")
                 else f"{source.name}[{position}]")
        if not isinstance(entry, dict):
            errors.append(f"{label}: task must be a JSON object")
            continue
        reason = tasks.validate(entry, index, planning=True)
        if reason:
            errors.append(f"{label}: {reason}")
        reasons[label] = reason or ""
        if isinstance(entry.get("id"), str) and entry["id"] not in index:
            index[entry["id"]] = entry
        staged.append(entry)
    # Forward pins are the split's one new temptation: name them exactly, with the
    # lawful alternative (the symbol table, or draft the provider first). A dependsOn
    # the per-task validator already called unresolvable is not reported twice - the
    # extra value here is the FIELD pointer and the pin law, not a second refusal.
    for entry in staged:
        if not isinstance(entry, dict):
            continue
        tid = str(entry.get("id") or "?")
        seen = reasons.get(tid, "")
        refs = [(str(d), "dependsOn") for d in (entry.get("dependsOn") or []) if str(d).strip()]
        for dep in (entry.get("ast_hints") or {}).get("dependencies", []) if isinstance(
                entry.get("ast_hints"), dict) else []:
            if isinstance(dep, dict) and str(dep.get("task_id", "")).strip():
                refs.append((str(dep["task_id"]), "ast_hints.dependencies"))
        for ref, field in refs:
            if ref not in index:
                if field == "dependsOn" and f"dependsOn {ref}" in seen:
                    continue
                errors.append(
                    f"{tid}.{field}/{ref}: references no task in the queue, the drafted "
                    "contexts, or this file - a context not yet drafted cannot be pinned; "
                    "pin only through the symbol table, or let the provider context's units "
                    "depend on yours")
    errors.extend(_reserved_segment_errors(staged))
    errors.extend(_writable_channel_errors(staged))
    errors.extend(_product_identity_errors(staged, world))
    errors.extend(_stage0_family_errors(staged, world))
    # The build-manifest precedence edge is NOT refused here on purpose: `emit_tasks` WIRES it
    # mechanically (`_wire_manifest_edges` runs before the same check at the authority), so a
    # unit that omits the manifest id in its draft is completed for free at emit. Refusing it at
    # lint forced the session to REWRITE its whole multi-unit draft to hand-type an id the engine
    # injects anyway - a billed full-rewrite for bookkeeping. The law is unchanged at the batch
    # authority; only the cheap in-session tier stops charging for it.
    stem = (source.name[len(slug) + 1:-len(".json")]
            if source.name.startswith(slug + "-") else "")
    if stem:
        errors.extend(_slice_coverage_errors(slug, stem, staged))
        errors.extend(_publish_obligation_errors(slug, stem, staged))
    # per-record joins that need no sibling file: refusing at lint costs one edit, at the
    # batch a repair session
    errors.extend(tasks.per_record_signal_problems(staged))
    errors.extend(_z3_prose_problems(staged, _strategy_meter_floor(slug)))
    errors.extend(_slice_isolation_problems(staged))
    errors.extend(_perf_budget_closure_errors(slug, staged))
    if errors:
        return "\n".join([_format_error(e) for e in errors])
    return ("LINT-CLEAN (this context's slice coverage ran: duties and floor steps "
            "accounted for; the cross-context laws remain DEFERRED to "
            "the engine's single --emit: the shared-literal join, provider closure "
            "across contexts, whole-board step-log ownership, the security reach into "
            "a sibling's surface).")


def claim_draft(slug, context):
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
    # hydration: references resolve in Python (see hydrate_batch); a refusal
    # here is the same one the session already saw at lint - ids are never rewritten on
    # a draft that will not claim, so the bytes stay as the session left them
    hydrated = any(isinstance(t, dict) and any(k in t for k in SHORTHAND_KEYS)
                   for t in batch)
    hy_problems, hy_notes = hydrate_batch(batch, slug, world)
    if hy_problems:
        stamp_draft_meta(slug, context, clean=False)
        return hy_problems, {}
    for note in hy_notes:
        print(f"[wire  ] {slug}: {note}")
    mirrored, synthesized = complete_board_draft(batch)
    if synthesized:
        print(f"[wire  ] {slug}: {synthesized} stage-3 record(s) issued by the engine "
              "(triple completion - the refactor task is derived, never typed)")
    for note in wire_pin_edges(batch, world):
        print(f"[wire  ] {slug}: {note}")
    # One product, one name is a CROSS-CONTEXT join, not a per-file fact: it compares this
    # draft's exports against every sibling's, so the tier that can answer it is the one whose
    # repair scope holds BOTH colliding files - the batch (route_refusals sends an id-spanning
    # line to the domain bucket with both drafts open, exactly the sibling-anchor precedent).
    # Judged HERE, a single context's claim hands its own-file repair a join against files it
    # may not touch: one context minting several shared names (unavoidable when bounded
    # contexts draft concurrently and each mints the obvious name for a cross-cutting duty) gets
    # more collisions than one bounded budget can rename, the bucket exhausts, and the wave
    # parks - the same class this file's lint note already defers to the emit. The law stands:
    # it is judged at the lint tier for the cheap in-session rename and at the batch authority
    # for every collision, so a colliding batch cannot be emitted, only the TIER moved.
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
        problems.extend(_single_file_errors(slug, context, batch, world))
    # Stamp regardless of rewrites: a changed input flips freshness deterministically.
    # The verdict is stamped too, so a REJECTED draft never relaunches as fresh (only
    # claim=clean skips a session; rejected escalates to a re-draft).
    stamp_draft_meta(slug, context, clean=not problems, reasons=problems)
    return problems, renames


def _single_file_errors(slug, context, batch, world):
    """Every law one draft file can answer alone, so a draft is never stamped clean only to
    be refused for it at the batch. Cross-file joins (product identity, sibling pins,
    shared literals) stay with the emit, whose repair can open both files."""
    index = dict(world)
    for task in batch:
        index.setdefault(str(task.get("id")), task)
    staged = json.loads(json.dumps(batch))
    errors = []
    for task in staged:
        reason = tasks.validate(task, index, planning=True)
        if reason:
            errors.append(f"{task.get('id')}: {reason}")
    errors.extend(_reserved_segment_errors(staged))
    errors.extend(_writable_channel_errors(staged))
    errors.extend(_stage0_family_errors(staged, world))
    stem = ddd.context_stem(context)
    errors.extend(_slice_coverage_errors(slug, stem, staged))
    errors.extend(_publish_obligation_errors(slug, stem, staged))
    errors.extend(tasks.per_record_signal_problems(staged))
    errors.extend(_perf_budget_closure_errors(slug, staged))
    return [_format_error(e) for e in errors]


def emit_draft_batch(slug, contexts, refusals=()):
    """The ONE batch emit, run by the ENGINE after every context file is drafted:
    cross-context pins, provider closure and the claim law each see every file, at zero
    sessions. Returns the emit_tasks reason (None on success)."""
    paths = [draft_path(slug, context) for context in contexts]
    return emit_tasks([str(p) for p in paths if p.is_file()], refusals)
