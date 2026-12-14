"""Skill dispatchers called by the pipeline between agent stages.

Every function here shells out to a ``.opencode/skills`` script and interprets its
JSON contract; none of them import agent logic or touch source files directly.
"""
import json
import subprocess
import sys
from pathlib import Path

import agent_runners
import lifecycle
import settings
import task_queue
import telemetry
import test_gate
import workspace


BUILD_MARKERS = ("pom.xml", "build.gradle", "build.gradle.kts", "package.json",
                 "pyproject.toml", "go.mod", "requirements.txt", "Cargo.toml")


def red_phase_problem(task):
    """Return a reason string if blackboard/red-phase/<id>.json is missing or invalid, else None.

    The red-phase artifact lives on the repository-root blackboard (same root the
    queue writers use). `compile_error` and `assertion_failure` are VALID reds
    (java-junit5 skill); only a pre-implementation pass is rejected.
    """
    path = settings.RED_PHASE_DIR / f"{task['id']}.json"
    if not path.is_file():
        return f"red-phase file missing: {path.name}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"red-phase file unreadable: {exc}"
    if not isinstance(data, dict) or not data:
        return f"red-phase file is empty or not an object: {path.name}"
    if data.get("executed") is not True:
        return f"red-phase not executed: {path.name}"
    status = data.get("status")
    if status == "passed":
        return f"red-phase passed before implementation, not a valid red: {path.name}"
    import red_guard
    return red_guard.validate_red(task, data)


def record_missing_packages(record):
    """Absent packages/modules the tool normalized for ANY language: its structured field only.

    Syntax parsing belongs to run-test-tool (it knows javac vs python vs tsc vs go phrasing);
    re-parsing raw excerpts here would re-introduce the javac-only assumption into the
    orchestrator. Legacy records without the field simply produce no candidates.
    """
    return {str(pkg) for pkg in (record.get("missing_packages") or []) if isinstance(pkg, str)}


def _package_segments(pkg):
    """Directory-run candidates for one module/package path, in ANY ecosystem notation.

    A path is tried twice: split on "/" only (TS filenames keep their dots: "user.service",
    python relative "./greeter"), and split on "/" and "." (java/python dotted packages,
    go repo-prefixed imports). Relative "." / ".." markers are dropped.
    """
    raw = str(pkg).replace("\\", "/")
    slash = [s for s in raw.split("/") if s and s not in (".", "..")]
    dotted = [part for chunk in slash for part in chunk.split(".") if part]
    variants = []
    for segs in (slash, dotted):
        if segs and segs not in variants:
            variants.append(segs)
    return variants


def _internal_package_runs(project, index):
    """Directory paths the project owns, as (dir-segments, file-stem) pairs.

    Language-neutral: built from production task `path`s and source files on disk, in any
    layout (java src/main/java/..., python src/app/..., go internal/store/...). No grammar,
    no extension assumptions - pure path segments.
    """
    runs = []
    for task in index.values():
        if task.get("project") != project or not isinstance(task.get("path"), str):
            continue
        path = task["path"].replace("\\", "/")
        if "/test/" in "/" + path or path.startswith("test/") or "/tests/" in path:
            continue
        segments = [s for s in path.split("/") if s]
        if len(segments) > 1:
            runs.append((segments[:-1], segments[-1].rsplit(".", 1)[0]))
    root = workspace.project_root_for(project) if project else None
    if root and root.is_dir():
        for source in test_gate.source_files(root):
            try:
                relative = source.relative_to(root)
            except ValueError:
                continue
            parts = list(relative.parts[:-1])
            if parts:
                runs.append((parts, relative.name.rsplit(".", 1)[0]))
    return runs


def _package_is_internal(pkg, runs):
    """True when the package/module names a path this project owns or will produce.

    Matches: the package as a contiguous run inside a task/source path (java package dirs,
    python dotted module paths), or as the tail of an import path that carries a module/repo
    prefix (go). Anything else is third-party: only the manifest can add it, and no agent
    in this pipeline may edit the manifest - which is exactly the hole to abort on.
    """
    variants = _package_segments(pkg)
    if not variants:
        return True
    for dirs, stem in runs:
        path = list(dirs) + ([stem] if stem else [])
        for segments in variants:
            size = len(segments)
            if path and any(path[i:i + size] == segments for i in range(len(path) - size + 1)):
                return True
            if dirs and size >= len(dirs) and segments[-len(dirs):] == list(dirs):
                return True
    return False


