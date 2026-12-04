import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import contextlib
import io
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

TMP = Path(tempfile.mkdtemp(
    prefix="swarmagents-",
    dir="/tmp/opencode" if Path("/tmp/opencode").is_dir() else None))
BOARD = TMP / "blackboard"
BOARD.mkdir(parents=True)
os.environ["SWARM_BOARD_DIR"] = str(BOARD)
# The scratch channel travels to the watcher/board subprocesses this suite spawns exactly
# like the board does: a child left on the machine's /tmp would collide with the next run
# and leave its drafts behind.
os.environ["BLACKBOARD_TMP_BASE"] = str(TMP / "scratch")
sys.path.insert(0, str(REPO / "watchers"))
import _lib  # noqa: E402

def _under(path, root):
    """True when PATH resolves inside ROOT (either may not exist yet: this judges intent)."""
    try:
        Path(str(path)).resolve().relative_to(Path(str(root)).resolve())
        return True
    except (ValueError, OSError):
        return False
