"""conftest - the one world the engine gauntlet shares, plus the pytest surface.

Real pytest: this file is collected normally (tmp_path and monkeypatch come from
pytest itself). Without pytest installed, gauntlet/mini_pytest.py registers
_pytest_compat as `pytest` before importing the suites and resolves the same
fixture names. Either way the suites are plain pytest modules.

`engine_world` is SESSION-scoped: one hermetic board per suite process (the
law tree patches settings once; a second boot would double-patch import state).
The `_section_guard` autouse fixture is what makes a recorded failed `check()`
FAIL the test: the sections report through the recorder (rule-named PASS
lines), and the guard converts any failure inside a test's
span into an assertion on that test - so pytest's exit code and its per-test
report stay truthful without rewriting hundreds of checks into bare asserts.
"""
import os
import sys
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

try:                                   # real pytest wins; the shim is the fallback
    import pytest                      # noqa: F401
except ImportError:
    import _pytest_compat
    sys.modules["pytest"] = _pytest_compat
    import pytest                      # noqa: F401

import gauntlet_lib                    # noqa: E402

# Boot EARLY, at conftest import: pytest imports conftest before collecting test
# modules, so module-level constants in the suites (SEC_FILE, AIS paths, ...) read
# the redirected settings, never the live repo. The fixture hands the same world
# to every test (session scope - law modules cache module state once).
_WORLD = gauntlet_lib.boot()
# the existing pins exercise the text detectors; test_pt_text_policy pins the default
os.environ.setdefault("SWARM_TEXT_LAWS", "enforce")


@pytest.fixture(scope="session")
def engine_world():
    yield _WORLD


@pytest.fixture
def law(engine_world):
    """The law tree modules the sections import (one attribute bag, no re-imports)."""
    return engine_world


@pytest.fixture(autouse=True, scope="module")
def _module_isolation():
    """Module-scoped snapshot/restore of the engine/law module attributes the deep
    suites monkeypatch (workspace.project_root_for / get_project_root, test_gate._tool_result
    / external_type_index, ddd.write_phase2_digest). FUNCTION scope broke the suite (the
    chained sections rely on a patch surviving to the next section in the SAME
    module); MODULE scope preserves those intra-module chains while guaranteeing a module
    that leaks a patch cannot poison a LATER module - which is what makes the run stable
    under --shuffle and pytest -n auto. It restores the session-boot values, never wipes
    board files (sections seed their own)."""
    import ddd
    import test_gate
    import workspace
    saved = [(workspace, "project_root_for", workspace.project_root_for),
             (workspace, "get_project_root", workspace.get_project_root),
             (test_gate, "_tool_result", test_gate._tool_result),
             (test_gate, "external_type_index", test_gate.external_type_index),
             (ddd, "write_phase2_digest", ddd.write_phase2_digest)]
    # also start each module from a CLEAN mutable board: sections self-seed within the
    # module (chain preserved - the reset runs once at module boundary, not per test), but
    # a prior module's queue/complete/error/snapshot records must not bleed in (that was
    # the T_assembly / U_double_defect cross-module file coupling).
    import settings as _s
    _settings_keys = ("ROOT", "BLACKBOARD", "QUEUE_DIR", "COMPLETE_DIR", "ERROR_DIR",
                      "CODER_CHANGES_DIR", "WEAVE_RESULTS_DIR", "EVALUATE_RESULTS_DIR",
                      "DOMAIN_DIR", "CONTEXT_MAP_DIR", "RED_PHASE_DIR", "ATTEMPTS_DIR",
                      "GATE_CACHE_DIR", "SEED_DIR", "PROJECTS_DIR", "TMP_BASE")
    _saved_settings = {k: getattr(_s, k) for k in _settings_keys}
    for sub in ("queue", "complete", "error", "snapshots", "drafts", "review",
                "review-drafts", "parked", "attempts", "swarm-attempts", "gate-cache",
                "ledger", "red-phase", "coder-changes", "weave-results", "ast-context",
                "lifecycle", "reopen", "green-verdicts"):
        d = _s.BLACKBOARD / sub
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
    try:
        yield
    finally:
        for obj, name, val in saved:
            setattr(obj, name, val)
        for k, v in _saved_settings.items():
            setattr(_s, k, v)
        for sub in ("queue", "complete", "error", "snapshots", "drafts", "review",
                    "review-drafts", "parked", "attempts", "swarm-attempts", "gate-cache",
                    "ledger", "red-phase", "coder-changes", "weave-results", "ast-context",
                "lifecycle", "reopen", "green-verdicts"):
            d = _s.BLACKBOARD / sub
            shutil.rmtree(d, ignore_errors=True)


@pytest.fixture(autouse=True)
def _section_guard(engine_world, request):
    start = len(engine_world.CHECKS)
    yield
    bad = engine_world.failures(start)
    assert not bad, "failed checks: " + ", ".join(bad)
