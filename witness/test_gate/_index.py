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
from ._vocab import (
    _EXT_INDEX_CACHE,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_atomic_write': '_gate',
    '_tree_fingerprint': '_gate',
    'source_files': '_verdict',
    'verdict_is_typed': '_verdict',
}


def external_type_index(project_root):
    """simple name -> list of fully qualified names provided by dependency JARs.

    Built ONCE per build-manifest (cached at blackboard/external-index.json AND
    in-process: the 1.3 MB parse must not repeat per gate). Non-JVM stacks return
    {} (their gap strategies are import-path based and need no such blocklist).
    """
    import zipfile
    import hashlib
    project_root = pathlib.Path(project_root)
    marker = next((project_root / m for m in stacks.JAVA_MARKERS
                   if (project_root / m).is_file()), None)
    if marker is None:
        return {}
    try:
        stamp_mtime = marker.stat().st_mtime_ns
    except OSError:
        return {}
    cache_hit = _EXT_INDEX_CACHE.get((str(marker), stamp_mtime))
    if cache_hit is not None:
        return cache_hit
    cache = settings.BLACKBOARD / "external-index.json"
    stamp = hashlib.sha1(marker.read_bytes()).hexdigest()
    if cache.is_file():
        try:
            cached = json.loads(cache.read_text(encoding="utf-8"))
            if cached.get("stamp") == stamp:
                index = cached.get("index") or {}
                _EXT_INDEX_CACHE[(str(marker), stamp_mtime)] = index
                return index
        except (OSError, json.JSONDecodeError):
            pass
    cp_file = pathlib.Path("/tmp/opencode") / f"cp-{stamp}.txt"
    if not cp_file.is_file():
        runner = stacks.classpath_probe_runner(project_root)
        try:
            subprocess.run(runner + ["-q", "dependency:build-classpath",
                                     f"-Dmdep.outputFile={cp_file}"],
                           cwd=str(project_root), stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=300)
        except (OSError, subprocess.TimeoutExpired):
            return {}
    if not cp_file.is_file():
        return {}
    index = {}
    for entry in cp_file.read_text().split(":"):
        if not entry.endswith(".jar") or not pathlib.Path(entry).is_file():
            continue
        try:
            with zipfile.ZipFile(entry) as zf:
                for name in zf.namelist():
                    if not name.endswith(".class") or "/" not in name:
                        continue
                    if "$" in name or name.startswith("META-INF") or name == "module-info.class":
                        continue
                    fq = name[:-len(".class")].replace("/", ".")
                    simple = fq.rsplit(".", 1)[-1]
                    index.setdefault(simple, set()).add(fq)
        except (OSError, zipfile.BadZipFile):
            continue
    index = {k: sorted(v) for k, v in index.items() if k[:1].isupper()}
    try:
        _atomic_write(cache, json.dumps({"stamp": stamp, "index": index}))
    except OSError:
        pass
    _EXT_INDEX_CACHE[(str(marker), stamp_mtime)] = index
    return index

def command_from_test_path(test_path, project_root):
    """The scoped test-command shapes the tester skills produce, from a test file path
    alone (None when no shape fits). Shared by green-gate synthesis and the
    deterministic red recovery: the ONE toolchain registry (stacks.ROWS) knows every
    shape, nothing guesses twice."""
    return stacks.scoped_test_command(test_path, project_root)

def _synthesized_command(task, record):
    """Legacy red-phase records predate command capture: rebuild the scoped command
    from the stage-1 task path via `command_from_test_path` - ONE shape table for
    every language. (The old inline chain stripped only the `.java` suffix from the
    stem, so a Kotlin/TS/Go/Python twin produced `AccountStateTest.kt` as a selector
    and duplicated build-file detection the table already owns.)"""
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
    payload = settings.ROOT / "blackboard" / "coder-changes" / f"{task['id']}.json"
    root = workspace.project_root_for(task["project"])
    def tree_sig(folder):
        files = source_files(folder)
        return [len(files), max((f.stat().st_mtime_ns for f in files), default=0)]
    return json.dumps({
        # Bumping this forces ONE rebuild after feedback-tool semantics change (e.g. the
        # run-test-tool assertion-message upgrade; v4: normalized member_demands; v5:
        # member_demands widened to `location: variable ... of type T` receivers and
        # nested-type `class` symbols, so a verdict cached before the field exists or in
        # its narrower first shape cannot be mistaken for "no demands"). Without it the
        # memo serves stale logs to retrying coders forever, silently defeating the
        # upgrade. v6: problem_kinds joined the verdict schema (kind-driven attribution
        # must never replay a pre-kind verdict). v7: bean_demands joined (a context-boot
        # deferral must not replay a verdict that never carried the demand). v3: content
        # fingerprint + wave verdicts (per-file list, not global max-mtime). v9:
        # excerpt_all joined (attribution must see the FULL blame evidence; a verdict
        # cached before the field exists would keep the filtered digest's blind charge).
        # v10: parse_counts aggregates per-class surefire lines - the first-match form
        # hid a failing class's errors behind an innocent class's zero-count line.
        # v11: member_demands widened to `variable` (the enum-constant gap: only when the
        # located class is NOT the failing file's own type) and nested owners kept as
        # `OUTER.Inner`; engine attribution and the classpath-hole classification changed
        # with it - every memoized verdict computed under the old evidence view is stale.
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
