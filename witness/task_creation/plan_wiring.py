"""plan_wiring - the engine's deterministic draft rewritings: compact unit
expansion, stage-3 triple synthesis, T1/T2 table mirroring, shorthand
hydration, pin/gate/config/manifest wiring. Python does the bookkeeping no
session should pay tokens for; refusals it cannot resolve are reported, never
silently patched."""

import json
import re
from pathlib import Path
import settings
import ddd
import tasks
from plan_board import BUILD_MANIFEST_EXPORT
from plan_drafts import draft_path


def resolve_sibling_anchors(slug, contexts):
    """Bind {type, context} dependency anchors drafted in parallel.

    Concurrent sessions cannot name sibling ids (claim renumbers them), so they pin
    siblings by ANCHOR - (type, context name), the facts a drafting session
    legitimately holds (the type is the product name the flows
    section states). After every context is claimed (ids final), this pass replaces
    each resolvable anchor with the producer's task_id and mirrors the pair edge onto
    the test side; an anchor no context answers becomes an ERR line for the routed
    repair rounds. The engine binds, never guesses: exact or simple-name product match
    first, then - since uniqueness is not a guess - the named context's SINGLE product
    when it has exactly one. A type found in a DIFFERENT than named context is still a
    refusal (the anchor named its owner), and an unresolvable anchor is refused WITH
    the candidate contracts, so the repair chooses a product rather than a spelling.
    Returns (problems, notes)."""
    batches, index, canon = {}, {}, {}
    for context in contexts:
        path = draft_path(slug, context)
        try:
            batch = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(batch, list):
            batch = [batch]
        batches[context] = (path, batch)
        for record in batch:
            if not isinstance(record, dict):
                continue
            stage = int(record.get("stage") or 0)
            export = tasks.exported_product(record) or ""
            tid = str(record.get("id") or "")
            if export and tid and stage == 2:
                index[(context, export)] = tid
                # canonical (identifier) form: 'Order Item' anchors to the type 'OrderItem'
                canon.setdefault((context, ddd.canonical_product(export)), set()).add(tid)

    def _pair(tid):
        return ("T1-" + tid.split("-", 1)[1], "T2-" + tid.split("-", 1)[1])

    problems, notes = [], []
    for context, (path, batch) in batches.items():
        touched = False
        for record in batch:
            if not isinstance(record, dict) or int(record.get("stage") or 0) not in (1, 2):
                continue
            hints = record.get("ast_hints")
            if not isinstance(hints, dict):
                continue
            for dep in hints.get("dependencies") or []:
                if not (isinstance(dep, dict) and dep.get("context") and not dep.get("task_id")):
                    continue
                anchor_type, anchor_ctx = str(dep["type"]), str(dep["context"])
                # the anchor's context name must be a drafted context (exact or case-insensitive)
                matched_ctx = next((c for c in contexts if c == anchor_ctx),
                                   next((c for c in contexts
                                         if c.strip().casefold() == anchor_ctx.strip().casefold()), None))
                tid = index.get((matched_ctx, anchor_type)) if matched_ctx else None
                if tid is None and matched_ctx:
                    tid = index.get((matched_ctx, anchor_type.rsplit(".", 1)[-1]))
                if tid is None and matched_ctx:
                    # canonical identifier match: the anchor may be spelled in the description's
                    # business language ('Order Item') while the producer exports a type
                    # ('OrderItem'); a UNIQUE canonical hit binds, an ambiguous one is refused
                    # (never a guess). The map's identifiers and the export share this projection.
                    hits = canon.get((matched_ctx, ddd.canonical_product(anchor_type))) or set()
                    if len(hits) == 1:
                        tid = next(iter(hits))
                if tid is None and matched_ctx:
                    # uniqueness is not a guess: a context with ONE stage-2 product
                    # answers the anchor whatever spelling the consumer typed
                    only = sorted(t for (c, t) in index if c == matched_ctx)
                    if len(only) == 1:
                        tid = index[(matched_ctx, only[0])]
                        notes.append(f"{record.get('id')}: anchor {anchor_type!r} bound to "
                                     f"{tid} (the only product of {matched_ctx!r})")
                if tid is None:
                    known = sorted(t for (c, t) in index if c == matched_ctx) if matched_ctx else []
                    # The pointer still carries the PRODUCING side's ids so route_refusals
                    # lands the line on the file that can create the product (a consumer may
                    # not edit another context). But the products are no longer guessed: the
                    # brief shows the authoritative context-map names to both sides, so an
                    # unbound anchor is an OWNERSHIP gap, not a name to choose from a list -
                    # the candidate-contract dump (built to recover a guess) is gone.
                    blamed = ", ".join([str(record.get("id"))] +
                                       [str(index[(matched_ctx, t)]) for t in known[:3]])
                    problems.append(
                        f"ERR [{blamed}]: pins {anchor_type!r} in context {anchor_ctx!r}, "
                        "which exports no such unit. "
                        + (f"That context's stage-2 exports are {', '.join(known)}: the consumer "
                           "anchors one of these names verbatim, or the producing draft "
                           "schedules the unit that exports this one."
                           if known else
                           "the context named here has no drafted product - it is not the "
                           "flow's producer, or the producing draft is absent on this board.")
                        + " A consumer never invents a provider's name and never deletes the "
                          "pin to silence the law: the boundary this record crosses is stated "
                          "in the context map (rule (k)). If this type is not a product of "
                          "the plan at all (a framework or JDK collaborator), it is NOT an "
                          "anchor: no context owns it - drop the anchor entry and the "
                          "collaborator is imported as the external type it is.")
                    continue
                t1_id, t2_id = _pair(tid)
                dep["task_id"] = t2_id
                del dep["context"]
                edges = record.setdefault("dependsOn", [])
                want = t2_id if int(record.get("stage") or 0) == 2 else t1_id
                if want not in edges:
                    edges.append(want)
                    notes.append(f"{record.get('id')}: dependsOn += {want} "
                                 f"(sibling anchor {anchor_ctx}/{anchor_type})")
                if int(record.get("stage") or 0) == 2:
                    t1 = next((r for r in batch if isinstance(r, dict)
                               and str(r.get("id")) == "T1-" + str(record.get("id", ""))[3:]), None)
                    if t1 is not None:
                        t1_edges = t1.setdefault("dependsOn", [])
                        if t1_id not in t1_edges:
                            t1_edges.append(t1_id)
                            notes.append(f"{t1.get('id')}: dependsOn += {t1_id} "
                                         f"(pair edge of the bound sibling pin)")
                touched = True
        if touched:
            path.write_text(json.dumps(batch, indent=1), encoding="utf-8")
    return problems, notes


