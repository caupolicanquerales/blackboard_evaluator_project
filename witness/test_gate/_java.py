"""test_gate._java: java_lang_names, _strip_non_code, repair_test_imports"""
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
    JAVA_LANG_NAMES,
    JDK_TYPES,
    _JAVA_NON_CODE,
    _JLANG_PROBE,
    _REPAIR_STATE,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_tree_fingerprint': '_gate',
}


def java_lang_names():
    """JAVA_LANG_NAMES plus every top-level java.lang type of the installed JDK."""
    cache = settings.GATE_CACHE_DIR / "javalang-types.txt"
    names = set(JAVA_LANG_NAMES)
    try:
        names |= {n for n in cache.read_text(encoding="utf-8").split() if n}
        return names
    except OSError:
        pass
    import subprocess
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as td:
            src = pathlib.Path(td) / "JLangTypes.java"
            src.write_text(_JLANG_PROBE, encoding="utf-8")
            out = subprocess.run(["java", str(src)], capture_output=True, text=True, timeout=60)
        derived = {n for n in out.stdout.split() if n and n[0].isupper() and not n.islower()}
        if out.returncode == 0 and len(derived) >= 40:
            settings.GATE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache.write_text("\n".join(sorted(derived)), encoding="utf-8")
            names |= derived
    except (OSError, subprocess.SubprocessError):
        pass
    return names

def _strip_non_code(text):
    """Comment/string-blind view of a Java source. The used-name scanners MUST read
    only this view: scanning raw text let a word inside a prose comment
    ('// A lone late sample...') resolve to a unique classpath class
    (checkerframework `...units.qual.A`) and the engine INSERTED A REAL IMPORT
    into a main-tree file between gates, breaking the whole module compile
    (observed live, run6 12:10:00).
    """
    return _JAVA_NON_CODE.sub(" ", text)

