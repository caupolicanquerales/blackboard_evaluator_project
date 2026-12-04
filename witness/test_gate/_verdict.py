"""test_gate._verdict: _tester_id, red_phase_record, _failure_detail, _runner_module, verdict_is_typed ..."""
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
    FILE_REFERENCE_RE,
    FINGERPRINT_SUFFIXES,
    SOURCE_SUFFIXES,
    _SKIP_DIRS,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    'repair_test_imports': '_java',
}


def _tester_id(task):
    """The stage-1 id whose red-phase record gates this unit (the record is keyed by it)."""
    return next((str(dep) for dep in task.get("dependsOn", [])
                 if str(dep).startswith("T1-")), None)

def red_phase_record(task):
    """The tester's persisted result, or None when absent/unreadable (stage 1 gates presence).

    The red-phase record lives on the repository blackboard (what the tester writes
    through its writer script) and is keyed by the stage-1 task, not by the unit.
    """
    path = settings.RED_PHASE_DIR / f"{_tester_id(task) or task['id']}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None

def _failure_detail(result, task=None):
    """Compact summary of a non-passing run-test-tool result, safe for retry feedback.

    Includes javac BLAME blocks (file:[line,col], symbol, location): without them a coder
    re-emits an unchanged payload because it cannot see WHICH call on WHICH type failed -
    each blind re-emit costs a session plus a full module build. When `task` is given,
    lines that name THIS unit's file or exported type are ranked first: the coder can act
    only on failures its payload owns, and a head of peer-unit lines is what makes it
    conclude "payload unchanged" while its own fixable error sits below the truncation.
    """
    counts = result.get("counts") or {}
    parts = [f"status={result.get('status')}", f"exit_code={result.get('exit_code')}"]
    if task:
        # The unit's OWN demanded surface first: blame lists below are dominated by
        # peer files and truncation buries the one call the coder can actually fix
        # (a unit was once charged for a member its type lacked while the text only
        # ever showed foreign missing types - blind re-emits followed). Structured field,
        # no toolchain grammar; the runner quotes the failing call itself into
        # `context`, so the coder sees the exact expression, not just its position.
        own_type = tasks.exported_product(task) or ""
        own_lines, seen_members = [], set()
        for d in (result.get("member_demands") or []):
            if not isinstance(d, dict) or d.get("owner") != own_type:
                continue
            member = str(d.get("member") or "")[:80]
            if not member or member in seen_members:
                continue
            seen_members.add(member)
            ctx = str(d.get("context") or "")[:120]
            own_lines.append(member + (f"  [at: {ctx}]" if ctx else ""))
        if own_lines:
            parts.append(f"YOUR TYPE {own_type} MUST PROVIDE: " + "; ".join(own_lines[:6]))
    if counts:
        parts.append(f"tests={counts.get('run', '?')} failures={counts.get('failures', 0)} errors={counts.get('errors', 0)}")
    missing = result.get("missing_symbols") or []
    if missing:
        parts.append("missing=" + ", ".join(str(item)[:80] for item in missing[:6]))
    blame = _blame_lines(result, limit=10)
    if task:
        own_name = str(task.get("path", "")).split("/")[-1]
        own_type = tasks.exported_product(task) or ""
        blame.sort(key=lambda entry: 0 if (own_name and own_name in entry)
                                    or (own_type and own_type in entry) else 1)
        blame = blame[:6]
    if blame:
        parts.append("blame: " + " || ".join(blame))
    named = [f for f in (result.get("failures") or []) if isinstance(f, dict) and f.get("test")]
    anonymous = [f for f in (result.get("failures") or []) if isinstance(f, dict) and not f.get("test")]
    for failure in (named + anonymous)[:3]:
        if isinstance(failure, dict):
            parts.append(f"failed {failure.get('test', '?')}: {failure.get('message', '')}")
    reason = result.get("reason")
    if reason:
        parts.append(str(reason)[:200])
    excerpt = result.get("excerpt") or []
    if excerpt and len(parts) == 1:
        parts.append("output tail: " + " | ".join(str(line) for line in excerpt[-4:]))
    return "; ".join(parts)