def _claim_norm(text) -> str:
    return " ".join(str(text or "").strip().lower().rstrip(".").split())


def _config_canon(path):
    """Relaxed-binding canonical form: each dotted segment camel->kebab, lowercase - so the
    binder's `secretHash` and the seed's `secret-hash` are ONE literal, as the runtime
    itself reads them."""
    return ".".join(re.sub(r"(?<=[a-z0-9])([A-Z])", r"-\1", str(path).strip()).lower()
                    .split("."))


def wire_pin_edges(staged, index):
    """Complete the code-task edge of every collaborator pin: the producer must be in
    `dependsOn` (the drain orders by it only, and the TYPE the code side imports must
    already exist). Pin-to-edge closure is pure graph arithmetic: the
    engine completes the edge, mechanically, like the manifest and guard wires."""
    world = dict(index)
    world.update({str(t.get("id")): t for t in staged if isinstance(t, dict) and t.get("id")})
    notes = []
    for task in staged:
        if not isinstance(task, dict) or int(task.get("stage") or 0) != settings.TDD_STAGE:
            continue
        depends = task.setdefault("dependsOn", [])
        have = {str(d) for d in depends}
        for pin in (task.get("ast_hints") or {}).get("dependencies") or []:
            if not isinstance(pin, dict):
                continue
            pid = str(pin.get("task_id") or "").strip()
            prod = world.get(pid)
            if (pid and pid not in have and isinstance(prod, dict)
                    and int(prod.get("stage") or 0) == settings.TDD_STAGE
                    and pid != str(task.get("id"))
                    and not tasks.depends_transitively(pid, str(task.get("id")), world)):
                depends.append(pid)
                have.add(pid)
                notes.append(f"{task.get('id')}: dependsOn += {pid} "
                             "(pin edge wired by the engine - the table already owned it)")
    return notes


