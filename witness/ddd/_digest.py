"""ddd._digest: phase2_stack_tables, tmp_base, phase2_digest_path, _digest_rule_index, _digest_table_rows ..."""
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
    BUILD_COORDINATES_RE,
    PHASE2_DIGEST_PREFIX,
    PHASE2_SLICE_PREFIX,
    PHASE2_TABLES,
    ROOT_CONTEXT,
    STRATEGY_SLICE_PREFIX,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_read_json': '_paths',
    'strategy_contexts': '_paths',
    'strategy_for': '_paths',
    'context_draft_order': '_planning',
    'context_stem': '_planning',
    '_waiver_note': '_waiver',
}


def phase2_stack_tables(slug):
    """Map each spec phase to the PLANNED stack's mapping table (2026-11-24): reading
    PHASE2_TABLES unconditionally injects Spring rows and Spring build_coordinates into a
    Python/TypeScript digest - wrong-stack facts wearing plan-fact clothes, exactly what the
    planner then copies VERBATIM into intents. Resolution mirrors the brief's stack-skill
    law: an architect directory `<token>-<phase>-architect` whose token shares a prefix with
    the strategy's framework (or language) family. A stack without mapping tables resolves
    to None per phase - the digest then states the honest shape (no table, every duty
    listed under `unmapped_duties`, `build_coordinates` EMPTY, never absent: a key that
    sometimes exists is a field every session must hunt to disprove). A strategy with no
    tech_stack at all (legacy boards, pre-split fixtures) keeps today's default map."""
    default = {p: PHASE2_TABLES.get(p) for p in _spec_phase_prefixes()}
    stack = stack_table(strategy_for(slug) or {})
    fw = re.findall(r"[a-z]+", str(stack.get("framework") or "").strip().lower())
    lg = re.findall(r"[a-z]+", str(stack.get("language") or "").strip().lower())
    if not fw and not lg:
        return default
    arch = settings.SKILLS_DIR / "tech-stack-architect"
    stems = sorted(d.name for d in arch.iterdir() if d.is_dir()) if arch.is_dir() else []
    _arch_rel = f"{settings.SKILLS_REL}/tech-stack-architect"
    out = {}
    for prefix in _spec_phase_prefixes():
        phase = prefix.replace("-spec-", "")
        hit = None
        for stem in stems:
            if not stem.endswith(f"-{phase}-architect"):
                continue
            token = stem.split("-")[0]
            fams = [t for t in (fw[0] if fw else "", lg[0] if lg else "") if t]
            if any(f == token or f.startswith(token) or token.startswith(f) for f in fams):
                hit = f"{_arch_rel}/{stem}/SKILL.md"
                break
        out[prefix] = hit
    return out


def _spec_phase_prefixes():
    """The spec phases are the CONTRACT REGISTRY's keys (one home): a fourth spec
    role registers a contract and immediately gets its table resolution, its digest
    row and its gaps list - no second list to update, no silent omission (2026-12-04
    audit: the loop iterated a spring-path dict, so the phase set was a by-product
    of the default map rather than the law that defines it). Lazy import:
    spec_contracts imports ddd."""
    import spec_contracts
    return [f"{c.artifact_prefix}-" for c in spec_contracts.iter_contracts()]

def tmp_base():
    """The scratch-channel root: ONE source of truth for every planning file. Reads
    settings at call time (a module constant would freeze the path before an isolated
    world re-points it)."""
    return Path(getattr(settings, "TMP_BASE", "/tmp"))

def phase2_digest_path(slug):
    """Same scratch channel the drafts use (edit grants already cover it; the repo
    stays clean)."""
    return tmp_base() / f"{PHASE2_DIGEST_PREFIX}{slug}.json"

