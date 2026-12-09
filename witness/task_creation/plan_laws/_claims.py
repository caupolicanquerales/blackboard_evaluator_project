"""plan_laws._claims: _steplog_claim_errors, _z3_prose_problems, _shared_literal_errors"""
import sys
from importlib import import_module as _im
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
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
# dotted lowercase identifier named right after a counting verb - shape, not vendor
PROSE_METER_RE = re.compile(
    r"\b(?:counts|increments)\s+([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_-]+){1,})\b", re.I)
_SIB = {
    '_perf_budget_closure_errors': '_closure_laws',
}


def _steplog_claim_errors(staged, index):
    """STRATEGY OBSERVABILITY FLOOR + STEP-LOG CLAIM COVERAGE (2026-11-13, two layers of
    the same live failure). The execution strategy promised 5 step logs, phase 2 claimed
    none, the delivered code logged nothing - and every gate stayed green, because all
    validators check consistency and none checked completeness. Layer 1 (the FLOOR):
    every executable context's strategy MUST carry the complete observability surface -
    correlation key, step logs, audit records, named metrics, export - UNCONDITIONALLY,
    whether or not the business description asked for auditing or visibility; a strategy
    without the floor is refused before claims are even read (the old version SKIPPED
    silent strategies, which was the loophole one layer deeper). Layer 2 (the CLAIMS):
    every step_logs entry must be claimed VERBATIM (normalized exact text) by exactly ONE
    stage-2 task; unowned entries, double claims and off-plan claims are refused naming
    the string. Boards whose project has NO strategy file (legacy, unknown stacks) still
    skip - coverage cannot be demanded of a plan that never went through phase 1.

    Layer 2 only applies once the project HAS stage-2 tasks on the board (queue or staged
    batch). The pipeline schedules the stage-0 scaffold task in phase 1, BEFORE any
    decomposition exists - demanding claims there is a phase-order hole no agent can fix:
    live 2026-11-16 09:50 the architect burned 19 calls (budget 12) chasing an impossible
    refusal on T0 and the run died `[fatal] no scaffold task`. Coverage is not lost: the
    FIRST stage-2 emit for the slug re-runs this gate over the whole board and refuses an
    incomplete decomposition (pinned by V1/V6)."""
    errors = []
    projects = {str(t.get("project", "")) for t in staged if t.get("project")}
    for slug in sorted(projects):
        file = settings.COMPLETE_DIR / f"execution-strategy-{slug}.json"
        if not file.is_file():
            continue
        try:
            strategy = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        obs = strategy.get("observability")
        if not isinstance(obs, dict) or not obs:
            errors.append(
                f"{slug}: the execution strategy carries NO `observability` object - the "
                "audit + step-log floor is UNCONDITIONAL for every executable context: "
                "correlation key, step logs, audit-trail records, named metrics and the "
                "export surface are planned whether or not the business description asked "
                "for them; a service nobody can audit or observe at runtime is a "
                "compliance hole no later gate can see - write the strategy first")
            continue
        missing = [surface for surface in OBSERVABILITY_SURFACES if not obs.get(surface)]
        if missing:
            errors.append(
                f"{slug}: the strategy's observability object is missing the mandatory floor "
                f"surfaces {missing} - all five (correlation_key, step_logs, audit_trail, "
                "metrics, export) are required: an incomplete promise becomes incomplete "
                "code (2026-11-13: 5 step logs planned, 0 owned, 0 logged, all gates green)")
            continue
        # BOTH strategy spellings flatten (tasks.step_log_entries): the per-context
        # dict is what agent-strategy-architect actually writes - the list-only reader
        # let a dict floor skip the whole completeness law (2026-11-20, V9)
        entries = tasks.step_log_entries(obs.get("step_logs"))
        wanted = {}
        for entry in entries:
            key = _claim_norm(entry)
            if key:
                wanted.setdefault(key, str(entry).strip())
        if not wanted:
            continue
        claims = {}
        by_id = {}
        for record in list(index.values()) + list(staged):
            if isinstance(record, dict) and record.get("id"):
                by_id[str(record["id"])] = record
        if not any(str(r.get("project", "")) == slug
                   and int(r.get("stage") or 0) == settings.TDD_STAGE
                   for r in by_id.values()):
            continue  # phase-order hole: decomposition has not landed yet (see docstring)
        for record in by_id.values():
            if (str(record.get("project", "")) != slug
                    or int(record.get("stage") or 0) != settings.TDD_STAGE):
                continue
            for entry in ((record.get("observability") or {}).get("step_logs") or []):
                key = _claim_norm(entry)
                if key:
                    claims.setdefault(key, []).append(str(record.get("id", "?")))
        for key, entry in wanted.items():
            owners = claims.get(key) or []
            if not owners:
                errors.append(
                    f"{slug}: step log '{entry}' is promised by the execution strategy but "
                    "claimed by NO stage-2 unit - an unowned step log is a log line that "
                    "will never exist: add it VERBATIM to exactly one unit's "
                    "`observability.step_logs` (its coder logs it, its tester asserts it)")
            elif len(owners) > 1:
                errors.append(
                    f"{slug}: step log '{entry}' claimed by {sorted(set(owners))} - exactly "
                    "one owner: the class that crosses that boundary")
        for key, owners in claims.items():
            if key not in wanted:
                errors.append(
                    f"{slug}: unit(s) {sorted(set(owners))} claim step log '{key}' the "
                    "execution strategy never planned - fix the plan or the claim")
    return errors

