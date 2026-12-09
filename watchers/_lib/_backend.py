"""_lib backend indication: which CLI starts a session decides WHICH profile tree
the agent id resolves in; these constants are import-time on purpose (repository
layout, not per-run state - the board seam is the env-backed part, see _board)."""
import os


# Which CLI starts a session decides WHICH profile tree the agent id resolves in:
#   github   -> .github/agents/<agent-id>.agent.md  (copilot CLI, --agent "<frontmatter name>")
#   opencode -> .opencode/agents/<agent-id>.md      (opencode CLI, --agent <file stem>)
# Resolution order: --backend flag > SWARM_BACKEND env > the watcher's own declared
# `backend` attribute. Nothing guesses silently: the watcher preflights the profile
# FILE before the first billed call and writes a "launch" line to the ledger naming
# the exact profile it is starting.
#
# The profile lookup itself lives in backends/launch.py (`agent_profiles.profiles()`); the
# backend default below is import-time on purpose - a launch decision the watcher resolves
# once, before any child session exists. Board paths are per-run state and are read at
# access time - see board_paths.
BACKENDS = ("github", "opencode")
ENV_DEFAULT_BACKEND = os.environ.get("SWARM_BACKEND")
