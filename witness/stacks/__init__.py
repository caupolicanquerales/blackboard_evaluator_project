"""ONE stack-toolchain registry for the whole engine.

Every module or sub-package in this folder that exports `ECOSYSTEMS` is an adapter
(see `base.Ecosystem`); the registry discovers them, so supporting a new ecosystem means
adding one file here plus its tech-stack skill. No engine module may read a build marker,
wrapper name, verify command, scoped-test shape or source layout of its own.

Two axes, deliberately separate:
  * ECOSYSTEM (here): toolchain facts keyed by build markers - how to build,
    test and typecheck a tree.
  * STRUCTURAL CONTRACT (`stack-profile.json` `assembly` block): entry uniqueness,
    schema wiring, composition rules per scaffoldable framework stack.
"""
import importlib
import pathlib
import pkgutil

from .base import Ecosystem


def _discover():
    found = []
    for info in pkgutil.iter_modules(__path__):
        if info.name != "base":
            module = importlib.import_module(f"{__name__}.{info.name}")
            found += getattr(module, "ECOSYSTEMS", ())
    return tuple(sorted(found, key=lambda e: e.order))


ROWS = _discover()
BY_KEY = {eco.key: eco for eco in ROWS}


def _union(attr):
    return tuple(dict.fromkeys(v for eco in ROWS for v in getattr(eco, attr)))


BUILD_MARKERS = _union("markers")
WRAPPER_FILES = _union("wrappers")
SOURCE_SUFFIXES = _union("source_suffixes")
SOURCE_DIRS = _union("source_dirs")
BUILD_OUTPUT_DIRS = _union("build_output_dirs")
SKIP_DIRS = _union("skip_dirs")
CORRUPT_OUTPUT_GLOBS = _union("corrupt_output_globs")
CORRUPT_OUTPUT_MARKS = _union("corrupt_output_marks")
CORRUPT_JSON_SUFFIXES = _union("corrupt_json_suffixes")
MIGRATION_DIRS = _union("migration_dirs")
MIGRATION_GLOBS = _union("migration_globs")


def detect(root):
    """The adapter whose build marker is present (first wins = marker priority)."""
    return next((eco for eco in ROWS if eco.matches(root)), None)


def verification_command(root, mode):
    """Stack-appropriate compile/typecheck command (None for unknown stacks)."""
    eco = detect(root)
    return eco.verify(pathlib.Path(root), mode) if eco else None


def scoped_test_command(test_path, root):
    """The scoped single-test command for one test file (None when no shape fits).

    Ecosystems whose marker is present are consulted first; those that declare
    `scoped_without_marker` then match on the file suffix alone."""
    root = pathlib.Path(root)
    p = pathlib.Path(test_path)
    candidates = [e for e in ROWS if any((root / m).is_file() for m in e.markers)]
    candidates += [e for e in ROWS if e.scoped_without_marker]
    for eco in candidates:
        if p.suffix in eco.test_suffixes:
            command = eco.scoped_test(p.stem, str(test_path), root)
            if command:
                return command
    return None


def _from_command(method, command):
    tokens = str(command or "").split()
    if not tokens:
        return None
    for eco in ROWS:
        result = getattr(eco, method)(tokens, str(command))
        if result:
            return result
    return None


def suite_command(command):
    """The whole-suite form of a recorded scoped command (None when unrecognized)."""
    return _from_command("suite_command", command)


def compile_probe_command(command):
    """A compile-only form of a suite command (None when the toolchain has none)."""
    return _from_command("compile_probe", command)


def closure_adapter(root):
    """The adapter whose import-gap parser grounds on this tree (None: stay silent)."""
    root = pathlib.Path(root)
    return next((eco for eco in sorted(ROWS, key=lambda e: e.closure_order)
                 if eco.claims_closure(root)), None)


def declared_dependencies(manifest):
    """The structural declarations of one build file (None: no adapter can read it)."""
    manifest = pathlib.Path(manifest)
    eco = next((e for e in ROWS if manifest.name in e.markers), None)
    return eco.declared_dependencies(manifest) if eco else None


def smoke_probes():
    return tuple(eco.smoke for eco in ROWS if type(eco).smoke is not Ecosystem.smoke)


def canonicalize(root):
    return sum(eco.canonicalize(pathlib.Path(root)) for eco in ROWS)


def test_imports(text):
    return next((names for eco in ROWS if (names := eco.test_imports(text))), [])


def builtin_type_names():
    return set().union(*(eco.builtin_type_names() for eco in ROWS))


def strip_builtin_references(text):
    for eco in ROWS:
        text = eco.strip_builtin_references(text)
    return text


def declared_type_names(suffix, text):
    return set().union(*(eco.declared_type_names(text) for eco in ROWS
                         if suffix in eco.source_suffixes))


def external_types(root):
    merged = {}
    for eco in ROWS:
        merged.update(eco.external_types(root))
    return merged