def _z3_prose_problems(records, floor):
    """(z3) prose-vs-own-table, a PER-RECORD join (route-shaped and floor-meter
    literals a unit spells but its own table omits). Extracted 2026-11-25 so LINT says
    it inside the session's budget; the batch keeps calling it (one body, two tiers).

    (2026-11-25 cold5 livelaw fix) For a STAGE-1 record the remedy points at the
    code-side twin, never the record's own table: mirror_pair_tables rewrites every
    test-side table from the code side at claim AND at every emit revalidation - an
    edit typed onto T1 is deleted before the repair sees the next verdict, so the
    refusal looped until the no-op guard fatals a healthy board (cold5: the repair
    DID table 'telemetry.ingest.samples' on T1-025 and the mirror ate it). The
    repairable home of a stage-1 table is its stage-2 twin."""
    twins = {}
    for rec in records:
        if isinstance(rec, dict) and int(rec.get("stage") or 0) in (1, 2):
            twins.setdefault(_unit_family(rec), {})[int(rec["stage"])] = rec
    errors = []
    for record in records:
        if (not isinstance(record, dict)
                or int(record.get("stage") or 0) not in (1, 2)):
            continue
        home = f"{record.get('id')}'s own"
        if int(record.get("stage") or 0) == 1:
            t2 = twins.get(_unit_family(record), {}).get(2)
            if isinstance(t2, dict) and t2.get("id"):
                home = (f"{t2['id']}'s (the CODE-side twin of {record.get('id')} - a "
                        f"table typed on {record.get('id')} is mirrored away at the "
                        "next validation; the code side owns the interface)")
        text = " ".join([str(record.get("intent", ""))]
                         + [str(m.get("semantics") or "")
                            for m in (record.get("ast_hints") or {}).get("methods") or []
                            if isinstance(m, dict)])
        own_routes = {_route_key(e.get("method"), e.get("path"))
                      for e in _z_tables(record, "routes") if isinstance(e, dict)}
        for literal in _route_prose(text):
            hit = any(path == literal for _method, path in own_routes)
            if not hit:
                errors.append(
                    f"{record.get('id')}: its text spells the route '{literal}' but the unit's "
                    "ast_hints.routes does not carry it - a route named in prose is a contract "
                    "the paired tester never receives (the seed-002 test posted "
                    "'/ingress/packets' while every tabled contract said '/telemetry/ingress'): "
                    f"add {{method, path, duty}} to {home} ast_hints.routes (serves for the unit that "
                    "answers it, uses for a guard/caller/slice) or move the sentence out of "
                    "the unit's text (rule (z3))")
        own_meters = {str(e.get("name")) for e in _z_tables(record, "meters")
                      if isinstance(e, dict)}
        for name in sorted(floor):
            if (re.search(rf"(?<![\w.\-]){re.escape(name)}(?![\w\-])", text)
                    and name not in own_meters):
                errors.append(
                    f"{record.get('id')}: its text spells the floor meter '{name}' but the "
                    "unit's ast_hints.meters does not carry it - the two frozen tests written "
                    "from prose while the table holds silence is how one board froze both "
                    f"spellings of one meter: add {{name, duty}} to {home} ast_hints.meters ('uses' "
                    "when this unit records or asserts it; 'owns' belongs to exactly one "
                    f"unit, the one registering '{name}') or move the name out of the unit's "
                    "text (rule (z3))")
        # NO floor-STEP prose check here (removed same day it was added, 2026-11-26):
        # a meter may be 'used' by many units, but a floor step is a SINGLE-OWNER claim -
        # a per-file rule cannot know the lawful owner, so its remedy ("add it to
        # claims_steps") pushes consumers into claiming their sibling's step. Live: the
        # rule manufactured a 3-way 'turn completed' collision that refused the batch.
        # Step accounting stays where all owners are visible: _slice_coverage_errors
        # (per-file, this context's floor only) and the batch one-owner join.
    return errors

