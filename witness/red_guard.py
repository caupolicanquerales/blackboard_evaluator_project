"""Red-phase guard: the engine's own proof that a stage-1 session produced a LEGITIMATE red.

The tester is judged here, never trusted: the engine (1) confines the session to test
files, (2) lints the test for vacuity, (3) accepts only a red it re-ran itself and
that fails for the unit's own missing behavior. Language-neutral: toolchain syntax is
read from the runner's typed fields, source patterns are plain per-ecosystem tables.
"""
import hashlib
import json
import os
import re
from pathlib import Path

import settings
import test_gate
import workspace

VALID_RED = ("compile_error", "assertion_failure")
_TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "e2e"}
_TEST_NAME = re.compile(r"(^test_|_test\.|\.test\.|\.spec\.|Tests?\.[A-Za-z]+$|Spec\.[A-Za-z]+$|IT\.[A-Za-z]+$)")
_VOID_LINE = re.compile(r"^\s*(//|#|\*|/\*)")

# a skipped / disabled test exercises nothing, in any ecosystem
_SKIP = re.compile(
    r"@Disabled\b|@Ignore\b|@Ignored\b|\bpytest\.mark\.(skip|xfail)|@unittest\.skip|\bunittest\.skip|"
    r"\b(xit|xdescribe|xtest)\s*\(|\b(it|test|describe)\.(skip|todo)\b|\bt\.Skip(Now)?\s*\(|#\[ignore\]|"
    r"\bpytest\.skip\s*\(|\bAssumptions?\.\w+\s*\(")
# assertions that cannot fail
_TRIVIAL = re.compile(
    r"assertTrue\s*\(\s*true\s*\)|assertFalse\s*\(\s*false\s*\)|assertEquals\s*\(\s*(\w+|\"[^\"]*\"|\d+)\s*,\s*\1\s*\)|"
    r"\bassert\s+True\b|\bassert\s+1\s*==\s*1\b|expect\s*\(\s*true\s*\)\s*\.\s*(toBe|toEqual)\s*\(\s*true\s*\)")
# at least one real check must exist
_ASSERTION = re.compile(
    r"\bassert\w*\s*\(|\bassert\s|\bexpect\s*\(|\bverify\w*\s*\(|\bshould\b|\brequire\.\w+\(|"
    r"\bt\.(Error|Errorf|Fatal|Fatalf|Fail)\b|\bfail\s*\(|\.(is|has|contains)\w*\s*\(|\bpytest\.raises\b|"
    r"\bassertThat\b|\bassertThrows\b")
_TEST_CASE = re.compile(
    r"@Test\b|@ParameterizedTest\b|@RepeatedTest\b|@TestFactory\b|\bdef\s+test_\w+|\b(it|test)\s*\(|"
    r"\bfunc\s+Test\w+\s*\(|#\[test\]")


def is_test_path(rel):
    """True for a path that is, by any ecosystem's convention, a test artifact."""
    parts = Path(str(rel).replace("\\", "/")).parts
    return any(p.lower() in _TEST_DIRS for p in parts[:-1]) or bool(_TEST_NAME.search(parts[-1] if parts else ""))


def _sha(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def snapshot(task):
    """{relative path: bytes} of every source file of the task's project, before a tester session."""
    root = workspace.project_root_for(task["project"])
    out = {}
    for f in test_gate.fingerprint_files(root):
        try:
            out[str(f.relative_to(root))] = f.read_bytes()
        except (OSError, ValueError):
            continue
    return out


def enforce_scope(task, before, allowed=(), strict=False):
    """Undo every non-test change a tester session made; returns a reason or None.

    Allowed: the unit's own test file and other test artifacts. Anything else (production
    sources, manifests, config) is restored/deleted - the tester stops at a clean RED, it
    never edits the code under test to make a test compile or pass.
    """
    if before is None:
        return None
    root = workspace.project_root_for(task["project"])
    own = str(task.get("path", "")).replace("\\", "/")
    after = {}
    for f in test_gate.fingerprint_files(root):
        try:
            after[str(f.relative_to(root))] = f.read_bytes()
        except (OSError, ValueError):
            continue
    violations = []
    for rel in sorted(set(before) | set(after)):
        if before.get(rel) == after.get(rel):
            continue
        norm = rel.replace("\\", "/")
        if not strict and (norm == own or norm in allowed or is_test_path(norm)):
            continue
        violations.append(rel)
        target = root / rel
        try:
            if rel in before:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(before[rel])
            else:
                target.unlink(missing_ok=True)
        except OSError:
            pass
    if violations:
        if strict:
            return ("coder scope violation: touched project file(s) "
                    f"{', '.join(violations[:5])} - reverted; a coder emits a payload, the weaver edits the tree")
        return ("tester scope violation: edited non-test file(s) "
                f"{', '.join(violations[:5])} - reverted; a tester writes tests only")
    return None


def lint_test(task):
    """Vacuity lint of the unit's test file; returns a reason or None."""
    path = workspace.project_root_for(task["project"]) / str(task.get("path", ""))
    if not path.is_file():
        return None
    code = "\n".join(l for l in path.read_text(encoding="utf-8", errors="ignore").splitlines()
                     if not _VOID_LINE.match(l))
    if _SKIP.search(code):
        return "test lint: skipped/disabled test (@Disabled, skip, xit, ...) exercises nothing"
    if _TRIVIAL.search(code):
        return "test lint: always-true assertion (assertTrue(true), assert True, ...) proves nothing"
    if not _TEST_CASE.search(code):
        return "test lint: no test case found in the test file"
    if not _ASSERTION.search(code):
        return "test lint: test file contains no assertion or verification"
    return None


def _tokens(values):
    return {t for v in values for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]*",
                                                  json.dumps(v) if isinstance(v, dict) else str(v))}


