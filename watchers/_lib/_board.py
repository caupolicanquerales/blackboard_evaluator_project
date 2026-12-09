"""_lib board seam: the repository root, the board directories (resolved by
`witness/board_paths.py` - the ONE resolver, env-backed per the M9 law: paths resolve at
ACCESS time and set_board/snapshot/restore are the only redirect), and the law-library
path bootstrap (`family_paths.install()`).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# The bootstrap is path-only and runs once at import: the witness root makes the flat law
# modules importable, and family_paths puts orchestration/, task_contract/, task_creation/
# and backends/ beside it - so every watcher's wake() can state its obligation in law terms
# without repeating a bootstrapping dance.
_WITNESS = str(ROOT / "witness")
if _WITNESS not in sys.path:
    sys.path.insert(0, _WITNESS)
import family_paths  # noqa: E402
import board_paths  # noqa: E402

board_root = board_paths.board_root
set_board = board_paths.set_board
snapshot_board = board_paths.snapshot_board
restore_board = board_paths.restore_board
locks_dir = board_paths.locks_dir
parks_dir = board_paths.parks_dir
attempts_dir = board_paths.attempts_dir
ledger_dir = board_paths.ledger_dir
board_dirs = board_paths.board_dirs


def ensure_dirs():
    for d in board_dirs():
        d.mkdir(parents=True, exist_ok=True)