def _shared_literal_errors(staged, index):
    errors = []
    universe = {}
    for record in list(index.values()) + list(staged):
        if isinstance(record, dict) and record.get("id"):
            universe[str(record["id"])] = record
    staged_ids = {str(t.get("id")) for t in staged}
    projects = {str(t.get("project", "")) for t in staged if t.get("project")}
    for slug in sorted(projects):
        units = [r for r in universe.values()
                 if str(r.get("project", "")) == slug
                 and int(r.get("stage") or 0) in (1, 2)]
        strategy = {}
        file = settings.COMPLETE_DIR / f"execution-strategy-{slug}.json"
        try:
            strategy = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            strategy = {}
        obs = strategy.get("observability") if isinstance(strategy, dict) else {}
        floor = set()
        for entry in (obs or {}).get("metrics") or []:
            name = str((entry or {}).get("name") if isinstance(entry, dict) else entry).strip()
            if name:
                floor.add(name)

        # z4 - one unit, one table.
        by_family = {}
        for record in units:
            if isinstance(record.get("ast_hints"), dict):
                by_family.setdefault(_unit_family(record), []).append(record)
        for members in by_family.values():
            if len(members) < 2:
                continue
            by_stage = {int(m.get("stage") or 0): m for m in members}
            twin_a, twin_b = by_stage.get(1), by_stage.get(2)
            if twin_a is None or twin_b is None:
                continue
            # the interface TABLE must agree; the typed per-unit claims are each side's own
            hints_a, hints_b = ({k: v for k, v in rec["ast_hints"].items()
                                 if k not in settings.AST_HINT_SIDE_KEYS}
                                for rec in (twin_a, twin_b))
            both_new = (str(twin_a.get("id")) in staged_ids
                        and str(twin_b.get("id")) in staged_ids)
            if both_new:
                if hints_a != hints_b:
                    differ = sorted(k for k in set(hints_a) | set(hints_b)
                                    if hints_a.get(k) != hints_b.get(k))
                    errors.append(
                        f"{twin_a.get('id')}/{twin_b.get('id')}: the test task and the code task of "
                        f"one unit carry DIFFERENT ast_hints in {differ} - the tester asserts the "
                        "table it is given and the coder implements the table it is given; two "
                        "tables are two contracts and no payload satisfies both (rule (z4): the "
                        "pair must carry IDENTICAL tables - mirror the table VERBATIM into the twin)")
            else:
                for key in sorted(set(hints_a) & set(hints_b)):
                    if hints_a[key] != hints_b[key]:
                        staged_side = twin_a if str(twin_a.get("id")) in staged_ids else twin_b
                        delivered = twin_b if staged_side is twin_a else twin_a
                        errors.append(
                            f"{staged_side.get('id')}: its ast_hints.{key} disagrees with the "
                            f"table its unit twin {delivered.get('id')} carries on the board - "
                            "the frozen artifact already asserts/writes the delivered table; fix "
                            "this draft to match it, or move the change to the domain's replan "
                            f"(--replan {slug}) (rule (z4))")

        # collect the declared vocabulary (owner counts are per unit family)
        meters = {}
        for record in units:
            for entry in _z_tables(record, "meters"):
                if (isinstance(entry, dict) and entry.get("name")
                        and entry.get("duty") in ("owns", "uses")):
                    slot = meters.setdefault(str(entry["name"]),
                                             {"owns": set(), "uses": set()})
                    slot[entry.get("duty")].add(_unit_family(record))
        # z1's PROSE twin (2026-12-09 audit): an intent that says a unit COUNTS a
        # dotted meter name is the sentence the coder builds from - if no structured
        # table registers that name, the promise is decoration no contract owns (the
        # repair dodge this closes: move the claim out of the field the gate reads and
        # into the prose it does not). The table is the claim; the prose must match it.
        _known_meters = {str(k).casefold() for k in meters}
        for record in units:
            if int(record.get("stage") or 0) != 2:
                continue
            for pm in PROSE_METER_RE.finditer(str(record.get("intent", ""))):
                if pm.group(1).casefold() not in _known_meters:
                    errors.append(
                        f"{record.get('id')}: the intent says it counts '{pm.group(1)}' but "
                        "no unit's `ast_hints.meters` registers that name - a prose promise "
                        "no contract owns: add the entry VERBATIM to the meter table of the "
                        "unit that registers it (duty 'owns'), or drop the sentence")
        routes = {}
        for record in units:
            for entry in _z_tables(record, "routes"):
                if (isinstance(entry, dict) and entry.get("path")
                        and entry.get("duty") in ("serves", "uses")):
                    key = _route_key(entry.get("method"), entry.get("path"))
                    slot = routes.setdefault(key, {"serves": set(), "uses": set()})
                    slot[entry.get("duty")].add(_unit_family(record))

        errors.extend(_z3_prose_problems([r for r in staged if str(r.get("project", "")) == slug],
                                         floor))
        errors.extend(_perf_budget_closure_errors(slug, staged, index))

        # z1 - meter ownership and verbatim joins (law armed by the fields)
        if meters:
            for name, slot in sorted(meters.items()):
                owners, users = sorted(slot["owns"]), sorted(slot["uses"])
                if not owners:
                    errors.append(
                        f"{slug}: meter '{name}' is tabled by unit(s) {users} with duty 'uses' "
                        "but OWNED by none - no unit's contract registers that name, so no "
                        "payload can ever make it exist (2026-11-19 R1: the consumer test pinned "
                        "'telemetry.samples.validation_failed'; the delivered facade registered "
                        "'telemetry.validation.failed'; the coder died 3/3 between two frozen "
                        f"spellings): give the registering unit the '{name}' entry with duty "
                        f"'owns' spelled VERBATIM{_closest_spelling(name, set(meters) | floor)} "
                        "- if that unit was delivered before this law, --replan " + slug)
                elif len(owners) > 1:
                    errors.append(
                        f"{slug}: meter '{name}' is OWNED by units {owners} - exactly one unit "
                        "registers a name (rule (l)'s owner, made machine-checkable): the facade/"
                        "instrument that creates it; the others switch to duty 'uses'")
                if floor and name not in floor:
                    errors.append(
                        f"{slug}: meter '{name}' is tabled but the strategy floor "
                        f"(observability.metrics) never planned it - plan it in the strategy or "
                        "drop the claim; an off-plan name is vocabulary the floor cannot serve "
                        "(the step-log doctrine, rule (z1))")
            stage2 = [r for r in units if int(r.get("stage") or 0) == 2]
            if (floor and stage2
                    and all(_z_has_table(r, "meters") for r in stage2)):
                for name in sorted(floor - set(meters)):
                    errors.append(
                        f"{slug}: the strategy floor declares meter '{name}' but no unit tables it "
                        "with duty 'owns' - an unowned meter is a counter that will never exist: "
                        "claim it VERBATIM in the registering unit's ast_hints.meters (rule (z1), "
                        "the completeness half rule (u) could not see: it paired NAMES FUZZILY, "
                        "never VERBATIM)")

        # z2 - route serving and verbatim joins (law armed by the fields)
        for (method, path), slot in sorted(routes.items()):
            servers, users = sorted(slot["serves"]), sorted(slot["uses"])
            if not servers:
                errors.append(
                    f"{slug}: route {method} {path} is tabled by unit(s) {users} with duty "
                    "'uses' but SERVED by none - the deny-by-default chain (or any guard/slice) "
                    "citing a route no inbound unit answers is the seed-002 pair that froze the "
                    "controller against its own test (R2): move the entry to the unit that "
                    "answers it with duty 'serves', or fix the spelling to the served pair "
                    f"VERBATIM{_closest_spelling(path, {p for _m, p in routes})}")
            elif len(servers) > 1:
                errors.append(
                    f"{slug}: route {method} {path} is `serves`ed by units {servers} - exactly "
                    "one inbound unit answers a route; the others switch to duty 'uses'")

        # z5 - property paths: one path, one shape (the binder's record is the shape truth)
        shapes = {}  # canon path -> {kind: {family...}, fields: {tuple: {family...}}}
        for record in units:
            for path, kind, fields, value in _config_entry_shape(record):
                slot = shapes.setdefault(_config_canon(path),
                                         {"raw": path, "kind": {}, "fields": {}, "value": {}})
                slot["kind"].setdefault(kind, set()).add(_unit_family(record))
                if fields:
                    slot["fields"].setdefault(fields, set()).add(_unit_family(record))
                if value:
                    slot.setdefault("value", {}).setdefault(value, set()).add(
                        _unit_family(record))
        if shapes:
            for canon, slot in sorted(shapes.items()):
                if len(slot["kind"]) > 1:
                    detail = {k: sorted(v) for k, v in sorted(slot["kind"].items())}
                    errors.append(
                        f"{slug}: property path '{canon}' is tabled in TWO shapes {detail} - one "
                        "path has ONE shape, and it belongs to the unit whose record binds it: "
                        "the reader/writer units cite that shape VERBATIM in their ast_hints.config "
                        "(2026-11-19 R4: the record bound `devices` as a list while the config "
                        "contract seeded `devices.secret-hash` as a scalar - no file satisfies "
                        "both, and no test could see the pair until two contracts froze)")
                if len(slot["fields"]) > 1:
                    detail = {list(k): sorted(v) for k, v in sorted(slot["fields"].items())}
                    errors.append(
                        f"{slug}: property path '{canon}' is tabled with conflicting element "
                        f"fields {detail} - the element shape belongs to the binding record; "
                        "every other unit cites the same `fields` VERBATIM (rule (z5))")
                if len(slot.get("value", {})) > 1:
                    detail = {k: sorted(v) for k, v in sorted(slot["value"].items())}
                    errors.append(
                        f"{slug}: property path '{canon}' is tabled with conflicting seeded "
                        f"VALUES {detail} - one operational path, one default (rule (l)'s "
                        "impossible pair made machine-visible by (z5)'s value field): pick "
                        "the owner's value and cite it VERBATIM, or split DISTINCT keys per "
                        "reader form")
                for other in sorted(shapes):
                    if (other != canon and canon.startswith(other + ".")
                            and "list" in shapes[other]["kind"]):
                        errors.append(
                            f"{slug}: path '{canon}' is tabled as a dotted child while "
                            f"'{other}' is tabled as a LIST - a list binds indexed entries "
                            "(`<path>[i].<field>`), never a dotted child; the element keys belong "
                            "in the list path's `fields` (R4: `devices.secret-hash` next to a "
                            "`devices` list is unreadable by every binder and unmissable by "
                            "every test)")
                        break
            # (b) host leg (2026-11-25 root restructure): coverage is a WIRE
            # (wire_config_coverage ran before this join and copied every tabled path
            # into the ONE config unit); what remains refused here is the shape the
            # wire cannot invent for the plan: a domain that tables operational paths
            # with no configuration-artifact unit anywhere - the ROOT pass owes it.
            config_units = [record for record in units
                            if str(record.get("project", "")) == slug
                            and int(record.get("stage") or 0) == settings.TDD_STAGE
                            and tasks._path_is_config_artifact(record.get("path"))]
            bound = {}
            for record in units:
                if (str(record.get("project", "")) != slug
                        or int(record.get("stage") or 0) != settings.TDD_STAGE):
                    continue
                for path, _kind, _fields, _value in _config_entry_shape(record):
                    bound.setdefault(_config_canon(path), set()).add(str(record.get("id")))
            if bound and not config_units:
                sample = ", ".join(f"'{p}'" for p in sorted(bound)[:8])
                errors.append(
                    f"{slug}: {len(bound)} property path(s) are bound by stage-2 units "
                    f"({sample}...) but the domain has NO stage-2 configuration-artifact "
                    "unit - rule (b): the ROOT pass schedules the ONE config unit; until "
                    "it exists, every runtime default is a number the coder invents. The "
                    "coverage itself is NOT your typing job: once the unit exists the "
                    "engine wires every tabled path into its ast_hints.config table")
            elif bound and config_units:
                seeded = set()
                for record in config_units:
                    for path, _kind, _fields, _value in _config_entry_shape(record):
                        seeded.add(_config_canon(path))
                missing = sorted(p for p in bound if p not in seeded)
                if missing and not any(str(r.get("id")) in staged_ids
                                       for cu in config_units for r in [cu]):
                    errors.append(
                        f"{slug}: {len(missing)} property path(s) tabled by the board are "
                        "not seeded in the DELIVERED config unit - the frozen artifact "
                        "cannot be rewritten by a later batch; relaunch with --replan "
                        + slug + " so the ROOT pass re-plans the full surface")

        # z6 - the slice that imports a guard must be able to construct the chain
        by_product = {}
        for record in units:
            if int(record.get("stage") or 0) == settings.TDD_STAGE:
                product = tasks.exported_product(record)
                if product:
                    by_product.setdefault(product.lower(), record)
        served_by_family = {}
        for record in units:
            for entry in _z_tables(record, "routes"):
                if isinstance(entry, dict) and entry.get("duty") == "serves":
                    served_by_family.setdefault(_unit_family(record), set()).add(
                        _route_key(entry.get("method"), entry.get("path")))
        for record in units:
            if (int(record.get("stage") or 0) != settings.TDD_STAGE
                    or _unit_family(record) not in served_by_family
                    or str(record.get("id")) not in staged_ids):
                continue  # only staged surface units can still be edited
            pinned = {str(d.get("type", "")).rsplit(".", 1)[-1].lower()
                      for d in _z_tables(record, "dependencies") if isinstance(d, dict)}
            for guard in units:
                if (guard is record
                        or int(guard.get("stage") or 0) != settings.TDD_STAGE):
                    continue
                guard_cites = {_route_key(e.get("method"), e.get("path"))
                               for e in _z_tables(guard, "routes")
                               if isinstance(e, dict) and e.get("duty") == "uses"}
                if not (guard_cites & served_by_family[_unit_family(record)]):
                    continue
                needed = set()
                for dep in _z_tables(guard, "dependencies"):
                    if isinstance(dep, dict):
                        name = str(dep.get("type", "")).rsplit(".", 1)[-1]
                        if name.lower() in by_product:
                            needed.add(name.lower())
                for member in _z_tables(guard, "methods"):
                    if isinstance(member, dict):
                        for token in tasks.CAMEL_TYPE_RE.findall(
                                _signature_param_text(member.get("signature"))):
                            if token.lower() in by_product:
                                needed.add(token.lower())
                own = (str(tasks.exported_product(record) or "").lower(),
                       str(tasks.exported_product(guard) or "").lower())
                missing = sorted(needed - pinned - set(own))
                if missing:
                    errors.append(
                        f"{record.get('id')}: it serves a route the guard {guard.get('id')} "
                        f"cites, but the guard's own table declares collaborators {missing} "
                        "the record does not pin - a slice importing that chain cannot "
                        "construct it (2026-11-19 R3: the controller test @Imported the chain "
                        "whose concrete manager bean the wiring factory alone registered; the "
                        "context died NoSuchBeanDefinition and the unit burned 3/3 on a gap in "
                        "its CONTRACT, while its sibling slice, which pinned the manager, "
                        "loaded fine). Pin each product the guard needs as a collaborator "
                        "{type, task_id} (doubles come from the table; the test writes only "
                        "against tables) - rule (z6)")
    return errors

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
