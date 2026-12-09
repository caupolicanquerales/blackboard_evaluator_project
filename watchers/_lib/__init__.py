"""_lib - the physical layer of the blackboard swarm: locks, parks, sessions,
ledger. This file knows no workflow: it does not know what any role does, in
what order they run, or that any order exists. Each agent script states its OWN
obligation - wake(board predicate), brief(session), gate(artifact law) - and
this module only executes that loop without races, without duplicates and
without a supervisor.

Stigmergy law of this design:
  - the ARTIFACT is the record: a role is "done" when its gate passes on the
    board, not when some dispatcher marked a status; there is no work queue,
    because an obligation with unmet wake conditions simply never fires;
  - a lock is an O_EXCL file: two live instances of the SAME agent race for one
    work key, exactly one creates the lock, the other skips this tick;
  - attempts are data: attempts/<role>.<key>.json counts runs; at the ceiling
    the key parks in parked/<role>.<key>.json WITH the input facts captured -
    the park auto-opens when those bytes move (a re-plan heals; a retry storm
    does not);
  - every transition appends one JSON line to ledger/swarm.jsonl: without a
    supervisor this file IS the observability, and `status` is just its tail.
"""
import os

from ._board import (ROOT, board_dirs, board_root, ensure_dirs, _law_paths,
                     locks_dir, parks_dir, attempts_dir, ledger_dir,
                     restore_board, set_board, snapshot_board)
from ._facts import facts_of, sha256, sha256_text
from ._locks import claim, release, touch, heartbeat, lock_verdict, _lock_record, _takeover
from ._records import (_atomic_write, attempts_bump, attempts_mark_inflight, attempts_reset,
                       ledger)
from ._park import park, park_state, unpark
from ._backend import (BACKENDS, ENV_DEFAULT_BACKEND, PROFILE_SUFFIX, PROFILE_TREES,
                       _frontmatter_name)
from ._agent import Agent, _CopilotArgs

# Back-compat for every `_lib.PARKS`-style consumer (10 call sites in this repo, and none of
# them from-imports, which is what makes this safe): the attribute still exists, but it is
# computed on access instead of frozen at import.
_PATH_ATTRS = {"BLACKBOARD": board_root, "LOCKS": locks_dir, "PARKS": parks_dir,
               "ATTEMPTS": attempts_dir, "LEDGER": ledger_dir, "BOARD_DIRS": board_dirs}


def __getattr__(name):
    resolve = _PATH_ATTRS.get(name)
    if resolve is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return resolve()


# the bootstrap is path-only: importing agents._lib makes the law library
# importable at once, so every agent's wake() can state its obligation in law
# terms without repeating a bootstrapping dance first
_law_paths()
