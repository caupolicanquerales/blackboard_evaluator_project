"""tdd_engine._drain: drain_queue"""
import sys
from importlib import import_module as _im
import heapq
import json
import re
import shutil
import time
from pathlib import Path
import attempt_ledger
import assembly
import lifecycle
import dispatchers
import refactor_audit
import settings
import task_queue
import test_gate
import tasks
import telemetry
import verification
import workspace
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_blocked_by_peers': '_attribution',
    '_mock_impossible_owner': '_attribution',
    '_note_on_quarantine': '_attribution',
    '_payload_proven_harmless': '_attribution',
    '_peers_outstanding': '_attribution',
    '_warn_unrevertable_poison': '_attribution',
    '_missing_artifact_problem': '_execute',
    '_reopen_contract_regression': '_execute',
    '_t3_foreign_symbols': '_execute',
    'execute_with_tdd': '_execute',
    '_build_manifest_duty': '_grants',
    '_ensure_task_parent': '_grants',
    '_log_wait': '_grants',
    '_manifest_duty_pending': '_grants',
    '_tester_close_out': '_grants',
    'quarantine_dependents': '_grants',
    'DeferredTask': '_pending',
    'ExhaustedTask': '_pending',
    'FatalPipeline': '_pending',
    '_sibling_payloads_pending': '_pending',
    '_unresolvable_missing': '_pending',
    '_surface_rollback_hole': '_terminal',
}


def _undo_refactor(task, eval_state):
    """Restore the production sources the evaluator session changed (the tree it started from
    is the last proven green); the unit is then judged on the failure, not on poisoned code."""
    import red_guard
    before = eval_state.get("sources")
    if before is not None:
        red_guard.restore_sources(task, before)
        print(f"[revert] {task['id']}: refactor undone - sources restored to the pre-session tree")