def _unit_names(task):
    """Names the unit under test owns: its export and its pinned method names."""
    import task_queue
    names = set()
    for peer in task_queue.load_index(include_error=True).values():
        if peer.get("stage") == settings.TDD_STAGE and task["id"] in (peer.get("dependsOn") or []):
            export = str(peer.get("export") or "")
            names.add(export.split(".")[-1].split("<")[0].strip())
            for m in (peer.get("ast_hints") or {}).get("methods") or []:
                sig = m.get("signature") if isinstance(m, dict) else str(m)
                head = str(sig or "").split("(")[0].split()
                if head:
                    names.add(head[-1])
    names.discard("")
    return names


def validate_red(task, result):
    """Reason string when `result` (the ENGINE's own run of the test) is not a legitimate red."""
    if not isinstance(result, dict):
        return "red verdict missing"
    status = result.get("status")
    if status not in VALID_RED:
        return (f"red-phase status {status!r} is not a valid red (needs one of {list(VALID_RED)}): "
                f"{str(result.get('reason') or '')[:200]}")
    counts = result.get("counts") or {}
    if status == "assertion_failure" and not (counts.get("run") or result.get("failures")):
        return "red-phase assertion_failure ran no test"
    if status == "compile_error":
        if result.get("missing_packages"):
            return None            # classpath hole: owned by the dependency-gap path, not a red-quality fault
        symbols = _tokens(result.get("missing_symbols") or [])
        unit = _unit_names(task)
        if unit and not (symbols & unit):
            return ("red-phase compile_error is not about the unit under test: missing "
                    f"{sorted(symbols)[:5] or 'nothing nameable'}, the unit owns {sorted(unit)[:5]}")
    return None


def stamp_record(task):
    """Engine-owned seal on the red record: the test's hash, marked engine_verified."""
    path = settings.RED_PHASE_DIR / f"{task['id']}.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        record["engine_verified"] = True
        record["test_path"] = str(task.get("path", ""))
        record["test_sha256"] = _sha(workspace.project_root_for(task["project"]) / str(task.get("path", "")))
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError):
        return False
    return freeze_test(task)


def tester_id_of(task):
    """The stage-1 id behind a unit at any stage (T2 -> T1, T3 -> T2 -> T1)."""
    import task_queue
    index = task_queue.load_index(include_error=True)
    seen, todo = set(), [task]
    while todo:
        current = todo.pop(0)
        for dep in current.get("dependsOn") or []:
            dep = str(dep)
            if dep.startswith("T1-"):
                return dep
            if dep not in seen and dep in index:
                seen.add(dep)
                todo.append(index[dep])
    return None


def refactor_scope(task, before):
    """Undo what a stage-3 session may not touch: test files and non-source artifacts.

    The evaluator owns production SOURCE only. Every test file (the judge) and every
    manifest/config/resource is restored byte-for-byte; the offending paths are returned
    so they land in the evaluate artifact.
    """
    if before is None:
        return []
    root = workspace.project_root_for(task["project"])
    after = {}
    for f in test_gate.fingerprint_files(root):
        try:
            after[str(f.relative_to(root))] = f.read_bytes()
        except (OSError, ValueError):
            continue
    reverted = []
    for rel in sorted(set(before) | set(after)):
        if before.get(rel) == after.get(rel):
            continue
        norm = rel.replace("\\", "/")
        if Path(norm).suffix in test_gate.SOURCE_SUFFIXES and not is_test_path(norm):
            continue
        reverted.append(rel)
        target = root / rel
        try:
            if rel in before:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(before[rel])
            else:
                target.unlink(missing_ok=True)
        except OSError:
            pass
    return reverted


def restore_sources(task, before_sources):
    """Put every production source back to its pre-session text (a refactor that broke the unit)."""
    root = workspace.project_root_for(task["project"])
    after = refactor_audit_snapshot(task)
    for rel in sorted(set(before_sources) | set(after)):
        target = root / rel
        try:
            if rel in before_sources:
                if before_sources[rel] != after.get(rel):
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(before_sources[rel], encoding="utf-8")
            else:
                target.unlink(missing_ok=True)
        except OSError:
            pass


def refactor_audit_snapshot(task):
    import refactor_audit
    return refactor_audit.snapshot_sources(task)


def _freeze_path(task):
    return settings.SNAPSHOTS_DIR / "frozen-tests" / f"{task['id']}.txt"


def freeze_test(task):
    """Keep a byte copy of the red test: the reference every later stage is judged against."""
    src = workspace.project_root_for(task["project"]) / str(task.get("path", ""))
    try:
        dest = _freeze_path(task)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
    except OSError:
        return False
    return True


def restore_frozen_test(unit):
    """Put the frozen red test back if anything changed it; returns a note or None.

    `unit` is a stage-2 task: its stage-1 record carries the test path and sha256 the
    ENGINE sealed at red time, so the judged party can never grade itself on an edited test.
    """
    tid = tester_id_of(unit)
    record = None
    if tid:
        try:
            record = json.loads((settings.RED_PHASE_DIR / f"{tid}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            record = None
    if not isinstance(record, dict) or not record.get("test_sha256") or not record.get("test_path"):
        return None
    target = workspace.project_root_for(unit["project"]) / record["test_path"]
    if _sha(target) == record["test_sha256"]:
        return None
    frozen = settings.SNAPSHOTS_DIR / "frozen-tests" / f"{tid}.txt"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(frozen.read_bytes())
    except OSError:
        return f"frozen test {record['test_path']} was altered and no frozen copy exists"
    return f"frozen test {record['test_path']} was altered after red; restored from its frozen copy"
