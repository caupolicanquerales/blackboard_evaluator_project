"""plan_laws._security_laws: _strategy_language, _security_spec, _security_declared_ids, _security_secret_inventory, _unit_text ..."""
import sys
from importlib import import_module as _im
import json
import re
from pathlib import Path
import settings
import ddd
import tasks
import typed_fields
import telemetry
import test_gate
from plan_board import BUILD_MANIFEST_EXPORT, SCAFFOLD_EXPORT, load_index
from plan_wiring import OBSERVABILITY_SURFACES, _claim_norm, _closest_spelling, _config_canon, _config_entry_shape, _route_key, _route_prose, _signature_param_text, _unit_family, _z_has_table, _z_tables, enforcers_text
from ._vocab import (
    SECURITY_REF_RE,
    SECURITY_TOKEN_SECTIONS,
    SECURITY_TRACE_FIELDS,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
}


def _strategy_language(slug):
    # shared with the (k)/(m)/(n) plan rules - one strategy reader, one vocabulary key
    return tasks.strategy_language(slug)

def _security_spec(slug):
    """The domain's security spec, or None when the phase never wrote one (legacy board).

    Same literal as `ddd.SECURITY_SPEC_PREFIX`; the pairing is pinned by construction -
    the gauntlet writes the fixture through `ddd.security_spec_path` and this gate must
    read it back, so a rename on one side fails a case instead of quietly blinding the
    claim gate.
    """
    path = settings.COMPLETE_DIR / f"security-spec-{slug}.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None

def _security_declared_ids(spec):
    """Every entry id the spec declares (section tables + the secrets inventory)."""
    declared = set()
    for section in SECURITY_TOKEN_SECTIONS:
        for entry in spec.get(section) or []:
            if isinstance(entry, dict) and str(entry.get("id", "")).strip():
                declared.add(str(entry["id"]).strip())
    for entry in _security_secret_inventory(spec):
        if isinstance(entry, dict) and str(entry.get("id", "")).strip():
            declared.add(str(entry["id"]).strip())
    return declared

def _security_secret_inventory(spec):
    """The secrets inventory list, or [] when the section is malformed: a spec the
    security step wrote badly is refused by the step's own gate, never by a crash here."""
    secrets = spec.get("secrets")
    entries = secrets.get("inventory") if isinstance(secrets, dict) else None
    return entries if isinstance(entries, list) else []

def _unit_text(record):
    """The fields a stack-neutral gate may read off a unit: its prose and its pinned table -
    never the source it has not written yet."""
    hints = record.get("ast_hints") or {}
    # typed `security` claims ({ref, capability}) join the text a claim is searched in, so a
    # unit may state its duty as data instead of spelling `AZ-03 ... capability` in its intent
    typed = [f"{e.get('ref', '')} {e.get('capability', '')}"
             for e in (hints.get("security") if isinstance(hints.get("security"), list) else [])
             if isinstance(e, dict)]
    return " ".join([str(record.get(field, "")) for field in SECURITY_TRACE_FIELDS]
                     + [str(value) for value in hints.values() if isinstance(value, str)]
                     + typed)

def _inbound_units(units, surface_names=()):
    """Stage-2 entry adapters - the same reading rule (p) uses (layer or inbound prose),
    widened by y5 (2026-11-24 v4 live): an internal-call surface's consuming adapter IS the
    entry even at application layer - a law that only recognizes HTTP controllers gets
    layer-hacked around (the repair relabeled a consumer 'interface' while its package
    stayed /application/). y2 already makes the unit that NAMES a surface the entry; the
    detector follows the law it enforces."""
    return [unit for unit in units if unit.get("stage") == settings.TDD_STAGE
            and (str(unit.get("layer", "")) in ("interface", "api", "entry")
                 or tasks.INBOUND_RE.search(str(unit.get("intent", "")))
                 or any(n and n in ddd.norm_surface(str(unit.get("intent", "")))
                        for n in surface_names))]

