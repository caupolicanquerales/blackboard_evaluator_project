"""board_paths - the ONE resolver of where the board lives.

`SWARM_BOARD_DIR` (read AT ACCESS TIME, empty counts as unset) names the board; without it
the board is `<repo>/blackboard`. Everything that needs a board path - the watcher `_lib`,
the lock plane, `settings` (module `__getattr__`), `status.py`, `doctor.py` - asks here, so
the process, its children and its observers cannot disagree about which board is meant.

`set_board` is the only redirect and it WRITES the environment variable instead of keeping a
private override: a hidden second variable would outrank the environment, and a child session
would then read a different board than its parent.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# settings.<NAME> -> directory under the board. Resolved at access, never frozen at import.
BOARD_SUBDIRS = {
    "QUEUE_DIR": "queue",
    "COMPLETE_DIR": "complete",
    "ERROR_DIR": "error",
    "ATTEMPTS_DIR": "attempts",
    "CODER_CHANGES_DIR": "coder-changes",
    "WEAVE_RESULTS_DIR": "weave-results",
    "EVALUATE_RESULTS_DIR": "evaluate-results",
    "DOMAIN_DIR": "domain",
    "CONTEXT_MAP_DIR": "context-map",
    "RED_PHASE_DIR": "red-phase",
    "GATE_CACHE_DIR": "gate-cache",
    "AST_CONTEXT_DIR": "ast-context",
    "ARCHIVE_DIR": "archive",
    "SNAPSHOTS_DIR": "snapshots",
    "REVIEW_DIR": "review",
    "WEAVE_BASELINE_DIR": "weave-baseline",
    "LIFECYCLE_DIR": "lifecycle",
    "REOPEN_DIR": "reopen",
    "GREEN_VERDICTS_DIR": "green-verdicts",
}


def board_root():
    """The board this process reads and writes, resolved AT ACCESS TIME: an operator who
    exports the board after launching a watcher, or several test worlds in one process,
    each get the board they named. An EMPTY value is unset (it used to mean the cwd)."""
    return Path(os.environ.get("SWARM_BOARD_DIR") or str(ROOT / "blackboard"))


def set_board(path=None):
    """Point EVERY board path at PATH for this process; None returns to the environment.
    Returns the previous value so a caller can restore exactly what it found."""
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
    """Undo a snapshot_board(). Passing None means 'no board but the default'."""
    _override, env = token or (None, None)
    if env is None:
        os.environ.pop("SWARM_BOARD_DIR", None)
    else:
        os.environ["SWARM_BOARD_DIR"] = env


def subdir(name, base=None):
    """The board directory a settings name (`QUEUE_DIR`...) stands for; BASE overrides the
    board root for a caller that pinned one explicitly."""
    return Path(base or board_root()) / BOARD_SUBDIRS[name]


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