def _build_file_rewritten_since(project, record_path):
    """True when the project build file changed after this record: the classpath hole may be closed."""
    if not project:
        return False
    root = workspace.project_root_for(project)
    try:
        stamp = record_path.stat().st_mtime
    except OSError:
        return False
    return any((root / name).is_file() and (root / name).stat().st_mtime > stamp
               for name in BUILD_MARKERS)


def foreign_missing_packages(record, project, record_path, index=None):
    """Missing packages the project itself will NEVER declare: third-party deps the manifest lacks.

    A manifest gap no agent may fix (stage 2 cannot edit build files), so the orchestrator
    aborts loudly. Anything matching an internal directory run is the domain's own business
    (a producer task or closure --emit resolves it).
    """
    if _build_file_rewritten_since(project, record_path):
        return []
    runs = _internal_package_runs(project, index if index is not None else task_queue.load_index(include_error=True))
    return [pkg for pkg in sorted(record_missing_packages(record))
            if not _package_is_internal(pkg, runs)]


def red_phase_dependency_gap(task):
    """Foreign missing packages of one tester task, or [] when the red is agent-fixable."""
    path = settings.RED_PHASE_DIR / f"{task['id']}.json"
    if not path.is_file():
        return []
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(record, dict):
        return []
    return foreign_missing_packages(record, task.get("project", ""), path)


def rerecord_red_phase(task):
    """Re-run the red command through run-test-tool and REWRITE the red-phase record.

    Used after the deterministic import repair rewrites a test file: the verdict must
    derive from the file as it now stands. Same two skill tools the tester piped
    together (run-test-tool | write-red-phase), so the record format is untouched.
    Returns True when the record was rewritten.
    """
    record_path = settings.RED_PHASE_DIR / f"{task['id']}.json"
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    command = record.get("command") if isinstance(record, dict) else None
    if not isinstance(command, str) or not command.strip():
        return False
    tool = [sys.executable, str(settings.RUN_TEST_TOOL),
            "--cwd", str(workspace.project_root_for(task.get("project", ""))),
            "--cmd", command, "--timeout", str(settings.TEST_GATE_TIMEOUT)]
    writer = [sys.executable, str(settings.RED_PHASE_WRITER), "--root", str(settings.ROOT),
              "--task-id", str(task["id"]), "--cmd", command]
    try:
        produced = subprocess.run(tool, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True,
                                  timeout=settings.TEST_GATE_TIMEOUT + 30, cwd=str(settings.ROOT))
        written = subprocess.run(writer, input=produced.stdout, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, text=True, timeout=60,
                                 cwd=str(settings.ROOT))
    except (OSError, subprocess.TimeoutExpired):
        return False
    return written.returncode == 0


def derive_red_phase(task):
    """Deterministic red recovery, zero sessions: the tester's test file is on disk but
    its red-phase record never was written (a session killed between the write and the
    record, or a batch interrupted mid-unit). The verdict is fully derivable - the
    scoped command comes from the test path, run-test-tool produces the verdict, the
    official writer persists it. Paying a whole agent session to re-derive a build
    result the engine can produce itself is pure waste; a genuinely wrong red still
    falls through to a real session, because the re-derived record is validated by the
    same red_phase_problem gate afterwards.
    """
    project_root = workspace.project_root_for(task.get("project", ""))
    test_path = str(task.get("path", ""))
    if not test_path or not (project_root / test_path).is_file():
        return False
    command = test_gate.command_from_test_path(test_path, project_root)
    if not command:
        return False
    tool = [sys.executable, str(settings.RUN_TEST_TOOL),
            "--cwd", str(project_root), "--cmd", command,
            "--timeout", str(settings.TEST_GATE_TIMEOUT)]
    writer = [sys.executable, str(settings.RED_PHASE_WRITER), "--root", str(settings.ROOT),
              "--task-id", str(task["id"]), "--cmd", command]
    try:
        produced = subprocess.run(tool, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True,
                                  timeout=settings.TEST_GATE_TIMEOUT + 30, cwd=str(settings.ROOT))
        written = subprocess.run(writer, input=produced.stdout, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, text=True, timeout=60,
                                 cwd=str(settings.ROOT))
    except (OSError, subprocess.TimeoutExpired):
        return False
    return written.returncode == 0


