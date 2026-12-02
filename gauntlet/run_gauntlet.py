"""Gauntlet runner: the pre-flight every change must pass before a live drain.

Usage:
    python3 gauntlet/run_gauntlet.py            # suites over temp boards, ~5 s
    python3 gauntlet/run_gauntlet.py --weaver   # also the weaver's JUnit suite (~1 min)

Rule of the repo: any fix to witness/ or .opencode/skills/ ships WITH a case
here. A bug that reaches a live run is a gauntlet gap, not an unlucky language shape.

Board integrity (added 2026-12-02, after a supervised session found the live plan
facts wiped during a test pass): the live blackboard is hashed before and after
every suite - a suite that touches the working board FAILS the gauntlet even if
its own cases pass. Tests read gauntlet/fixtures/, never blackboard/.
"""
import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SUITES = [HERE / "test_skill_scripts.py", HERE / "test_engine_decisions.py",
          HERE / "test_swarm_watchers.py"]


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


failures = []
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
    if before != after:
        failures.append(f"{suite.name} (MUTATED THE LIVE BOARD: {before} -> {after})")
        print(f"   !! the live blackboard changed during this suite - forbidden")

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
