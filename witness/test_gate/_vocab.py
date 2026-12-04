"""test_gate._vocab: module-level constants, verbatim (regexes, path templates,
vocabulary tables). Constants have no sibling dependencies, so this is the leaf."""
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

JAVA_LANG_NAMES = {
    "String", "Integer", "Long", "Double", "Float", "Boolean", "Byte", "Short", "Character",
    "Object", "Class", "System", "Thread", "Runnable", "Iterable", "Exception", "RuntimeException",
    "Error", "Number", "Math", "Void", "StringBuilder", "StringBuffer", "Comparable", "Enum", "Record",
    "Throwable", "CharSequence", "Cloneable", "AutoCloseable", "StackTraceElement", "Package",
    "NoSuchMethodException",
    # Complete java.lang throwable inventory: reflection signature tests write
    # `throws NoSuchFieldException` / `catch (AssertionError` against these built-ins;
    # a manual trickle of additions kept handing the closure gate a new one each run.
    "AbstractMethodError", "ArithmeticException", "ArrayIndexOutOfBoundsException",
    "ArrayStoreException", "AssertionError", "BootstrapMethodError", "ClassCastException",
    "ClassNotFoundException", "CloneNotSupportedException", "DataFormatError",
    "DuplicateFormatFlagsException", "EnumConstantNotPresentException",
    "ExceptionInInitializerError", "IllegalAccessError", "IllegalAccessException",
    "IllegalArgumentException", "IllegalFormatException", "IllegalMonitorStateException",
    "IllegalStateException", "IllegalThreadStateException", "IncompatibleClassChangeError",
    "IndexOutOfBoundsException", "InstantiationException", "InterruptedException",
    "LayerNotFoundException", "NegativeArraySizeException", "NoClassDefFoundError",
    "NoSuchFieldError", "NoSuchFieldException", "NoSuchMethodError", "NullPointerException",
    "NumberFormatException", "ReflectiveOperationException", "SecurityException",
    "StackOverflowError", "TypeNotPresentException", "UndeclaredThrowableException",
    "UnknownError", "UnsupportedOperationException", "VerifyError",
}

JDK_TYPES = {
    "UUID": "java.util", "List": "java.util", "Map": "java.util", "Set": "java.util",
    "Optional": "java.util", "Arrays": "java.util", "Collections": "java.util",
    "LocalDate": "java.time", "LocalDateTime": "java.time", "ZoneId": "java.time",
    "Instant": "java.time", "ChronoUnit": "java.time", "Duration": "java.time",
    "BigDecimal": "java.math", "Collectors": "java.util.stream", "Stream": "java.util.stream",
}

# The static lists above are SEEDS, never the truth: hand-enumerating a language's
# vocabulary is the treadmill that killed a run on `Throwable` (a java.lang type no
# one had typed yet). The authoritative inventory is derived ONCE from the installed
# JDK's module filesystem (jrt:) and cached; every consumer of JAVA_LANG_NAMES gets
# the derived superset. No JDK or a failed probe falls back to the seed silently -
# worst case returns to the pre-probe behavior, never a false gap.
_JLANG_PROBE = '''
import java.net.URI;
import java.nio.file.FileSystem;
import java.nio.file.FileSystems;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.stream.Stream;

public class JLangTypes {
    public static void main(String[] args) throws Exception {
        FileSystem fs = FileSystems.getFileSystem(URI.create("jrt:/"));
        try (Stream<Path> s = Files.list(fs.getPath("/modules/java.base/java/lang"))) {
            s.map(p -> p.getFileName().toString())
             .filter(n -> n.endsWith(".class") && !n.contains("$"))
             .map(n -> n.substring(0, n.length() - 6))
             .sorted()
             .forEach(System.out::println);
        }
    }
}
'''

_REPAIR_STATE = {}   # str(root) -> tree fingerprint the last repair pass ran on

_JAVA_NON_CODE = re.compile(
    r'"""(?:[^\\]|\\.)*?"""'          # text blocks
    r'|"(?:[^"\\\n]|\\.)*"'           # string literals
    r"|'(?:[^'\\\n]|\\.)*'"           # char literals
    r'|//[^\n]*'                      # line comments
    r'|/\*.*?\*/', re.S)               # block comments

# Compile/test error locations across toolchains: javac "Foo.java:[12,3]", tsc "foo.ts(12,5)",
# go "main.go:12:5", pytest "test_foo.py:12:5", kotlinc "Foo.kt: (12, 3)". One generic pattern
# so the orchestrator's blame/defer logic is not Maven-only: any source file + line (+col).
SOURCE_EXT = (r"(?:java|kt|kts|scala|groovy|ts|tsx|js|jsx|mjs|cjs|go|py|rs|rb|php|c|h|cc|cpp|hpp|cs|m|swift|vue|svelte)")

FILE_REFERENCE_RE = re.compile(rf"([^\s:()\[\]]+\.{SOURCE_EXT})[\s\[\(:]+(\d+)\s*[,:]?\s*(\d+)?")

# Phrases that mark a CASCADING error (a symbol missing because a FOREIGN file is broken),
# not a structural defect of the blamed file itself.
SOURCE_SUFFIXES = {".java", ".kt", ".kts", ".scala", ".groovy", ".ts", ".tsx", ".js", ".jsx",
                   ".mjs", ".cjs", ".go", ".py", ".rs", ".rb", ".php", ".c", ".h", ".cc",
                   ".cpp", ".hpp", ".cs", ".m", ".swift", ".vue", ".svelte"}

# Verdict identity must cover EVERY file a build reads, not only compilable sources:
# a re-woven application.yml/.sql/.properties moves no java/py/ts byte, so a memo
# fingerprinted on sources alone replays the PREVIOUS red for the fixed config file
# forever (caught live 2026-11-12: T2-002's two-document yml re-weave was "verified"
# by a cached verdict in 0.2s and re-quarantined without ever running the suite).
FINGERPRINT_SUFFIXES = SOURCE_SUFFIXES | {".yml", ".yaml", ".properties", ".xml", ".sql",
                                          ".ini", ".toml", ".cfg", ".conf", ".env"}

_RUNNER_MODULE = None

_SKIP_DIRS = {".git", "target", "build", "dist", "node_modules", "__pycache__", ".venv", "venv"}

_EXT_INDEX_CACHE = {}   # (marker path, mtime_ns) -> parsed index, per process

_FP_CACHE = {}      # str(root) -> (stat-signature, content-fingerprint)

# The wave verdict cache's grammar version. It must move WITH the run-test-tool
# normalization: a wave stored under the old parser carries verdicts WITHOUT the
# member_demands the new attribution requires, and `_shared_verdict` replays them to
# every unit of the tree - all evidence present, zero charges, mutual deferral forever
# (2026-11-18 live: memo_version moved to 11 and the per-unit memos refreshed, but the
# v9 wave kept serving the pre-demand verdict and the drain stayed at processed 0).
# v10: variable demands + OUTER.Inner owners joined the evidence (see memo_version v11).
WAVE_GRAMMAR = "v10"

_CORRUPT_FORK_MARKS = ("Truncated class file", "Error while running fork",
                       "The forked VM terminated without properly saying goodbye")

# Regenerable build-output directories a killed build can leave half-written. The
# NAMES are toolchain facts; the table lives in ONE place and only ever drives
# DELETE-AND-REBUILD of derived output - a source directory can never appear here
# because healing refuses paths the fingerprint set would treat as tree facts.
_BUILD_OUTPUT_DIRS = ("target", "build", "out")   # maven, gradle, generic

