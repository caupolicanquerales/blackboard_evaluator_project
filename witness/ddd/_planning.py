"""ddd._planning: strategy_slice_path, write_strategy_slice, context_stem, phase2_slice_path, context_draft_order ..."""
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
    PHASE2_SLICE_PREFIX,
    ROOT_CONTEXT,
    STRATEGY_SLICE_PREFIX,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    'tmp_base': '_digest',
    '_read_json': '_paths',
    'context_map_path': '_paths',
    'norm_surface': '_paths',
    'strategy_contexts': '_paths',
    'strategy_for': '_paths',
}


def strategy_slice_path(slug, context):
    return tmp_base() / f"{STRATEGY_SLICE_PREFIX}{slug}-{context_stem(context)}.json"

def write_strategy_slice(slug, context):
    """Write strategy-slice-<slug>-<context>.json in the scratch channel - the
    planner's ONLY view of phase 1.

    Context-scoped by field: surfaces and step logs carry a context key, so they filter
    exactly; packages filter to shared + this context's own; risks and build_order are
    phase-1 output for the OPERATOR, never a planning input, and drop. persistence stays
    in full: one domain ships one schema, and a context that reads what another wrote is
    the normal shape - null-ing it out would delete the store law the repository units
    need, so the honest slice keeps it and drops only the prose. (2026-11-20 audit: the
    full strategy rode every per-context session; this file is ~half of it.)
    Two fields stay WHOLE on purpose (2026-11-24 seed-002): `composition_root_surfaces` -
    a unit that installs the entry-wide gate (chain, filter list, router) decides which
    routes of the WHOLE root live, and a per-context surface list hid the sibling's stream
    route behind a "rest denied" clause; and `rules` - the description's numeric bounds,
    windows and status names ride phase 1's table, because every later phase reads the
    strategy and the digest, never the seed."""
    strategy = strategy_for(slug)
    if strategy is None:
        return None, [f"no readable execution strategy for {slug}"]
    if str(context or "") == ROOT_CONTEXT:
        # the ROOT pass sees the WHOLE domain: every surface (the gate must account for
        # all of them), every rule (the config unit seeds their defaults), the full
        # floor, the persistence drivers - nothing is filtered away, because ROOT owns
        # exactly the responsibilities no bounded context may own
        root_payload = {
            "slug": slug, "context": ROOT_CONTEXT,
            "project_root": strategy.get("project_root"),
            "tech_stack": stack_table(strategy),
            "layers": strategy.get("layers"),
            "module_layout": strategy.get("module_layout") or {},
            "bounded_contexts": strategy_contexts(slug),
            "surfaces": [s for s in (strategy.get("surfaces") or []) if isinstance(s, dict)],
            "composition_root_surfaces": [
                {k: v for k, v in s.items() if k in ("name", "context", "kind", "method", "path")}
                for s in (strategy.get("surfaces") or []) if isinstance(s, dict)
                and str(s.get("name", "")).strip()],
            "rules": [r for r in (strategy.get("rules") or []) if isinstance(r, dict)],
            "persistence": strategy.get("persistence") or {},
            "observability": dict(strategy.get("observability") or {}),
        }
        root_path = strategy_slice_path(slug, ROOT_CONTEXT)
        try:
            root_path.write_text(json.dumps(root_payload, indent=1), encoding="utf-8")
        except OSError as exc:
            return None, [f"strategy root-slice write failed: {exc}"]
        return root_path, []
    persistence = strategy.get("persistence") or {}
    data_model = persistence.get("data_model") or []
    owned = bool(data_model) or bool(persistence.get("drivers"))
    observability = dict(strategy.get("observability") or {})
    if isinstance(observability.get("step_logs"), dict):
        observability["step_logs"] = {context: (observability["step_logs"].get(context) or [])}
    if isinstance(observability.get("contexts"), list):
        observability["contexts"] = [context]
    module_layout = strategy.get("module_layout") or {}
    surfaces = [s for s in (strategy.get("surfaces") or [])
                if isinstance(s, dict) and str(s.get("context", "")).strip() == context]
    payload = {
        "slug": slug,
        "context": context,
        "project_root": strategy.get("project_root"),
        "tech_stack": stack_table(strategy),
        "layers": strategy.get("layers"),
        "module_layout": module_layout,
        "surfaces": surfaces,
        # WHOLE composition root, not just this context (2026-11-24 seed-002): a root-wide
        # admission unit (chain/filter/router) must see every route it governs, including a
        # sibling context's, or its terminal deny closes a surface this session never sees.
        "composition_root_surfaces": [
            {k: v for k, v in s.items() if k in ("name", "context", "kind", "method", "path")}
            for s in (strategy.get("surfaces") or []) if isinstance(s, dict)
            and str(s.get("name", "")).strip()],
        "rules": [r for r in (strategy.get("rules") or []) if isinstance(r, dict)],
        "contexts_without_inbound": [c for c in (strategy.get("contexts_without_inbound") or [])
                                     if isinstance(c, dict)
                                     and str(c.get("context", "")).strip() == context],
        "persistence": {k: v for k, v in persistence.items()
                        if k in ("drivers", "storage_paradigm", "data_model", "queries",
                                 "migration_plan")} if owned else None,
        "observability": observability,
    }
    path = strategy_slice_path(slug, context)
    try:
        path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    except OSError as exc:
        return None, [f"strategy slice write failed: {exc}"]
    return path, []

