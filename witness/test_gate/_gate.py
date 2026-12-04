"""test_gate._gate: _atomic_write, _write_memo, read_memo, verdict_tree_stale, _tree_fingerprint ..."""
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
    _BUILD_OUTPUT_DIRS,
    _CORRUPT_FORK_MARKS,
    _FP_CACHE,
    _SKIP_DIRS,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_fingerprint': '_index',
    '_read_memo': '_index',
    '_failure_detail': '_verdict',
    'fingerprint_files': '_verdict',
    'verdict_is_typed': '_verdict',
}


def _atomic_write(path, text):
    """Write-then-rename: a SIGTERM between bytes can only leave the COMPLETE old
    file or the COMPLETE new one (2026-11-25 review: direct write_text in the cache
    writers is the same crash class _fork_boot_corruption heals FOR THE TREE - a
    truncated JSON gate cache poisons every later read until manual archaeology)."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)   # os.replace under the hood: atomic on the same filesystem

def _write_memo(task, reason, result):
    settings.GATE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    memo = {"fingerprint": _fingerprint(task), "reason": reason,
            "result": result if isinstance(result, dict) else None}
    _atomic_write(settings.GATE_CACHE_DIR / f"{task['id']}.json",
                  json.dumps(memo, ensure_ascii=False) + "\n")

def read_memo(task):
    """Public: the unit's memoized gate verdict if it still matches its fingerprint."""
    return _read_memo(task)

def verdict_tree_stale(task):
    """True when the unit's last recorded verdict no longer describes the current TREE.

    Compares only the tree component: quarantine discards the payload, which would make
    the full fingerprint (and thus `read_memo`) permanently stale for restored units -
    the world-moved question is strictly about the source tree.
    """
    path = settings.GATE_CACHE_DIR / f"{task['id']}.json"
    if not path.is_file():
        return True
    try:
        memo = json.loads(path.read_text(encoding="utf-8"))
        recorded = json.loads(memo.get("fingerprint") or "{}").get("tree")
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return True
    if not recorded:
        return True
    root = workspace.project_root_for(task.get("project", ""))
    return recorded != _tree_fingerprint(root)

def _tree_fingerprint(project_root):
    """Content identity of everything a module-wide build compiles.

    SHA-1 of the file BYTES (not mtimes: an mtime signature invalidates on every touch,
    including byte-identical restore-then-reweave, which turned the wave cache back into
    a full rebuild per unit). Two tiers so callers may hammer it every attempt: a cheap
    stat signature (path,size,mtime_ns) guards an in-process cache of the expensive
    byte-hash. Toolchain-neutral - any source suffix the runner understands.
    """
    import hashlib
    root = pathlib.Path(project_root)
    files = sorted(fingerprint_files(root), key=lambda p: str(p))
    sig = []
    for f in files:
        try:
            st = f.stat()
            sig.append((str(f), st.st_size, st.st_mtime_ns))
        except OSError:
            sig.append((str(f), -1, 0))
    key = str(root)
    cached = _FP_CACHE.get(key)
    if cached and cached[0] == sig:
        return cached[1]
    digest = hashlib.sha1()
    for f, size, _ in sig:
        digest.update(str(f).encode("utf-8", "ignore"))
        digest.update(b"\0")
        if size < 0:
            digest.update(b"unreadable")
            continue
        try:
            digest.update(hashlib.sha1(pathlib.Path(f).read_bytes()).digest())
        except OSError:
            digest.update(b"unreadable")
    fp = digest.hexdigest()[:16]
    _FP_CACHE[key] = (sig, fp)
    return fp

def _compile_probe_command(suite_command):
    """A cheap compile-only shape of the suite command, when one exists per toolchain.

    While the module does not compile, every unit's wave verdict is the same compile
    error - learning it must not cost a whole test-suite boot (surefire, Spring
    contexts). The probe mirrors `_suite_command`'s recognized shapes; anything else
    returns None and the caller pays the full suite, as before.
    """
    toks = str(suite_command or "").split()
    if not toks:
        return None
    if "./mvnw" in suite_command or " mvn " in f" {suite_command} ":
        new = ["test-compile" if t == "test" else t for t in toks]
        for i, tok in enumerate(new):
            if tok.endswith("mvnw") or tok.endswith("mvn"):
                new.insert(i + 1, "-q")
                break
        return " ".join(new)
    if toks[:2] == ["go", "test"]:
        return " ".join(["go", "vet"] + toks[2:])
    if toks[:2] == ["npx", "jest"]:
        return "npx tsc --noEmit"
    if toks[:3] == ["python3", "-m", "pytest"]:
        return " ".join(["python3", "-m", "pytest", "--collect-only", "-q"] + toks[3:])
    return None

