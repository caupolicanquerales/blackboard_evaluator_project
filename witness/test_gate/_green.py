"""test_gate._green: green_test_result"""
import sys
from importlib import import_module as _im
import json
import re
import subprocess
import sys
import pathlib
import importlib.util
import shutil
import settings
import stacks
import tasks
import telemetry
import workspace
from ._vocab import (
    WAVE_GRAMMAR,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_fork_boot_corruption': '_gate',
    '_tree_fingerprint': '_gate',
    '_tree_wide_failure': '_gate',
    '_write_memo': '_gate',
    '_write_wave': '_gate',
    'heal_interrupted_build': '_gate',
    'wave_gate_verdict': '_gate',
    '_read_memo': '_index',
    '_synthesized_command': '_index',
    '_failure_detail': '_verdict',
    'canonicalize_tree': '_verdict',
    'red_phase_record': '_verdict',
}


def green_test_result(task):
    """Run the recorded test; return (reason_or_None, tool_result_or_None).

    Skips quietly (None, None) when the red-phase record holds no command: older
    records predate command capture and the build gate still applies.
    """
    record = red_phase_record(task)
    command = _synthesized_command(task, record)
    if not command:
        print(f"[test] {task['id']} no recorded or derivable test command; green test gate skipped")
        return None, None

    tool_command = [
        sys.executable, str(settings.RUN_TEST_TOOL),
        "--cwd", str(workspace.project_root_for(task["project"])),
        "--cmd", command,
        "--timeout", str(settings.TEST_GATE_TIMEOUT),
    ]
    fixed = canonicalize_tree(workspace.project_root_for(task["project"]))
    if fixed:
        print(f"[test] {task['id']} repaired missing imports in {fixed} test file(s)")
    memo = _read_memo(task)
    if memo is not None:
        print(f"[test] {task['id']} cached verdict (tree unchanged)")
        return memo.get("reason"), memo.get("result")
    wave = wave_gate_verdict(task, command)
    if wave is not None:
        _write_memo(task, wave[0], wave[1])
        return wave
    print(f"[test] {task['id']} re-running recorded test: {command}")
    with telemetry.span("blackboard.test_gate", {"task": task["id"]}) as current:
        try:
            completed = subprocess.run(
                tool_command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=settings.TEST_GATE_TIMEOUT + 30,
                cwd=str(settings.ROOT),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            reason = f"test gate could not run: {exc}"
            telemetry.mark_error(current, reason)
            print(f"[test] {task['id']} {reason}")
            return reason, None
        try:
            result = json.loads(completed.stdout)
        except json.JSONDecodeError:
            reason = f"test gate produced unparseable output: {completed.stdout.strip()[:400]}"
            telemetry.mark_error(current, reason)
            print(f"[test] {task['id']} gate output is not JSON")
            return reason, None
        if not isinstance(result, dict):
            return f"test gate produced unexpected output: {str(result)[:400]}", None
        if (result.get("status") == "error" and not (result.get("counts") or {}).get("run")
                and _fork_boot_corruption(workspace.project_root_for(task["project"]))):
            # The empty fork is a tooling wound, not a verdict: heal it BEFORE memo, wave
            # publish or ledger signature can launder it into a tree-wide fact.
            print(f"[test] {task['id']} fork boot dies on corrupted build output: "
                  "wiping target/build derived output and re-running the gate once "
                  "(zero-session repair)")
            heal_interrupted_build(workspace.project_root_for(task["project"]))
            try:
                completed = subprocess.run(
                    tool_command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True,
                    timeout=settings.TEST_GATE_TIMEOUT + 30, cwd=str(settings.ROOT))
                rerun = json.loads(completed.stdout)
                if isinstance(rerun, dict):
                    result = rerun
            except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
                pass
        if result.get("status") == "passed":
            counts = result.get("counts") or {}
            print(f"[test] {task['id']} green ({counts.get('run', '?')} tests passed)")
            _write_memo(task, None, result)
            return None, result
        if _tree_wide_failure(result):
            # This scoped build just proved a tree-wide verdict: publish it to the wave
            # cache so every sibling unit at this fingerprint shares it for free instead
            # of re-deriving byte-identical output with its own full build.
            root = workspace.project_root_for(task["project"])
            _write_wave(result, f"{task['project']}-{WAVE_GRAMMAR}-{_tree_fingerprint(root)}")
        reason = f"test gate: {_failure_detail(result, task)}"
        telemetry.mark_error(current, reason)
        print(f"[test] {task['id']} {reason}")
        if result.get("status") != "not_run":
            _write_memo(task, reason, result)
        return reason, result

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