def _runner_module():
    """Import run-test-tool.py as a module (cached) - ONE source for VERDICT_VERSION
    and the parse() normalizer, so the engine can never drift from the tool's schema."""
    global _RUNNER_MODULE
    if _RUNNER_MODULE is None:
        spec = importlib.util.spec_from_file_location("run_test_tool", settings.RUN_TEST_TOOL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _RUNNER_MODULE = module
    return _RUNNER_MODULE

def verdict_is_typed(result):
    return isinstance(result, dict) and "verdict_version" in result

def parse_verdict_text(text, cwd):
    """Normalize raw build output through the TOOL'S OWN parser (used by the
    verification gate, which runs a build without going through the CLI)."""
    rtt = _runner_module()
    (compile_hit, missing, missing_packages, failures, counts, demands, problems,
     beans, mocks, pkg_demands, blamed) = rtt.parse(text, str(cwd))
    status = rtt.classify(1, compile_hit, missing, failures, counts, text)
    verdict = {"verdict_version": rtt.VERDICT_VERSION, "status": status,
               "exit_code": 1, "missing_symbols": missing,
               "missing_packages": missing_packages, "failures": failures,
               "counts": counts, "blamed_files": blamed}
    if demands:
        verdict["member_demands"] = demands
    if problems:
        verdict["problem_kinds"] = problems
    if beans:
        verdict["bean_demands"] = beans
    if mocks:
        verdict["mock_impossible"] = mocks
    if pkg_demands:
        verdict["package_symbol_demands"] = pkg_demands
    return verdict

def source_files(folder):
    """Every source file under a folder, in any supported language (never build output).

    os.walk with in-place directory pruning: the old rglob("*") enumerated every file
    under target/ (thousands) before filtering, and this runs on every fingerprint /
    repair / wave call - per attempt. Pruned walk visits ~only the real sources.
    """
    import os
    root = pathlib.Path(folder)
    if not root.is_dir():
        return []
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fn in filenames:
            if pathlib.Path(fn).suffix in SOURCE_SUFFIXES:
                out.append(pathlib.Path(dirpath, fn))
    return sorted(out)

def fingerprint_files(folder):
    """source_files() plus config/resource artifacts - the full input set of a build
    and therefore of a verdict (see FINGERPRINT_SUFFIXES)."""
    import os
    root = pathlib.Path(folder)
    if not root.is_dir():
        return []
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fn in filenames:
            if pathlib.Path(fn).suffix in FINGERPRINT_SUFFIXES:
                out.append(pathlib.Path(dirpath, fn))
    return sorted(out)

def _blame_lines(result, limit=3):
    """(file:line[,col] message [+ javac symbol/location detail]) blocks, toolchain-agnostic."""
    lines = [str(line) for line in (result.get("excerpt") or [])]
    blame = []
    for index, line in enumerate(lines):
        if len(blame) >= limit:
            break
        match = FILE_REFERENCE_RE.search(line)
        if not match:
            continue
        name = match.group(1).split("/")[-1].lstrip(".")
        col = f",{match.group(3)}" if match.group(3) else ""
        tail = line[match.end():].replace("[ERROR]", "").strip()[:60]
        entry = f"{name}:{match.group(2)}{col} {tail}"
        for follow in lines[index + 1:index + 3]:
            stripped = follow.replace("[ERROR]", "").strip()
            if stripped.startswith(("symbol:", "location:")):
                entry += " " + stripped[:90]
        blame.append(entry[:200])
    return blame

def canonicalize_tree(project_root):
    """O4 (2026-11-25 single-owner boundary): every engine-owned, deterministic,
    behavior-free tree normalization runs HERE, and EVERY fingerprint is taken after
    it. The old shape - repairs called ad hoc at some gate paths, fingerprints taken
    at others - made an engine repair indistinguishable from an agent's tree change
    (the rollback-hole check fired on OUR import pass). Canonicalize-then-hash means
    the hashed tree is always the canonical tree: idempotent, fingerprint-stable,
    and one honest place to see what the engine itself touches."""
    n = _count(ensure_wrapper_executables(project_root))
    n += _count(repair_test_imports(project_root))
    return n

def _count(result):
    """Normalize a normalizer's return (count or file list) to a count."""
    if isinstance(result, int):
        return result
    return len(result or [])

def ensure_wrapper_executables(project_root):
    """Restore the exec bit on build wrappers a scaffold produced or moved without it.

    Generated-in-Docker trees routinely lose +x on `mvnw`/`gradlew`; the gate's recorded
    command is `./mvnw ...` and EXEC_ERROR: Permission denied is then charged to the CODER
    as a unit failure (3 burned sessions per unit + cascade quarantines). This is tooling
    hygiene the engine owes every stack, not an edit of unit content: bit only, never text.
    """
    fixed = []
    for wrapper in stacks.WRAPPER_FILES:
        f = pathlib.Path(project_root) / wrapper
        if f.is_file() and not f.stat().st_mode & 0o111:
            try:
                f.chmod(f.stat().st_mode | 0o755)
                fixed.append(wrapper)
            except OSError:
                pass
    if fixed:
        print(f"[perm] {project_root.name}: restored exec bit on {', '.join(fixed)}")
    return fixed

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