def _suite_command(command):
    """Generalize a unit's recorded scoped test command to the whole-suite command.

    Mirrors exactly the shapes `_synthesized_command` (and the tester skills) produce:
    maven `-Dtest=X`, go `-run X`, `npx jest <pattern>`, `python3 -m pytest <path>::...`.
    Anything unrecognized returns None: the caller keeps the per-unit scoped run, so
    an unsupported stack degrades to today's behavior, never to a wrong verdict.
    """
    toks = str(command or "").split()
    if not toks:
        return None
    if any(t.startswith("-Dtest=") for t in toks):
        rest = [t for t in toks if not t.startswith("-Dtest=")]
        return " ".join(rest) if "test" in rest else None
    if "-run" in toks:
        i = toks.index("-run")
        rest = toks[:i] + toks[i + 2:]
        return " ".join(rest) if rest else None
    if toks[:2] == ["npx", "jest"]:
        return " ".join(toks[:2] + [t for t in toks[2:] if t.startswith("-")])
    if toks[:3] == ["python3", "-m", "pytest"]:
        folder = next((t.split("::")[0].rsplit("/", 1)[0] for t in toks[3:] if not t.startswith("-")), "")
        return " ".join(toks[:3] + [folder or "tests"] + [t for t in toks[3:] if t.startswith("-")])
    return None

def _ident_tail(name):
    """Simple-name tail of ANY identifier shape: path, FQCN, file://basename.

    Extension order matters: `pricing.spec.ts` -> `pricing` (file), while
    `com.x.FooTest` -> `FooTest` (package tail). Splitting on "." naively turns
    both into the file extension and silently breaks selector matching.
    """
    s = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    s = re.sub(r"\.(spec|test)\.[cm]?[jt]sx?$", "", s)
    s = re.sub(r"\.(py|go|java|kt|kts|scala|groovy|js|jsx|mjs|cjs|ts|tsx|rs|rb)$", "", s)
    if "." in s:
        s = s.rsplit(".", 1)[-1]
    return s

def _tool_result(root, command, timeout):
    tool_command = [sys.executable, str(settings.RUN_TEST_TOOL), "--cwd", str(root),
                    "--cmd", command, "--timeout", str(timeout)]
    completed = subprocess.run(tool_command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, timeout=timeout + 30,
                               cwd=str(settings.ROOT))
    try:
        data = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None

def _tree_wide_failure(data) -> bool:
    """Is this module build's verdict a fact about the TREE, not about any one class?

    A decisive non-pass status with zero per-class evidence - compile output, surefire
    boot crash, toolchain error before any test ran - does not vary with `-Dtest` scope:
    every unit's own scoped build re-derives byte-identical output. Those verdicts are
    shared across the wave; statuses WITH class evidence (assertion_failure/passed) keep
    their per-class routing. Toolchain-neutral: speaks only the runner's status contract.
    """
    if not isinstance(data, dict) or data.get("classes"):
        return False
    return data.get("status") in ("compile_error", "error")

def _shared_verdict(data, task):
    """The wave's decisive failure as any unit's own gate verdict: the same fields it
    would have seen in its own (byte-identical) scoped build."""
    shared = {k: data.get(k) for k in ("status", "exit_code", "missing_symbols",
                                       "missing_packages", "failures", "counts",
                                       "excerpt", "member_demands", "problem_kinds",
                                       "bean_demands", "blamed_files", "verdict_version",
                                       "package_symbol_demands", "mock_impossible", "stack_files")}
    shared = {k: v for k, v in shared.items() if v is not None}
    return f"test gate: {_failure_detail(shared, task)}", shared

def _write_wave(data, stamp):
    data["_stamp"] = stamp
    settings.GATE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    wave_files = sorted(settings.GATE_CACHE_DIR.glob("wave-*.json"), key=lambda f: f.stat().st_mtime)
    for stale in wave_files[:-5]:
        stale.unlink(missing_ok=True)
    _atomic_write(settings.GATE_CACHE_DIR / f"wave-{stamp}.json", json.dumps(data))

