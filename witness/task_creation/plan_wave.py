"""plan_wave - the phase-2 planning loop: one bounded-context session per
context, engine-side claim, routed bounded repair, ONE batch emit, the
post-amendment shape gate. Sessions decide, Python joins and judges.

It lives in task_creation/ because it is the engine side of the planner role:
`watchers/agent-planner-architect.py` drives it."""
from pathlib import Path

import settings
import ddd
import prompts
import task_queue
import workspace
from plan_migrate import migrate_typed
from plan_wiring import bind_cross_owner_test_rows, resolve_sibling_anchors



WAVE_TYPED_FIELDS = ("pairs", "kind", "test_rows", "security", "installs")
# The prose claims the batch tier itself reads, bound at the emit for free. `files` is
# excluded on purpose (see the binding pass in _batch): its law demands an owning record,
# and an artifact an earlier phase already delivered has none.

PLANNER_REPAIR_ROUNDS = 2  # engine-side refusals are ROUTED: every guilty bucket
# gets TWO bounded repair passes over ITS OWN lines; a third pass over the same ERR text is
# a retry storm; --replan is the lawful third try. The bucket fingerprint guard additionally starves any bucket whose
# repair changed no byte, so a round is only ever billed on a bucket that can move.


def _plan_domain_tasks(args, backend, slug):
    """ONE planner session per bounded context, the ENGINE emitting the batch.

    The session sees only what it needs - the strategy, ITS digest slice (duties with
    their rule rows and matched mechanism rows pre-attached), and the symbol table of
    already-drafted contexts - so the draft of context N never rides the turns of
    context N+1 (per-turn transcript re-sends are expensive). The batch laws survive:
    claims, provider closure and cross-context pins still see every file at once,
    because the batch `--emit` is a Python call, not an agent turn. Id arithmetic,
    collisions and dangling joins are repaired by Python first (claim_draft); only a
    real plan defect costs a repair session, and at most two."""
    digest, problems = ddd.write_phase2_digest(slug)
    for line in problems[:5]:
        print(f"[fatal] digest {slug}: {line}")
    if problems:
        return False, ("the phase-2 digest refused - a duty or covers id resolves to no "
                       "rule row; relaunch with --replan " + slug)
    print(f"[digst] {slug}: {digest.name} carries duties, joined rules, matched table rows")
    # snapshot the binding inputs BEFORE any session can touch them
    task_queue.snapshot_plan_inputs(slug)
    # PHASE 1.5: the ONE stage-0 build-manifest is ENGINE data (the stack table's Build
    # coordinates filtered by the planned capabilities), queued before any session so
    # every context sees the same manifest.
    manifest_id, manifest_notes, manifest_problems = ddd.plan_build_manifest(slug)
    for line in manifest_notes:
        print(f"[wire  ] {slug}: {line}")
    for line in manifest_problems:
        print(f"[fatal] manifest prepass {slug}: {line}")
    if manifest_problems:
        return False, ("the engine could not queue the ONE build manifest: "
                       + "; ".join(manifest_problems[:3]))
    contexts = [ddd.ROOT_CONTEXT] + ddd.context_draft_order(slug)
    if len(contexts) == 1:
        return False, f"{slug}: the strategy declares no bounded contexts to plan"
    # selective clear: drafts newer than every plan input are a previous (crashed or
    # budget-killed) run's RESULT and cost no session; only stale bytes are dropped.
    removed = []
    for context in contexts:
        path = task_queue.draft_path(slug, context)
        state = task_queue.draft_state(slug, context)
        # an UNJUDGED draft (no sidecar) goes to the claim gate; only stale or damaged
        # files are dropped.
        if path.is_file() and state in ("broken", "stale"):
            path.unlink()
            removed.append(path.name)
            task_queue.draft_meta_path(slug, context).unlink(missing_ok=True)
        # a lingering legacy .gaps.json is stale noise and goes with its draft
        legacy = str(path)[:-len(".json")] + ".gaps.json"
        if Path(legacy).is_file():
            Path(legacy).unlink()
    if removed:
        print(f"[draft ] {slug}: cleared stale drafts {', '.join(removed)}")
    drafted = []
    # Slice preparation first for EVERY context: it is pure Python and a refusal must not
    # surface after sessions were billed. PLAN_PARALLEL <= 1 keeps serial order; the
    # parallel path only changes WHEN sessions run.
    slices = {}
    for context in contexts:
        slice_path, slice_problems = ddd.write_phase2_digest_slice(slug, context)
        if slice_problems:
            return False, f"{slug}/{context}: " + "; ".join(slice_problems[:3])
        slices[context] = slice_path

    def _state_gate(context):
        """Prints the resume/validate/redraft line; (proceed, needs_session, reason)."""
        state = task_queue.draft_state(slug, context)
        if state == "fresh":
            print(f"[resume] {slug}/{ddd.context_stem(context)}: draft kept - current facts, "
                  "clean verdict; claimed without a session")
            return True, False, ""
        if state == "unjudged":
            # no sidecar (killed run), a LAW bump, or a pre-verdict stamp: the claim gate
            # re-VALIDATES these bytes for free - a session is billed only when the law
            # actually refuses them.
            print(f"[draft ] {slug}/{ddd.context_stem(context)}: not validated against the "
                  "current law/facts yet - the claim gate re-validates it free")
            return True, False, ""
        if state == "exhausted":
            return False, False, (f"{slug}/{context}: refused the claim gate after "
                                  f"{task_queue.MAX_REDRAFTS} re-draft sessions - the "
                                  "escalation ladder is spent; inspect the draft, its "
                                  "digest slice and the refusal history, fix the plan (or "
                                  f"the law), then --replan {slug}")
        if state == "rejected":
            attempt = task_queue.record_redraft_attempt(slug, context)
            print(f"[redraft] {slug}/{ddd.context_stem(context)}: the board refused this "
                  f"draft under the current law - re-draft "
                  f"{attempt}/{task_queue.MAX_REDRAFTS} (bounded escalation)")
        return True, True, ""

    def _run_session(context, siblings=None, next_free=None):
        """One planner session for one context; the failed-session-with-bytes rule is
        identical serial or parallel: the claim gate, not the session exit, judges."""
        symbols_path = None
        if drafted:
            symbols_path = (task_queue.draft_dir()
                            / f"{slug}-symbols-{ddd.context_stem(context)}.json")
            symbols_path, write_problems = task_queue.draft_symbol_table(
                slug, drafted, symbols_path)
            if write_problems:
                return False, "; ".join(write_problems)
        message = prompts.build_planner_prompt(
            workspace.get_project_root(), settings.BOARD_CLI,
            slug, context, task_queue.draft_path(slug, context), slices[context],
            symbols_path, next_free if next_free is not None else _next_free_for(slug),
            [c for c in contexts if c not in drafted and c != context],
            siblings=siblings)
        refused = task_queue.refusal_reasons(slug, context)
        if refused:
            message += ("\n\nA previous draft of this context was REFUSED. The file is still at "
                        f"{task_queue.draft_path(slug, context)}; fix exactly these lines:\n"
                        + "\n".join(refused))
        ok, reason = backend.run_planner(args, slug, context, message)
        if not ok:
            # a failed (e.g. budget-killed) session that left bytes keeps its draft for the
            # claim gate; only total absence of a draft re-plans.
            if task_queue.draft_state(slug, context) == "absent":
                return False, f"{slug}/{context}: {reason}"
            print(f"[draft ] {slug}/{ddd.context_stem(context)}: the session failed "
                  f"({reason[:120]}) but its draft stands - the claim gate judges it, "
                  "refusals route to the bounded repair rounds")
        return True, ""

    def _claim_and_repair(context):
        claim_problems, renames = task_queue.claim_draft(slug, context)
        for old, new in sorted(renames.items()):
            print(f"[id    ] {slug}: {old} -> {new} (draft ids joined to the board's number space)")
        round_left = PLANNER_REPAIR_ROUNDS
        while claim_problems and round_left:
            round_left -= 1
            print(f"[repair] {slug}/{context}: {len(claim_problems)} draft problem(s), "
                  f"{round_left} repair session(s) left")
            for line in claim_problems[:8]:
                # a supervisor that cannot see the refusal text cannot root-cause a stop
                print(f"[repair]   {line[:240]}")
            before = _repair_fingerprint(slug, [context])
            backend.run_planner_repair(
                args, slug, prompts.build_planner_repair_prompt(
                    settings.BOARD_CLI, slug, "\n".join(claim_problems[:40]),
                    [task_queue.draft_path(slug, context)], digest))
            if _repair_fingerprint(slug, [context]) == before:
                return False, (f"{slug}/{context}: the repair session changed no draft "
                               "byte - refusing identically would burn the next round; "
                               "operator decision or --replan " + slug)
            claim_problems, more = task_queue.claim_draft(slug, context)
            renames.update(more)
        if claim_problems:
            return False, (f"{slug}/{context}: the draft still refuses after "
                           f"{PLANNER_REPAIR_ROUNDS} repair session(s): "
                           + "\n".join(claim_problems[:5]))
        drafted.append(context)
        return True, ""

    parallel = settings.PLAN_PARALLEL > 1 and len(contexts) > 2
    if not parallel:
        for context in contexts:
            proceed, needs_session, why = _state_gate(context)
            if not proceed:
                return False, why
            if needs_session:
                ok, why = _run_session(context)
                if not ok:
                    return False, why
            ok, why = _claim_and_repair(context)
            if not ok:
                return False, why
    else:
        # PHASE P: drafting dominates planning time. The root pass stays first
        # (the symbol table every sibling pins its gate/config ids from), then bounded
        # contexts draft CONCURRENTLY - each writes only its own draft file, and each
        # lint runs on its own file: sessions share no writable state. Claims stay
        # sequential (ids, sidecar verdicts), and {type, context} anchors the siblings
        # left instead of unknown ids are bound by resolve_sibling_anchors below, all
        # before the ONE batch emit. Wall time moves from sum(sessions) to root + max.
        root = contexts[0]
        proceed, needs_session, why = _state_gate(root)
        if not proceed:
            return False, why
        if needs_session:
            ok, why = _run_session(root)
            if not ok:
                return False, why
        ok, why = _claim_and_repair(root)
        if not ok:
            return False, why
        bounded = contexts[1:]
        to_run = []
        for context in bounded:
            proceed, needs_session, why = _state_gate(context)
            if not proceed:
                return False, why
            if needs_session:
                to_run.append(context)
        next_free = _next_free_for(slug) if to_run else None
        outcomes = {}
        workers = []
        import threading

        def _worker(context):
            outcomes[context] = _run_session(
                context, siblings=[c for c in bounded if c != context], next_free=next_free)

        slot = max(1, int(settings.PLAN_PARALLEL))
        queue_threads = [threading.Thread(target=_worker, args=(c,), daemon=True) for c in to_run]
        live = []
        for t in queue_threads:
            while len(live) >= slot:
                for x in list(live):
                    if not x.is_alive():
                        live.remove(x)
                if len(live) >= slot:
                    live[0].join(1)
            t.start()
            live.append(t)
        for t in live:
            t.join()
        for context in to_run:  # report in board order, first failure decides
            ok, why = outcomes.get(context, (False, f"{slug}/{context}: session thread died"))
            if not ok:
                return False, why
        for context in bounded:
            ok, why = _claim_and_repair(context)
            if not ok:
                return False, why
    # Refusals are ROUTED: an `ERR [id]` pointer names one context file, so each bucket
    # gets its own lines, files and rounds; only cross-context lines ("domain") repair
    # the whole batch. The batch judgment first binds sibling anchors: unresolvable
    # pins refuse to the consumer, resolvable ones become pair edges.
    def _batch():
        problems, bound = resolve_sibling_anchors(slug, drafted)
        for note in bound:
            print(f"[wire  ] {slug}: {note} (engine binding - sibling anchor)")
        # ONE verdict per pass: anchor refusals used to SHORT-CIRCUIT the
        # batch laws below, so consecutive passes counted different LAYERS (36 -> 2 -> 33):
        # a repair that re-spelled a broken pin as a bad anchor billed a whole extra round
        # just to reveal what the previous pass had never measured. The batch laws now run
        # on every pass and the anchor lines ride in FRONT of its verdict. Nothing unsafe:
        # an anchor line forces the refusal, emit writes nothing on a refusal, so an unbound
        # context pin can never ship; the cross-owner bind degrades honestly while anchors
        # stay unbound (its edge is wired the round the anchor resolves).
        # The y3 remedy the security law itself names is fully specified, so it is bound
        # HERE, not billed: rows Python can add never reach a repair round - unbound, they
        # would bill one session per enforcement pair per round and starve the emit.
        # Runs AFTER the anchor bind: the reach join the law makes
        # needs sibling pins resolved, so the seed sees the batch as emit will.
        for note in bind_cross_owner_test_rows(slug, drafted, task_queue.load_index()):
            print(f"[wire  ] {slug}: {note} (engine binding - cross-owner test row)")
        # What a session proved in prose, the engine types. The batch laws read the TYPED
        # field first, so a claim that never lands in the table is a claim the emit judges
        # twice under two spellings - and `schema_gen` says gen-2 while half the board is
        # still prose. Every value here is derived from the record's own words and the specs
        # the gates already consulted (plan_migrate), written only on dirty files, never
        # overwriting a field a session typed: bookkeeping, not judgment, so it never bills.
        # `files` is deliberately NOT bound here: the file-duty law refuses a typed artifact
        # no record's path owns, and an artifact an earlier stage already delivered has no
        # record to receive that duty - binding it at the emit would manufacture a refusal
        # the repair ladder cannot answer. The whole-board verb keeps that field.
        for context_name, changes in sorted(migrate_typed(slug, apply=True,
                                                          fields=WAVE_TYPED_FIELDS).items()):
            for task_id in sorted(changes):
                print(f"[wire  ] {slug}/{context_name}: {task_id} += "
                      f"{', '.join(sorted(changes[task_id]))} "
                      "(engine binding - prose claim typed from the record's own words)")
        return task_queue.emit_draft_batch(slug, drafted, problems)

    # A strategy that is already unlawful would have its whole batch emitted against it and
    # then fail the post-emit shape gate, leaving tasks on a board nobody can finish. Judged
    # BEFORE the emit (zero sessions): a deterministic, park-able verdict instead of damage.
    reason = ddd.validate_strategy(slug)
    if reason:
        return False, (f"strategy {slug} is not lawful before the batch emit - {reason}; "
                       f"nothing was emitted; relaunch with --replan {slug} if the schema "
                       "itself must change")
    reason = _batch()
    # A sweep bills one session PER GUILTY BUCKET, so the global cap scales with the
    # bucket count (contexts + "domain"); the per-bucket cap and fingerprint starvation
    # are the real storm guards.
    total_rounds, max_rounds = 0, PLANNER_REPAIR_ROUNDS * (len(drafted) + 1)
    bucket_rounds = {}
    stuck = {}
    while reason and total_rounds < max_rounds:
        buckets, scope = task_queue.route_refusals(reason, slug, drafted)
        routed = sum(len(v) for v in buckets.values())
        blame = ", ".join(f"{k} [{len(v)} line(s)]" for k, v in sorted(buckets.items()))
        print(f"[emit  ] {slug}: the batch refused ({routed} routed line(s)); blame: "
              f"{blame or 'no routed lines'}")
        for line in [l for l in reason.splitlines() if l.strip()][:8]:
            print(f"[emit  ]   {line[:240]}")
        progress = False
        for bucket, lines in sorted(buckets.items()):
            # a domain repair reads ONLY the files its lines name
            # unless a line names none of them - the whole-board reading is for true
            # whole-board laws, not for a join that spans two contexts.
            files = ((scope.get("domain") or drafted) if bucket == "domain" else [bucket])
            if bucket_rounds.get(bucket, 0) >= PLANNER_REPAIR_ROUNDS:
                continue  # this bucket had its rounds; the domain verdict stands
            bucket_rounds[bucket] = bucket_rounds.get(bucket, 0) + 1
            total_rounds += 1
            before = _repair_fingerprint(slug, files)
            backend.run_planner_repair(
                args, slug, prompts.build_planner_repair_prompt(
                    settings.BOARD_CLI, slug, "\n".join(lines),
                    [task_queue.draft_path(slug, c) for c in files],
                    digest if bucket == "domain" else
                    # a routed repair reads its OWN context's slice of the digest -
                    # the duties it is accountable for, not the whole domain's
                    ddd.phase2_slice_path(slug, bucket)))
            # a repair may amend strategy TEXT lawfully; restructuring is
            # rolled back at the boundary, never carried to the next launch
            restored, amended = task_queue.verify_plan_inputs(slug)
            for name in restored:
                print(f"[heal  ] {slug}: {name} restored to the phase-1 snapshot - a "
                      "session mutated it outside its amendment rights")
            for name in amended:
                print(f"[warn  ] {slug}: {name} carries a lawful rule (t)/(k) text "
                      "amendment; phase-1 bytes stay snapshotted")
            if amended:
                for context_name in drafted:
                    task_queue.restamp_inputs(slug, context_name)
            if _repair_fingerprint(slug, files) == before:
                # A no-op is the guilty BUCKET's verdict, not the domain's: exhaust that
                # bucket (no more billing) and let the others take their turns, so one
                # unroutable line cannot starve fixable errors.
                bucket_rounds[bucket] = PLANNER_REPAIR_ROUNDS
                stuck[bucket] = lines
                print(f"[emit  ] {slug}: {bucket} changed no draft byte - the bucket "
                      "is exhausted and its lines ride to the final verdict; other "
                      "buckets keep their rounds")
                continue
            progress = True
        if not progress:
            break
        reason = _batch()
    if reason:
        # the verdict carries ITS LINES whatever shape the refusing rule wrote them in:
        # filtering for an "ERR " prefix silently dropped verdicts whose rule phrases
        # differently. The pointer format is for ROUTING; the record shows every line.
        first = [line for line in reason.splitlines() if line.strip()][:5]
        starved = "; exhausted without progress: " + ", ".join(sorted(stuck)) if stuck else ""
        return False, ("the batch still refuses after "
                       f"{total_rounds} repair round(s){starved}; relaunch with --replan "
                       f"{slug} - " + " | ".join(first))
    if not any((match := settings.ID_PATTERN.match(task_id)) and int(match.group(1)) >= 1
               for task_id in task_queue.load_index()):
        return False, f"{slug}: the planner queued no application tasks"
    # post-amendment shape gate: sessions may amend strategy text (rule (t)) but not its
    # shape; re-validating here fails the same launch that made the damage.
    reason = ddd.validate_strategy(slug)
    if reason:
        return False, (f"strategy {slug} no longer satisfies its shape after the planning "
                       f"pass - {reason}; an amendment may only reword sentences of "
                       f"existing fields; relaunch with --replan {slug} if the schema "
                       "itself must change")
    print(f"[plan  ] {slug}: {len(drafted)} bounded-context session(s), one batch emit")
    return True, ""




def _repair_fingerprint(slug, contexts):
    """Digest of every draft + input file a repair session could lawfully change. A repair
    that changes nothing cannot change the next emit's verdict, so no further session
    is billed."""
    import hashlib
    h = hashlib.sha256()
    for path in ([task_queue.draft_path(slug, c) for c in contexts]
                 + task_queue._plan_input_paths(slug)):
        try:
            h.update(path.read_bytes())
        except OSError:
            h.update(b"<absent>")
    return h.hexdigest()




def _next_free_for(slug):
    """The next-free ids the planner's file starts from: the board's index plus every
    drafted file already claimed for THIS domain (the symbol table carries the same
    numbers; stating them in the brief is the one id rule the session must see early)."""
    world = task_queue.draft_world(slug)
    stages = {}
    # stage 0 included: a planner needs the next-free T0 printed rather than guessed
    # (a hand-picked id leaves confusing gaps).
    for stage in (0, 1, 2, 3):
        numbers = [int(m.group(2)) for tid in world
                   if (m := settings.ID_PATTERN.match(tid)) and int(m.group(1)) == stage]
        stages[f"T{stage}"] = f"T{stage}-{(max(numbers) + 1 if numbers else 1):03d}"
    return stages
