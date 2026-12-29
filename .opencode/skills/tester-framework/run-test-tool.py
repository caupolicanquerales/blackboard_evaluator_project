#!/usr/bin/env python3
"""Run one test command, parse raw output, emit compact JSON to stdout.

Framework-agnostic by contract: the command runs WITHOUT a shell (argv only),
and pass/fail classification uses per-framework output patterns (Maven/Surefire,
Gradle, Jest/ts-jest, pytest, unittest, go test, cargo).

Usage:
  python3 run-test-tool.py --cwd <project_root> --cmd "<argv test command>" [--timeout 300]

Output JSON:
  status: passed | compile_error | assertion_failure | not_run | error
  exit_code, missing_symbols[], failures[{test, message}], counts{}, excerpt
  member_demands[{member, owner, kind}] when a compiler says a KNOWN type lacks a
  member/constructor (javac symbol/location pairs, tsc TS2339, AttributeError,
  go field/method undefined) - normalized here so the engine can attribute the gap
  to the unit exporting `owner` without reading any toolchain grammar.
  problem_kinds[{file, line, kind, supertypes?}] classifying every positioned compile
  error as supertype | missing-symbol | other (phrase tables live HERE): the engine's
  cascade-vs-structural and moving-port deferral decisions read this field, and the
  blamed file's declared `supertypes` ride along for supertype entries.
  bean_demands[simpleTypeName] when a context boot failed demanding a bean that does
  not exist yet (Spring phrasing parsed HERE only): the engine defers the demanding
  unit while the bean belongs to a peer's exported product.
  A "passed" status requires evidence of executed tests; a silent exit-0 run is
  reported as "not_run" so the orchestrator never mistakes an unexecuted suite
  for a green gate.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_EXCERPT_LINES = 40

# The interpreter this tool runs a test on is a STACK-SHAPE fact, not a task fact, and this
# carrier is the one execution seam every caller shares (the tester's own argv, the green
# gate's frozen rerun, the evaluator). A generated Python project carries its dependencies in
# its OWN manifest; a bare `python3` is the machine interpreter, which holds none of them.
# Reading `python3 -m pytest` literally makes every unit red with a toolchain error that is
# about NOTHING the unit owns - and that one false red cascades every dependsOn descendant of
# the whole graph into error/. So the carrier resolves the project to the environment its own
# manifest describes, exactly as the JVM path resolves to a project wrapper that self-fetches
# its dependencies. Nothing here names a project, a seed or a package: it reads the tree's
# markers and the tree's manifest, and it fails soft to the given command when it cannot.
PYTHON_MARKERS = ("requirements.txt", "pyproject.toml", "setup.py", "setup.cfg")
_PY_LAUNCHERS = ("python", "python3", "py")
# (O1 2026-11-25 verdict contract) The schema this tool's output speaks. The engine
# binds EVERY decision to typed fields; a verdict without this stamp is a contract
# violation: caches refuse to replay it and fresh runs carry it. Bump on any field
# change, so a paid gate never re-decides from a schema it cannot read.
VERDICT_VERSION = 2
MAX_LIST = 50

# These tokens need a real shell; with argv-only execution they would silently
# run the first command and ignore the rest, so they are refused up front.
SHELL_OPERATOR_TOKENS = ("&&", "||", ";", "|", "&", ">", "<", "$", "`")

# javac / maven / tsc: [ERROR] path.java:[12,5] cannot find symbol | error TS2554:
RE_COMPILE_HEAD = re.compile(
    r"cannot find symbol|cannot access|package .* does not exist|No module named|"
    r"[Cc]annot find module|could not import|no required module provides|error: |error TS\d+"
    r"|does not override|incorrectly implements|does not implement|does not satisfy"
)
# javac symbol line: "  symbol:   class Foo"
RE_SYMBOL = re.compile(r"^\s*symbol:\s+(?:class|variable|method|interface|enum|package)?\s*(.+?)\s*$")
# Member demands on a KNOWN receiver type, normalized to `member_demands`:
# [{"member": name, "owner": TYPE, "kind": method|constructor|property|attribute}].
# Toolchain grammar lives HERE (this tool owns it) so the orchestrator can attribute
# "the gap sits on MY exported type" without ever reading a compiler's output shape:
# javac pairs `symbol: method compute(X)` with `location: class com.x.Box<T>`; tsc prints
# "Property 'x' does not exist on type 'Y'"; python AttributeError names the object's
# class; go names "undefined (type Foo has no field or method x)".
RE_JAVAC_MEMBER = re.compile(r"^\s*symbol:\s+(method|constructor|variable|class)\s+(.+?)\s*$")
RE_POSITIONED_FILE = re.compile(
    r"(\S+\.(?:java|kt|kts|scala|groovy|ts|tsx|js|jsx|mjs|cjs|go|py|rs|rb|php|c|h|cc|cpp|hpp|cs|swift))"
    r":?[\[(](\d+)")
RE_JAVAC_LOCATION = re.compile(r"^\s*location:\s*(?:class|interface|record|enum)\s+(\S+)")
# `location: package com.x.y` proves the PACKAGE resolves on the classpath and merely
# lacks the class - a payload defect of the importing file, never a scheduling hole.
# Normalized to `package_symbol_demands` so the engine never re-scans javac pairing.
RE_JAVAC_LOCATION_PACKAGE = re.compile(r"^\s*location:\s*package\s+([\w.]+)")
# `location: variable NAME of type com.x.Receiver<...>`: javac's phrasing when the receiver
# object resolves but the member on its TYPE does not. A `symbol: class Nested` under a
# `location: class Outer` names a NESTED type of the owner (Outer.Nested), never a gap in
# the file that referenced it - attribution goes to Outer's producer either way.
RE_JAVAC_LOCATION_VARIABLE = re.compile(
    r"^\s*location:\s*variable\s+\S+\s+of\s+type\s+(\S+)")
RE_TSC_PROPERTY = re.compile(r"Property ['\"]([\w]+)['\"] does not exist on type ['\"]([\w.\[\]<>]+)['\"]")
RE_PY_ATTRIBUTE = re.compile(r"AttributeError: ['\"](\w+)['\"] object has no attribute ['\"](\w+)['\"]")
RE_GO_FIELD = re.compile(r"([\w]+) undefined \(type ([\w.\-]+) has no field or method ([\w]+)\)")
# Context-boot demands: "No qualifying bean of type 'x.Y' available" (Spring) - the
# engine needs the SIMPLE TYPE NAME as a normalized field, never this phrasing.
RE_MISSING_BEAN = re.compile(r"No qualifying bean of type '([\w.$]+)'")
# Mockability gap: "Mockito cannot mock this class: interface x.Y. / Sealed interfaces or
# abstract classes can't be mocked" - a FROZEN test stubs type Y and the current source
# forbids stubbing (sealed modifier). Normalized to the simple TYPE NAME so the engine
# attributes the red to whoever CLOSED the type (its producer), never to the mocking unit
# whose test it cannot edit (seed-002 2026-11-16: an evaluator sealed an event interface;
# the consumer's 7 mock-based tests died and its unit was charged for a foreign file).
RE_MOCK_IMPOSSIBLE = re.compile(
    r"Mockito cannot mock this class: (?:interface|class|abstract class)?\s*"
    r"([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)"
    r"|Cannot mock (?:final class|sealed\w* (?:class|interface))[:\s]*"
    r"([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)")
# Problem kinds per compile-error location, normalized to `problem_kinds`:
# [{"file": NAME, "line": N, "kind": supertype|missing-symbol|other}]. The engine's
# cascade-vs-structural and supertype-conflict decisions read this FIELD instead of
# scanning message text; every toolchain's phrasing is tabled HERE, at the tool that
# owns syntax. `supertypes` (the blamed file's declared supertype names) rides along
# for supertype-kind entries so ownership questions never need source grammar either.
PROBLEM_KIND_PATTERNS = (
    ("supertype", re.compile(r"does not override|from a supertype|incorrectly implements"
                             r"|does not implement|does not satisfy", re.I)),
    ("missing-symbol", re.compile(r"cannot find symbol|cannot access|Cannot find name"
                                  r"|undefined:|NameError|error TS2304", re.I)),
)
RE_TYPE_SUPERTYPES = re.compile(
    r"\b(?:implements|extends)\s+([\w.]+(?:\s*,\s*[\w.]+)*)")
# A missing PACKAGE/MODULE (not a symbol) means the dependency is not on the classpath/module
# path and no coder payload can add it: the orchestrator aborts on these instead of burning
# sessions. Every toolchain phrasing is normalized HERE, so consumers read one field.
RE_MISSING_PACKAGE = re.compile(
    r"package ([a-z][\w.]*) does not exist"                 # javac
    r"|No module named ['\"]([\w.]+)['\"]"                  # python
    r"|[Cc]annot find module ['\"]([^'\"]+)['\"]"           # tsc / node
    r"|could not import ([\w./\-]+)"                        # go
    r"|no required module provides package ([\w./\-]+)"      # go
)
# python: NameError / ImportError / ModuleNotFoundError
RE_PY_MISSING = re.compile(r"(?:NameError|ImportError|ModuleNotFoundError): (.+)")
# go: undefined: Foo
RE_GO_MISSING = re.compile(r"undefined: (\S+)")
# JUnit / Surefire failure header: "testName(Class)  Time elapsed: 0.1 s  <<< FAILURE!"
RE_JUNIT_FAIL = re.compile(r"^\s*(?:\[ERROR\]\s+)?([\w$.()\[\], ]+?)\s+(?:Time elapsed:.*)?<<<\s*(FAILURE|ERROR)!?")
# Jest / ts-jest: suite header "FAIL src/x.test.ts" and case line "  × creates user"
RE_JEST_SUITE = re.compile(r"^FAIL[ \t]+\S+")
RE_JEST_CASE = re.compile(r"^\s*[×✕✖]\s+(.+)$")
# go test: "--- FAIL: TestFoo (0.00s)"
RE_GO_FAIL = re.compile(r"^--- FAIL: (\S+)")
# Surefire console summary (NOT the .txt style): the failure/error sections list each
# case as `Class.method[:line] » ExceptionKind message`. Without this branch the wave
# verdicts carry UNNAMED, MESSAGE-LESS failures and retrying coders iterate blind (the
# T2-003 pair-defect evidence: `errors=3` shown as an empty message).
RE_JUNIT_SUMMARY = re.compile(
    r"^\s*(?:\[ERROR\]\s+)?((?:[A-Za-z_$][\w$]*\.)+[A-Za-z_$][\w$]*)(?::\d+)?\s+\u00bb\s+(\S.*)$")
# Assertion messages
RE_ASSERT = re.compile(
    r"(AssertionError|AssertionFailedError|expected: |Expected:|expecting |Expecting |"
    r"E\s+assert|FAILED |AssertionError:|expect\()"
)
# Summary counts: "Tests run: 3, Failures: 1, Errors: 0"
RE_COUNTS = re.compile(r"Tests run:\s*(\d+),\s*Failures:\s*(\d+),\s*Errors:\s*(\d+)")
# Cross-framework summaries: pytest ("1 failed, 2 passed"), jest ("Tests: 3 passed, 4 total"),
# cargo ("12 passed; 0 failed"), unittest ("Ran 10 tests")
RE_FAILED = re.compile(r"(\d+) failed")
RE_PASSED = re.compile(r"(\d+) passed")
RE_TOTAL = re.compile(r"(\d+) total")
RE_RAN = re.compile(r"Ran (\d+) tests")
# Proof that tests actually executed and succeeded (only consulted when exit code is 0).
RE_PASS_EVIDENCE = re.compile(
    r"BUILD SUCCESS"          # maven / gradle
    r"|\bPASS\b"              # go test summary
    r"|^[ \t]*ok[ \t]+\S"     # go test per-package
    r"|^OK$"                  # unittest summary
    r"|\d+ passed",           # pytest / jest / cargo
    re.IGNORECASE | re.MULTILINE,
)


def unit_match(cmd, classes):
    """Which suite-reported class a scoped command's selector names (O2 2026-11-25).

    The selector is toolchain grammar (-Dtest=, -run, jest pattern, pytest path), so the
    join from selector to the suite's `classes` keys lives HERE, at the parser, not in
    the engine's fuzzy stem normalization. Deterministic tiers only: exact key, simple-
    name equality, case-insensitive simple name. NO unique hit -> class_key None, and
    the engine falls to the unit's own scoped build instead of guessing - an ambiguous
    match is answered by a build, never by a heuristic.
    """
    try:
        toks = shlex.split(cmd or "")
    except ValueError:
        toks = (cmd or "").split()
    selector = None
    for t in toks:
        if t.startswith("-Dtest="):
            selector = t[len("-Dtest="):].split("#")[0].split(",")[0]
    if selector is None and "-run" in toks and toks.index("-run") + 1 < len(toks):
        selector = toks[toks.index("-run") + 1]
    if selector is None and "npx" in toks:
        i = toks.index("npx")
        selector = next((t for t in toks[i + 2:] if not t.startswith("-")), None)
    if selector is None and any("pytest" in t for t in toks):
        # ONLY a pytest invocation makes a .py argv token a selector; a bare
        # `python3 script.py` command has no unit to select (smoke-caught 2026-11-25)
        selector = next((t for t in toks if t.endswith(".py") or ".py::" in t), None)
        if selector:
            selector = selector.split("::")[0]
    if not selector:
        return None
    def tail(k):
        return k.split("$")[0].split("/")[-1].split(".")[-1]
    want = re.sub(r"\.py$", "", selector.split("/")[-1])
    keys = list(classes or {})
    hits = [k for k in keys if k == selector
            or tail(k) == want
            or tail(k).lower() == want.lower()]
    if len(hits) != 1:
        return {"selector": selector, "class_key": None, "candidates": len(hits)}
    return {"selector": selector, "class_key": hits[0], "candidates": 1}


RE_JAVA_FRAME = re.compile(
    r"^\s*at\s+[\w.$<>()\[\], -]+?\(([\w$]+\.(?:java|kt|kts|scala|groovy)):(\d+)(?::\d+)?\)")
RE_PY_FRAME = re.compile(r"\s*File \"[^\"]*[\\/]([\w$]+\.py)\", line (\d+)")
RE_JS_FRAME = re.compile(
    r"^\s*at\s+[^()]+\(([\w$./\\-]+\.(?:ts|tsx|js|jsx|mjs|cjs)):(\d+)(?::\d+)?\)")


def stack_frame_files(lines):
    """(O1 2026-11-25) Basenames named by RUNTIME stack frames - the toolchain shapes
    belong here, not in the engine's terminal-suite attribution. A red delivered test
    whose failure trace points at a production file blames that file's owner; the
    engine joins the basename to the task registry, it never reads a frame line."""
    out = []
    for line in lines:
        for rx in (RE_JAVA_FRAME, RE_PY_FRAME, RE_JS_FRAME):
            m = rx.search(line)
            if m:
                base = m.group(1).replace("\\", "/").split("/")[-1]
                if base not in out:
                    out.append(base)
                break
    return out[:MAX_LIST]


def shell_guard(cmd):
    """Reject commands whose unquoted text needs a shell.

    Operators inside quotes are ordinary argv characters and are allowed; bare
    &&, ||, ;, |, redirects and $/` expansions (in or out of quotes) are refused
    because argv-only execution would run them differently than intended.
    """
    in_single = in_double = False
    i = 0
    while i < len(cmd):
        char = cmd[i]
        if in_single:
            in_single = char != "'"
        elif in_double:
            if char == '"':
                in_double = False
            elif char in ("$", "`"):
                return _guard_error(char)
        elif char == "'":
            in_single = True
        elif char == '"':
            in_double = True
        elif cmd.startswith(("&&", "||"), i):
            return _guard_error(cmd[i:i + 2])
        elif char in SHELL_OPERATOR_TOKENS:
            return _guard_error(char)
        i += 1
    try:
        shlex.split(cmd)
    except ValueError as exc:
        return "unbalanced quotes in --cmd: %s" % exc
    return None


