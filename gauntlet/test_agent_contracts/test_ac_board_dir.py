"""test_agent_contracts/test_ac_board_dir.py: the github session is handed its own board root.

The board is the artifact every session reads and writes. copilot scopes its workspace tools
(glob/list) to the `--add-dir` roots, so when an operator pins the board OUTSIDE the repo
(SWARM_BOARD_DIR, the documented per-run mode) an agent that discovers its inputs with those tools
sees an empty board and refuses a plan that is lawful on disk (a live run: the mapping
agent reported "the domain folder is empty" and parked, while the slice existed). `build_copilot_command`
must therefore name the board as a root when it is external, and stay byte-for-byte the default when
it is not (an in-repo board is already under ROOT; the cwd-bound writer CLI `watchers/board.py` is
untouched).

Reverting the board add-dir in copilot_backend turns the EXTERNAL case red; dropping the outside-ROOT
guard so the board is added unconditionally turns the DEFAULT in-repo case red.
"""
from ._shared import settings, Path
from argparse import Namespace
import copilot_backend

_CARGS = Namespace(copilot_bin="copilot", allow_tool="read,write,shell")


def _copilot_add_dirs(command):
    return [command[i + 1] for i, v in enumerate(command) if v == "--add-dir"]


def _build(root, board):
    """build_copilot_command with only settings.board_path()/settings.ROOT pinned - the two facts
    the guard reads. add_project_root=False keeps the project-root root out of the argv."""
    profile = {"name": "Display", "file": str(root / ".github" / "agents" / "x.agent.md")}
    command = copilot_backend.build_copilot_command(_CARGS, profile, "M", add_project_root=False)
    return command


def test_board_is_named_as_a_root_when_external(engine_world, monkeypatch, tmp_path):
    """A board outside the repo that exists on disk must reach the session as an --add-dir root."""
    root = tmp_path / "repo"
    board = tmp_path / "elsewhere-board"          # sibling of root -> NOT under ROOT
    root.mkdir(); board.mkdir()
    monkeypatch.setattr(settings, "ROOT", root)
    monkeypatch.setattr(settings, "board_path", lambda *p: board.joinpath(*p))
    cmd = _build(root, board)
    assert str(board.resolve()) in _copilot_add_dirs(cmd), cmd


def test_in_repo_board_leaves_argv_at_the_default(engine_world, monkeypatch, tmp_path):
    """The default board lives under the repo; ROOT already exposes it, so it is NOT added again
    (the command stays byte-for-byte the pre-fix default - no second --add-dir, no drift)."""
    root = tmp_path / "repo"
    board = root / "blackboard"                    # under ROOT -> already visible
    root.mkdir(); board.mkdir()
    monkeypatch.setattr(settings, "ROOT", root)
    monkeypatch.setattr(settings, "board_path", lambda *p: board.joinpath(*p))
    cmd = _build(root, board)
    adds = _copilot_add_dirs(cmd)
    assert str(board) not in adds and str(board.resolve()) not in adds, cmd
    assert str(root) in adds, cmd                  # ROOT itself is still the base root