def _unit_family(record):
    """The number one unit's T1/T2/T3 records share - owners are counted per unit. The typed
    `pairs` (the stage-1 twin's id) names the family FIRST; the id suffix is the fallback of
    every gen-1 record."""
    pairs = str(record.get("pairs") or "").strip()
    if pairs and "-" in pairs:
        return pairs.rsplit("-", 1)[-1]
    ident = str(record.get("id", ""))
    return ident.rsplit("-", 1)[-1] if "-" in ident else ident


def _route_key(method, path):
    return (str(method or "").strip().upper(), "/" + str(path or "").strip().strip("/"))


def _closest_spelling(name, candidates):
    import difflib
    near = difflib.get_close_matches(str(name), sorted(candidates), n=1, cutoff=0.75)
    return f" - closest tabled spelling: '{near[0]}'" if near else ""


def _z_tables(record, key):
    hints = record.get("ast_hints") if isinstance(record.get("ast_hints"), dict) else {}
    entries = hints.get(key)
    return entries if isinstance(entries, list) else []


def mirror_pair_tables(records):
    """z4 as a WIRE: the CODE side owns the interface; its table is mirrored onto the
    test twin, so a repair edit cannot drift the pair. Idempotent."""
    by_family = {}
    for record in records:
        if isinstance(record, dict) and int(record.get("stage") or 0) in (1, 2):
            by_family.setdefault(_unit_family(record), {})[int(record["stage"])] = record
    mirrored = 0
    for sides in by_family.values():
        t1, t2 = sides.get(1), sides.get(2)
        if not (isinstance(t1, dict) and isinstance(t2, dict)):
            continue
        hints = t2.get("ast_hints")
        if not isinstance(hints, dict):
            continue
        # the typed per-unit claims (test_rows / files / security / installs) are NOT part of
        # the interface table: each side keeps its own, only the table is mirrored
        side = {k: v for k, v in (t1.get("ast_hints") or {}).items()
                if k in settings.AST_HINT_SIDE_KEYS} if isinstance(t1.get("ast_hints"), dict) else {}
        want = {k: v for k, v in hints.items() if k not in settings.AST_HINT_SIDE_KEYS}
        want.update(side)
        if t1.get("ast_hints") != want:
            t1["ast_hints"] = json.loads(json.dumps(want))
            mirrored += 1
    return mirrored


def _wire_manifest_edges(staged, index):
    """Build-manifest edges are MECHANICAL: a context drafted before the manifest was
    scheduled cannot depend on it, so Python joins the edge and discloses every append."""
    world = dict(index)
    world.update({str(task.get("id")): task for task in staged
                  if isinstance(task, dict) and task.get("id")})
    manifests = {}
    for tid, task in world.items():
        if not isinstance(task, dict) or int(task.get("stage") or 0) != 0:
            continue
        if str(task.get("export", "")).strip() == BUILD_MANIFEST_EXPORT:
            manifests.setdefault(str(task.get("project", "")), []).append(str(tid))
    notes = []
    for task in staged:
        if not isinstance(task, dict) or int(task.get("stage") or 0) not in (1, 2):
            continue
        targets = manifests.get(str(task.get("project", "")))
        if not targets:
            continue
        seen, stack = set(), [str(task.get("id", ""))]
        reached = None
        while stack:
            for dep in world.get(stack.pop(), {}).get("dependsOn") or []:
                dep = str(dep)
                if dep in targets:
                    reached = dep
                    break
                if dep not in seen:
                    seen.add(dep)
                    stack.append(dep)
            if reached:
                break
        if reached is None:
            task.setdefault("dependsOn", []).append(targets[0])
            notes.append(f"{task.get('id')}: dependsOn += {targets[0]} "
                         "(build-manifest edge wired by the engine - mechanical, not billed)")
    return notes