def _guard_error(found):
    return ("--cmd runs argv without a shell; no bare &&, ;, |, redirects or $ expansion: %s" % found)


def _abs(path):
    """Absolute, expanded form of a directory for interpreter/program resolution.

    A relative `--cwd` (or a relative root handed by a module caller) leaves a resolved
    interpreter like `<rel>/.venv/bin/python` relative: `is_file()` still passes against the
    TOOL's own cwd, but `subprocess.run(cwd=...)` chdirs first and the relative program then
    does not exist -> a spurious EXEC_ERROR that reads as `not_run`. Stack-neutral: it names no
    language; it also fixes a relative `./mvnw`. Never raises: an unresolvable path is returned
    untouched so a genuinely missing dir still reports honestly."""
    if not path:
        return path
    try:
        return str(Path(path).expanduser().resolve())
    except (OSError, RuntimeError):
        return path


def run(cmd, cwd, timeout):
    cwd = _abs(cwd)
    try:
        proc = subprocess.run(
            shlex.split(cmd), cwd=cwd, capture_output=True, text=True, timeout=timeout
        )
        return proc.returncode, proc.stdout + "\n" + proc.stderr
    except subprocess.TimeoutExpired:
        return None, "TIMEOUT after %ss" % timeout
    except (FileNotFoundError, OSError) as exc:
        return None, "EXEC_ERROR: %s" % exc


