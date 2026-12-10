"""test_board_carriers.py: the carrier tools honour SWARM_BOARD_DIR when the board lives OUTSIDE
the repo and the cwd has no `blackboard/` folder (the operator's real split)."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / ".opencode" / "skills" / "read-write-file-ddd"
WRITER = SKILLS / "writer-file" / "scripts" / "writer_file.py"
RED = SKILLS / "writer-red-phase" / "write-red-phase.py"


def _run(argv, cwd, board, stdin=""):
    env = {**os.environ, "SWARM_BOARD_DIR": str(board)}
    return subprocess.run([sys.executable, *argv], cwd=cwd, env=env, input=stdin,
                          capture_output=True, text=True)


def test_bc1_taught_blackboard_literals_resolve_to_the_env_board():
    with tempfile.TemporaryDirectory() as tmp:
        board, cwd = Path(tmp) / "board", Path(tmp) / "cwd"
        cwd.mkdir()
        slice_ = {"bounded_contexts": [{"name": "Ctx"}]}
        (board / "domain").mkdir(parents=True)
        (board / "domain" / "domain-boundary-x.json").write_text(json.dumps(slice_))
        sys.path.insert(0, str(WRITER.parent))
        try:
            import writer_file
            old = os.environ.get("SWARM_BOARD_DIR")
            os.environ["SWARM_BOARD_DIR"] = str(board)
            try:
                names, reason = writer_file.load_context_names("blackboard/domain")
                path, _ = writer_file.resolve_target("context-map", "blackboard",
                                                     "blackboard/context-map/context-map-x.json")
            finally:
                os.environ.pop("SWARM_BOARD_DIR", None) if old is None else \
                    os.environ.__setitem__("SWARM_BOARD_DIR", old)
        finally:
            sys.path.remove(str(WRITER.parent))
        assert reason is None and names == ["ctx"]
        assert path == board / "context-map" / "context-map-x.json"


def test_bc2_root_writers_land_on_the_env_board():
    with tempfile.TemporaryDirectory() as tmp:
        board, cwd = Path(tmp) / "board", Path(tmp) / "cwd"
        cwd.mkdir()
        done = _run([str(RED), "--root", str(cwd), "--task-id", "T1-001"], cwd, board, "{}")
        assert done.returncode == 0, done.stdout + done.stderr
        assert (board / "red-phase" / "T1-001.json").is_file()
        assert not (cwd / "blackboard").exists()