def context_stem(context):
    """File-safe form of a bounded-context name (the strategy spells them in English)."""
    return "-".join(re.sub(r"[^a-z0-9]+", " ", str(context or "").lower()).split()) or "shared"

def phase2_slice_path(slug, context):
    return tmp_base() / f"{PHASE2_SLICE_PREFIX}{slug}-{context_stem(context)}.json"

def context_map_flows(slug, context):
    """The map's cross-boundary flows naming THIS context: the pre-decided contract
    vocabulary (who provides what to whom) that a drafting session needs to name a
    sibling's product correctly. Pure reader of the context map; [] when the map or
    its flows are absent. Nothing here is decided - the flows are phase-1.5's own
    records, joined by context name."""
    report = _read_json(context_map_path(slug)) or {}
    name = str(context or "").strip()
    out = []
    for flow in (report.get("cross_boundary_flows") or []):
        if not isinstance(flow, dict):
            continue
        involved = [str(c).strip() for c in (flow.get("contexts_involved") or [])]
        if name in involved:
            out.append(flow)
    return out


def context_draft_order(slug):
    """Bounded contexts in DRAFT order: context-map relationship edges point provider ->
    consumer, so a Kahn pass over them (ties broken by the strategy's own order) drafts
    every provider before its consumers. A cycle (or a map without relationships) keeps
    the strategy order for the remainder: the repair pass after the batch emit owns any
    pin a cycle made unavoidable."""
    contexts = strategy_contexts(slug)
    if not contexts:
        return []
    known = set(contexts)
    edges = {name: set() for name in contexts}
    indegree = {name: 0 for name in contexts}
    report = _read_json(context_map_path(slug)) or {}
    for entry in (report.get("context_map") or []):
        if not isinstance(entry, dict):
            continue
        up = str(entry.get("upstream", "")).strip()
        down = str(entry.get("downstream", "")).strip()
        if up in known and down in known and up != down and down not in edges[up]:
            edges[up].add(down)
            indegree[down] += 1
    order, remaining = [], dict(indegree)
    pool = [name for name in contexts if remaining[name] == 0]
    while pool:
        pick = min(pool, key=lambda name: contexts.index(name))
        pool.remove(pick)
        order.append(pick)
        for nxt in sorted(edges[pick], key=lambda name: contexts.index(name)):
            remaining[nxt] -= 1
            if remaining[nxt] == 0:
                pool.append(nxt)
    order.extend(name for name in contexts if name not in order)
    return order

def _duty_context(duty, rules, surfaces):
    """The bounded context a digest duty belongs to: the duty's own owner_context, else
    the surface of its rule row mapped through the strategy's surfaces table. None means
    UNATTRIBUTED - the first context's slice carries it (a duty nobody may claim is a
    duty nobody defends)."""
    owner = str(duty.get("owner_context") or "").strip()
    if owner:
        return owner
    entry = (rules.get(str(duty.get("spec_ref", ""))) or {}).get("entry") or {}
    surface = str(entry.get("surface") or "").strip()
    if surface:
        norm = norm_surface(surface)
        for s in surfaces:
            if isinstance(s, dict) and norm_surface(s.get("name")) == norm:
                ctx = str(s.get("context") or "").strip()
                if ctx:
                    return ctx
    return None

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
