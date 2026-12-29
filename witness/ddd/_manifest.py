"""ddd._manifest: _manifest_rows, build_manifest_state, plan_build_manifest"""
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
    CAPABILITY_TOKEN_RE,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
}


def _manifest_rows(slug):
    """(coordinate, scope) pairs from the digest's build_coordinates, filtered by the
    planned capability set. A scope cell that names capability-shaped tokens is a
    CONDITION; it schedules when any named token is planned. Over-inclusion costs one
    inert dependency the container merges blindly; under-inclusion kills the first red
    compile - so the safe direction is to include, and the scope text rides the intent
    for the operator's eye.

    The strategy's optional `tech_stack.dependencies` [{coordinate, capability?, scope?}]
    is the project's own choice: each entry is owed, and a table row whose whole met
    condition the strategy chose for is superseded by it.

    An applicable row whose first cell is not a literal artifact identifier - prose, a
    template with a placeholder, several artifacts in one cell - is a dependency nobody
    named. No build file can contain it and no later step names it, so it is a PROBLEM:
    the build is not reproducible until the table or the strategy spells the package.
    Returns (rows, problems)."""
    path, problems = PKG.write_phase2_digest(slug)
    if problems:
        return None, problems
    try:
        digest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"digest {path.name} unreadable: {exc}"]
    planned = {str(d.get("capability", "")).strip().lower() for d in digest.get("duties") or []}
    scope_re = re.compile(r"\b(compile|test|runtime|provided|import|annotationProcessor)\b", re.I)
    rows, chosen_for = [], set()
    declared = stack_table(PKG.strategy_for(slug) or {}).get("dependencies") or []
    if not isinstance(declared, list):
        return None, [f"{slug}: strategy tech_stack.dependencies must be a list of "
                      "{coordinate, capability?, scope?}"]
    for entry in declared:
        entry = entry if isinstance(entry, dict) else {}
        coordinate = str(entry.get("coordinate", "")).strip()
        capability = str(entry.get("capability", "")).strip().lower()
        if not is_buildable_coordinate(coordinate):
            problems.append(f"{slug}: strategy tech_stack.dependencies coordinate "
                            f"{coordinate!r} is not one literal package identifier")
            continue
        if capability:
            if planned and capability not in planned:
                continue
            chosen_for.add(capability)
        rows.append((coordinate, str(entry.get("scope", "")).strip().lower(),
                     "strategy choice" + (f" for {capability}" if capability else "")))
    for phase in sorted((digest.get("build_coordinates") or {})):
        entry = digest["build_coordinates"][phase] or {}
        for cells in entry.get("rows") or []:
            if not isinstance(cells, list) or not cells:
                continue
            coordinate = str(cells[0]).strip()
            if not coordinate:
                continue
            scope = " ".join(str(c).strip() for c in cells[1:])
            scope = re.sub(r"[*`]", "", scope)
            tokens = {t for t in CAPABILITY_TOKEN_RE.findall(" ".join(str(c) for c in cells[1:]))}
            if tokens and planned and not (tokens & planned):
                continue  # condition not planned - schedule nothing for it
            met = sorted(tokens & planned)
            if met and set(met) <= chosen_for:
                continue
            if not is_buildable_coordinate(coordinate):
                problems.append(f"{slug}: [{phase}] build coordinate {coordinate[:80]!r} is not "
                                "one literal package identifier - name it in the stack table's "
                                "Build coordinates (one package per row) or in the strategy's "
                                "tech_stack.dependencies")
                continue
            if any(coordinate == owed[0] for owed in rows):
                continue
            found = scope_re.search(scope)
            # the ADJUDICATION, not the rule: a row that reaches here is owed
            rows.append((coordinate, found.group(1).lower() if found else "",
                         ("condition met: " + ", ".join(met) + " planned") if met
                         else "unconditional row"))
    return rows, problems


# A LITERAL build coordinate: a single artifact identifier - a name token (a scoped or
# namespaced prefix is part of the name), optionally split into further identifier
# segments by the stack's own id separators, optionally carrying a bracketed capability
# list and one version constraint. Anything else - a cell with spaces, punctuation joining
# several names, an angle-bracket placeholder, markup backticks - names no addressable
# artifact: no build file can ever contain that string, so promising it guarantees an
# undeliverable stage-0 record. Pure shape: no ecosystem is named, so every stack's
# mapping table is judged by the same ladder.
_BUILDABLE_COORDINATE_RE = re.compile(
    r"^(?=[^A-Za-z0-9]*[A-Za-z0-9])[A-Za-z0-9_@][A-Za-z0-9_.\-/@]*"                 # name, scope or namespace prefix
    r"(?::[A-Za-z0-9_.\-/@]+)*"                        # further identifier segments
    r"(?:\[[A-Za-z0-9,._\-]+\])?"                      # bracketed capability list
    r"(?:(?:[~=^<>!]=?|@)[0-9][A-Za-z0-9_.\-+]*)?$"   # one version constraint, any spelling
)