def _pins(entry_unit, product_unit, by_id):
    """Does the entry unit carry the enforcing unit - by task id or by its exported type -
    in its own collaborator table, or depend on it (directly or through the graph)?
    The drain schedules ONLY on `dependsOn` (tdd_engine: unmet = deps - complete) and the
    tester writes assertions ONLY against pinned tables, so an enforcing unit the entry
    never pulls in can be gated and closed in the same wave as the surface it was meant to
    defend - after that surface's frozen test was written against a constructor with no
    guard in it, and the retrofit arrives too late to change the frozen pair."""
    deps = [dep for dep in (entry_unit.get("ast_hints") or {}).get("dependencies") or []
            if isinstance(dep, dict)]
    product_id = str(product_unit.get("id", ""))
    if product_id in {str(dep.get("task_id", "")) for dep in deps}:
        return True
    pinned_types = {str(dep.get("type", "")).strip().lower() for dep in deps}
    faces = {str(face).strip().lower()
             for face in [tasks.exported_product(product_unit), product_unit.get("export"),
                          *((product_unit.get("ast_hints") or {}).get("implements") or [])]
             if face}
    if faces & pinned_types:
        return True
    return tasks.depends_transitively(str(entry_unit.get("id", "")), product_id, by_id)

def _security_reach_errors(slug, spec, claims, by_id, seeds_out=None):
    """Gap B (2026-11-18): the claim gate proved a duty was CLAIMED, never that it was claimed
    BY THE UNIT THAT RUNS ON THE DEFENDED PATH. Three refusals, all field comparisons on the
    plan's own vocabulary (no source is read):

    (y1 IMPLANTATION) the claim must sit on a stage-2 unit: a duty named only in a tester's or
        an evaluator's prose is a duty no code ever implements;
    (y2 REACH) the unit that enforces a row must be reachable from the entry adapter that IS
        that row's surface - its collaborator table or its `dependsOn` - so the guard exists
        and is wired BEFORE the surface's frozen test is written and before its own close-out
        (the drain orders units only by `dependsOn`);
    (y3 ASSERTION AT THE SURFACE) that adapter's paired stage-1 test carries the row id and the
        cross-owner case: a permission rule proven only on the predicate's own unit test is a
        rule the request path never exercises (a role check that still fetches another tenant's
        row by id passes it, and that is the IDOR the spec forbids).

    The join key is the row's `surface` text, widened by any strategy surface whose name it
    carries: phase 1's `surfaces[].name` is what the architect is told to copy into both the
    row and the entry unit's intent, so a row matched to no inbound adapter is either a
    consumer/job/cli row (nothing to wire) or a plan that never named its surface. SURFACE
    OWNERSHIP closes that dodge: a declared surface no inbound unit carries is refused - the
    reach law needs the name, and a plan that hides the adapter hides the hole.
    """
    errors = []
    surfaces = [ddd.norm_surface(surface.get("name"))
                for surface in (ddd.strategy_surfaces(slug) or []) if isinstance(surface, dict)]
    rows = {str(row.get("id", "")).strip(): row for row in (spec.get("authorization_matrix")
            or []) if isinstance(row, dict)}
    units = [record for record in by_id.values()
             if str(record.get("project", "")) == slug and int(record.get("stage") or 0) >= 1]
    # y5 (2026-11-24 v4): the detector is widened by the DECLARED surface names - the
    # unit that names a surface IS its entry, whatever layer it lives at.
    inbound = _inbound_units(units, surfaces)
    testers = {}
    for unit in units:
        if int(unit.get("stage") or 0) != settings.TESTER_STAGE:
            continue
        mark = str(unit.get("id", "")).rsplit("-", 1)
        if len(mark) == 2:
            testers.setdefault(mark[1], []).append(unit)
    tester_by_id = {str(u.get("id")): u for ts in testers.values() for u in ts}
    for name in sorted(n for n in surfaces if n):
        # SURFACE OWNERSHIP: the reach law below needs a join, and a join needs the entry unit
        # to name its surface. A declared surface no inbound unit carries is therefore either
        # an unscheduled adapter or a plan that dodges the join by silence - both are the same
        # hole the step-log claim law killed (a promised boundary with no owner).
        if not any(name in ddd.norm_surface(_unit_text(unit)) for unit in inbound):
            errors.append(
                f"{slug}: surface {name!r} is declared by phase 1 and named by NO inbound unit "
                "of the plan - schedule the adapter that IS this surface (its intent carries the "
                "strategy's `surfaces[].name` verbatim), or the surface ships unwired and "
                "unauthorized while every per-unit gate stays green")
    for rid, row in sorted(rows.items()):
        row_text = ddd.norm_surface(row.get("surface"))
        names = {name for name in (row_text,) if name}
        names |= {name for name in surfaces
                  if name and (name in row_text or row_text in name)}
        if not names:
            continue
        matched = [unit for unit in inbound
                   if any(name in ddd.norm_surface(_unit_text(unit)) for name in names)]
        if not matched:
            continue  # no inbound adapter claims this surface: nothing on the path to wire
        claim = claims.get(rid)
        if not claim:
            continue  # (closure) already refused above
        implementers = [record for record in claim["records"]
                        if int(record.get("stage") or 0) == settings.TDD_STAGE]
        if not implementers:
            errors.append(
                f"{slug}: security duty {rid} is claimed only by "
                f"{sorted(str(record.get('id', '?')) for record in claim['records'])} - a test "
                "or refactor task carries no implementation: name the token in the stage-2 unit "
                "that ENFORCES it, or the duty ships as a comment")
            continue
        wired = [entry for entry in matched if any(_pins(entry, unit, by_id)
                                                   for unit in implementers)]
        # COVERAGE: the law guards the REQUEST PATH, not the text. An inbound unit that sits
        # DOWNSTREAM of a wired entry rides that entry's guard: the path enters at the wired
        # unit, passes the enforcement there, and only then delegates along its dependency
        # graph - the collaborator never runs unwarded. Demanding such a unit pin the
        # enforcer BACK asks for a cycle (the adapter already depends on the guard), an
        # undeliverable line no repair session can lawfully silence - the shape that storms
        # the emit: a unit that merely names the defended surface in its intent gets matched
        # as an entry and burns every round on a fix whose only legal shape would reorder
        # the drain against itself.
        wired_ids = {str(entry.get("id")) for entry in wired}
        for entry in [item for item in matched if item not in wired]:
            eid = str(entry.get("id"))
            # reached = downstream on the dependency graph OR directly in a wired entry's
            # collaborator table (the two edges the drain and the tester actually read).
            if any(str(dep.get("task_id", "")) == eid
                   for wid in wired_ids
                   for dep in ((by_id.get(wid, {}).get("ast_hints") or {})
                               .get("dependencies") or [])
                   if isinstance(dep, dict)) \
                    or any(tasks.depends_transitively(wid, eid, by_id)
                           for wid in wired_ids):
                continue          # reached from a wired entry: the guard precedes it
            errors.append(
                f"{slug}: surface {row.get('surface')!r}: {rid} is enforced by "
                f"{sorted(str(unit.get('id')) for unit in implementers)} but the entry unit "
                f"{entry.get('id')} neither pins that unit in `ast_hints.dependencies` nor "
                "depends on it - the drain orders units ONLY by `dependsOn` and the tester "
                "writes assertions ONLY against pinned tables, so this surface is implemented, "
                "gated and closed with no guard on its path (and the guard arrives, if at all, "
                "as a retrofit that can no longer change the frozen pair). Wire the enforcing "
                "unit into the entry unit's contract, or put the predicate on the unit that "
                "does the lookup")
        for entry in wired:
            mark = str(entry.get("id", "")).rsplit("-", 1)
            typed_pair = tester_by_id.get(str(entry.get("pairs") or "").strip())
            pair = [typed_pair] if typed_pair is not None \
                else (testers.get(mark[-1], []) if len(mark) == 2 else [])
            # STRICT_TYPED_FIELDS: the pair carries a `test_rows` entry {ref: rid, case:
            # cross-owner}; the CROSS_OWNER prose scraper is gone.
            typed_row = any(isinstance(e, dict) and str(e.get("ref", "")).strip() == rid
                            and e.get("case") in settings.TEST_ROW_CASES
                            for tester in pair for e in typed_fields.typed_list(tester, "test_rows"))
            if not typed_row:
                if seeds_out is not None:
                    # The refusal's remedy is FULLY SPECIFIED here - the ref, the case and
                    # the paired tester are all known - so hand the same tuple to the
                    # engine's binding pass (plan_wiring.bind_cross_owner_test_rows): rows
                    # Python can add are not plan defects, and a repair session billed to
                    # copy a table entry is the storm shape - one session per enforcement
                    # pair per round, the emit never landing.
                    for tester in pair:
                        if isinstance(tester, dict) and tester.get("id"):
                            seeds_out.append((str(tester["id"]), rid))
                errors.append(
                    f"{slug}/{entry.get('id')}: {rid} is enforced on the request path but the "
                    "paired stage-1 test never carries the row and its CROSS-OWNER case - add "
                    f"`ast_hints.test_rows` [{{ref: {rid}, case: cross-owner}}] (a valid "
                    "identifier owned by someone else, refused) - the spec's `test_duty` is "
                    "asserted AT the lookup: a permission rule proven only on its own unit test "
                    "is a rule no request ever meets")
    return errors

