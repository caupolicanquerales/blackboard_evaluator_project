"""_lib backend indication: which CLI starts a session decides WHICH profile tree
the agent id resolves in; these constants are import-time on purpose (repository
layout, not per-run state - the board seam is the env-backed part, see _board)."""
import os
from pathlib import Path

from ._board import ROOT


# Which CLI starts a session decides WHICH profile tree the agent id resolves in:
#   github   -> .github/agents/<agent-id>.agent.md  (copilot CLI, --agent "<frontmatter name>")
#   opencode -> .opencode/agents/<agent-id>.md      (opencode CLI, --agent <file stem>)
# Resolution order: --backend flag > SWARM_BACKEND env > the watcher's own declared
# `backend` attribute. Nothing guesses silently: the watcher preflights the profile
# FILE before the first billed call and writes a "launch" line to the ledger naming
# the exact profile it is starting.
#
# These three ARE import-time: the profile trees are the repository's layout (code, not
# per-run state) and the backend default is a launch decision the watcher resolves once,
# before any child session exists. Board paths are per-run state and are read at access
# time - see board_root().
BACKENDS = ("github", "opencode")
PROFILE_TREES = {"github": ROOT / ".github" / "agents",
                 "opencode": ROOT / ".opencode" / "agents"}
PROFILE_SUFFIX = {"github": ".agent.md", "opencode": ".md"}
ENV_DEFAULT_BACKEND = os.environ.get("SWARM_BACKEND")

def _frontmatter_name(path):
    """The copilot --agent label lives in the profile's YAML frontmatter `name:`.
    Read here, locally: the indication check must not depend on the law tree's
    module state (settings.ROOT relocations must never hide a real profile)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    for line in text[3:end].splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "name":
            name = value.strip().strip('"').strip("'")
            return name or None
    return None
