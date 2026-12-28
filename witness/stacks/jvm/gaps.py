"""Java import-gap scan: types the tests reference that nothing is scheduled to produce."""
import re

from .imports import java_lang_names
from .lang import PACKAGE_REGEX

TYPE_POSITIONS = (
    r"new\s+([A-Z]\w*)\s*[(<]",
    r"\b([A-Z]\w*)\s+[a-z_$]\w*\s*[=,)]",
    # declaration positions the plain patterns miss: a method return type
    # (`public ValidationStatus validate(`) or a field (`ValidationStatus status;`).
    # JDK/imports in these positions are subtracted below or by the blocklists.
    r"\b([A-Z]\w*)\s+[a-z_$][\w$]*\s*[(;]",
    r"([A-Z]\w*)\.class",
    r"instanceof\s+([A-Z]\w*)",
    r"catch\s*\(\s*([A-Z]\w*)",
    r"throws\s+([A-Z]\w*)",
    r"isInstanceOf\(\s*([A-Z]\w*)",
    r"forClass\(\s*([A-Z]\w*)\.class",
)

# `java.util.function.BiFunction.class` is a JDK type used fully qualified: no import
# statement exists to filter it, and no domain task may ever own it.
JDK_QUALIFIED_RE = re.compile(r"\b(?:java|javax|jakarta)\.[\w.]*\.([A-Z]\w*)\b")

STRING_LITERAL_RE = re.compile(r'"(?:[^"\\]|\\.)*"')
LINE_COMMENT_RE = re.compile(r"//[^\n]*")
BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)

_BLOCKLIST = {"Test", "BeforeEach", "AfterEach", "BeforeAll", "AfterAll", "Nested",
              "DisplayName", "TempDir", "Timeout", "RepeatedTest", "EnumSource",
              "CsvSource", "MethodSource", "ValueSource", "Mock",
              "UUID", "List", "Map", "Set", "Optional", "LocalDate",
              "LocalDateTime", "ZoneId", "LocalTime", "Instant", "Duration", "BigDecimal",
              "BigInteger", "ChronoUnit", "Collectors", "Stream",
              "IllegalArgumentException", "IllegalStateException",
              "NullPointerException", "UnsupportedOperationException", "NumberFormatException",
              "ClassCastException", "ArithmeticException", "IndexOutOfBoundsException",
              "ConcurrentModificationException", "TimeoutException"}


def declared_in_file(text):
    return set(re.findall(r"\b(?:class|interface|enum|record)\s+([A-Z]\w*)", text))


def _imported_classes(test_file):
    """(class_name, package) pairs imported from the test file's own root package."""
    text = test_file.read_text(encoding="utf-8", errors="ignore")
    pkg = re.search(PACKAGE_REGEX, text)
    if not pkg:
        return
    root = ".".join(pkg.group(1).split(".")[:4])
    for line in text.splitlines():
        m = re.match(r"import (?:static )?([\w.]+);", line)
        if not m or not m.group(1).startswith(root + "."):
            continue
        segs = m.group(1).split(".")
        if segs[-1][:1].isupper():
            yield segs[-1], ".".join(segs[:-1])
        elif len(segs) >= 2 and segs[-2][:1].isupper():
            yield segs[-2], ".".join(segs[:-2])


def _code_only(text):
    """Drop literals and comments: SQL inside a string is not a reference to a Java type."""
    return LINE_COMMENT_RE.sub("", BLOCK_COMMENT_RE.sub("", STRING_LITERAL_RE.sub('""', text)))


def _used_without_import(text, imported_or_same, declared, external=None):
    """Uppercase names appearing in type position that the file neither imports nor declares."""
    import tasks
    found = set()
    code = _code_only(text)
    for pattern in TYPE_POSITIONS:
        found |= set(re.findall(pattern, code))
    found -= set(JDK_QUALIFIED_RE.findall(code))
    # ANY dotted chain qualifies its segments: fully-qualified and outer-qualified uses
    # are not bare references needing an import.
    qualified = {m.group(1) for m in re.finditer(r"(?<=[a-z0-9_$])\.([A-Z]\w*)", code)}
    qualified |= {m.group(1) for m in re.finditer(r"\b([A-Z]\w*)\.[a-z_]", code)}
    qualified |= {m.group(2) for m in re.finditer(r"\b([A-Z]\w*)\.([A-Z]\w*)\b", code)}
    # Auto-imported language types are never imported by name and need no producer task.
    blocklist = _BLOCKLIST | java_lang_names()
    return {name for name in (found - imported_or_same - declared - blocklist - qualified
                              - (external or set()))
            if tasks.is_type_shape(name)}