INFRA_FAULTS = ("tool_missing", "tool_timeout", "no_builder", "builder_crash", "dispatcher_unrunnable")
WEAVE_REJECT = "weave-reject:"      # the weaver refused the PAYLOAD: a free coder bounce
TOOL_BLOCKER = "tool-blocker:"      # the environment/target blocks the weave: nobody's unit defect
_TIMEOUT_NOTE = "timeout after"


def _tool_budget(timeout):
    """The budget handed to the dispatcher itself: strictly inside the engine's kill timeout."""
    return max(10, int(timeout) - 20)


def _dispatch(command, timeout, span_name, task_id, failure_reason, env=None):
    """Shared subprocess call for the skill dispatchers.

    Returns (returncode, stdout, telemetry_reason_or_None). ``failure_reason``
    turns a non-zero exit into the reason recorded on the span. On expiry the WHOLE process
    group is killed (the dispatcher's JVM child included) and the stdout slot carries
    "timeout after Ns" with a None return code.
    """
    import os
    import signal
    with telemetry.span(span_name, {"task": task_id}) as current:
        try:
            proc = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, cwd=str(settings.ROOT), start_new_session=True, env=env)
        except OSError as exc:
            telemetry.mark_error(current, str(exc))
            return None, str(exc), str(exc)
        try:
            output, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()
            proc.communicate()
            note = f"{_TIMEOUT_NOTE} {timeout}s"
            telemetry.mark_error(current, note)
            return None, note, note
        if proc.returncode != 0:
            reason = failure_reason(proc.returncode, output)
            telemetry.mark_error(current, reason)
            return proc.returncode, output, reason
        return proc.returncode, output, None


def _unrunnable_fault(note):
    """Typed fault of a dispatcher that could not run: a timeout, else a missing interpreter/file."""
    return "tool_timeout" if str(note).startswith(_TIMEOUT_NOTE) else "dispatcher_unrunnable"


def ast_context_problem(task):
    """Return a reason string if the unit's AST contract is missing or empty, else None.

    The coder writes the payload from the red-phase verdict plus this contract (constructors,
    calls, stubbed returns). Without it the coder guesses signatures the weaver splices and
    the green gate punishes with coder-retry sessions: the orchestrator enforces it exactly
    like the red-phase record, so the hallucination guard can never be silently skipped.
    """
    tester_id = next((str(dep) for dep in task.get("dependsOn", [])
                      if str(dep).startswith("T1-")), None)
    if not tester_id:
        return "stage-2 task has no stage-1 dependency: nothing defines its test contract"
    return ast_file_problem(tester_id)


def ast_file_problem(tester_id):
    """Reason when blackboard/ast-context/<T1>.json is missing or holds no contract, else None."""
    path = settings.AST_CONTEXT_DIR / f"{tester_id}.json"
    if not path.is_file():
        return f"ast-context missing: blackboard/ast-context/{tester_id}.json " \
               "(the tester's dispatch must produce it: production contract or test contract)"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"ast-context unreadable: {exc}"
    if not isinstance(data, dict) or not data.get("context"):
        return f"ast-context holds no extracted contract: {tester_id}.json"
    return None


def evaluate_result_problem(task):
    """Return a reason string if blackboard/evaluate-results/<id>.json is missing or not green, else None."""
    path = settings.EVALUATE_RESULTS_DIR / f"{task['id']}.json"
    if not path.is_file():
        return f"evaluate-results file missing: {path.name}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"evaluate-results file unreadable: {exc}"
    if not isinstance(data, dict) or not data:
        return f"evaluate-results file is empty or not an object: {path.name}"
    if data.get("executed") is not True:
        return f"evaluate-results not executed: {path.name}"
    final_test = data.get("final_test")
    status = final_test.get("status") if isinstance(final_test, dict) else None
    if status != "passed":
        return f"evaluator did not finish green (final_test.status={status!r})"
    return None