def _security_claim_errors(staged, index, seeds_out=None):
    """SECURITY DUTY CLAIM COVERAGE - the same completeness hole the step-log gate closed,
    one artifact later. The security spec tables what must hold; if the decomposition never
    claims a duty, that rule exists in no unit, ships in no code, and every per-unit gate
    stays green. An unclaimed authorization rule is an unenforced one.
    Two layers, both stack-neutral token comparisons (no source is ever read):
    (closure) every duty's `spec_ref` must appear as a token in at least one task of that
     domain - naming a duty is what schedules it;
    (mapping) and the claiming task must also carry the duty's `capability` token, because a
     bare `AZ-03` is a citation, not a realization: the requirement and the thing that holds it
     travel together, or the duty is only decorated. The engine never checks WHICH mechanism the
     architect chose - that judgment belongs to the tech-stack skill, and a stack-neutral validator
     naming frameworks would be the leak this whole phase exists to prevent;
    (fabrication) a token shaped like a spec entry that the spec does not declare is refused
     too: one plan, one vocabulary.
    The placement layer that coverage alone cannot see ((y1) implantation, (y2) reach,
    (y3) assertion at the surface) lives in `_security_reach_errors`.
    Three deliberate skips, each blocking a refusal no agent could answer:
    (a) the domain has no spec file - boards that never ran the phase;
    (b) the batch stages no application task - the scaffold and the database step emit
     stage 0 only, and a stage-0 session cannot claim a decomposition duty;
    (c) the project has no stage-2 unit on the board yet - demanding claims before
     decomposition exists is the phase-order hole that burned an architect's whole budget
     on 2026-11-16 09:50.
    """
    errors = []
    projects = {str(t.get("project", "")) for t in staged if t.get("project")}
    if not any(int(record.get("stage") or 0) >= 1 for record in staged):
        return errors  # skip (b): a stage-0 emit answers no decomposition duty
    by_id = {}
    for record in list(index.values()) + list(staged):
        if isinstance(record, dict) and record.get("id"):
            by_id[str(record["id"])] = record
    for slug in sorted(projects):
        spec = _security_spec(slug)
        if spec is None:
            continue  # skip (a)
        declared = _security_declared_ids(spec)
        # spec_ref -> the capability tokens its duties say must hold. A claim without one of
        # them is a token pasted onto a unit: the duty was "covered" and nothing was mapped.
        duty_caps = {}
        row_caps = {}
        for duty in (spec.get("duties") or []):
            if not isinstance(duty, dict):
                continue
            ref = str(duty.get("spec_ref", "")).strip()
            if ref:
                capability = str(duty.get("capability", "")).strip()
                duty_caps.setdefault(ref, set())
                if capability:
                    duty_caps[ref].add(capability)
                # (row layer) a row discharged THROUGH this duty's `covers` inherits its
                # capability: the row-level claim map accepts the covering duty's token
                # as the row's mapping evidence.
                row_caps.setdefault(ref, duty_caps[ref])
                for cid in (str(x).strip() for x in (duty.get("covers") or [])):
                    if cid:
                        row_caps.setdefault(cid, set())
                        if capability:
                            row_caps[cid].add(capability)
        if not any(str(record.get("project", "")) == slug
                   and int(record.get("stage") or 0) == settings.TDD_STAGE
                   for record in by_id.values()):
            continue  # skip (c): decomposition has not landed yet (see docstring)
        claims, fabricated = {}, {}
        for record in by_id.values():
            if str(record.get("project", "")) != slug or int(record.get("stage") or 0) < 1:
                continue
            text = _unit_text(record)
            for token in SECURITY_REF_RE.findall(text):
                if token in declared:
                    claim = claims.setdefault(token, {"owners": set(), "mapped": False,
                                                      "records": []})
                    claim["owners"].add(str(record.get("id", "?")))
                    claim["records"].append(record)
                    caps = duty_caps.get(token) or set()
                    if not caps or any(cap in text for cap in caps):
                        claim["mapped"] = True
                else:
                    fabricated.setdefault(token, []).append(str(record.get("id", "?")))
        for token in sorted(set(duty_caps) - set(claims)):
            errors.append(
                f"{slug}: security duty {token} is claimed by NO unit - name the token in the "
                "enforcing unit's intent (the unit that owns its `unit_kind`: see the mechanism "
                "table), and its tester asserts the permitted, denied and cross-owner cases. Where "
                "the stack realizes nothing, the duty still needs its home - the CONFIG unit for "
                "custody/lifetime facts, the store or domain unit for identifier and crypto shapes; "
                "a reported risk never substitutes for a claiming unit (this session has no write "
                "path to the spec: if the spec itself is wrong, stop and re-run the security phase "
                "for this domain with the strategy amended)")
        # (row layer 2026-11-26, measured live: 3 of 8 authorization rows unclaimed while every
        # duty was) duty-level closure has a hole: a row discharged only through another duty's
        # `covers` is scheduled at SPEC level but never SPOKEN in the plan - the surface unit then
        # carries neither the row id, nor its capability, nor the row's own test_duty cases.
        # Authorization rows are the IDOR law made concrete: an unspoken row ships untested.
        for row in (spec.get("authorization_matrix") or []):
            if not isinstance(row, dict):
                continue
            rid = str(row.get("id", "")).strip()
            if not rid:
                continue
            if rid not in claims:
                cases = str(row.get("test_duty", "")).strip()
                errors.append(
                    f"{slug}: authorization row {rid} (surface {str(row.get('surface'))!r}) is "
                    "claimed by NO unit - duty coverage is not scheduling: the unit that IS this "
                    "row's surface entry spells the row id beside the capability of the duty that "
                    "discharges it"
                    + (f", and its paired tester asserts the row's test_duty: {cases[:140]}"
                       if cases else ""))
            elif row_caps.get(rid) and not claims[rid]["mapped"] and not any(
                    any(cap in _unit_text(rec) for cap in row_caps[rid])
                    for rec in claims[rid]["records"]):
                errors.append(
                    f"{slug}: authorization row {rid} is cited without the capability of any duty "
                    f"that discharges it ({sorted(row_caps[rid])}) - spell the capability token "
                    "beside the mechanism in the enforcing unit (rule (y1))")
        for token in sorted(claims):
            caps = duty_caps.get(token) or set()
            if caps and not claims[token]["mapped"]:
                errors.append(
                    f"{slug}: security duty {token} is claimed by {sorted(claims[token]['owners'])} "
                    f"without the capability its duty names ({sorted(caps)}) - a bare token is a "
                    f"citation, not a mapping: spell the capability beside the concrete mechanism "
                    f"the active tech-stack skill provides, in that unit's intent")
        for token, owners in sorted(fabricated.items()):
            errors.append(
                f"{slug}: unit(s) {sorted(set(owners))} name security entry {token} the spec never "
                f"declares - fix the plan or the spec, never both silently")
        errors.extend(_security_reach_errors(slug, spec, claims, by_id, seeds_out))
    return errors

