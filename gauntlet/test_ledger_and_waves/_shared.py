"""test_ledger_and_waves - the ATTEMPT boundary: budgets, grants, wave state.

Ported from the monolithic gauntlet (layer split, 2026-12-03): decisive verdicts
cost one build per shared gate state, the attempt ledger with its granted
informed attempts, and auto-grant selection with the storm guards intact.
Judgment runs through attempt_ledger and tdd_engine over the session board."""

import json
import sys

from pathlib import Path
from pathlib import Path as _Path

_HERE = Path(__file__).resolve().parents[1]
_REPO = _HERE.parent
sys.path.insert(0, str(_REPO / "witness"))
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_REPO / "watchers"))

import settings
from gauntlet_lib import task
import attempt_ledger
import tdd_engine
import test_gate



# --- shared builders and plan-shaped constants (module scope on purpose:

#     the sections are one chained incident suite; promoting the vocabulary

#     makes every chunk independently runnable and kills the duplicate defs

#     the AST split left behind) ---

LEDGER_TASK = task(tid="T2-900", export="Chan")
