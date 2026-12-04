"""
plan_laws - every plan-time law check, as pure verdict functions.

Each returns ERR-pointer texts; the tiers (claim / lint / emit batch) decide
where a law runs. One body per law, several tiers (the 2026-11-26 split rule):
a law that lives in two copies drifts - the lint slug bug proved it.
"""
import json
import re
from pathlib import Path
import settings
import ddd
import tasks
import telemetry
import test_gate
from plan_board import BUILD_MANIFEST_EXPORT, SCAFFOLD_EXPORT, load_index
from plan_wiring import OBSERVABILITY_SURFACES, _claim_norm, _closest_spelling, _config_canon, _config_entry_shape, _route_key, _route_prose, _signature_param_text, _unit_family, _z_has_table, _z_tables, enforcers_text
from . import _vocab  # noqa: F401
from ._claims import (
    _shared_literal_errors,
    _steplog_claim_errors,
    _z3_prose_problems,
)
from ._security_laws import (
    _inbound_units,
    _pins,
    _planning_claim_lines,
    _security_claim_errors,
    _security_declared_ids,
    _security_reach_errors,
    _security_secret_inventory,
    _security_spec,
    _strategy_language,
    _unit_text,
    planning_claim_gaps,
    security_claim_gaps,
)
from ._structural import (
    _manifest_order_errors,
    _reserved_segment_errors,
    _stage0_family_errors,
    _writable_channel_errors,
)
from ._closure_laws import (
    _perf_budget_closure_errors,
    _slice_coverage_errors,
    _slice_isolation_problems,
)
LANGUAGE_RESERVED_SEGMENTS = _vocab.LANGUAGE_RESERVED_SEGMENTS
SECURITY_REF_RE = _vocab.SECURITY_REF_RE
SECURITY_TOKEN_SECTIONS = _vocab.SECURITY_TOKEN_SECTIONS
SECURITY_TRACE_FIELDS = _vocab.SECURITY_TRACE_FIELDS
CROSS_OWNER_RE = _vocab.CROSS_OWNER_RE


import sys as _sys
_SELF = _sys.modules[__name__]
for _m in (['_claims', '_security_laws', '_structural', '_closure_laws']):
    _mod = getattr(_SELF, _m, None) or _sys.modules[f"__name__.{_m}"]
    for _nm, _sib in getattr(_mod, "_SIB", {}).items():
        if _nm not in _mod.__dict__:
            setattr(_mod, _nm, getattr(_SELF, _nm))