def security_cross_owner_seeds(staged, index):
    """Run the claim law once and return its FULLY-SPECIFIED y3 remedies as
    [(tester_id, row_ref)]: the same loop `_security_reach_errors` already judges,
    handing its own remedy to the caller instead of only to the refusal text. This is
    not a second law - one detection, one remedy, no drift - and it lets
    `plan_wiring.bind_cross_owner_test_rows` close the bookkeeping in the drafts at
    zero sessions. A y3 gap with NO paired tester on the board is a real plan defect:
    it never lands in this list, the ERR stands, and the routed repair rounds own it."""
    seeds = []
    _security_claim_errors(staged, index, seeds_out=seeds)
    return seeds

def _planning_claim_lines(slug, units):
    """Unclaimed performance/AI duties for one domain, read over `units` (all records of
    the project the caller can see). The claim law is the (y1) FORM - the pair (spec_ref +
    capability) VERBATIM inside one STAGE-2 unit's text - and deliberately not (y2)/(y3):
    a load-shed or a model-port duty has no surface-reach geometry the way an ownership
    predicate does, and inventing one would refuse lawful placements. Phase-order hole
    (V6b doctrine): until the domain has any stage-2 unit, nothing is demanded.
    A spec the phase never wrote is not this gate's subject (the pipeline already stops
    on a missing mandatory spec; an AI spec is optional by directive)."""
    lines = []
    for label, path in (("performance", ddd.performance_spec_path(slug)),
                        ("AI", ddd.ai_spec_path(slug))):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(spec, dict):
            continue
        duties = [duty for duty in (spec.get("duties") or []) if isinstance(duty, dict)]
        stage2 = [u for u in units if int(u.get("stage") or 0) == settings.TDD_STAGE]
        if not duties or not stage2:
            continue
        for duty in duties:
            ref = str(duty.get("spec_ref", "")).strip()
            cap = str(duty.get("capability", "")).strip()
            if not ref or not cap:
                continue
            claimed = any(ref in _unit_text(unit)
                          and re.search(r"\b" + re.escape(cap) + r"\b", _unit_text(unit))
                          for unit in stage2)
            if not claimed:
                lines.append(
                    f"{slug}: {label} duty {ref} ({cap}) is claimed by no stage-2 unit - "
                    "the plan cannot discharge a rule it was never shown: copy spec_ref and "
                    "capability VERBATIM into the intent of the unit that enforces it (the "
                    "claim law of the (y) family; the machine enforces the claim, the "
                    "placement stays the architect's) - if this spec arrived after its "
                    f"decomposition, relaunch with --replan {slug}")
    return lines

def planning_claim_gaps(slug):
    """One domain's unclaimed performance/AI duties OVER THE LIVE BOARD (same reading the
    emit gate applies, same role `security_claim_gaps` plays for the security spec)."""
    index = load_index()
    units = [record for record in index.values()
             if isinstance(record, dict) and str(record.get("project", "")) == slug]
    return _planning_claim_lines(slug, units)

def security_claim_gaps(slug):
    """One domain's security-claim gaps OVER THE LIVE BOARD (queue + complete; quarantined
    records are invisible, exactly as the drain sees them).

    Same reading `_security_claim_errors` applies to an emit batch, so the pipeline can
    answer a question the emit gate structurally cannot: is a spec that arrived AFTER its
    decomposition actually discharged? [] means every duty is claimed, implemented,
    reachable from the surface it defends, and asserted at that surface.
    """
    index = load_index()
    live = [record for record in index.values()
            if isinstance(record, dict) and str(record.get("project", "")) == slug]
    return _security_claim_errors(live, index)

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
