"""
The TDD loop and the dependency-graph queue drain.

``drain_queue`` is backend-agnostic: the entry scripts pass ``invoke_for_task``
(the backend's agent call) and it wires per-task invoke/verify closures around
the skill dispatchers and the verification gate.

"""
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
from . import _vocab  # noqa: F401
from ._pending import (
    DeferredTask,
    FatalPipeline,
    _package_demand_map,
    _payloadless_peers,
    _pending_symbols_of,
    _queued_main_file_owners,
    _resolvable_types,
    _sibling_payloads_pending,
    _testless_peers,
    _unresolvable_missing,
)
from ._execute import (
    _failure_signature,
    _missing_artifact_problem,
    _reopen_contract_regression,
    _t3_foreign_symbols,
    _tdd_attempt_state,
    execute_with_tdd,
)
from ._terminal import (
    _dangling_main_consumers,
    _safe_read,
    _surface_rollback_hole,
    terminal_suite_gate,
)
from ._attribution import (
    _blocked_by_peers,
    _identifier_tokens,
    _mock_impossible_owner,
    _note_on_quarantine,
    _own_declared_supertypes,
    _own_hallucinated_import,
    _own_structural,
    _own_test_file,
    _own_type_member_demand,
    _owner_matches_export,
    _payload_proven_harmless,
    _peer_supertype_conflict,
    _peer_supertype_materialized,
    _peers_outstanding,
    _pending_bean_demand,
    _unambiguous_member_demand,
    _warn_unrevertable_poison,
)
from ._grants import (
    _build_manifest_duty,
    _ensure_task_parent,
    _log_wait,
    _manifest_duty_pending,
    _source_is_proven_poison,
    _tester_close_out,
    autogrant_progressing,
    quarantine_dependents,
    wait_snapshot,
)
from ._drain import (
    drain_queue,
)
BATCH_MIN_PEERS = _vocab.BATCH_MIN_PEERS
BATCH_MAX = _vocab.BATCH_MAX
_TERMINAL_SUITE_SEEN = _vocab._TERMINAL_SUITE_SEEN
_TERMINAL_T4_ATTRIBUTED = _vocab._TERMINAL_T4_ATTRIBUTED
_WAIT_LOGGED = _vocab._WAIT_LOGGED


import sys as _sys
_SELF = _sys.modules[__name__]
for _m in (['_pending', '_execute', '_terminal', '_attribution', '_grants', '_drain']):
    _mod = getattr(_SELF, _m, None) or _sys.modules[f"__name__.{_m}"]
    for _nm, _sib in getattr(_mod, "_SIB", {}).items():
        if _nm not in _mod.__dict__:
            setattr(_mod, _nm, getattr(_SELF, _nm))