def _hoist_references(entry):
    """A reference key typed INSIDE `ast_hints` is moved beside it, where hydration reads it:
    the intent is unambiguous, so it never costs a repair session. References belong to the
    code side; on a test or refactor record the stray copy is dropped."""
    if not isinstance(entry, dict):
        return
    holder = entry if "stage" in entry else entry.get("code")
    for owner in (holder, entry.get("test")):
        hints = owner.get("ast_hints") if isinstance(owner, dict) else None
        if not isinstance(hints, dict):
            continue
        for key in SHORTHAND_KEYS:
            if key not in hints:
                continue
            value = hints.pop(key)
            if owner is not holder or ("stage" in entry and entry.get("stage") != settings.TDD_STAGE):
                continue
            if isinstance(value, list) and isinstance(owner.get(key), list):
                owner[key] = owner[key] + [v for v in value if v not in owner[key]]
            else:
                owner.setdefault(key, value)


def expand_unit_draft(batch):
    """THE COMPACT UNIT FORM -> the canonical triad, deterministically. The session submits
    ONE record per unit - both paths, both intents, ONE ast_hints, the two dependsOn
    lists - and this materializes T1+T2+T3. In Python because T1/T2 must carry identical
    tables (z4), the rest is boilerplate, and the draft stays much smaller. A fully-formed task record (has `stage`) passes through untouched, so
    both draft shapes are lawful inputs until the draft is claimed. Returns (tasks, errors)
    with ERR pointers in the derived-object space (T1-007 = unit 7 test side)."""
    out, errors = [], []
    for entry in batch:
        _hoist_references(entry)
    for position, entry in enumerate(batch, start=1):
        if not isinstance(entry, dict) or "stage" in entry:
            out.append(entry)          # canonical record (or garbage for validate to name)
            continue
        if "n" not in entry and "test" not in entry and "code" not in entry:
            out.append(entry)          # not a unit record: the id-less refusal names it
            continue
        n = entry.get("n")
        label = f"unit[{n}]" if isinstance(n, int) else f"unit[{position}]"
        if not isinstance(n, int) or n < 1:
            errors.append(f"ERR [{label}].n: a unit needs a positive integer n "
                          "(the id number its triad will carry)")
            continue
        test, code = entry.get("test") or {}, entry.get("code") or {}
        if not isinstance(test, dict) or not isinstance(code, dict) or not test or not code:
            errors.append(f"ERR [{label}]: a unit needs both objects test (the stage-1 test "
                          "side) and code (the stage-2 production side)")
            continue
        missing = [f"{side}.{key}" for side, d in (("test", test), ("code", code))
                   for key in ("path", "export", "intent")
                   if not str(d.get(key) or "").strip()]
        if missing:
            errors.append(f"ERR [{label}]: {', '.join(missing)} empty - each side carries "
                          "its path, export and intent")
            continue
        hints = code.get("ast_hints")
        if hints is not None and not isinstance(hints, dict):
            errors.append(f"ERR [{label}].code.ast_hints: must be an object - the SAME table "
                          "lands byte-identical on T1 and T2 (z4 by construction)")
            continue
        shared = {"layer": entry.get("layer"), "feature": entry.get("feature"),
                  "project": entry.get("project")}
        deps = entry.get("dependsOn") or []
        if isinstance(deps, list):
            # flat list = unit-wide dependencies (scaffold, manifest, db ids): the model's
            # canonical-form habit, honored as BOTH sides' base rather than dropped
            deps = {"test": deps, "code": deps}
        t1_deps = [str(d) for d in (deps.get("test") or [])]
        t2_extra = [str(d) for d in (deps.get("code") or [])]
        # stage-0 bootstrap ids are UNIT facts, not side facts: the code side
        # compiles against the same scaffold/manifest/database classpath the TEST side
        # compiles against - red precedes green, so the tester's first compile needs them
        # too. Propagate any T0-* listed on either side to both (the law's "its T1 twin
        # inherits through the pair", enforced by construction); side-specific T1/T2 pins
        # stay side-specific.
        t0_shared = sorted({d for d in t1_deps + t2_extra if d.startswith("T0-")})
        if t0_shared:
            t1_deps = t0_shared + [d for d in t1_deps if not d.startswith("T0-")]
            t2_extra = t0_shared + [d for d in t2_extra if not d.startswith("T0-")]
        tid1, tid2, tid3 = f"T1-{n:03d}", f"T2-{n:03d}", f"T3-{n:03d}"
        t1 = {"id": tid1, "targetAgent": settings.STAGE_AGENTS[1], "stage": 1,
              "dependsOn": t1_deps, "kind": settings.STAGE_KINDS[1][0],
              "path": test["path"], "export": test["export"], "intent": test["intent"],
              **shared}
        t2 = {"id": tid2, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
              "dependsOn": [tid1] + [d for d in t2_extra if d != tid1],
              "kind": settings.STAGE_KINDS[2][0],
              "path": code["path"], "export": code["export"], "intent": code["intent"],
              **shared}
        if hints is not None:
            t1["ast_hints"] = json.loads(json.dumps(hints))
            t2["ast_hints"] = json.loads(json.dumps(hints))
        if code.get("observability") is not None:
            t2["observability"] = json.loads(json.dumps(code["observability"]))
        # REFERENCE keys ride to the code side for hydrate_batch: the session
        # declares WHAT it consumes; the engine looks the owner up and tables the literal.
        for key in SHORTHAND_KEYS:
            if code.get(key) is not None:
                t2[key] = json.loads(json.dumps(code[key]))
        intent3 = str(entry.get("refactor_intent") or "").strip() or (
            f"Refactor {code['export']}: keep the tabled contract and the paired tests "
            "green; no behavior, status, meter or route change.")
        t3 = {"id": tid3, "targetAgent": settings.STAGE_AGENTS[3], "stage": 3,
              "dependsOn": [tid2], "kind": settings.STAGE_KINDS[3][0],
              "path": code["path"], "export": code["export"], "intent": intent3, **shared}
        out.extend([t1, t2, t3])
    return out, errors


