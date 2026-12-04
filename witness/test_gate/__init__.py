"""
Green-phase test gate: re-runs the tester's recorded test command.

The tester (stage 1) executes the scoped test through the shared
``run-test-tool.py`` and persists its JSON (plus the exact command) to
``blackboard/red-phase/<id>.json``. After the code-weaver applies the coder's
body, the orchestrator re-runs that same command: a deterministic gate, no LLM
in the loop. A non-passing status becomes retry feedback for the coder inside
``execute_with_tdd``; after MAX_TDD_RETRIES the task moves to the error folder.

"""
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
from . import _vocab  # noqa: F401
from ._java import (
    _strip_non_code,
    java_lang_names,
    repair_test_imports,
)
from ._verdict import (
    _blame_lines,
    _count,
    _failure_detail,
    _runner_module,
    _tester_id,
    canonicalize_tree,
    ensure_wrapper_executables,
    fingerprint_files,
    parse_verdict_text,
    red_phase_record,
    source_files,
    verdict_is_typed,
)
from ._index import (
    _fingerprint,
    _read_memo,
    _synthesized_command,
    command_from_test_path,
    external_type_index,
    last_adjudicated,
)
from ._gate import (
    _atomic_write,
    _compile_probe_command,
    _fork_boot_corruption,
    _ident_tail,
    _pruned_files,
    _run_suite_once,
    _shared_verdict,
    _suite_command,
    _tool_result,
    _tree_fingerprint,
    _tree_wide_failure,
    _wave_is_current,
    _write_memo,
    _write_wave,
    heal_interrupted_build,
    read_memo,
    verdict_tree_stale,
    wave_gate_verdict,
)
from ._green import (
    green_test_result,
)
JAVA_LANG_NAMES = _vocab.JAVA_LANG_NAMES
JDK_TYPES = _vocab.JDK_TYPES
_JLANG_PROBE = _vocab._JLANG_PROBE
_REPAIR_STATE = _vocab._REPAIR_STATE
_JAVA_NON_CODE = _vocab._JAVA_NON_CODE
SOURCE_EXT = _vocab.SOURCE_EXT
FILE_REFERENCE_RE = _vocab.FILE_REFERENCE_RE
SOURCE_SUFFIXES = _vocab.SOURCE_SUFFIXES
FINGERPRINT_SUFFIXES = _vocab.FINGERPRINT_SUFFIXES
_RUNNER_MODULE = _vocab._RUNNER_MODULE
_SKIP_DIRS = _vocab._SKIP_DIRS
_EXT_INDEX_CACHE = _vocab._EXT_INDEX_CACHE
_FP_CACHE = _vocab._FP_CACHE
WAVE_GRAMMAR = _vocab.WAVE_GRAMMAR
_CORRUPT_FORK_MARKS = _vocab._CORRUPT_FORK_MARKS
_BUILD_OUTPUT_DIRS = _vocab._BUILD_OUTPUT_DIRS


import sys as _sys
_SELF = _sys.modules[__name__]
for _m in (['_java', '_verdict', '_index', '_gate', '_green']):
    _mod = getattr(_SELF, _m, None) or _sys.modules[f"__name__.{_m}"]
    for _nm, _sib in getattr(_mod, "_SIB", {}).items():
        if _nm not in _mod.__dict__:
            setattr(_mod, _nm, getattr(_SELF, _nm))