def _run_suite_once(root, suite_command, stamp):
    """Cheap compile probe first: while the module does not compile, every unit's
    verdict is the SAME compile error, and a `test-compile`/`tsc`/`collect-only`
    probe says it in a fraction of a full-suite boot. Only a module that COMPILES
    earns the expensive per-class verdicts."""
    probe = _compile_probe_command(suite_command)
    if probe:
        print(f"[gate ] wave compile probe: {probe}")
        try:
            data = PKG._tool_result(root, probe, settings.TEST_GATE_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired):
            data = None
        # A decisive probe verdict (compile error OR toolchain failure before any test
        # class ran) is the whole module's answer: booting the suite to rediscover the
        # identical failure would burn a second full build per tree state.
        if _tree_wide_failure(data):
            _write_wave(data, stamp)
            return data
    print(f"[gate ] wave build for {root.name}: {suite_command}")
    data = PKG._tool_result(root, suite_command, settings.WAVE_GATE_TIMEOUT)
    if not isinstance(data, dict):
        return None
    _write_wave(data, stamp)
    return data

def _wave_is_current(data):
    """O1: the same version door the memo uses, for the shared wave cache."""
    return isinstance(data, dict) and verdict_is_typed(data)

def wave_gate_verdict(task, command):
    """(reason, result) from ONE module-wide build shared by every unit's green gate,
    or None to fall back to the per-unit scoped run.

    Surefire/pytest/jest go compile the WHOLE module, so N scoped runs prove nothing
    more than one suite run + per-class verdicts (which run-test-tool parses into
    result["classes"]; this engine layer never looks at toolchain syntax). Verdicts are
    cached per content fingerprint of the trees: a sibling re-weave costs exactly one
    rebuild that refreshes every unit at once. Decisive tree-wide failures (compile
    errors, toolchain boots that die before any class runs) are shared verbatim -
    every unit would see the same failure in its own build.
    """
    if task.get("stage") != settings.TDD_STAGE:
        return None
    root = workspace.project_root_for(task["project"])
    fp = _tree_fingerprint(root)
    stamp = f"{task['project']}-{WAVE_GRAMMAR}-{fp}"
    cache_file = settings.GATE_CACHE_DIR / f"wave-{stamp}.json"
    data = None
    if cache_file.is_file():
        try:
            data = json.loads(cache_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
        # O1: a wave written before the current verdict schema is not evidence the
        # current engine can read - drop it; the rebuild costs a compile, no session
        if data is not None and not _wave_is_current(data):
            data = None
    # A cached tree-wide failure serves EVERY unit regardless of how the unit's own
    # command is shaped: the fact is about the tree, not the selector. (This is also
    # where a scoped fallback that primed its decisive verdict gets reused for free.)
    if data is not None and _tree_wide_failure(data):
        if data.get("status") == "error" and not (data.get("counts") or {}).get("run") \
                and _fork_boot_corruption(root):
            cache_file.unlink(missing_ok=True)
            # corrupted fork boot is not a tree fact: drop the cached wave and fall to
            # the scoped per-unit gate, which wipes the build output and re-runs as a
            # zero-session repair (green_test_result) instead of laundering one killed
            # build into every unit's verdict - and do NOT rebuild the suite HERE on
            # the still-corrupted output; the scoped path heals first.
            return None
        return _shared_verdict(data, task)
    suite = _suite_command(command)
    if not suite:
        return None
    if data is None or not _wave_is_current(data):
        try:
            data = _run_suite_once(root, suite, stamp)
        except (OSError, subprocess.TimeoutExpired) as exc:
            # NOT a fact about the tree - the toolchain could not run HERE. Returning a
            # not_run verdict would hand green_test_result a memoizable environmental
            # phantom (a wave primed under a wrong cwd replays forever as "cached
            # verdict"); fall to the unit's own scoped gate path instead, where a
            # persistent environment fault aborts loudly through the EXEC_ERROR contract.
            print(f"[gate ] {task['id']} wave build could not run: {str(exc)[:120]}")
            return None
    if not isinstance(data, dict) or data.get("status") == "not_run":
        return None
    if data.get("status") == "error" and not (data.get("counts") or {}).get("run") \
            and _fork_boot_corruption(root):
        # fresh suite run died at fork boot on a corrupted output: same refusal as the
        # cached door - the scoped gate heals (wipe + rerun) before any unit sees a verdict
        return None
    if _tree_wide_failure(data):
        return _shared_verdict(data, task)
    classes = data.get("classes") or {}
    if not classes:
        return None
    # O2 (2026-11-25): the selector->class join is FRAMEWORK GRAMMAR and lives in the
    # tool - unit_match names the one key the scoped command selected, or none. The
    # engine no longer fuzzy-matches stems: ambiguity falls to the unit's own scoped
    # build (costs a compile, never a wrong attribution).
    match = data.get("unit_match") or {}
    key = str(match.get("class_key") or "")
    if key not in classes:
        return None
    if classes[key] == "passed":
        counts = data.get("counts") or {}
        print(f"[gate ] {task['id']} wave verdict: green ({key})")
        return None, {"status": "passed", "counts": counts}
    unit_failures = [f for f in (data.get("failures") or [])
                     if isinstance(f, dict) and (str(f.get("class") or "") == key
                     or (not f.get("class") and str(f.get("test") or "").startswith(key + ".")))]
    digest = str((data.get("unit_match") or {}).get("selector") or key)
    excerpt = [line for line in (data.get("excerpt") or []) if digest.lower() in str(line).lower()]
    shared = {"status": "assertion_failure", "exit_code": data.get("exit_code", 1),
              "failures": unit_failures or [{"test": key, "message": ""}],
              "counts": data.get("counts") or {}, "missing_symbols": [], "missing_packages": []}
    # Attribution reads the FULL tree evidence; the selector-filtered excerpt is only the
    # coder-facing digest. Dropping main-file blame lines here used to blind
    # _blocked_by_peers into charging a demand-owner for a peer file's compile error
    # (seed-002 rerun 14:03: T2-017 billed 3 attempts for the wiring unit's call site).
    if data.get("excerpt"):
        shared["excerpt_all"] = data["excerpt"]
    # attribution fields ride along when the wave run produced them: the engine's
    # deferral decisions read ONLY these normalized fields (the tool owns syntax).
    for field in ("bean_demands", "member_demands", "problem_kinds",
                  "blamed_files", "package_symbol_demands", "mock_impossible",
                  "stack_files", "unit_match"):
        if data.get(field):
            shared[field] = data[field]
    if excerpt:
        shared["excerpt"] = excerpt
    print(f"[gate ] {task['id']} wave verdict: red ({key})")
    return f"test gate: {_failure_detail(shared, task)}", shared

def _fork_boot_corruption(project_root):
    """True when a KILLED build left poisoned derived output the next build will inhale.

    A build interrupted mid-write leaves a half-written artifact - a .class under
    target/ that kills every forked test JVM at CLASS LOADING (Maven/Surefire), the
    same crash in Gradle's build/test-results dumps, or a truncated TypeScript
    incremental cache (.tsbuildinfo) that makes tsc die before running anything
    (2026-11-25 review: the recovery existed only for Surefire dumpstreams, so a
    SIGTERM inside a Gradle or tsc build became everybody's phantom defect). Every
    shape is TOOLING evidence, not a unit defect: status=error with zero tests run
    plus this probe means heal free by wiping the derived output and re-running -
    charging it to units (or memoizing it as a tree-wide fact) converts one killed
    build into a whole board of false identical failures (live 2026-11-18).
    """
    root = pathlib.Path(project_root)
    for pattern in ("target/surefire-reports/**/*.dumpstream",
                    "build/test-results/**/*.dumpstream"):
        try:
            dumps = sorted(root.glob(pattern), key=lambda f: f.stat().st_mtime_ns)[-2:]
        except OSError:
            continue
        if any(mark in f.read_text(encoding="utf-8", errors="ignore")
               for f in dumps for mark in _CORRUPT_FORK_MARKS):
            return True
    # TypeScript's incremental cache is JSON; a kill mid-write truncates it and tsc
    # then errors at READ time, before any test exists. Unparsable = poisoned.
    for info in _pruned_files(root, ".tsbuildinfo"):
        try:
            json.loads(info.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, json.JSONDecodeError):
            return True
    return False

def _pruned_files(root, suffix):
    """Files under root with `suffix`, skipping build/dependency folders."""
    out = []
    for dirpath, dirnames, filenames in __import__("os").walk(str(root)):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        out.extend(pathlib.Path(dirpath, fn) for fn in filenames if fn.endswith(suffix))
    return sorted(out)

def heal_interrupted_build(project_root):
    """Delete the poisoned derived output a killed build left behind (the ONE place
    the engine wipes build directories); returns the names/paths healed. Source
    bytes are never touched - this is cache surgery, fingerprint-invisible."""
    root = pathlib.Path(project_root)
    healed = []
    for name in _BUILD_OUTPUT_DIRS:
        d = root / name
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            healed.append(name)
    for info in _pruned_files(root, ".tsbuildinfo"):
        try:
            info.unlink()
            healed.append(info.name)
        except OSError:
            pass
    return healed

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
