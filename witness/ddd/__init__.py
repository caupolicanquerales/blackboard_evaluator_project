"""
DDD artifact gates: validate discovery files, context maps, strategies, security specs.

The reports themselves are produced by the specialist agents; these gates decide
whether a phase may be skipped and whether one finished cleanly.

"""
import json
from pathlib import Path
import re
import subprocess
import sys
import settings
from task_rules import STACK_KEYS, stack_table, stack_terms, strategy_layers
from . import _vocab  # noqa: F401
from ._paths import (
    _read_json,
    _security_strings,
    context_map_path,
    database_slugs,
    domain_path,
    norm_surface,
    security_spec_path,
    strategy_contexts,
    strategy_for,
    strategy_path,
    strategy_surfaces,
)
from ._digest import (
    _digest_build_coordinates,
    _digest_duty_row,
    _digest_rule_index,
    _digest_table_rows,
    phase2_digest_path,
    phase2_stack_tables,
    tmp_base,
    write_phase2_digest,
)
from ._planning import (
    _duty_context,
    context_draft_order,
    context_map_relations,
    boundary_products,
    relationship_products,
    published_products_for_stem,
    canonical_product,
    context_map_flows,
    context_stem,
    phase2_slice_path,
    strategy_slice_path,
    write_strategy_slice,
)
from ._manifest import (
    _manifest_rows,
    is_buildable_coordinate,
    build_manifest_state,
    plan_build_manifest,
)
from ._slice import (
    write_phase2_digest_slice,
)
from ._security import (
    _risk_is_accepted,
    _secret_inventory,
    _security_capability_errors,
    _security_capability_tokens,
    _security_entry_ids,
    _security_leaks,
    _security_risk_errors,
    _security_strategy_errors,
    security_open_questions,
    security_risks,
    security_spec_slugs,
    validate_security_spec,
    validate_strategy,
)
from ._specs import (
    _duty_closure_errors,
    _measurement_errors,
    _performance_capability_tokens,
    _spec_absent,
    _spec_open_questions,
    _spec_risks,
    _spec_shell_errors,
    ai_open_questions,
    ai_risks,
    ai_spec_path,
    performance_open_questions,
    performance_risks,
    performance_spec_path,
    validate_ai_spec,
    validate_performance_spec,
)
from ._directive import (
    _norm_text,
    ai_directive,
    ai_required,
    validate_ai_directives,
)
from ._waiver import (
    _waiver_note,
    security_directive,
    security_waived,
    validate_security_directives,
)
from ._board import (
    validate_context_maps,
    validate_domain_files,
    validate_report,
    validate_strategy_coverage,
)
SECURITY_SPEC_PREFIX = _vocab.SECURITY_SPEC_PREFIX
STRATEGY_PREFIX = _vocab.STRATEGY_PREFIX
SURFACE_KEYS = _vocab.SURFACE_KEYS
SURFACE_OPTIONAL_KEYS = _vocab.SURFACE_OPTIONAL_KEYS
SURFACE_KINDS = _vocab.SURFACE_KINDS
STRATEGY_CONTRACT_KEYS = _vocab.STRATEGY_CONTRACT_KEYS
SECURITY_SOURCE_SECTIONS = _vocab.SECURITY_SOURCE_SECTIONS
SECURITY_SPEC_KEYS = _vocab.SECURITY_SPEC_KEYS
SECURITY_ID_SECTIONS = _vocab.SECURITY_ID_SECTIONS
SECURITY_VISIBILITY_FIELDS = _vocab.SECURITY_VISIBILITY_FIELDS
SECURITY_CAPABILITY_RE = _vocab.SECURITY_CAPABILITY_RE
SECURITY_LAYER_WORDS = _vocab.SECURITY_LAYER_WORDS
SECURITY_UNIT_KINDS = _vocab.SECURITY_UNIT_KINDS
RISK_ACCEPTED_PREFIXES = _vocab.RISK_ACCEPTED_PREFIXES
SECURITY_LEAK_WORDS = _vocab.SECURITY_LEAK_WORDS
SECURITY_LEAK_RE = _vocab.SECURITY_LEAK_RE
DOMAIN_PREFIX = _vocab.DOMAIN_PREFIX
DOMAIN_GLOB = _vocab.DOMAIN_GLOB
CONTEXT_MAP_PREFIX = _vocab.CONTEXT_MAP_PREFIX
CONTEXT_MAP_GLOB = _vocab.CONTEXT_MAP_GLOB
PHASE2_DIGEST_PREFIX = _vocab.PHASE2_DIGEST_PREFIX
PHASE2_TABLES = _vocab.PHASE2_TABLES
BUILD_COORDINATES_RE = _vocab.BUILD_COORDINATES_RE
PHASE2_SLICE_PREFIX = _vocab.PHASE2_SLICE_PREFIX
STRATEGY_SLICE_PREFIX = _vocab.STRATEGY_SLICE_PREFIX
ROOT_CONTEXT = _vocab.ROOT_CONTEXT
SLICE_DUTY_JOIN_KEYS = _vocab.SLICE_DUTY_JOIN_KEYS
SLICE_DUTY_KEYS = _vocab.SLICE_DUTY_KEYS
CAPABILITY_TOKEN_RE = _vocab.CAPABILITY_TOKEN_RE
PERFORMANCE_SPEC_PREFIX = _vocab.PERFORMANCE_SPEC_PREFIX
AI_SPEC_PREFIX = _vocab.AI_SPEC_PREFIX
PERFORMANCE_SPEC_KEYS = _vocab.PERFORMANCE_SPEC_KEYS
AI_SPEC_KEYS = _vocab.AI_SPEC_KEYS
PERFORMANCE_MEASUREMENT_KINDS = _vocab.PERFORMANCE_MEASUREMENT_KINDS
AI_MEASUREMENT_KINDS = _vocab.AI_MEASUREMENT_KINDS
PERFORMANCE_UNIT_KINDS = _vocab.PERFORMANCE_UNIT_KINDS
AI_UNIT_KINDS = _vocab.AI_UNIT_KINDS
AI_CAPABILITY_TOKENS = _vocab.AI_CAPABILITY_TOKENS
AI_HANDOFF_TOKEN = _vocab.AI_HANDOFF_TOKEN
AI_STATEFULNESS = _vocab.AI_STATEFULNESS
AI_MEMORY_TECHNIQUES = _vocab.AI_MEMORY_TECHNIQUES
AI_REQUIRED_INVARIANT = _vocab.AI_REQUIRED_INVARIANT


import sys as _sys
_SELF = _sys.modules[__name__]
for _m in (['_paths', '_digest', '_planning', '_manifest', '_slice', '_security', '_specs', '_directive', '_waiver', '_board']):
    _mod = getattr(_SELF, _m, None) or _sys.modules[f"__name__.{_m}"]
    for _nm, _sib in getattr(_mod, "_SIB", {}).items():
        if _nm not in _mod.__dict__:
            setattr(_mod, _nm, getattr(_SELF, _nm))

