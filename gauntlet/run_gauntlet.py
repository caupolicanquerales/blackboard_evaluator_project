"""Gauntlet runner: the pre-flight every change must pass before a live drain.

Usage:
    python3 gauntlet/run_gauntlet.py            # CONTRACT LAYER (fast): tools,
                                                #   swarm mechanics, artifact schemas,
                                                #   profile registries, 3 E2E smokes
    python3 gauntlet/run_gauntlet.py --deep     # + every per-law gate-test (run this
                                                #   on ANY witness/ change)
    python3 gauntlet/run_gauntlet.py --weaver   # + the Java weaver JUnit (needs maven)
    python3 gauntlet/run_gauntlet.py --shuffle  # randomize pytest-module order

The suite layout (contract-only). The rule of thumb decides
membership: a test stays only if its absence lets a PYTHON bug corrupt queue/,
misroute a failed task, or let invalid code through a gate. Prompt wording and
mocked-agent-turns are NOT tested here - prompt quality belongs to the live
benchmark (gauntlet/bench_live.py: real backend, deterministic final-state grading).
The default layer judges BEHAVIOR and STRUCTURE only:
  * tools run and are judged on their output           (test_skill_scripts/)
  * watchers run against temp boards, no sessions      (test_swarm_watchers/)
  * machine config is policed as DATA registries       (test_agent_contracts/:
    headers, write grants, mirrors, SpecContract suite, artifact schemas -
    NO assertion reads prompt prose; rewriting any .md breaks ZERO tests)
  * the whole pipeline runs end to end three ways      (test_smoke_e2e/: happy
    path, informed-retry failure loop, bounded park/hard-stop + healing)
The --deep layer keeps the per-law suites (the ones that refuse a specific
board shape); they are engine behavior tests, so they survive prompt refactors too.

Rule of the repo: any fix to witness/ or .opencode/skills/ ships WITH a case
here. A bug that reaches a live run is a gauntlet gap, not an unlucky language shape.

Board integrity (a test pass must never alter the working plan facts): the live blackboard is hashed before and after
every suite - a suite that touches the working board FAILS the gauntlet even if
its own cases pass. Tests read gauntlet/fixtures/, never blackboard/. When a
supervised swarm is polling the same board, the digest delta belongs to that run:
the guard says so, with the process count it saw, and still fails whenever no
swarm is alive.
"""



import hashlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path




HERE = Path(__file__).resolve().parent

REPO = HERE.parent

SUITES = [HERE / "test_skill_scripts" / "suite.py", HERE / "test_swarm_watchers" / "suite.py"]

# One folder per suite, files split by section family; the folder is the unit for
# both loaders: pytest collects the directory recursively, mini_pytest loads every
# test_* module inside it (helpers are _-prefixed and never items).
PYTEST_MODULES = ["test_agent_contracts", "test_smoke_e2e"]

DEEP_MODULES = ["test_plan_gates", "test_tdd_attribution", "test_ledger_and_waves"]

# Discovery, not lists: a test module or suite folder under gauntlet/ that no list above names
# still runs (default layer) unless excluded BY NAME - a pin no runner loads is prose.
EXCLUDED = set()
_listed = set(PYTEST_MODULES) | set(DEEP_MODULES) | {s.parent.name for s in SUITES}
PYTEST_MODULES += sorted(
    p.stem if p.is_file() else p.name for p in HERE.glob("test_*")
    if (p.is_file() and p.suffix == ".py" or p.is_dir() and (p / "__init__.py").is_file())
    and (p.stem if p.is_file() else p.name) not in _listed | EXCLUDED)

def pytest_command(deep=False):
    mods = PYTEST_MODULES + (DEEP_MODULES if deep else [])
    if importlib.util.find_spec("pytest") is not None:
        return [sys.executable, "-m", "pytest", "-q"] + [str(HERE / m) for m in mods]
    return [sys.executable, str(HERE / "mini_pytest.py")] + mods

def board_digest():
    root = REPO / "blackboard"
    if not root.is_dir():
        return "no-board"
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            digest.update(str(path.relative_to(root)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def swarm_running():
    """Watcher processes of THIS repo that are polling right now.

    The board-integrity guard answers one question: did a SUITE touch the working board? When a
    supervised swarm is live it writes that same board on its own schedule - records claimed,
    sealed, completed - and a digest delta then describes the operator's run, not a test defect.
    The law stands for the case it was written for (no swarm running, board moved, so the suite
    that did it FAILS); the other case is announced instead of hidden, because passing silently
    would bury a real mutation as loudly as a false alarm buries the swarm."""
    try:
        seen = subprocess.run(["ps", "-eo", "args="], capture_output=True, text=True,
                              timeout=10).stdout.splitlines()
    except Exception:
        return 0
    return sum(1 for line in seen
               if "python3 watchers/" in line and "--watch" in line and "run_gauntlet" not in line)


def integrity_verdict(name, before, after):
    """(failure entry, printed note) for one board-digest comparison."""
    if before == after:
        return None, ""
    live = swarm_running()
    if live:
        return None, (f"   note: the live board moved ({before} -> {after}) while {live} "
                      "watcher process(es) are polling it - the running swarm owns that change")
    return f"{name} (MUTATED THE LIVE BOARD: {before} -> {after})", (
        "   !! the live blackboard changed during this pass - forbidden")

failures = []
# the suites pin the text detectors; test_pt_text_policy pins the non-blocking default
os.environ.setdefault("SWARM_TEXT_LAWS", "enforce")

for suite in SUITES:
    print(f"== {suite.name}")
    before = board_digest()
    result = subprocess.run([sys.executable, str(suite)], capture_output=True, text=True)
    after = board_digest()
    tail = [line for line in result.stdout.splitlines() if "SUITE" in line or "FAILED" in line]
    for line in tail:
        print("   " + line)
    if result.returncode != 0:
        failures.append(suite.name)
        print(result.stdout[-1500:])
        print(result.stderr[-600:])
    fail, note = integrity_verdict(suite.name, before, after)
    if fail:
        failures.append(fail)
    if note:
        print(note)

print("== pytest layer modules")

before = board_digest()

cmd = pytest_command(deep="--deep" in sys.argv)

if "--shuffle" in sys.argv:
    import os
    os.environ["GAUNTLET_SHUFFLE"] = "1"

result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(REPO))

after = board_digest()

tail = [line for line in result.stdout.splitlines()
        if "CHECKS:" in line or "TESTS:" in line or "failed" in line or "passed" in line]

for line in tail[-6:]:
    print("   " + line)

if result.returncode != 0:
    failures.append("pytest modules")
    print(result.stdout[-2000:])
    print(result.stderr[-600:])

fail, note = integrity_verdict("pytest modules", before, after)
if fail:
    failures.append(fail)
if note:
    print(note)

if "--weaver" in sys.argv:
    tool = HERE.parent / "ast_weaver_tools" / "ast_weaver_java"
    print("== ast_weaver_java (JUnit)")
    result = subprocess.run(["./mvnw", "-q", "test"], cwd=tool, capture_output=True, text=True)
    if result.returncode != 0:
        failures.append("ast_weaver_java")
        print(result.stdout[-2000:])

print()

print("GAUNTLET:", "ALL GREEN" if not failures else f"FAILED -> {', '.join(failures)}")

sys.exit(1 if failures else 0)