def _digest_rule_index(spec, sections):
    """id -> (section, entry) for every rule row a duty may reference in this spec."""
    index = {}
    for label, entries in sections:
        if label == "secrets.inventory":
            entries = ((spec.get("secrets") or {}).get("inventory") or [])
        elif label == "workload.entries":
            entries = ((spec.get("workload") or {}).get("entries") or [])
        else:
            entries = spec.get(label) or []
        for entry in entries:
            if isinstance(entry, dict) and str(entry.get("id", "")).strip():
                index[str(entry["id"]).strip()] = (label, entry)
    return index

def _digest_table_rows(table_path, wanted_tokens, wanted_kinds):
    """The mapping table (the first pipe table whose header names a token/family column AND
    a unit column) reduced to rows a duty actually claims. Returns None when no such table
    parses - the architect must then read the file itself, and the digest says so.
    The mapping table is a CARRIER (source tree), not board state: resolve it against this
    module's repository root, so a rebased settings.ROOT (gauntlet sandbox) cannot starve
    the digest - the specs it joins remain board paths.

    Each kept row carries its own token/kind sets (2026-11-20): the digest attaches the
    MATCHED row to the duty that asked for it, so the planner copies a mechanism without
    ever opening the table - the reading is Python's, the mapping stays the architect's."""
    repo_base = Path(__file__).resolve().parents[2]
    try:
        lines = (repo_base / table_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    table, best = [], None
    for line in lines + [""]:
        if line.startswith("|"):
            cells = [c.strip().strip("`*") for c in line.strip().strip("|").split("|")]
            if set("".join(cells)) <= set("-: ") or not any(cells):
                continue
            table.append(cells)
            continue
        if table:
            head = " ".join(c.lower() for c in table[0])
            if ("token" in head or "family" in head) and "unit" in head:
                best = table
                break
            table = []
    if best is None:
        return None
    header, rows, seen_tokens, seen_kinds = best[0], [], set(), set()
    head = " ".join(c.lower() for c in header)
    by_token = "family" not in head  # security/AI tables key rows on the token cell;
    # the performance table keys on unit_kind (its first cell is a family LABEL, never a token)
    for cells in best[1:]:
        # mapping tables may merge several tokens in one cell ("a / b") or several
        # unit kinds ("x + y") - match on the split members, not the whole cell
        keys = {t.strip().strip("`*").lower() for t in re.split(r"[/,]", cells[0]) if t.strip()}
        kind_cell = cells[1] if len(cells) > 1 else ""
        kinds = {k.strip().strip("`*").lower() for k in re.split(r"[+,/]", kind_cell) if k.strip()}
        hit = bool(keys & wanted_tokens) if by_token else bool(kinds & wanted_kinds)
        if hit:
            rows.append({"cells": cells, "tokens": sorted(keys), "kinds": sorted(kinds)})
            seen_tokens |= keys
            seen_kinds |= kinds
    return {"table": table_path, "header": header, "rows": rows,
            "seen_tokens": seen_tokens, "seen_kinds": seen_kinds}

def _digest_duty_row(table_info, duty):
    """The one mapping-table row a duty claims: the FIRST kept row whose TOKEN set
    contains the duty's capability. Kind never matches: a shape (policy-adapter, validator)
    is shared by many rows, so a shape-match borrows some other duty's mechanism - the
    planner is then FAITHFULLY copying poison the digest manufactured (2026-11-24 seed-002
    v2: SI-03 `append-only-write`, unit_kind policy-adapter, was handed the `scope-check`
    row's `hasAuthority("SCOPE_...")` mechanism because the shape matched; the security
    chain task shipped claiming append-only with an authorization mechanism). None is
    honest - the duty appears in `unmapped_duties` and only THAT sends the architect to
    the raw table, where an absent token is a reported flow defect."""
    if table_info is None:
        return None
    cap = str(duty.get("capability", "")).strip().lower()
    for row in table_info["rows"]:
        if cap in row["tokens"]:
            return row
    return None

def _digest_build_coordinates(table_path):
    """The table's Build-coordinates pipe rows, extracted ONCE per spec phase (2026-11-20):
    a coordinate the scaffold lacks becomes the ONE lawful stage-0 manifest task, and the
    planner must be able to schedule it without opening the table - the coordinates are
    plan inputs, not prose. [] when the table has no such section or is unreadable."""
    repo_base = Path(__file__).resolve().parents[2]
    try:
        text = (repo_base / table_path).read_text(encoding="utf-8")
    except OSError:
        return []
    match = BUILD_COORDINATES_RE.search(text)
    if not match:
        return []
    rows, started = [], False
    for line in text[match.end():].splitlines():
        if line.startswith("|"):
            started = True
            cells = [c.strip().strip("`*") for c in line.strip().strip("|").split("|")]
            if set("".join(cells)) <= set("-: ") or not any(cells):
                continue
            if cells[0].lower().startswith("coordinate"):
                continue
            rows.append(cells)
        elif started:
            break
        # a '#' line before the first pipe is the header's comment continuation - keep scanning
    return rows

def write_phase2_digest(slug):
    """Build /phase2-digest-<slug>.json for the architect's tasks phase. Returns (path,
    problems): a digest is only lawful when EVERY claimed capability found its table row
    set or was listed as a gap, and a duty whose spec_ref/covers id resolves to nothing
    here is a spec the emit gate would refuse later - surface it now, not in the session."""
    strategy = strategy_for(slug)
    if strategy is None:
        return None, [f"no readable execution strategy for {slug}"]
    sections = {
        "security": ("authorization_matrix", "invariants", "data_classification",
                     "trust_boundaries", "secrets.inventory", "principals"),
        "performance": ("workload.entries", "budgets", "invariants", "assumptions"),
        "ai": ("capabilities", "invariants", "model_roles"),
    }
    problems, duties, mechanisms, specs, rules = [], [], {}, {}, {}
    build_coordinates = {}
    stack_tables = phase2_stack_tables(slug)
    for phase, prefix in (("security", "security-spec-"),
                          ("performance", "performance-spec-"),
                          ("ai", "ai-spec-")):
        path = settings.COMPLETE_DIR / f"{prefix}{slug}.json"
        specs[phase] = "present" if path.is_file() else \
            ("waived" if phase == "security" and _waiver_note(slug)[0] else "absent")
        if not path.is_file():
            continue
        spec = _read_json(path)
        if spec is None:
            problems.append(f"{path.name} is not readable JSON")
            continue
        table_path = stack_tables.get(prefix)
        index = _digest_rule_index(spec, [(k, None) for k in sections[phase]])
        phase_duties = [d for d in (spec.get("duties") or []) if isinstance(d, dict)]
        wanted_tokens = {str(d.get("capability", "")).strip().lower() for d in phase_duties}
        wanted_kinds = {str(d.get("unit_kind", "")).strip().lower() for d in phase_duties}
        table = _digest_table_rows(table_path, wanted_tokens, wanted_kinds) if table_path else None
        gaps = []
        if table_path is None:
            # no mapping table exists for the PLANNED stack (2026-11-24): every duty of this
            # phase is an honest unmapped gap rather than another stack's rows copied into
            # this plan; not a digest problem - the planner reports the flow defect per its
            # brief ("no tables listed => reported gap for phase 1").
            gaps = sorted(f"{d.get('spec_ref')}:{str(d.get('capability', '')).strip().lower()}/"
                          f"{str(d.get('unit_kind', '')).strip().lower()}" for d in phase_duties)
            mechanisms[phase] = {"table": None, "header": None, "rows": []}
        elif table is None:
            problems.append(f"{path.name}: mapping table {table_path} unreadable - "
                            "the architect must read it directly")
        else:
            for duty in phase_duties:
                cap = str(duty.get("capability", "")).strip().lower()
                kind = str(duty.get("unit_kind", "")).strip().lower()
                if cap not in table["seen_tokens"]:
                    gaps.append(f"{duty.get('spec_ref')}:{cap}/{kind}")
            mechanisms[phase] = {"table": table["table"], "header": table["header"],
                                 "rows": table["rows"]}
        coordinates = _digest_build_coordinates(table_path) if table_path else []
        if coordinates:
            build_coordinates[phase] = {"table": table_path, "rows": coordinates}
        if gaps:
            mechanisms.setdefault(phase, {"table": table_path, "rows": []})
            mechanisms[phase]["unmapped_duties"] = sorted(gaps)
        for duty in phase_duties:
            ref = str(duty.get("spec_ref", "")).strip()
            entry = index.get(ref)
            if entry is None:
                problems.append(f"{path.name} duty {ref}: spec_ref resolves to no rule row here")
            covered = []
            for cid in (duty.get("covers") or []):
                cid = str(cid).strip()
                centry = index.get(cid)
                if centry is None:
                    problems.append(f"{path.name} duty {ref}: covers id {cid!r} resolves to no rule row")
                    continue
                covered.append(cid)
                if cid not in rules:
                    rules[cid] = {"section": centry[0], "entry": centry[1]}
            if ref in index and ref not in rules:
                rules[ref] = {"section": entry[0], "entry": index[ref][1]}
            row = _digest_duty_row(table, duty)
            duties.append({"spec": phase, "spec_ref": ref,
                           "obligation": duty.get("obligation"),
                           "capability": duty.get("capability"),
                           "unit_kind": duty.get("unit_kind"),
                           "owner_context": duty.get("owner_context") or None,
                           "covers": covered,
                           # 2026-11-20: the mechanism travels WITH the duty - the planner
                           # copies cells[3]/cells[4] (identifier, key) from here and never
                           # opens the table unless this duty is listed under unmapped_duties.
                           "table_row": {"header": (table or {}).get("header"),
                                         "cells": (row or {}).get("cells")} if row else None})
    persistence = strategy.get("persistence") or {}
    contexts = strategy_contexts(slug)
    # COMMITMENTS channel (2026-11-26): the strategy's risk lines split by VOICE.
    # "accepted:" lines are exposures the plan chose to live with - documentation,
    # never work. Every other line is a COMMITMENT the map adjudicated and phase 1
    # accepted (an ordering, a fallback, a serialization): decomposition must land it
    # on an enforcing unit or report it as a phase-1 gap. Carried on the digest - the
    # session's own input - because DG6's audit rightly keeps the whole strategy file
    # out of the slices, while a decision no unit carries ships as prose.
    _risk_lines = [str(r).strip() for r in (strategy.get("risks") or []) if str(r).strip()]
    digest = {
        "slug": slug,
        "specs": specs,
        "commitments": [r for r in _risk_lines if not r.lower().startswith("accepted:")],
        "surfaces": strategy.get("surfaces") or [],
        "bounded_contexts": contexts,
        "draft_order": context_draft_order(slug),
        "data_model": persistence.get("data_model") or [],
        "observability": strategy.get("observability") or {},
        "duties": duties,
        "rules": rules,
        "mechanisms": mechanisms,
        "build_coordinates": build_coordinates,
    }
    path = phase2_digest_path(slug)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(digest, indent=1), encoding="utf-8")
    except OSError as exc:
        problems.append(f"digest write failed: {exc}")
    # stale slices of SUPERSEDED context names must not linger (2026-11-20 audit: /tmp
    # held slices of two contexts this board no longer has - a wrong-path read could
    # have loaded a dead generation's duties)
    keep = {context_stem(c) for c in digest["draft_order"]} | {context_stem(ROOT_CONTEXT)}
    for prefix in (PHASE2_SLICE_PREFIX, STRATEGY_SLICE_PREFIX):
        for stale_slice in tmp_base().glob(f"{prefix}{slug}-*.json"):
            stem = stale_slice.name[len(prefix) + len(slug) + 1:-len(".json")]
            if stem not in keep:
                stale_slice.unlink(missing_ok=True)
    return path, problems

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
