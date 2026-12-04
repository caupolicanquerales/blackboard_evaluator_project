"""tdd_engine._vocab: module-level constants, verbatim (regexes, path templates,
vocabulary tables). Constants have no sibling dependencies, so this is the leaf."""
import heapq
import json
import re
import shutil
import time
from pathlib import Path
import attempt_ledger
import assembly
import dispatchers
import refactor_audit
import settings
import task_queue
import test_gate
import tasks
import telemetry
import verification
import workspace

BATCH_MIN_PEERS = 4

BATCH_MAX = 4

_TERMINAL_SUITE_SEEN = set()

_TERMINAL_T4_ATTRIBUTED = set()

_WAIT_LOGGED = {}

