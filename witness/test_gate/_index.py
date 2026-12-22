"""test_gate._index: external_type_index, command_from_test_path, _synthesized_command, _fingerprint, _read_memo ..."""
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
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_atomic_write': '_gate',
    '_tree_fingerprint': '_gate',
    'source_files': '_verdict',
    'verdict_is_typed': '_verdict',
}


def external_type_index(project_root):
    """simple name -> fully qualified names provided by the project's dependencies
    ({} when its ecosystem offers no such index)."""
    return stacks.external_types(project_root)

def command_from_test_path(test_path, project_root):
    """The scoped test-command shapes the tester skills produce, from a test file path
    alone (None when no shape fits). Shared by green-gate synthesis and the
    deterministic red recovery: the ONE toolchain registry (stacks.ROWS) knows every
    shape, nothing guesses twice."""
    return stacks.scoped_test_command(test_path, project_root)

def _synthesized_command(task, record):
    """Legacy red-phase records predate command capture: rebuild the scoped command
    from the stage-1 task path via `command_from_test_path` - ONE shape table for
    every language. (Stripping only one language's suffix from the stem would
    produce a broken selector for the others.)"""
    if isinstance(record, dict):
        command = record.get("command")
        if isinstance(command, str) and command.strip():
            return command.strip()
    import task_queue
    index = task_queue.load_index()
    root = workspace.project_root_for(task["project"])
    for dep in task.get("dependsOn", []):
        t1 = index.get(dep)
        if t1 and str(dep).startswith("T1-") and isinstance(t1.get("path"), str):
            command = command_from_test_path(t1["path"], root)
            if command:
                return command
    return None

def _fingerprint(task):
    """Cheap identity of everything the recorded test depends on: payload, main tree, test tree."""
    payload = settings.CODER_CHANGES_DIR / f"{task['id']}.json"
    root = workspace.project_root_for(task["project"])
    return json.dumps({
        # Bumping this forces ONE rebuild after feedback-tool semantics change (the
        # verdict schema or evidence view): without it the memo serves stale verdicts to
        # retrying coders forever, silently defeating the upgrade.
        "memo_version": 11,
        "payload": payload.stat().st_mtime_ns if payload.is_file() else 0,
        "tree": _tree_fingerprint(root),
    }, sort_keys=True)

def _read_memo(task):
    path = settings.GATE_CACHE_DIR / f"{task['id']}.json"
    if not path.is_file():
        return None
    try:
        memo = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not (isinstance(memo, dict) and memo.get("fingerprint") == _fingerprint(task)):
        return None
    # O1: a verdict recorded before the current schema is not a fact about the
    # CURRENT engine's fields - drop it; the re-run costs a build, never a session
    if isinstance(memo.get("result"), dict) and not verdict_is_typed(memo["result"]):
        return None
    return memo

def last_adjudicated(task):
    """The unit's most recent FRESH gate verdict ({'reason','result'}), or None.

    The drain consults this at quarantine time to decide whether the failing unit's
    payload is proven harmless to the shared tree (see tdd_engine): the value must
    come from the CURRENT tree bytes, so a stale memo returns None - reverting is
    then the safe default.
    """
    return _read_memo(task)

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