def is_buildable_coordinate(coordinate):
    """Whether a table row's first cell is a literal coordinate the manifest may promise."""
    return bool(_BUILDABLE_COORDINATE_RE.match(str(coordinate or "").strip()))

def build_manifest_state(slug):
    """The manifest row the board already carries, or None (resume-safe read of
    queue/complete/error only - directories, zero sessions)."""
    for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR):
        for file in folder.glob(f"T0-*-{slug}.json"):
            try:
                task = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if (isinstance(task, dict)
                    and str(task.get("export", "")).strip() == settings.BUILD_MANIFEST_EXPORT
                    and str(task.get("project", "")) == slug):
                return {"id": str(task.get("id")), "intent": str(task.get("intent") or "")}
    return None

def plan_build_manifest(slug):
    """Queue the ONE stage-0 build-manifest task deterministically. Returns
    (task_id or None, notes, problems). Idempotent: an already-queued manifest is
    kept byte-exact and a relaunch says so."""
    rows, problems = _manifest_rows(slug)
    if problems:
        return None, [], problems
    notes = []
    existing = build_manifest_state(slug)
    if existing:
        stale = [c for c, _s, _b in rows if c not in existing["intent"]]
        if stale:
            notes.append(f"{slug}: {existing['id']} predates the current coordinates and lacks "
                         f"{', '.join(stale)} - delete that record to requeue it")
        return existing["id"], notes + [f"build manifest already on the board: {existing['id']}"], []
    if not rows:
        return None, notes + ["build_coordinates empty across every planned duty - the scaffold "
                      "carries every dependency; NO manifest scheduled (rule (b)'s "
                      "coordinate half: empty => none)"], []
    scaffold = None
    for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR):
        for file in folder.glob(f"T0-*-{slug}.json"):
            try:
                task = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if (isinstance(task, dict)
                    and str(task.get("export", "")).strip() == settings.SCAFFOLD_EXPORT):
                scaffold = task
    if scaffold is None:
        return None, [], [f"{slug}: no stage-0 scaffold task on the board - the manifest "
                          "patches the scaffold's build file, so phase 1 must land first"]
    # Both sides must use the FULL id format ("T0-001"), or the counter never advances and
    # the manifest overwrites the scaffold task. Last-line guard: the engine's stage-0
    # prepass may queue, never overwrite.
    used = {f"T0-{f.name.split('-')[1]}" for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR,
                                                        settings.ERROR_DIR)
            for f in folder.glob(f"T0-*-{slug}.json")}
    number = 1
    while f"T0-{number:03d}" in used:
        number += 1
    tid = f"T0-{number:03d}"
    spelled = "; ".join(f"{c} ({s})" if s else c for c, s, _b in rows)
    typed = [{"coordinate": c, "scope": s, "because": b} for c, s, b in rows]
    if not scaffold.get("path"):
        return None, [], [f"{slug}: the scaffold task carries no build-marker path - the "
                          "manifest patches that file, so its name must be on the record "
                          "(the tech-stack skill's build marker; the engine never assumes one)"]
    task = {"id": tid, "targetAgent": settings.STAGE_AGENTS[0], "stage": 0, "dependsOn": [],
            "path": scaffold.get("path"), "kind": settings.STAGE_KINDS[0][0],
            "layer": "root", "feature": None, "export": settings.BUILD_MANIFEST_EXPORT,
            "project": slug,
            "build_coordinates": typed,
            "intent": ("Add EVERY coordinate listed in `build_coordinates` to the scaffold "
                       "build file, versions and spelling owned by the build definition. The "
                       "engine already adjudicated each row's condition against the planned "
                       "duties (see each `because`): all are owed, none is optional. "
                       f"Coordinates: {spelled}. Engine-queued (PHASE 1.5) - never a second "
                       "manifest.")}
    destination = settings.QUEUE_DIR / f"{tid}-{slug}.json"
    if destination.is_file():
        return None, [], [f"{slug}: {destination.name} already exists - the manifest "
                          "prepass queues, it never overwrites a stage-0 record"]
    destination.write_text(json.dumps(task, indent=2) + "\n", encoding="utf-8")
    return tid, notes + [f"{tid}: build manifest queued by the ENGINE from the stack table "
                 f"({len(rows)} coordinate row(s)) - zero sessions"], []

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
