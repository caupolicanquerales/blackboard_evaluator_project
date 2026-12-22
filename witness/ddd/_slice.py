"""ddd._slice: write_phase2_digest_slice"""
import sys
from importlib import import_module as _im
import json
from pathlib import Path
import re
import subprocess
import sys
import settings
from task_rules import STACK_KEYS, stack_table, stack_terms, strategy_layers
from ._vocab import (
    ROOT_CONTEXT,
    SLICE_DUTY_JOIN_KEYS,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    'build_manifest_state': '_manifest',
    'norm_surface': '_paths',
    '_duty_context': '_planning',
    'phase2_slice_path': '_planning',
    'write_strategy_slice': '_planning',
}


def write_phase2_digest_slice(slug, context):
    """Build /phase2-slice-<slug>-<stem>.json for ONE context's planning session: the
    duties attributable to it (plus the deterministic unattributed share), only the rule
    rows those duties cite, only the mechanism rows those duties claim, and the context's
    own surfaces. Every byte of it is joinable from the full digest, and the full digest
    stays the repair pass's input. Returns (path, problems)."""
    full_path, problems = PKG.write_phase2_digest(slug)
    if problems:
        return None, problems
    try:
        full = json.loads(full_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"{full_path.name}: unreadable after write: {exc}"]
    order = full.get("draft_order") or []
    first = order[0] if order else None
    surfaces = full.get("surfaces") or []
    if str(context or "") == ROOT_CONTEXT:
        root_duties = [d for d in (full.get("duties") or []) if isinstance(d, dict)
                       and _duty_context(d, full.get("rules") or {}, surfaces) is None]
        mechanisms = {}
        for phase, mech in (full.get("mechanisms") or {}).items():
            if not any(d.get("spec") == phase for d in root_duties):
                continue
            mechanisms[phase] = {"table": mech.get("table"), "header": mech.get("header"),
                                 "rows": mech.get("rows")}
        # The root slice carries rules, surfaces and observability: the root session joins duty
        # context through them (_duty_context reads the rules + surfaces maps) and the root pass
        # seeds the single configuration document from the strategy rules. The bounded slice omits
        # them (their data is IN the duties by join keys); the root slice keeps them because root
        # has no owner to bind them to and reads the board whole. Machine input: compact JSON.
        root_slice = {
            "slug": slug, "context": ROOT_CONTEXT,
            "engine_build_manifest": build_manifest_state(slug),
            "commitments": full.get("commitments") or [],
            "duties": root_duties,
            "rules": {k: v for k, v in (full.get("rules") or {}).items()},
            "mechanisms": mechanisms,
            "surfaces": surfaces,
            "specs": full.get("specs") or {},
            "bounded_contexts": order,
            "observability": full.get("observability") or {},
        }
        # the two slices are generated together for ROOT too: no session may see one
        # generation's digest with the other generation's strategy bytes
        write_strategy_slice(slug, ROOT_CONTEXT)
        root_slice_path = phase2_slice_path(slug, ROOT_CONTEXT)
        try:
            root_slice_path.write_text(json.dumps(root_slice, separators=(",", ":")),
                                       encoding="utf-8")
        except OSError as exc:
            return None, [f"root slice write failed: {exc}"]
        return root_slice_path, []
    duties = []
    for duty in full.get("duties") or []:
        owner = _duty_context(duty, full.get("rules") or {}, surfaces)
        if owner is not None and owner != context:
            continue
        if owner is None:
            # unattributed duties ride the ROOT slice ONLY: "whichever
            # context drafts first" inherited them before, which made the first session
            # carry the whole domain's singleton load and made sibling order load-bearing
            continue
        # the duty arrives COMPLETE: the fields the planner
        # cites - surface, test_duty, measurement, effect_on_deny, statement, class,
        # operation, threat - are JOINED OFF the rule row INTO the duty, so the slice
        # needs no rules map at all and never sees authorization_matrix, principals,
        # assumptions or trust_boundaries whole; the prose keys (rationale, notes,
        # description) stay in the full digest, which is the repair pass's input
        rule = ((full.get("rules") or {}).get(str(duty.get("spec_ref", ""))) or {}).get("entry") or {}
        flat = {k: duty[k] for k in ("spec", "spec_ref", "capability", "unit_kind",
                                     "obligation", "owner_context")
                if k in duty and duty[k] not in (None, "", [], {})}
        flat["covers"] = duty.get("covers") or []
        for jk in SLICE_DUTY_JOIN_KEYS:
            if jk in rule and rule[jk] not in (None, "", [], {}):
                flat[jk] = rule[jk]
        # Row-case inheritance: a duty that COVERS rule rows carries their
        # test cases and surface even when its OWN row states none: control rows guard
        # the authorization rows they discharge, and the cross-owner case lives ON the
        # row. Losing it at the join hands the planner an empty field for a covered rule.
        if not str(flat.get("test_duty") or "").strip() or not str(flat.get("surface") or "").strip():
            for cid in (flat.get("covers") or []):
                centry = ((full.get("rules") or {}).get(str(cid)) or {}).get("entry") or {}
                if not str(flat.get("test_duty") or "").strip() \
                        and str(centry.get("test_duty") or "").strip():
                    flat["test_duty"] = centry["test_duty"]
                    flat["test_duty_of"] = str(cid)
                if not str(flat.get("surface") or "").strip() \
                        and str(centry.get("surface") or "").strip():
                    flat["surface"] = centry["surface"]
                    flat["surface_of"] = str(cid)
        # y5 pre-joined: the surface's declared KIND rides the duty, so
        # the session learns the entry SHAPE (route-taking controller vs events-arrive-at
        # adapter vs runner) without re-deriving it - and with no room to guess it.
        _duty_surface = norm_surface(flat.get("surface"))
        if _duty_surface:
            for _s in surfaces:
                if isinstance(_s, dict) and norm_surface(_s.get("name")) == _duty_surface:
                    if str(_s.get("kind") or "").strip():
                        flat["surface_kind"] = str(_s.get("kind")).strip()
                    if str(_s.get("method") or "").strip():
                        flat["surface_method"] = str(_s.get("method")).strip()
                    if str(_s.get("path") or "").strip():
                        flat["surface_path"] = str(_s.get("path")).strip()
                    break
        if isinstance(duty.get("table_row"), dict):
            flat["table_row"] = {"cells": (duty["table_row"] or {}).get("cells")}
        else:
            flat["table_row"] = None
        duties.append(flat)
    mechanisms = {}
    for phase, mech in (full.get("mechanisms") or {}).items():
        phase_duties = [d for d in duties if d.get("spec") == phase]
        if not phase_duties:
            continue  # a phase with no duty in this slice carries no table bytes here
        entry = {"table": mech.get("table"), "header": mech.get("header")}
        gaps = mech.get("unmapped_duties") or []
        refs = {str(d.get("spec_ref", "")) for d in phase_duties}
        keep = [gap for gap in gaps if str(gap).split(":", 1)[0] in refs]
        if keep:
            entry["unmapped_duties"] = keep
        mechanisms[phase] = entry
    coordinates = {phase: value for phase, value in
                   (full.get("build_coordinates") or {}).items()
                   if any(d.get("spec") == phase for d in duties)}
    slice_digest = {
        "slug": slug,
        "context": context,
        "commitments": full.get("commitments") or [],
        "draft_order": order,
        "drafted_before": [name for name in order if order.index(name) < order.index(context)]
        if context in order else [],
        "specs": full.get("specs") or {},
        "duties": duties,
        "mechanisms": mechanisms,
        "build_coordinates": coordinates,
    }
    # the two slices are the planner's complete world - generate them together so no
    # session can see one generation of the plan with the other generation's bytes
    strategy_slice, str_problems = write_strategy_slice(slug, context)
    path = phase2_slice_path(slug, context)
    try:
        path.write_text(json.dumps(slice_digest, separators=(",", ":")), encoding="utf-8")
    except OSError as exc:
        return None, [f"slice write failed: {exc}"]
    if str_problems:
        return path, str_problems
    return path, []

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