def drain_queue(args, invoke_for_task):
    """Drain the claimed stage's queue once (stages 0, 1, 3 and 4; stage 2 is event-driven).

    A stage watcher passes `args.stage` and `args.only`: ONE claimed unit is attempted, with
    one session billed under its own lock. Nothing here scans or repairs other units.

    The queue and completion folders are scanned once per pass. Tasks that become
    ready after a completion are pushed onto a heap ordered by (stage, project, path),
    keeping work grouped by domain within each stage.

    ``invoke_for_task(task, feedback)`` runs the backend-specific agent call.
    With ``args.parallel > 1`` independent domains run concurrently; at most one
    task per project is in flight so concurrent builds never share a target/ dir.
    """
    kept, complete_ids = [], set()
    try:
        kept, complete_ids = task_queue.load_valid_tasks()
    except task_queue.ScaffoldUnresolved as scaffold:
        raise FatalPipeline(str(scaffold))
    # queue membership changed since the last pass: rebuild the payload scans once
    dispatchers.invalidate_payload_cache()
    if not kept:
        return 0, []

    by_id = {task["id"]: task for _, task in kept}
    files = {task["id"]: file for file, task in kept}
    by_stage = {}
    for _, task in kept:
        by_stage.setdefault(task["stage"], []).append(task["id"])

    pending_deps = {}
    dependents = {}
    for task_id, task in by_id.items():
        unmet = [dep for dep in task["dependsOn"] if dep not in complete_ids]
        pending_deps[task_id] = len(unmet)
        for dep in unmet:
            dependents.setdefault(dep, []).append(task_id)

    processed = {"count": 0}
    attempted = set()
    remaining = set(by_id)
    deferred_ids = set()

    def eligible(task_id):
        """Attemptable: every dependency is complete, or a same-stage peer already attempted.

        A stage-2 unit defers when the whole-module compile fails on a sibling's symbols. Blocking
        that sibling afterwards would freeze the domain: nothing gets woven, so the failure repeats.
        Attempt eligibility therefore travels inside the stage, while completion (what the evaluator
        stage needs) still requires the dependency to be genuinely done.
        """
        task = by_id[task_id]
        for dep in task["dependsOn"]:
            if dep in complete_ids:
                continue
            if dep in deferred_ids and by_id.get(dep, {}).get("stage") == task["stage"]:
                continue
            return False
        return True

    def closures_for(task):
        eval_state = {}

        def invoke(feedback):
            _ensure_task_parent(task)
            if (task["stage"] == 0 and feedback is None
                    and workspace.task_path(task["project"], task["path"]).is_file()
                    and not _build_manifest_duty(task)):
                print(f"[skip-agent] {task['id']} bootstrap artifact already on disk "
                      f"({task['path']}); no agent session needed")
                return True, ""
            if (task["stage"] == settings.TESTER_STAGE and feedback is None
                    and workspace.task_path(task["project"], task["path"]).is_file()):
                # Resume guard: a killed tester can leave a valid test + red record without
                # [done]. Close it out deterministically (re-dispatching the contract) instead
                # of re-billing the whole session (~130K). Invalid record -> fall through:
                # the tester runs again and overwrites it, exactly as before.
                ok_red, reason_red = _tester_close_out(task)
                if ok_red:
                    print(f"[skip-agent] {task['id']} test and valid red record on disk; "
                          "contract dispatched without a new session")
                    return True, ""
            # Every path below may BILL a session: the lifecycle cap is checked once, here,
            # and each billed session is recorded below (the ledger's single writer).
            blocked = lifecycle.session_block(task["id"])
            if blocked:
                raise ExhaustedTask(blocked)
            if task["stage"] == settings.EVALUATOR_STAGE:
                # Session-shape storm (15:30): thirteen evaluators were BILLED to
                # re-verify a module that could not compile because a peer T2's class
                # was missing while its owner re-attempted. Defer before paying the
                # session: the same free evidence check the verify gate uses.
                root_b = workspace.project_root_for(task["project"])
                ok_b, reason_b = verification.verify_project(
                    root_b, args.verify, args.verify_timeout)
                if not ok_b:
                    # O1: the deferral reads the build verdict NORMALIZED BY THE TOOL
                    # (verification routes the same parse() the test CLI uses)
                    foreign = _t3_foreign_symbols(
                        task, verification.verify_verdict(root_b, args.verify))
                    if foreign:
                        raise DeferredTask(
                            f"module build misses {', '.join(sorted(foreign)[:3])}: owned by "
                            "live sibling units - evaluator session not billed")
            pre_edit_snapshot = (refactor_audit.snapshot_sources(task)
                                 if task["stage"] == settings.EVALUATOR_STAGE else None)
            tester_before = None
            if task["stage"] == settings.TESTER_STAGE:
                import red_guard
                tester_before = red_guard.snapshot(task)
            started = time.time()
            lifecycle.record_session(task["id"])
            ok, reason = invoke_for_task(task, feedback)
            problem = _missing_artifact_problem(task, ok)
            if not problem and ok and _build_manifest_duty(task):
                # A MUTATION duty is not proved by existence: the build file has been on disk
                # since the scaffold made it, so the existence guard read the container's honest
                # "no pom was moved" halt as [done] (2026-11-18 live). The duty is delivered only
                # when the session moved the file it owns (mtime is content-time, mv-safe).
                moved = workspace.task_path(task["project"], str(task.get("path", "")))
                if moved.is_file() and moved.stat().st_mtime < started:
                    problem = (f"build-manifest duty ended with {task['path']} untouched - its "
                               "contract is to MODIFY the build file the scaffold already "
                               "created, and an unchanged classpath repeats the same gap on "
                               "every relaunch")
            if problem:
                return False, problem
            if ok and task["stage"] == settings.TESTER_STAGE:
                return _tester_close_out(task, tester_before)
            if ok and task["stage"] == settings.EVALUATOR_STAGE:
                problem = dispatchers.evaluate_result_problem(task)
                if problem:
                    if _peers_outstanding(task):
                        raise DeferredTask(f"evaluate artifact pending ({problem}) while peers remain queued")
                    return False, problem
                refactor_audit.attach_engine_diff(task, pre_edit_snapshot)
                refactor_audit.attach_engine_verdict(task, None, eval_state.get("reverted") or ())
            return ok, reason

        def verify():
            project_root = workspace.project_root_for(task["project"])
            if task["stage"] == settings.EVALUATOR_STAGE:
                ok_build, reason_build = verification.verify_project(
                    project_root, args.verify, args.verify_timeout)
                if not ok_build:
                    foreign = _t3_foreign_symbols(
                        task, verification.verify_verdict(project_root, args.verify))
                    if foreign:
                        raise DeferredTask(
                            f"module build misses {', '.join(sorted(foreign)[:3])}: owned by "
                            "live sibling units - evaluator deferred, not charged")
                if not ok_build:
                    _undo_refactor(task, eval_state)
                    return False, f"{reason_build} [refactor reverted]"
                # The compile gate proves nothing about behavior: the engine re-runs the
                # unit's FROZEN test on the refactored tree itself and trusts no self-report.
                import red_guard
                tid = red_guard.tester_id_of(task)
                if tid:
                    problem, result = test_gate.green_test_result({**task, "dependsOn": [tid]})
                    if result is not None and result.get("status") == "not_run":
                        raise FatalPipeline(
                            f"{task['id']} refactor gate could not EXECUTE the test "
                            f"({str(result.get('reason'))[:160]}): environment fault, not a unit defect")
                    if problem:
                        _undo_refactor(task, eval_state)
                        return False, f"refactor broke the frozen test: {problem} [refactor reverted]"
                    refactor_audit.attach_engine_verdict(
                        task, result or {"status": "passed"}, eval_state.get("reverted") or ())
                return True, ""
            if task["stage"] == settings.ASSEMBLY_STAGE:
                # The gate IS the verification: the container boots or it does not.
                # No agent artifact is trusted - the engine runs the smoke test itself.
                return assembly.gate(task)
            return verification.run_verification(
                project_root, args.verify, args.verify_scope, task, args.verify_timeout)

        return invoke, verify

    def attempt(task):
        invoke, verify = closures_for(task)
        try:
            ok, reason = execute_with_tdd(task, invoke, verify)
        except DeferredTask as defer:
            return "defer", str(defer)
        return ("done", "") if ok else ("fail", reason)

    def finalize(task_id, outcome, detail, stage, ready, limit_hit):
        file = files[task_id]
        task = by_id[task_id]
        if outcome == "done":
            with telemetry.span("blackboard.complete", {"file": file.name,
                                                        **telemetry.task_attributes(task)}):
                file.replace(settings.COMPLETE_DIR / file.name)
            print(f"[done] {task['id']}")
            complete_ids.add(task_id)
            deferred_ids.discard(task_id)
            remaining.discard(task_id)
            for dependent_id in dependents.get(task_id, []):
                pending_deps[dependent_id] -= 1
            push_eligible(task_id, stage, ready)
        elif outcome == "defer":
            _log_wait(task_id, detail)
            deferred_ids.add(task_id)
            push_eligible(task_id, stage, ready)
            return
        else:
            task_queue.send_to_error(file, detail, task)
            print(f"[fail] {task['id']}: {detail}")
            if stage == 0 and task.get("kind") == "bootstrap" and not task.get("dependsOn"):
                # The domain ROOT is broken: cascading ~90 dependents one by one into
                # error/ turned recoverable waits into a 91-file graveyard and a watch
                # loop that spun silently on an empty queue (seed-002 rerun, 2026-11-12).
                # Dependents STAY in the queue; the next launch's ScaffoldUnresolved (or
                # --retry after the fix) resumes the domain. One fatal line, no scatter.
                what = ("build-manifest duty" if _build_manifest_duty(task) else "scaffold")
                raise FatalPipeline(
                    f"stage-0 {what} {task['id']} of '{task.get('project', '?')}' failed: "
                    f"{str(detail)[:300]} - the domain cannot build while its root is broken; "
                    f"its {len(dependents.get(task_id, []))} dependent(s) stayed in the queue. "
                    "Fix the container stage (MCP image/skill/environment) and relaunch with --retry.")
            remaining.discard(task_id)
            quarantine_dependents(task_id, by_id, files, dependents, remaining)
        processed["count"] += 1

    workers = max(1, int(getattr(args, "parallel", 1) or 1))

    def push_eligible(task_id, stage, ready):
        """Queue the dependents that this task's outcome may have made attemptable."""
        for dependent_id in dependents.get(task_id, []):
            if (dependent_id in remaining and dependent_id not in attempted
                    and by_id[dependent_id]["stage"] == stage and eligible(dependent_id)):
                heapq.heappush(ready, (tasks.task_sort_key(by_id[dependent_id]), dependent_id))

    def next_ready(stage, ready, busy):
        """Pop the next attemptable item.

        Items that are not attemptable are dropped rather than parked: every event that can change
        eligibility (a completion or a deferral) re-queues the dependents it affects, and a task
        already attempted this pass is never attempted twice. That is what keeps the stage loop from
        spinning on the whole-module gate failures of a domain that is still being woven.
        """
        while ready:
            item = heapq.heappop(ready)
            _, task_id = item
            if task_id not in remaining or task_id in attempted or not eligible(task_id):
                continue
            if workers > 1 and by_id[task_id]["project"] in busy:
                heapq.heappush(ready, item)
                return None
            attempted.add(task_id)
            return item
        return None

    # A stage watcher drains ONE role's work: `args.stage` keeps the walk on its stage and
    # `args.only` on its one claimed task (both absent = the whole queue, the historical walk).
    only_stage = getattr(args, "stage", None)
    only_task = getattr(args, "only", None)
    for stage in sorted(by_stage):
        if only_stage is not None and stage != only_stage:
            continue
        if stage == settings.TDD_STAGE:
            # The green phase is event-driven (tdd_stage2): agent-coder, tool-code-weaver and
            # tool-green-gate each own one step. No process walks stage 2 any more.
            if only_stage == stage:
                raise FatalPipeline("stage 2 is not drained: it is driven by the agent-coder, "
                                    "tool-code-weaver and tool-green-gate watchers")
            continue
        ready = []
        for task_id in by_stage[stage]:
            if only_task is not None and task_id != only_task:
                continue
            if task_id in remaining and eligible(task_id):
                heapq.heappush(ready, (tasks.task_sort_key(by_id[task_id]), task_id))

        if workers == 1:
            while ready:
                item = next_ready(stage, ready, set())
                if item is None:
                    break
                _, task_id = item
                task = by_id[task_id]
                print(f"[run ] {task['id']} -> {task['targetAgent']} ({task['path']})")
                outcome, detail = attempt(task)
                finalize(task_id, outcome, detail, stage, ready, False)
                if args.limit and processed["count"] >= args.limit:
                    return processed["count"], []
        else:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            with ThreadPoolExecutor(max_workers=workers) as pool:
                inflight = {}
                busy = set()
                while ready or inflight:
                    while ready and len(inflight) < workers:
                        item = next_ready(stage, ready, busy)
                        if item is None:
                            break
                        _, task_id = item
                        task = by_id[task_id]
                        busy.add(task["project"])
                        print(f"[run ] {task['id']} -> {task['targetAgent']} ({task['path']})")
                        inflight[pool.submit(attempt, task)] = task_id
                    if not inflight:
                        break
                    future = next(as_completed(inflight))
                    task_id = inflight.pop(future)
                    busy.discard(by_id[task_id]["project"])
                    outcome, detail = future.result()
                    finalize(task_id, outcome, detail, stage, ready, False)
                    if args.limit and processed["count"] >= args.limit:
                        return processed["count"], []

        if any(task_id in remaining for task_id in by_stage[stage]
               if only_task is None or task_id == only_task):
            blocked = sorted(remaining, key=lambda item: tasks.task_sort_key(by_id[item]))
            return processed["count"], blocked
    if remaining:
        blocked = sorted(remaining, key=lambda item: tasks.task_sort_key(by_id[item]))
        return processed["count"], blocked
    return processed["count"], []

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
