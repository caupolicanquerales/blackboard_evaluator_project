"""_lib board seam: the repository root, the ONE board redirect (env-backed,
per the M9 law: paths resolve at ACCESS time, and set_board/snapshot/restore are
the only redirect), the board directories, and the law-library path bootstrap.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def set_board(path=None):
    """Point EVERY board path at PATH for this process; None returns to the environment.
    Returns the previous value so a caller can restore exactly what it found.

    The redirect WRITES `SWARM_BOARD_DIR` rather than keeping a private second variable, and
    that is the whole point: a hidden override would OUTRANK the environment, so a suite that
    redirected by env (as the watcher tree has always done) would be silently re-pointed by
    whoever set the override last - reproduced 2026-12-03 when a combined shuffle run failed
    `test_swarm_watchers` while the same module passed alone. One variable, read at access
    time, inherited by every child session: the parent and the child cannot disagree because
    there is nothing for them to disagree about.

    `_lib.PARKS = ...` is NOT a redirect: the paths resolve at access time, and an ASSIGNMENT
    installs a real module attribute that outranks the accessor forever, pinning the process
    to one board. That is how the gauntlet wrote
    `parked/agent-security-architect.ai-chat-agent.json` into the LIVE board (caught by the
    runner's own mutation guard) - and a park left in the real board is not cosmetic: the next
    watcher for that role and key reads it and stays silent."""
    prev = os.environ.get("SWARM_BOARD_DIR")
    if path:
        os.environ["SWARM_BOARD_DIR"] = str(path)
    else:
        os.environ.pop("SWARM_BOARD_DIR", None)
    return prev


def snapshot_board():
    """The board redirect in force, as one token for restore_board()."""
    return (None, os.environ.get("SWARM_BOARD_DIR"))


def restore_board(token):
    """Undo a snapshot_board(). Passing None means 'no board but the environment default'."""
    _override, env = token or (None, None)
    if env is None:
        os.environ.pop("SWARM_BOARD_DIR", None)
    else:
        os.environ["SWARM_BOARD_DIR"] = env


def board_root():
    """The board this process writes to, resolved AT ACCESS TIME.

    These paths used to be module constants computed once at import, from the environment as
    it stood then. That broke two ways (2026-12-03, order-dependent gauntlet failure):
      * several test modules in ONE process each set `SWARM_BOARD_DIR` before importing
        `_lib`, but only the first import ran - so the later module silently drove its
        assertions against ANOTHER module's temp board, and a lock file it waited for never
        existed (`No such file or directory: .../swarm-attempts/twin.job.json`);
      * an operator who exported the board after launching a watcher got the repo board.

    The repo's own law already answers this - `settings.model_for` is "read at call time: an
    operator, a bench run or a test sets the environment and every later session follows
    without a reload". The board is state, and state is read when it is used. An EMPTY value
    counts as unset: `SWARM_BOARD_DIR=""` used to resolve to the current directory, which is
    a board nobody intended."""
    return Path(os.environ.get("SWARM_BOARD_DIR") or str(ROOT / "blackboard"))


def locks_dir():
    return board_root() / "locks"


def parks_dir():
    return board_root() / "parked"


def attempts_dir():
    return board_root() / "swarm-attempts"


def ledger_dir():
    return board_root() / "ledger"


def board_dirs():
    return (locks_dir(), parks_dir(), attempts_dir(), ledger_dir())

def ensure_dirs():
    for d in board_dirs():
        d.mkdir(parents=True, exist_ok=True)

def _law_paths():
    """Import the orchestrator tree as the LAW LIBRARY it is: prompts (carriers),
    ddd (gates), task_queue (emit), workspace, the backend session runner. None
    of these schedules anything by themselves; importing them runs no driving
    code. This seam is what 'the agents invoke the functions directly' means."""
    base = str(ROOT / "witness")
    for rel in ("", "orchestration", "task_contract", "task_creation", "backends"):
        p = str(os.path.join(base, rel)) if rel else base
        if p not in sys.path:
            sys.path.insert(0, p)


# the bootstrap is path-only: importing agents._lib makes the law library
# importable at once, so every agent's wake() can state its obligation in law
# terms without repeating a bootstrapping dance first
_law_paths()
