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

# Compile/test error locations across toolchains: javac "Foo.java:[12,3]", tsc "foo.ts(12,5)",
# Phrases that mark a CASCADING error (a symbol missing because a FOREIGN file is broken),
# not a structural defect of the blamed file itself.
SOURCE_SUFFIXES = {".java", ".kt", ".kts", ".scala", ".groovy", ".ts", ".tsx", ".js", ".jsx",
                   ".mjs", ".cjs", ".go", ".py", ".rs", ".rb", ".php", ".c", ".h", ".cc",
                   ".cpp", ".hpp", ".cs", ".m", ".swift", ".vue", ".svelte", *stacks.SOURCE_SUFFIXES}

# Compile/test error locations across toolchains: javac "Foo.java:[12,3]", tsc "foo.ts(12,5)",
# go "main.go:12:5", pytest "test_foo.py:12:5", kotlinc "Foo.kt: (12, 3)". One generic pattern
# so the engine's blame/defer logic is not Maven-only: any source file + line (+col).
SOURCE_EXT = "(?:" + "|".join(sorted((s[1:] for s in SOURCE_SUFFIXES),
                                     key=lambda s: (-len(s), s))) + ")"

FILE_REFERENCE_RE = re.compile(rf"([^\s:()\[\]]+\.{SOURCE_EXT})[\s\[\(:]+(\d+)\s*[,:]?\s*(\d+)?")

# Verdict identity must cover EVERY file a build reads, not only compilable sources:
# a re-woven config/.sql file moves no source byte, so a memo
# fingerprinted on sources alone replays the PREVIOUS red for the fixed config file
# forever.
FINGERPRINT_SUFFIXES = SOURCE_SUFFIXES | {".yml", ".yaml", ".properties", ".xml", ".sql",
                                          ".ini", ".toml", ".cfg", ".conf", ".env"}

_RUNNER_MODULE = None

_SKIP_DIRS = {".git", *stacks.SKIP_DIRS}

_FP_CACHE = {}      # str(root) -> (stat-signature, content-fingerprint)

# The wave verdict cache's grammar version. It must move WITH the run-test-tool
# normalization: a wave stored under the old parser carries verdicts WITHOUT the
# member_demands the new attribution requires, and `_shared_verdict` replays them to
# every unit of the tree - all evidence present, zero charges, mutual deferral forever.
# v10: variable demands + OUTER.Inner owners joined the evidence (see memo_version v11).
WAVE_GRAMMAR = "v10"

_CORRUPT_FORK_MARKS = stacks.CORRUPT_OUTPUT_MARKS

# Regenerable build-output directories a killed build can leave half-written. The names
# come from the ecosystem adapters and only ever drive DELETE-AND-REBUILD of derived output.
_BUILD_OUTPUT_DIRS = stacks.BUILD_OUTPUT_DIRS