LAST_AST_DISPATCH = {}   # task id -> (status, reason) of the last dispatch, for the close-out decision
LAST_AST_FAULT = {}      # task id -> typed fault of the last dispatch (INFRA_FAULTS) or None


def _input_hash(*paths):
    """Identity of a tool's INPUT bytes (absent files hash as such): the key of its rerun cap."""
    import hashlib
    digest = hashlib.sha256()
    for path in paths:
        try:
            digest.update(Path(path).read_bytes())
        except OSError:
            digest.update(b"<absent>")
    return digest.hexdigest()[:16]


def run_ast_dispatcher(task):
    """The metered AST dispatch: a deterministic tool that already failed on these exact
    bytes is not run again beyond MAX_TOOL_RERUNS (lifecycle ledger); a success never counts."""
    key = _input_hash(workspace.task_path(task["project"], task.get("path", "")),
                      settings.RED_PHASE_DIR / f"{task['id']}.json")
    blocked = lifecycle.tool_block(task["id"], "ast", key)
    if blocked:
        LAST_AST_DISPATCH[task["id"]] = ("error", f"tool-rerun cap: {blocked}")
        print(f"[ast ] {task['id']} not run: {blocked}")
        return False
    LAST_AST_FAULT.pop(task["id"], None)
    ok = _run_ast_dispatcher(task)
    infra = LAST_AST_FAULT.get(task["id"]) in INFRA_FAULTS
    lifecycle.tool_record(task["id"], "ast", key, None if infra else ok)
    return ok


def _run_ast_dispatcher(task):
    """Run the AST dispatcher once agent-tester finishes, then mark agent-coder as ready.

    The dispatcher reads <root>/blackboard and writes blackboard/ast-context/<id>.json.
    `unsupported` is an outcome, not a failure: a brand-new unit has no production source
    to extract yet, and agent-coder proceeds from the red-phase record. A dispatcher
    failure is reported but does not block agent-coder.
    """
    command = [sys.executable, str(settings.AST_DISPATCHER),
               "--root", str(settings.ROOT),
               "--project-root", str(workspace.project_root_for(task["project"])),
               "--task-id", task["id"],
               "--timeout", str(_tool_budget(settings.AST_DISPATCH_TIMEOUT))]
    print(f"[ast ] {task['id']} running ast-dispatcher")
    code, stdout, reason = _dispatch(
        command, settings.AST_DISPATCH_TIMEOUT, "blackboard.ast_dispatcher", task["id"],
        lambda exit_code, text: f"dispatcher exit {exit_code}",
    )
    if code is None:
        LAST_AST_FAULT[task["id"]] = _unrunnable_fault(stdout)
        LAST_AST_DISPATCH[task["id"]] = ("error", f"dispatcher could not run: {stdout}")
        print(f"[ast ] {task['id']} dispatcher could not run: {stdout}")
        return False
    status = ""
    detail = ""
    try:
        payload = json.loads(stdout)
        status = str(payload.get("status") or "")
        detail = str(payload.get("reason") or "")
        LAST_AST_FAULT[task["id"]] = payload.get("fault") or None
    except (TypeError, AttributeError, json.JSONDecodeError):
        pass
    LAST_AST_DISPATCH[task["id"]] = (status, detail or str(stdout)[-300:])
    if status == "unsupported":
        print(f"[ast ] {task['id']} no context produced: {detail[:200]}")
        return True
    if status == "test_contract":
        print(f"[ast ] {task['id']} greenfield contract extracted from the test "
              f"-> blackboard/ast-context/{task['id']}.json")
        return True
    if code != 0 or status not in ("ok", ""):
        print(f"[ast ] {task['id']} dispatcher exit {code}: {agent_runners.verify_tail(stdout)}")
        return False
    print(f"[ast ] {task['id']} context saved to blackboard/ast-context/{task['id']}.json")
    print(f"[next] {task['id']} tester done; agent-coder notified to start")
    return True