SHORTHAND_KEYS = ("uses_meters", "uses_routes", "uses_config", "claims_steps", "root_gate")
# prompt emits /tmp/tasks/{slug}-db-tasks.json directly) is NOT a planning draft: it
# shares DRAFT_DIR and the {slug}- prefix, so without this exception draft_world treats
# already-queued stage-0 records as drafts (a stale channel would mark T0 ids used)

def hydrate_batch(batch, slug, world):
    """THE MECHANICAL JOINS ARE PYTHON'S, NOT SESSIONS'. A draft record may REFERENCE a
    shared fact instead of copying it; each reference is resolved against the batch and
    drafted world, tabled VERBATIM where the emit law demands, then stripped. The
    verbatim-copy laws (z)/(z5)/(j) are bookkeeping an LLM drifts on. Contract:
      uses_meters  [name]      -> ast_hints.meters {name, duty: uses} from the OWNING unit
      uses_routes  ["M /path"] -> ast_hints.routes {method, path, duty: uses} from the SERVING unit
      uses_config  [path]      -> ast_hints.config {path, kind, fields?} from the BINDING unit
      claims_steps [string]    -> observability.step_logs, VERBATIM from the strategy floor
      root_gate    true        -> the engine tables every addressed surface of the
                                  composition root (own AND foreign) into this unit's
                                  routes: the ONE gate accounts for the whole root, and
                                  the session types zero foreign citations
    An unresolvable reference is a one-line deterministic problem naming the closest
    tabled spelling - fail fast at lint, never a billed repair guess. `root_gate` is the
    ONE reference key that STAYS on the record: it is a machine-checked marker (one gate
    per project, the symbol table shows it to later contexts)."""
    problems, notes = [], []
    by_id = dict(world)
    for record in batch:
        if isinstance(record, dict) and record.get("id"):
            by_id[str(record["id"])] = record
    twins = {}
    for record in batch:
        if isinstance(record, dict) and int(record.get("stage") or 0) in (1, 2):
            twins.setdefault(_unit_family(record), {})[
                int(record["stage"])] = record
    strategy = {}
    try:
        strategy = json.loads((settings.COMPLETE_DIR
                               / f"execution-strategy-{slug}.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        strategy = {}
    floor = {}
    for entry in tasks.step_log_entries(
            (strategy.get("observability") or {}).get("step_logs")):
        key = _claim_norm(entry)
        if key:
            floor[key] = str(entry).strip()
    metric_floor = set()
    for m in ((strategy.get("observability") or {}).get("metrics") or []):
        if isinstance(m, dict) and str(m.get("name", "")).strip():
            metric_floor.add(str(m["name"]).strip())
        elif isinstance(m, str) and m.strip():
            metric_floor.add(m.strip())
    surfaces = [s for s in (strategy.get("surfaces") or []) if isinstance(s, dict)]
    claimed_steps = {}
    for source, record in by_id.items():
        if isinstance(record, dict) and int(record.get("stage") or 0) == 2:
            for entry in ((record.get("observability") or {}).get("step_logs") or []):
                claimed_steps.setdefault(_claim_norm(entry), str(record.get("id")))
    for record in batch:
        if not (isinstance(record, dict) and int(record.get("stage") or 0) == 2):
            for key in SHORTHAND_KEYS:
                if isinstance(record, dict) and record.pop(key, None) is not None:
                    problems.append(f"ERR [{record.get('id')}].{key}: references belong to "
                                    "the stage-2 side - the pair's table mirrors them")
            continue
        label = str(record.get("id"))
        hints = record.setdefault("ast_hints", {}) if isinstance(
            record.get("ast_hints", {}) or {}, dict) else None
        if hints is None:
            problems.append(f"ERR [{label}].ast_hints: must be an object to hydrate")
            continue
        twin = twins.get(_unit_family(record), {}).get(1)
        def _append_both(key, entry):
            holders = [hints]
            if isinstance(twin, dict) and isinstance(twin.get("ast_hints"), dict):
                holders.append(twin["ast_hints"])
            for holder in holders:
                table = holder.setdefault(key, [])
                if key == "meters" and not any(
                        isinstance(e, dict) and str(e.get("name")) == str(entry.get("name"))
                        for e in table):
                    table.append(json.loads(json.dumps(entry)))
                elif key == "routes" and not any(
                        isinstance(e, dict) and _route_key(e.get("method"), e.get("path"))
                        == _route_key(entry.get("method"), entry.get("path")) for e in table):
                    table.append(json.loads(json.dumps(entry)))
                elif key == "config" and not any(
                        isinstance(e, dict) and _config_canon(e.get("path"))
                        == _config_canon(entry.get("path")) for e in table):
                    table.append(json.loads(json.dumps(entry)))
        for name in (record.pop("uses_meters", None) or []):
            owner, owner_id = None, None
            for source, candidate in by_id.items():
                if not isinstance(candidate, dict):
                    continue
                for entry in _z_tables(candidate, "meters"):
                    if (isinstance(entry, dict) and entry.get("duty") == "owns"
                            and str(entry.get("name", "")).strip() == str(name).strip()):
                        owner, owner_id = entry, str(source)
            if owner is None and str(name).strip() in metric_floor:
                # a floor meter is a strategy TABLED name: the first context may lawfully
                # reference a sibling's meter before the owning unit is drafted - the
                # batch join still demands exactly one `owns` when the batch completes (z1)
                _append_both("meters", {"name": str(name).strip(), "duty": "uses"})
                notes.append(f"{label}: meter '{str(name).strip()}' cited from the floor "
                             "(the registering unit owes the 'owns' entry at batch)")
                continue
            if owner is None:
                problems.append(f"ERR [{label}].uses_meters: no unit owns '{name}' and no "
                                "floor meter carries it - the registering unit must table "
                                "it with duty 'owns' (or the strategy must plan it)"
                                + _closest_spelling(name, {
                                    str(e.get("name")) for r in by_id.values()
                                    if isinstance(r, dict) for e in _z_tables(r, "meters")}))
                continue
            _append_both("meters", {"name": str(owner.get("name")), "duty": "uses"})
        for ref in (record.pop("uses_routes", None) or []):
            parts = str(ref).split(None, 1)
            if len(parts) != 2:
                problems.append(f"ERR [{label}].uses_routes: '{ref}' is not "
                                "'<METHOD> /path' - spell the reference like the serving "
                                "unit tables it")
                continue
            method, path = parts[0].upper(), "/" + parts[1].strip().lstrip("/")
            server = None
            for _source, candidate in by_id.items():
                for entry in _z_tables(candidate, "routes"):
                    if (isinstance(entry, dict) and entry.get("duty") == "serves"
                            and _route_key(entry.get("method"), entry.get("path"))
                            == _route_key(method, path)):
                        server = entry
            if server is None:
                row = next((s for s in surfaces
                            if str(s.get("method", "")).strip().upper() == method
                            and "/" + str(s.get("path", "")).strip().lstrip("/") == path), None)
                if row is not None:
                    # the address is a strategy TABLED surface: a sibling's inbound unit
                    # will answer it in the same batch - the join still demands the server
                    _append_both("routes", {"method": method, "path": path, "duty": "uses"})
                    notes.append(f"{label}: route {method} {path} cited from the strategy "
                                 "surface table (the serving unit owes 'serves' at batch)")
                    continue
                problems.append(f"ERR [{label}].uses_routes: no unit serves {method} {path} "
                                "and the strategy tables no such address - the inbound unit "
                                "must table it with duty 'serves' first"
                                + _closest_spelling(path, {
                                    str(e.get("path")) for r in by_id.values()
                                    if isinstance(r, dict) for e in _z_tables(r, "routes")}))
                continue
            _append_both("routes", {"method": str(server.get("method")),
                                    "path": str(server.get("path")), "duty": "uses"})
        for path in (record.pop("uses_config", None) or []):
            binder = None
            shapes = []
            for _source, candidate in by_id.items():
                for entry in _z_tables(candidate, "config"):
                    if (isinstance(entry, dict)
                            and _config_canon(entry.get("path")) == _config_canon(path)):
                        shapes.append({k: v for k, v in entry.items()
                                       if k in ("kind", "fields")})
                        binder = binder or entry
            if binder is None:
                problems.append(f"ERR [{label}].uses_config: no unit tables '{path}' - the "
                                "binding unit owns the shape; table it there first"
                                + _closest_spelling(path, {
                                    str(e.get("path")) for r in by_id.values()
                                    if isinstance(r, dict) for e in _z_tables(r, "config")}))
                continue
            if len({json.dumps(s, sort_keys=True) for s in shapes}) > 1:
                problems.append(f"ERR [{label}].uses_config: '{path}' is tabled in two "
                                "shapes - one path, one shape (rule (z5)): fix the binders, "
                                "the reference cannot pick")
                continue
            entry = json.loads(json.dumps(binder))
            entry["path"] = str(entry.get("path"))
            _append_both("config", entry)
        steps = record.pop("claims_steps", None)
        if steps:
            obs = record.setdefault("observability", {})
            table = obs.setdefault("step_logs", [])
            if isinstance(twin, dict):
                twin.setdefault("observability", {}).setdefault("step_logs", table)
            for step in (steps if isinstance(steps, list) else [steps]):
                key = _claim_norm(step)
                if key not in floor:
                    problems.append(f"ERR [{label}].claims_steps: '{step}' is not on the "
                                    "strategy floor - claim the floor's string VERBATIM"
                                    + _closest_spelling(str(step).strip(), set(floor.values())))
                    continue
                if claimed_steps.get(key) not in (None, label):
                    problems.append(f"ERR [{label}].claims_steps: '{floor[key]}' is already "
                                    f"claimed by {claimed_steps[key]} - one owner per step "
                                    "(rule (j))")
                    continue
                if floor[key] not in table:
                    table.append(floor[key])
                    claimed_steps[key] = label
                    notes.append(f"{label}: claims '{floor[key]}' VERBATIM from the floor")
        if record.get("root_gate"):
            others = [str(r.get("id")) for r in by_id.values()
                      if isinstance(r, dict) and r.get("root_gate")
                      and str(r.get("project", "")) == str(record.get("project", ""))
                      and str(r.get("id")) != label]
            if others:
                problems.append(f"ERR [{label}].root_gate: {others[0]} already carries the "
                                "ONE root gate for this project - PIN that unit (add its "
                                "type to your dependencies); never a second gate (y4)")
                record["root_gate"] = False
            else:
                for s in surfaces:
                    if not (str(s.get("method", "")).strip() and str(s.get("path", "")).strip()):
                        continue
                    _append_both("routes", {"method": str(s["method"]).upper(),
                                            "path": "/" + str(s["path"]).strip().lstrip("/"),
                                            "duty": "uses"})
                notes.append(f"{label}: root gate - the engine tabled every addressed "
                             "surface of the composition root (y4 hydration; a session "
                             "never cites a foreign address itself)")
    return problems, notes


def synthesize_triples(batch):
    """A BOARD-object draft that omits a
    unit's stage-3 record is COMPLETE, not deficient: the refactor task is pure
    boilerplate derived from the code side, exactly like the compact form's triad.
    The engine issues the missing T3 records (id from the family, default intent,
    stage-2's path); a family without both sides is left untouched (a lone record is a
    real defect the joins must still name). Returns the number synthesized."""
    sides = {}
    for record in batch:
        if isinstance(record, dict) and int(record.get("stage") or 0) in (1, 2, 3):
            sides.setdefault(_unit_family(record), set()).add(int(record["stage"]))
    added = 0
    by_id = {str(r.get("id")): r for r in batch if isinstance(r, dict) and r.get("id")}
    for family, stages in sorted(sides.items()):
        if 3 in stages or not {1, 2} <= stages:
            continue
        t2 = next((r for r in batch if isinstance(r, dict)
                   and int(r.get("stage") or 0) == 2 and _unit_family(r) == family), None)
        if t2 is None:
            continue
        t3 = {"id": f"T3-{family}", "targetAgent": settings.STAGE_AGENTS[3], "stage": 3,
              "dependsOn": [str(t2.get("id"))], "kind": settings.STAGE_KINDS[3][0],
              "path": t2.get("path"), "export": t2.get("export"),
              "layer": t2.get("layer"), "feature": t2.get("feature"),
              "project": t2.get("project"),
              "intent": (f"Refactor {t2.get('export')}: keep the tabled contract and the "
                         "paired tests green; no behavior, status, meter or route change.")}
        batch.append(t3)
        by_id[t3["id"]] = t3
        added += 1
    return added


def complete_board_draft(batch):
    """Mechanical draft completion: pair mirror then triple synthesis. Idempotent;
    returns (mirrored, synthesized)."""
    mirrored = mirror_pair_tables(batch)
    synthesized = synthesize_triples(batch)
    return mirrored, synthesized