def unique(items):
    seen, out = set(), []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out[:MAX_LIST]


def unique_pkg_demands(items):
    """Order-preserving dedupe of {symbol, package} dicts (json-key identity)."""
    seen, out = set(), []
    for d in items:
        key = json.dumps(d, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out[:MAX_LIST]


def unique_demands(items):
    """`unique` for dict entries: identity is (member, owner, kind), kept hashable."""
    seen, out = set(), []
    for item in items:
        key = (item.get("member"), item.get("owner"), item.get("kind"))
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out[:MAX_LIST]


def tag_mock_gaps(failures):
    """Attach `mock_type` to failure entries whose message is a Mockito mockability gap.
    Phrase matching lives in the tool; the engine gets a structured per-class link
    between the red class and the CLOSED type, so the victim unit's owner is never
    charged for a collaborator that was sealed under it (2026-11-16)."""
    for f in failures:
        m = RE_MOCK_IMPOSSIBLE.search(str(f.get("message") or ""))
        if m:
            f["mock_type"] = next(g for g in m.groups() if g).rsplit(".", 1)[-1]
    return failures


def unique_problems(items):
    seen, out = set(), []
    for item in items:
        key = (item.get("file"), item.get("line"), item.get("kind"))
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out[:MAX_LIST]


def _follow_message(lines, i):
    """Meaningful lines under a failure header.

    Surefire prints the exception class on the first line (`org.opentest4j.AssertionFailedError:`)
    and the expected/actual detail BELOW it: returning only the first line hands a retrying coder
    a class name, which is why assertion-level failures exhaust the 3 attempts unchanged. Collect
    up to 4 non-empty lines, stop at stack frames, cap the message.
    """
    collected = []
    for follow in lines[i + 1:i + 16]:
        text = follow.strip()
        if not text:
            continue
        if text.startswith(("at ", "Caused by", "Suppressed", "[ERROR] Tests run", "=== ", "--- ")):
            break
        collected.append(text[:120])
        if sum(len(item) for item in collected) >= 300:
            break
    return " | ".join(collected)[:320]


def _class_of(test_name):
    """The FAILING CLASS a surefire test name names: `com.x.BoxTest.shouldSave` ->
    `com.x.BoxTest`; `shouldSave(BoxTest)` -> `BoxTest` (paren form). '' when no class
    can be typed (go/jest names) - consumers fall back to the test string, never to a
    stem guess (O2: the engine joins red classes to owners by this field)."""
    import os as _os
    name = str(test_name or "").strip()
    m = re.search(r"\(([\w.$]+)\)\s*$", name)
    if m:
        return m.group(1)
    name = re.sub(r"\(.*\)$", "", name).split(" ")[0]
    parts = [q for q in name.split(".") if q]
    if len(parts) >= 2 and parts[-1][:1].islower():
        return ".".join(parts[:-1])
    return ""


def parse(output, root=None):
    # Maven's logger wraps some plugin/javac detail lines in `[ERROR] ` and leaves others
    # raw; anchored symbol/location parsing must see both alike. Positions are preserved
    # (the raw `output` still feeds the coder-facing excerpt).
    lines = [re.sub(r"^\s*\[ERROR\]\s*", "", l) for l in output.splitlines()]
    missing, missing_packages, failures, compile_hit = [], [], [], False
    # Normalized "type X is missing a member/constructor" facts, extracted from whatever
    # compiler phrased them. The engine attributes these to a unit by exported type name.
    demands = []
    # Normalized problem-kind ledger: see PROBLEM_KIND_PATTERNS above.
    problems = []
    # Context-boot bean demands, normalized to simple type names (index 7).
    beans = []
    # Mockability gaps (sealed/final type a frozen test stubs), simple type names (index 8).
    mocks = []
    # (O1 2026-11-25 verdict contract) Every compile-error position, as a file BASENAME:
    # the engine attributes blame against the task registry from THIS field and never
    # scans excerpt text for `file:line:` shapes again.
    blamed = []
    # Symbols missing from a package that RESOLVES (see RE_JAVAC_LOCATION_PACKAGE):
    # [{symbol, package}] - a payload defect of the importing file, not a hole.
    pkg_demands = []

    def owner_of(type_name):
        head = type_name.split("<", 1)[0].rstrip(";,)")
        parts = [p for p in head.split(".") if p]
        # A nested spelling `OUTER.Inner` (or `com.x.OUTER.Inner`) loses its OWNER when
        # collapsed to the last segment: the surface that must change is OUTER (its
        # producer, its file, its unit). The collapse to `Inner` made nested demands
        # unattributable (2026-11-18 live: `location: class ...TelemetryEvent.Type`
        # became owner `Type` - nobody exports Type, every unit deferred).
        if len(parts) >= 2 and parts[-1][:1].isupper() and parts[-2][:1].isupper():
            return ".".join(parts[-2:])
        return parts[-1] if parts else head

    def declared_supertypes(path_text):
        import os
        candidate = path_text if os.path.isabs(path_text) else os.path.join(root or "", path_text)
        try:
            with open(candidate, encoding="utf-8", errors="ignore") as handle:
                source = handle.read()
        except OSError:
            return []
        names = []
        for match in RE_TYPE_SUPERTYPES.finditer(source):
            for part in match.group(1).split(","):
                name = part.strip().split("<")[0].split(".")[-1].strip()
                if name and name not in names:
                    names.append(name)
        return names[:8]

    def source_context(header_line):
        """Quote the failing source line at the position the log names.

        Any toolchain that prints `file:[line,col]` works - the line number addresses
        the file the build just read, so the coder sees the exact expression that does
        not compile instead of burning a tool call re-grepping the frozen test.
        """
        m = RE_POSITIONED_FILE.search(header_line)
        if not m:
            return None
        try:
            with open(m.group(1), encoding="utf-8", errors="ignore") as fh:
                for n, ln in enumerate(fh, 1):
                    if n == int(m.group(2)):
                        return ln.strip()[:160] or None
        except OSError:
            return None
        return None

    def javac_location_package(idx):
        # The same 3-line window javac_location_owner scans, for the package spelling.
        for follow in lines[idx + 1:idx + 4]:
            m = RE_JAVAC_LOCATION_PACKAGE.match(follow)
            if m:
                return m.group(1)
            if RE_JAVAC_LOCATION.match(follow) or RE_JAVAC_LOCATION_VARIABLE.match(follow) \
                    or RE_COMPILE_HEAD.search(follow):
                return None
        return None

    def javac_location_owner(idx):
        # symbol:/location: pairs may interleave a `kind:` line; stop at the next block.
        # Two location shapes: `location: class com.x.Box<T>` (reference inside/through
        # Box) and `location: variable v of type com.x.Box<...>` (receiver resolves,
        # member on its type does not). Both name Box as the surface that must change.
        for follow in lines[idx + 1:idx + 4]:
            m = RE_JAVAC_LOCATION.match(follow) or RE_JAVAC_LOCATION_VARIABLE.match(follow)
            if m:
                return owner_of(m.group(1))
            if RE_JAVAC_MEMBER.match(follow) or RE_COMPILE_HEAD.search(follow):
                return None
        return None

    for i, line in enumerate(lines):
        if RE_COMPILE_HEAD.search(line):
            compile_hit = True
            head = RE_POSITIONED_FILE.search(line)
            if head:
                blamed.append(head.group(1).rsplit("/", 1)[-1].lstrip("."))
                kind = next((k for k, pattern in PROBLEM_KIND_PATTERNS
                             if pattern.search(line)), "other")
                entry = {"file": head.group(1).rsplit("/", 1)[-1].lstrip("."),
                         "line": int(head.group(2)), "kind": kind}
                if kind == "supertype":
                    sup = declared_supertypes(head.group(1))
                    if sup:
                        entry["supertypes"] = sup
                problems.append(entry)
            for offset, follow in enumerate(lines[i + 1:i + 4]):
                m = RE_SYMBOL.match(follow)
                if m:
                    missing.append(m.group(1))
                member = RE_JAVAC_MEMBER.match(follow)
                if member and member.group(1) in ("method", "constructor", "class", "variable"):
                    owner = javac_location_owner(i + offset + 1)
                    # `symbol: variable X located in class Y` reads two ways: Y is the top type
                    # of the FAILING FILE itself (a local/import gap inside Y - its producer's
                    # own defect, never a demand on another surface) or Y is a DIFFERENT type
                    # whose constant/field X is missing. The blanket exclusion of `variable`
                    # from demands hid the second reading - enum-constant gaps charged nobody
                    # and the domain livelocked in mutual deferral (2026-11-18).
                    if (owner and member.group(1) == "variable" and head and
                            owner == head.group(1).rsplit("/", 1)[-1].rsplit(".", 1)[0]):
                        owner = None
                    if owner is None and member.group(1) == "class":
                        pkg = javac_location_package(i + offset + 1)
                        if pkg:
                            pkg_demands.append({"symbol": member.group(2), "package": pkg})
                    if owner:
                        entry = {"member": member.group(2), "owner": owner,
                                 "kind": member.group(1)}
                        ctx = source_context(line)
                        if ctx:
                            entry["context"] = ctx
                        demands.append(entry)
            m = RE_MISSING_PACKAGE.search(line)
            if m:
                pkg = next((g for g in m.groups() if g), None)
                if pkg:
                    missing_packages.append(pkg)
        m = RE_PY_MISSING.search(line)
        if m:
            compile_hit = True
            missing.append(m.group(1).strip())
        m = RE_GO_MISSING.search(line)
        if m:
            compile_hit = True
            missing.append(m.group(1))
        m = RE_TSC_PROPERTY.search(line)
        if m:
            demands.append({"member": m.group(1), "owner": owner_of(m.group(2)),
                            "kind": "property"})
        m = RE_PY_ATTRIBUTE.search(line)
        if m:
            demands.append({"member": m.group(2), "owner": m.group(1), "kind": "attribute"})
        m = RE_GO_FIELD.search(line)
        if m:
            demands.append({"member": m.group(3), "owner": owner_of(m.group(2)),
                            "kind": "method"})
        bean = RE_MISSING_BEAN.search(line)
        if bean:
            beans.append(bean.group(1).rsplit(".", 1)[-1])
        mock = RE_MOCK_IMPOSSIBLE.search(line)
        if mock:
            mocks.append(next(g for g in mock.groups() if g).rsplit(".", 1)[-1])

        matched_failure = False
        m = RE_JUNIT_SUMMARY.match(line)
        if m:
            failures.append({"test": m.group(1).strip(), "message": m.group(2).strip()[:300],
                             "class": _class_of(m.group(1))})
            matched_failure = True
        else:
            m = RE_JUNIT_FAIL.match(line)
            if m:
                failures.append({"test": m.group(1).strip(), "message": _follow_message(lines, i),
                                 "class": _class_of(m.group(1))})
                matched_failure = True
            else:
                m = RE_GO_FAIL.match(line)
                if m:
                    failures.append({"test": m.group(1), "message": _follow_message(lines, i)})
                    matched_failure = True
                elif RE_JEST_SUITE.match(line):
                    failures.append({"test": line.strip(), "message": _follow_message(lines, i)})
                    matched_failure = True
                else:
                    m = RE_JEST_CASE.match(line)
                    if m:
                        failures.append({"test": m.group(1).strip(), "message": _follow_message(lines, i)})
                        matched_failure = True
        if not matched_failure and RE_ASSERT.search(line) and "Tests run" not in line:
            failures.append({"test": "", "message": line.strip()[:300]})

    return (compile_hit, unique(missing), unique(missing_packages),
            tag_mock_gaps(failures)[:MAX_LIST],
            parse_counts(output), unique_demands(demands), unique_problems(problems),
            unique(beans), unique(mocks), unique_pkg_demands(pkg_demands), unique(blamed))


def parse_counts(output):
    # Surefire prints one "Tests run:" line PER CLASS plus a summary, and the first
    # match is whichever innocent class ran first - taking it HID the failing class's
    # errors from every verdict that went through the wave path (live 2026-11-12:
    # coder feedback said "failures=0 errors=0" for a class with 4 <<< ERROR! blocks).
    # Aggregate the per-class lines when they exist; the bare summary is the fallback.
    per_class = RE_MVN_CLASS.findall(output)
    if per_class:
        run = sum(int(r) for r, _f, _e, _s, _c in per_class)
        failures = sum(int(f) for _r, f, _e, _s, _c in per_class)
        errors = sum(int(e) for _r, _f, e, _s, _c in per_class)
        skipped = sum(int(sk) for _r, _f, _e, sk, _c in per_class)
        out = {"run": run, "failures": failures, "errors": errors}
        if skipped:
            out["skipped"] = skipped
        return out
    m = RE_COUNTS.search(output)
    if m:
        return {"run": int(m.group(1)), "failures": int(m.group(2)), "errors": int(m.group(3))}
    failed = RE_FAILED.search(output)
    passed = RE_PASSED.search(output)
    if failed or passed:
        failures = int(failed.group(1)) if failed else 0
        passed_n = int(passed.group(1)) if passed else 0
        total = RE_TOTAL.search(output)
        run_n = int(total.group(1)) if total else failures + passed_n
        return {"run": run_n, "failures": failures, "errors": 0}
    ran = RE_RAN.search(output)
    if ran:
        return {"run": int(ran.group(1)), "failures": 0, "errors": 0}
    return {}


RE_MVN_CLASS = re.compile(r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+).*? in (\S+)")
RE_PYTEST_RES = re.compile(r"^(PASSED|FAILED|ERROR)\s+(\S+?)(?:::|\s|$)", re.M)
RE_JEST_RES = re.compile(r"^(PASS|FAIL)\s+(\S+\.[cm]?[jt]sx?)\s*$", re.M)
RE_GO_RES = re.compile(r"^(ok|FAIL)\s*\t(\S+)", re.M)


def parse_classes(output):
    """Per-test-file verdicts of a whole-suite run: {identifier: "passed"|"failed"}.

    The orchestrator's wave gate maps a unit's scoped selector onto these keys by
    simple-name/stem equality and refuses to guess on collisions. Toolchain syntax is
    parsed HERE (this tool owns it); the engine consumes a neutral map.
    """
    classes = {}
    for m in RE_MVN_CLASS.finditer(output):
        run, fails, errors, _skipped, fqcn = m.groups()
        if int(run) <= 0:
            continue
        # a class whose tests were all skipped proved nothing: it is never "passed"
        if int(fails) == 0 and int(errors) == 0 and int(_skipped) >= int(run):
            continue
        classes[fqcn] = "passed" if int(fails) == 0 and int(errors) == 0 else "failed"
    for m in RE_PYTEST_RES.finditer(output):
        ident = m.group(2).split("::")[0]
        if m.group(1) in ("FAILED", "ERROR"):
            classes[ident] = "failed"
        else:
            classes.setdefault(ident, "passed")
    for m in RE_JEST_RES.finditer(output):
        if m.group(1) == "PASS":
            classes.setdefault(m.group(2), "passed")
        else:
            classes[m.group(2)] = "failed"
    for m in RE_GO_RES.finditer(output):
        if m.group(1) == "ok":
            classes.setdefault(m.group(2), "passed")
        else:
            classes[m.group(2)] = "failed"
    return classes


def excerpt(output):
    lines = [l for l in output.splitlines() if l.strip()]
    return lines[-MAX_EXCERPT_LINES:]


def surefire_reports(cwd, started):
    """Ground truth a silent run cannot hide: Surefire writes TEST-*.xml per class
    even when Maven -q suppresses every console line (live 2026-11-16 10:30: a green
    10-test class ran under `./mvnw -q ...`, printed nothing, and the gate's silent
    exit-0 guard classified the unit as not_run -> fatal: the class of failure where
    the PROOF exists on disk and only the console was muted). Returns
    (counts, failures, classes) aggregated over report files touched at/after
    `started`, or None when there is no fresh Surefire evidence.
    """
    root = Path(cwd)
    candidates = list(root.glob("target/surefire-reports/TEST-*.xml"))
    for child in root.glob("*/target/surefire-reports/TEST-*.xml"):
        candidates.append(child)
    fresh = []
    for report in candidates:
        try:
            # NO negative slop: consecutive scoped runs start seconds apart, and a
            # tolerance window sweeps the PREVIOUS unit's fresh report into this
            # verdict (live probe 2026-11-16 10:41: a 10-test class reported 17).
            if report.stat().st_mtime >= started:
                fresh.append(report)
        except OSError:
            continue
    if not fresh:
        return None
    run = failures = errors = 0
    failure_list, class_map, mock_list = [], {}, []
    for report in fresh:
        try:
            suite = ET.parse(report).getroot()
        except (ET.ParseError, OSError):
            continue
        if suite.tag != "testsuite":
            continue
        run += int(suite.get("tests") or 0)
        suite_failed = int(suite.get("failures") or 0) + int(suite.get("errors") or 0)
        failures += int(suite.get("failures") or 0)
        errors += int(suite.get("errors") or 0)
        name = str(suite.get("name") or report.stem.removeprefix("TEST-"))
        class_map[name] = "failed" if suite_failed else "passed"
        for case in suite.iter("testcase"):
            bad = case.find("failure") if case.find("failure") is not None else case.find("error")
            if bad is not None:
                message = str(bad.get("message") or (bad.text or "")).strip()
                mock = RE_MOCK_IMPOSSIBLE.search(message)
                if mock:
                    mock_list.append(next(g for g in mock.groups() if g).rsplit(".", 1)[-1])
                failure_list.append({
                    "test": f"{case.get('classname', name)}.{case.get('name', '?')}",
                    "message": message[:300]})
    if not run:
        return None
    return ({"run": run, "failures": failures, "errors": errors}, tag_mock_gaps(failure_list),
            class_map, unique(mock_list))


def classify(exit_code, compile_hit, missing, failures, counts, output):
    if compile_hit or missing:
        return "compile_error"
    # A green toolchain cannot be talked into red by log noise: the loose assertion
    # vocabulary ("expected", "Expecting ", ...) also matches application LOG lines,
    # INFO output, and test stdout. When the runner's OWN aggregated counts report
    # zero failures/errors and the exit code is 0, failure entries that name no test
    # (the noise-only shape produced by the loose RE_ASSERT sweep) must not flip the
    # verdict (2026-11-16: a 258/258-green suite was classified assertion_failure by
    # the terminal suite gate, which then reported a fake tree-wide red with no
    # producing unit - a false alarm of the kind that erases operator trust).
    counted_clean = (exit_code == 0 and not counts.get("failures")
                     and not counts.get("errors") and counts.get("run"))
    if failures and not counted_clean:
        return "assertion_failure"
    if counts.get("failures") or counts.get("errors"):
        return "assertion_failure"
    if exit_code != 0:
        return "error"
    if counts.get("skipped") and counts["skipped"] >= int(counts.get("run") or 0):
        return "not_run"             # every test skipped: no behavior was exercised
    if counts.get("run") or RE_PASS_EVIDENCE.search(output):
        return "passed"
    return "not_run"


def _is_python_project(cwd):
    """True when this tree declares a Python manifest of its own."""
    try:
        return any((Path(cwd) / m).is_file() for m in PYTHON_MARKERS)
    except OSError:
        return False


def _manifest_fingerprint(cwd):
    """Identity of the project's declared dependencies: a changed manifest re-provisions."""
    digest = hashlib.sha256()
    for marker in PYTHON_MARKERS:
        path = Path(cwd) / marker
        try:
            if path.is_file():
                digest.update(marker.encode())
                digest.update(path.read_bytes())
        except OSError:
            digest.update(b"<unreadable>")
    return digest.hexdigest()[:16]


def _venv_python(venv):
    """The interpreter of a virtualenv on either POSIX or Windows layout, or None."""
    for rel in (("bin", "python"), ("Scripts", "python.exe")):
        candidate = venv.joinpath(*rel)
        if candidate.is_file():
            return candidate
    return None


def _provision_python_env(cwd, timeout):
    """Ensure the project's own virtualenv exists and holds its declared dependencies.

    Returns the interpreter path to run on, or None to leave the command untouched. Every
    failure - no venv module, no network, an unresolvable manifest - returns None so the run
    degrades to exactly the previous behaviour; a broken environment must never be turned into
    a wrong VERDICT, and a tool must not fabricate a green. Idempotent: an existing venv whose
    manifest is unchanged is reused without a second install.
    """
    venv = Path(cwd) / ".venv"
    py = _venv_python(venv)
    fingerprint = _manifest_fingerprint(cwd)
    stamp = venv / ".swarm-provisioned"
    if py is not None and stamp.is_file():
        try:
            if stamp.read_text(encoding="utf-8").strip() == fingerprint:
                return str(py)
        except OSError:
            pass
    if py is None:
        try:
            subprocess.run([sys.executable, "-m", "venv", str(venv)],
                           capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError):
            return None
        py = _venv_python(venv)
        if py is None:
            return None
    requirements = Path(cwd) / "requirements.txt"
    try:
        if requirements.is_file():
            install = subprocess.run([str(py), "-m", "pip", "install", "-r", str(requirements)],
                                     capture_output=True, text=True, timeout=timeout)
        elif any((Path(cwd) / m).is_file() for m in ("pyproject.toml", "setup.py", "setup.cfg")):
            install = subprocess.run([str(py), "-m", "pip", "install", "."],
                                     cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
        else:
            install = None
        if install is not None and install.returncode != 0:
            return None
    except (OSError, subprocess.SubprocessError):
        return None
    try:
        stamp.write_text(fingerprint, encoding="utf-8")
    except OSError:
        pass
    return str(py)


def _normalize_python_cmd(cmd, interpreter):
    """Point a pytest invocation at the project interpreter; leave every other command alone.

    Only `python[3] -m pytest ...` and a bare `pytest ...` are rewritten: a `python -c` probe or
    any other runner keeps its argv so the tool never changes what a caller actually asked to run.
    """
    try:
        toks = shlex.split(cmd)
    except ValueError:
        return cmd
    if not toks:
        return cmd
    head = os.path.basename(toks[0]).lower()
    if head in _PY_LAUNCHERS:
        if len(toks) >= 3 and toks[1] == "-m" and toks[2] == "pytest":
            toks[0] = interpreter
            return " ".join(shlex.quote(token) for token in toks)
        return cmd
    if head == "pytest":
        return " ".join([shlex.quote(interpreter), "-m", "pytest"]
                        + [shlex.quote(token) for token in toks[1:]])
    return cmd


def resolve_python_interpreter(cwd, cmd, timeout):
    """The command to actually run: a Python project's tests run on the project interpreter.

    Gated by markers and a kill-switch (`SWARM_PY_PROVISION=0`) so hermetic suites that only
    build command STRINGS, never execute them, are unaffected. Fail-soft in every direction.
    `cwd` is absolutized so the resolved interpreter is an absolute path (a relative one breaks
    once `run` chdirs)."""
    if os.environ.get("SWARM_PY_PROVISION", "1") == "0":
        return cmd
    cwd = _abs(cwd)
    if not _is_python_project(cwd):
        return cmd
    interpreter = _provision_python_env(cwd, max(60, timeout))
    if not interpreter:
        return cmd
    return _normalize_python_cmd(cmd, interpreter)


def main():
    ap = argparse.ArgumentParser(description="Run one test command and emit structured JSON.")
    ap.add_argument("--cwd", required=True, help="Project root where the command runs")
    ap.add_argument("--cmd", required=True, help="Test command as argv, e.g. './mvnw -Dtest=Foo test' (must print its test summary)")
    ap.add_argument("--timeout", type=int, default=300, help="Seconds before abort")
    args = ap.parse_args()
    args.cwd = _abs(args.cwd)   # absolutize once: interpreter, ./mvnw, parse, surefire all agree

    blocked = shell_guard(args.cmd)
    if blocked:
        print(json.dumps({"verdict_version": VERDICT_VERSION,
                         "status": "not_run", "reason": blocked}, indent=2))
        return 1

    started = time.time()
    cmd = resolve_python_interpreter(args.cwd, args.cmd, args.timeout)
    exit_code, output = run(cmd, args.cwd, args.timeout)
    if exit_code is None:
        result = {"verdict_version": VERDICT_VERSION, "status": "not_run", "reason": output}
        print(json.dumps(result, indent=2))
        return 1

    (compile_hit, missing, missing_packages, failures, counts, demands, problems,
     beans, mocks, pkg_demands, blamed_files) = parse(output, args.cwd)
    status = classify(exit_code, compile_hit, missing, failures, counts, output)
    xml_evidence = None
    if status == "not_run" and exit_code == 0:
        xml_evidence = surefire_reports(args.cwd, started)
    if xml_evidence:
        counts, failures, xml_classes, xml_mocks = xml_evidence
        mocks = mocks or xml_mocks
        classes = dict(parse_classes(output))
        classes.update(xml_classes)
        status = "assertion_failure" if (counts.get("failures") or counts.get("errors")
                                         or failures) else "passed"
    else:
        classes = parse_classes(output)
    result = {
        "verdict_version": VERDICT_VERSION,
        "status": status,
        "exit_code": exit_code,
        "missing_symbols": missing,
        "missing_packages": missing_packages,
        "failures": failures,
        "counts": counts,
        "classes": classes,
        "blamed_files": blamed_files,
    }
    if pkg_demands:
        result["package_symbol_demands"] = pkg_demands
    match = unit_match(cmd, classes)
    if match:
        result["unit_match"] = match
    frames = stack_frame_files(output.splitlines())
    if frames:
        result["stack_files"] = frames
    if xml_evidence:
        result["evidence"] = "surefire-xml"
    if demands:
        result["member_demands"] = demands
    if problems:
        result["problem_kinds"] = problems
    if beans:
        result["bean_demands"] = beans
    if mocks:
        result["mock_impossible"] = mocks
    if status != "passed":
        result["excerpt"] = excerpt(output)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