# LEGACY fallback for weavers with no typed outcome (non-Java builders): reasons the WEAVER TOOL
# produced from the payload itself. The unit's code never ran;
# burning a TDD attempt on a tool rejection wastes a session and a full module build, so
# the reason is prefixed and execute_with_tdd bounces it back without counting the attempt.
# "not parseable" (yaml builder) and "cannot derive" (java type-name extraction from a
# malformed export) are the same class: the TOOL refused the payload shape, the unit's
# code never compiled at all - live 2026-11-12: "export: final CorrelationContext" was
# charged as three unit failures while it was a re-emit-field fix.
_LEGACY_REJECT_MARKERS = ("does not parse", "no builder matched", "payload", "unsupported",
                           "not parseable", "cannot derive")


def _reset_stale_weave(task, project_root):
    """Restore the unit's file to its pre-first-weave state before a NEW payload re-weaves it.

    The weaver ADDS members: retry payloads merge onto the previous weave, accumulating
    duplicate constructors, dropped class headers and vestigial methods (observed as the
    WindowBufferService frankenstein file). The first weave snapshots the target as it was;
    every later weave undoes the old splice first, so each attempt sees a clean file.
    Cache hits (unchanged payload) never reach a re-weave, so they are untouched.
    """
    import shutil
    payload_file = settings.CODER_CHANGES_DIR / f"{task['id']}.json"
    result_file = settings.WEAVE_RESULTS_DIR / f"{task['id']}.json"
    if not payload_file.is_file():
        return
    try:
        changes = json.loads(payload_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    target_rel = changes.get("targetFile") if isinstance(changes, dict) else None
    if not isinstance(target_rel, str) or not target_rel:
        return
    target = project_root / target_rel
    baseline = settings.WEAVE_BASELINE_DIR / task["id"] / target_rel.replace("/", "__")
    if not baseline.exists():
        baseline.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file():
            shutil.copy2(target, baseline)
        else:
            (baseline.parent / "absent").write_text(target_rel, encoding="utf-8")
        return
    try:
        reweave_pending = not result_file.is_file() or \
            payload_file.stat().st_mtime_ns > result_file.stat().st_mtime_ns
    except OSError:
        reweave_pending = True
    if not reweave_pending:
        return
    if (baseline.parent / "absent").exists():
        if target.is_file():
            target.unlink()
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(baseline, target)


_PAYLOADLESS_GEN = 0
_PAYLOADLESS_CACHE = {}   # project -> (generation, set of T2 ids without payload)


def invalidate_payload_cache():
    """Any event that can change payload existence (attempt, apply, revert) bumps this."""
    global _PAYLOADLESS_GEN
    _PAYLOADLESS_GEN += 1


def payloadless_t2_ids(project):
    """T2 ids queued for one domain that have no coder payload yet - computed once
    per generation, not once per task. Pure file presence, any stack."""
    if _PAYLOADLESS_CACHE.get(project, (None, None))[0] != _PAYLOADLESS_GEN:
        ids = set()
        for f in settings.QUEUE_DIR.glob(f"T2-*-{project}.json"):
            try:
                peer = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            peer_id = peer.get("id") if isinstance(peer, dict) else None
            if isinstance(peer_id, str) and not (settings.CODER_CHANGES_DIR
                                                 / f"{peer_id}.json").is_file():
                ids.add(peer_id)
        _PAYLOADLESS_CACHE[project] = (_PAYLOADLESS_GEN, ids)
    return _PAYLOADLESS_CACHE[project][1]


def _weave_up_to_date(task, project_root, payload_file, result_file):
    """Orchestrator-side mirror of the dispatcher's own `_cached_success`.

    Checking it HERE avoids paying a python-startup subprocess (~140 ms) on every
    attempt of every pass just to be told 'nothing to apply' - the same answer for
    any payload language. When unsure (unreadable JSON, moved files), return False
    and let the real dispatcher decide."""
    try:
        if not payload_file.is_file() or not result_file.is_file():
            return False
        changes = json.loads(payload_file.read_text(encoding="utf-8"))
        previous = json.loads(result_file.read_text(encoding="utf-8"))
        if not isinstance(changes, dict) or not isinstance(previous, dict):
            return False
        if previous.get("status") != "ok" or not previous.get("executed"):
            return False
        if payload_file.stat().st_mtime_ns > result_file.stat().st_mtime_ns:
            return False
        target_rel = changes.get("targetFile")
        if not isinstance(target_rel, str):
            return False
        target = project_root / target_rel
        if not target.is_file():
            return False
        return target.stat().st_mtime_ns <= result_file.stat().st_mtime_ns
    except (OSError, json.JSONDecodeError):
        return False


def revert_weave(task, discard_payload=True):
    """Undo a unit's woven payload when the unit is quarantined (restores the baseline
    snapshotted by _reset_stale_weave, or deletes a file the unit created).

    A quarantined stage-2 unit with its broken payload still spliced into src/main is the
    worst tree state there is: it never passes a gate again (the task is in error/), yet
    every other unit's module-wide compile keeps failing on it - the whole T2 wave hangs
    on the few poisoned files. Reverting makes the tree contain only units that passed;
    dependents dangle honestly (cascade quarantine) and --retry can re-run the unit later.
    Returns True when the tree was restored.
    """
    import shutil
    payload_file = settings.CODER_CHANGES_DIR / f"{task['id']}.json"
    if not payload_file.is_file():
        return False
    try:
        changes = json.loads(payload_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    target_rel = changes.get("targetFile") if isinstance(changes, dict) else None
    if not isinstance(target_rel, str) or not target_rel:
        return False
    baseline = settings.WEAVE_BASELINE_DIR / task["id"] / target_rel.replace("/", "__")
    if not baseline.exists() and not (settings.WEAVE_BASELINE_DIR / task["id"] / "absent").exists():
        return False
    target = workspace.project_root_for(task.get("project", "")) / target_rel
    try:
        if (settings.WEAVE_BASELINE_DIR / task["id"] / "absent").exists():
            target.unlink(missing_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(baseline, target)
    except OSError:
        return False
    (settings.WEAVE_RESULTS_DIR / f"{task['id']}.json").unlink(missing_ok=True)
    (settings.GATE_CACHE_DIR / f"{task['id']}.json").unlink(missing_ok=True)
    print(f"[revert] {task['id']}: woven payload undone ({target_rel}) - quarantined code must not poison the shared tree")
    if discard_payload:
        # A unit that failed its OWN attempts 3x has a proven-bad payload: keeping it
        # lets the next resume skip-agent re-splice identical poison. Untested cascade
        # victims keep theirs - it was never disproven, and the next weave can pass.
        payload_file.unlink(missing_ok=True)
    invalidate_payload_cache()
    return True


def run_code_weaver_dispatcher(task):
    """The metered weave: the same payload bytes are not re-woven after the weaver failed on
    them more than MAX_TOOL_RERUNS times (lifecycle ledger). Returns None or a reason."""
    key = _input_hash(settings.CODER_CHANGES_DIR / f"{task['id']}.json")
    blocked = lifecycle.tool_block(task["id"], "weaver", key)
    if blocked:
        return f"tool-rerun cap: {blocked}"
    reason = _run_code_weaver_dispatcher(task)
    # a blocker is the environment's verdict, not the payload's: it never counts against the bytes
    lifecycle.tool_record(task["id"], "weaver", key,
                          None if str(reason or "").startswith(TOOL_BLOCKER) else reason is None)
    return reason


def _run_code_weaver_dispatcher(task):
    """Splice the agent-coder payload into the source tree via the code-weaver dispatcher.

    The dispatcher reads blackboard/coder-changes/<id>.json, selects the weaver
    executable by payload language and records blackboard/weave-results/<id>.json.
    Returns None on success, or a reason string; the reason is fed back to the
    coder as TDD retry feedback, so it must explain what to re-emit with --retry.
    """
    payload_file = settings.CODER_CHANGES_DIR / f"{task['id']}.json"
    result_file = settings.WEAVE_RESULTS_DIR / f"{task['id']}.json"
    project_root = workspace.project_root_for(task["project"])
    if _weave_up_to_date(task, project_root, payload_file, result_file):
        print(f"[weave] {task['id']} payload already applied (tree unchanged since); dispatcher skipped")
        return None
    _reset_stale_weave(task, project_root)
    command = [
        sys.executable,
        str(settings.CODE_WEAVER_DISPATCHER),
        "--root", str(settings.ROOT),
        "--project-root", str(project_root),
        "--task-id", task["id"],
        "--timeout", str(_tool_budget(settings.WEAVER_DISPATCH_TIMEOUT)),
    ]
    print(f"[weave] {task['id']} running code-weaver-dispatcher")
    env = None
    if settings.WEAVER_CLASSPATH:
        import os
        env = {**os.environ, "WEAVER_CLASSPATH": settings.WEAVER_CLASSPATH,
               "WEAVER_SEMANTIC_MODE": settings.WEAVER_SEMANTIC_MODE}
    code, stdout, reason = _dispatch(
        command, settings.WEAVER_DISPATCH_TIMEOUT, "blackboard.code_weaver_dispatcher", task["id"],
        lambda exit_code, text: _weaver_failure_reason(text), env=env,
    )
    if code is None:
        return (f"{TOOL_BLOCKER} code-weaver dispatcher could not run "
                f"({_unrunnable_fault(stdout)}): {reason}")
    if code != 0:
        print(f"[weave] {task['id']} failed (exit {code})")
        return _route_weave_failure(stdout, reason)
    invalidate_payload_cache()
    print(f"[weave] {task['id']} changes applied; result saved to blackboard/weave-results/{task['id']}.json")
    return None


def _route_weave_failure(output_text, fallback_reason):
    """Decide WHO answers for a failed weave, from the dispatcher's typed fields.

    The weaver speaks `{errorCode, category, diagnostics}` (the Java jar's WeaveResult, parsed by
    its builder into `weave`), and the dispatcher marks environment faults in `fault`:

    * PAYLOAD_INVALID, or GATE_FAILED about the rendered source -> `weave-reject:` (a free bounce
      back to the coder, capped by MAX_WEAVE_REJECT_BOUNCES);
    * GATE_FAILED semantic (the optional classpath gate) -> a plain failure: charged like any
      coder attempt;
    * TARGET_UNPARSEABLE, IO_ERROR, USAGE_ERROR, INTERNAL_ERROR, GATE_FAILED environment (no JDK
      compiler), or a dispatcher `fault` (tool missing / timeout / no builder) -> `tool-blocker:`,
      an infrastructure blocker nobody's unit caused: the drain parks, no coder attempt is charged.

    Only a weaver that emits no typed outcome (the non-Java builders) falls back to the legacy
    prose markers.
    """
    try:
        summary = json.loads(output_text)
    except (TypeError, json.JSONDecodeError):
        summary = None
    if isinstance(summary, dict):
        fault = summary.get("fault")
        if fault in INFRA_FAULTS:
            return f"{TOOL_BLOCKER} weaver unavailable ({fault}): {summary.get('reason') or summary.get('stderr') or ''}".strip()[:500]
        weave = summary.get("weave")
        if isinstance(weave, dict) and weave.get("errorCode"):
            code, category = str(weave["errorCode"]), weave.get("category")
            detail = "; ".join(str(d) for d in (weave.get("diagnostics") or []))[:400]
            if code == "PAYLOAD_INVALID" or (code == "GATE_FAILED" and category == "payload"):
                return f"{WEAVE_REJECT} code-weaver {code}: {detail}"
            if code == "GATE_FAILED" and category == "semantic":
                return f"code-weaver semantic gate rejected the woven file: {detail}"
            return f"{TOOL_BLOCKER} code-weaver {code} ({category}): {detail}"
    reason = _weaver_failure_reason(output_text) or fallback_reason or ""
    if any(marker in reason.lower() for marker in _LEGACY_REJECT_MARKERS):
        return WEAVE_REJECT + " " + reason
    return reason


def _weaver_failure_reason(output_text):
    """Compact the dispatcher JSON into a single actionable line for coder retry feedback."""
    try:
        summary = json.loads(output_text)
    except (TypeError, json.JSONDecodeError):
        summary = None
    detail = ""
    if isinstance(summary, dict):
        detail = str(summary.get("reason") or summary.get("stdout") or summary.get("stderr") or "").strip()
    if not detail:
        detail = agent_runners.verify_tail(output_text)
    return f"code-weaver failed: {detail[:400] if detail else 'no dispatcher output'}"