def _is_nested_type(package, cls, outer):
    """True when `cls` is imported as Outer.Inner, i.e. its package ends in an owned type.

    A nested enum is part of the unit that owns its outer class, not a file of its own:
    emitting it as a producer task would create `Outer/Inner.java` and duplicate ownership.
    """
    parts = [part for part in package.split(".") if part]
    return len(parts) >= 2 and parts[-1] in outer and parts[-1] != cls


def java_gaps(service_root, slug, index):
    """Types this domain's Java tests reference (imports or type positions) with no producer.

    Coverage is per (class, package): Java imports are fully qualified, so a producer
    in one package never satisfies an import from another. Keying by simple name let
    the first package win and livelocked every test importing the same name elsewhere.
    """
    import settings
    import tasks
    import test_gate
    test_root = service_root / "src" / "test" / "java"
    main_root = service_root / "src" / "main" / "java"
    if not test_root.is_dir():
        return []
    produced_pairs = set()
    outer_names = set()
    for task in index.values():
        if task.get("project") == slug and isinstance(task.get("stage"), int) \
                and task["stage"] == settings.TDD_STAGE:
            name = tasks.exported_product(task)
            if not name:
                continue
            path = str(task.get("path", "")).replace("\\", "/")
            match = re.search(r"src/main/[^/]+/(.+)/[^/]+$", path)
            produced_pairs.add((name, match.group(1).replace("/", ".") if match else ""))
            outer_names.add(name)
    main_stems = set()
    if main_root.is_dir():
        for f in test_gate.source_files(main_root):
            pkg = str(f.parent.relative_to(main_root)).replace("/", ".")
            produced_pairs.add((f.stem, pkg))
            main_stems.add(f.stem)
            # Nested types (record Row declared inside Box.java) ARE
            # declared here: a stem-only scan made every nested collaborator look like
            # an unscheduled hole and aborted healthy drains.
            for name in declared_in_file(f.read_text(encoding="utf-8", errors="ignore")):
                if name != f.stem:
                    produced_pairs.add((name, pkg))
    produced = {name for name, _ in produced_pairs}
    outer = outer_names | main_stems
    external = set(test_gate.external_type_index(service_root)) - produced
    missing = {}
    seen_declared = {}

    def declared_in_tree(f, tree_root):
        cached = seen_declared.get(tree_root)
        if cached is None:
            cached = {d: declared_in_file(d.read_text(encoding="utf-8", errors="ignore"))
                      for d in test_gate.source_files(tree_root)}
            seen_declared[tree_root] = cached
        return cached.get(f, set()) | {
            n for other, names in cached.items()
            if other != f and other.parent == f.parent for n in names}

    for tree_root in (test_root, main_root):
        for f in test_gate.source_files(tree_root):
            text = f.read_text(encoding="utf-8", errors="ignore")
            pkg_match = re.search(PACKAGE_REGEX, text)
            own_pkg = pkg_match.group(1) if pkg_match else ""
            imported_simple = set(re.findall(r"import (?:static )?[\w.]*?\.([A-Z]\w*);", text))
            declared = declared_in_tree(f, tree_root)
            for cls, pkg in _imported_classes(f):
                if (cls, pkg) in produced_pairs or (cls, pkg) in missing or _is_nested_type(pkg, cls, outer):
                    continue
                if cls in external:  # dependency-provided type: a missing import, not a hole
                    continue
                missing[(cls, pkg)] = {"class": cls, "package": pkg, "test": f.name}
            for cls in _used_without_import(text, imported_simple | produced, declared, external):
                key = (cls, own_pkg)
                if key not in missing and not _is_nested_type(own_pkg, cls, outer):
                    missing[key] = {"class": cls, "package": own_pkg, "test": f.name}
    return list(missing.values())
