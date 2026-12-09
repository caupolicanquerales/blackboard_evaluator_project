"""test_tdd_attribution - the DRAIN boundary: blame, repair, the runner tree.

Ported from the monolithic gauntlet (layer split, 2026-12-03): attribution on
structured fields, charge precedence, the tester batch, import repair reading
CODE, the hollow-boot and assembly schedules, quarantine/path-guard closures and
the orchestrator probes. The R1 adoption law is kept as its BEHAVIORAL proof (the
two-level SIGTERM probe); the greping siblings were retired with the same law
re-expressed through specs_and_tasks stdout in test_agent_contracts.
Sections keep their incident history inline."""

import builtins
import contextlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import time

from pathlib import Path
from pathlib import Path as _Path

_HERE = Path(__file__).resolve().parents[1]
_REPO = _HERE.parent
sys.path.insert(0, str(_REPO / "witness"))
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_REPO / "watchers"))

import settings
from gauntlet_lib import demand_verdict, gtask, task
import assembly
import dispatchers
import drain_report
import prompts
import status
import task_queue
import tdd_engine
import test_gate
import workspace