def repair_test_imports(project_root):
    """Deterministically fix missing or malformed same-project imports in Java sources.

    Testers sometimes reference a production type that lives in another package
    without importing it; javac then reports the unit's own class as missing and
    no coder run can fix it. Nested types are worse: a `record` nested inside a
    top-level type's file is importable ONLY through its enclosing class, so
    `import p.RawSampleDto;` never resolves and a bare same-package use does not
    compile either. Coders repeat the same mistakes in MAIN sources, and a wrong
    import there classifies as a cascade the retry loop defers forever. Adding or
    re-routing an import never changes behavior: it only resolves a name the file
    already uses. Returns the number of files repaired.

    The pass is a pure function of the tree BYTES, so it is gated on the content
    fingerprint: an unchanged tree since the previous pass provably yields no
    changes - the whole-tree scan is skipped, per every unit's gate call.
    """
    root = pathlib.Path(project_root)
    fp = _tree_fingerprint(root)
    if _REPAIR_STATE.get(str(root)) == fp:
        return 0
    main_root = root / "src" / "main" / "java"
    test_root = root / "src" / "test" / "java"
    if not main_root.is_dir() or not test_root.is_dir():
        return 0
    jlang = java_lang_names()   # derived java.lang superset (post-guard: cold passes only)

    top_main = {}     # package -> names declared AS the file's own top-level type
    nested_main = {}  # (package, name) -> enclosing file stems holding the nested type
    for f in main_root.rglob("*.java"):
        text = f.read_text(encoding="utf-8", errors="ignore")
        pkg = re.search(stacks.PACKAGE_REGEX, text)
        if not pkg:
            continue
        declared = re.findall(r"\b(?:class|interface|enum|record)\s+([A-Z]\w*)", text)
        top_main.setdefault(pkg.group(1), set()).add(f.stem)
        for name in declared:
            if name != f.stem:
                nested_main.setdefault((pkg.group(1), name), set()).add(f.stem)
    # Queued producers that have not been woven yet are still the SCHEDULED home of a
    # type: repair must be able to route imports there, not only at files on disk.
    try:
        import task_queue
        for task in task_queue.load_index().values():
            if not isinstance(task, dict) or task.get("stage") != settings.TDD_STAGE:
                continue
            path = str(task.get("path", "")).replace("\\", "/")
            m = re.match(r"src/main/[^/]+/(.+)/([^/]+)\.java$", path)
            if m:
                top_main.setdefault(m.group(1).replace("/", "."), set()).add(m.group(2))
    except Exception:  # noqa: BLE001 - scheduled overlay is best effort
        pass

    external_index = PKG.external_type_index(root)

    # Rerouting needs the name to have a UNIQUE home inside the project's own package
    # namespace. `own_packages` membership is NOT required - a fabricated import package
    # (the tester inventing `p.ingestion.domain` for a type scheduled in `p.intake.domain`)
    # is precisely the case that is not declared anywhere; the >=3-segment shared prefix
    # against the unique home is what separates it from third-party imports.
    def _common_prefix_len(a: str, b: str) -> int:
        shared = 0
        for left, right in zip(a.split("."), b.split(".")):
            if left != right:
                break
            shared += 1
        return shared

    def _reroute(match):
        pkg, name = match.group(1), match.group(2)
        if name in top_main.get(pkg, set()):
            return match.group(0)
        outers = nested_main.get((pkg, name), set())
        if len(outers) == 1:
            return f"import {pkg}.{next(iter(outers))}.{name};"
        if outers:
            return match.group(0)  # ambiguous enclosing type: leave it to the agents
        homes = {p for p, names in top_main.items() if name in names}
        if len(homes) == 1:
            home = next(iter(homes))
            if home != pkg and _common_prefix_len(pkg, home) >= 3:
                return f"import {home}.{name};"
        return match.group(0)

    repaired = 0
    for tree_root in (test_root, main_root):
        for tf in tree_root.rglob("*.java"):
            src = tf.read_text(encoding="utf-8", errors="ignore")
            pkg_match = re.search(stacks.PACKAGE_REGEX, src)
            if not pkg_match:
                continue
            own_pkg = pkg_match.group(1)
            original = src
            src, _n = re.subn(r"^import ([\w.]+)\.([A-Z]\w*);$", _reroute, src, flags=re.M)
            rewrote = src != original
            code = _strip_non_code(src)   # name scanners read code ONLY (see _strip_non_code)
            own_declared = set(re.findall(r"\b(?:class|interface|enum|record)\s+([A-Z]\w*)", code))
            imported_simple = set(re.findall(r"import (?:static )?[\w.]*?\.([A-Z]\w*);", code))
            additions = []
            for cls in sorted(set(re.findall(r"\b([A-Z]\w*)\b", code))):
                if cls in jlang or cls in imported_simple or cls in own_declared:
                    continue
                if cls in top_main.get(own_pkg, set()):
                    continue  # same-package top-level: already in scope
                candidates = {f"import {pkg}.{cls};" for pkg, names in top_main.items() if cls in names}
                candidates |= {f"import {pkg}.{outer}.{cls};"
                               for (pkg, name), outers in nested_main.items() if name == cls
                               for outer in outers}
                if len(candidates) != 1:
                    continue  # absent (real gap) or ambiguous (two owners): leave it to the agents
                stmt = next(iter(candidates))
                if stmt in src:
                    continue
                if any(re.search(rf"\b{outer}\.{cls}\b", code)
                       for outer in {o for (p, n), os_ in nested_main.items() if n == cls for o in os_}):
                    continue  # already referenced through its outer type: no import needed
                additions.append(stmt)
            for cls, jdk_pkg in JDK_TYPES.items():
                if cls in jlang or cls in imported_simple or cls in own_declared:
                    continue
                if any(name == cls for (_p, name) in nested_main) or \
                   any(cls in names for names in top_main.values()):
                    continue
                if re.search(r"\b" + cls + r"\b", code):
                    additions.append(f"import {jdk_pkg}.{cls};")
            # Unambiguous dependency-provided types used bare (tester/coder forgot the
            # import): add the FQCN the classpath actually offers. Ambiguous simple
            # names stay with the agents - a guessed package compiles against the
            # wrong library, which is worse than the compile error the loop reacts to.
            for cls in sorted(set(re.findall(r"\b([A-Z]\w*)\b", code))):
                if cls in jlang or cls in imported_simple or cls in own_declared:
                    continue
                if any(name == cls for (_p, name) in nested_main) or \
                   any(cls in names for names in top_main.values()):
                    continue
                fqs = external_index.get(cls) or ()
                if len(fqs) == 1 and re.search(r"(?<![\w.])" + cls + r"\b", code) \
                        and f"import {fqs[0]};" not in src:
                    additions.append(f"import {fqs[0]};")
            if rewrote:
                tf.write_text(src, encoding="utf-8")
            if additions:
                src = src.replace(pkg_match.group(0) + "\n",
                                  pkg_match.group(0) + "\n" + "\n".join(additions) + "\n", 1)
                tf.write_text(src, encoding="utf-8")
            if rewrote or additions:
                repaired += 1
    _REPAIR_STATE[str(root)] = _tree_fingerprint(root)
    return repaired

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
