"""plan_laws._structural: _manifest_order_errors, _writable_channel_errors, _reserved_segment_errors, _product_identity_errors, _stage0_family_errors"""
import sys
from importlib import import_module as _im
import json
import re
from pathlib import Path
import settings
import ddd
import stack_profile
import tasks
import telemetry
import test_gate
from plan_board import BUILD_MANIFEST_EXPORT, SCAFFOLD_EXPORT, load_index
from plan_wiring import OBSERVABILITY_SURFACES, _claim_norm, _closest_spelling, _config_canon, _config_entry_shape, _route_key, _route_prose, _signature_param_text, _unit_family, _z_has_table, _z_tables, enforcers_text
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_strategy_language': '_security_laws',
}


def _manifest_order_errors(staged, index):
    """BUILD-MANIFEST PRECEDES EVERY RED COMPILE: a stage-0 task whose export is
    `build-manifest` means the plan ADDS coordinates the scaffold build file lacks, and a
    module's test compile pulls the WHOLE module's classpath in any build system.
    So EVERY stage-1 and stage-2 task of that project must reach the manifest through
    `dependsOn`, transitively. The rule reads ONLY structural board facts - the
    export marker and the dependency closure - never an annotation, artifact or
    framework name."""
    world = dict(index)
    world.update({str(task.get("id")): task for task in staged
                  if isinstance(task, dict) and task.get("id")})
    manifests = {}
    for tid, task in world.items():
        if not isinstance(task, dict) or int(task.get("stage") or 0) != 0:
            continue
        if str(task.get("export", "")).strip() == BUILD_MANIFEST_EXPORT:
            manifests.setdefault(str(task.get("project", "")), []).append(str(tid))
    errors = []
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
        if not reached:
            errors.append(
                f"{task.get('id')}: the project schedules build-manifest {targets} - new "
                "coordinates must be in the build file BEFORE the first compile of the "
                "module its tests build - add the manifest id to `dependsOn` (the pair's "
                "twin then inherits it through the pair)")
    return errors

def _config_endings(profile):
    """The file endings a stack's configuration documents may carry: its writable_suffixes
    plus the ending of every config_file_tails entry ('.env' is a whole-name ending, a
    dotfile has no pathlib suffix). No resolved profile = the union over every installed
    stack (a configuration file is one on every ecosystem)."""
    if profile:
        suffixes = stack_profile.words(profile, "writable_suffixes")
        tails = stack_profile.words(profile, "config_file_tails")
    else:
        suffixes = stack_profile.all_words("writable_suffixes")
        tails = stack_profile.all_words("config_file_tails")
    endings = {s.lower() for s in suffixes}
    for tail in tails:
        tail = tail.lower()
        endings.add(tail if tail.startswith(".") and tail.count(".") == 1
                    else Path(tail).suffix)
    return {e for e in endings if e}


def _writable_channel_errors(staged):
    errors = []
    base_allowed = set(test_gate.SOURCE_SUFFIXES) | {".yml", ".yaml", ".properties"}
    for task in staged:
        if int(task.get("stage") or 0) not in (settings.TESTER_STAGE, settings.TDD_STAGE):
            continue
        path = str(task.get("path") or "").replace("\\", "/")
        if not path:
            continue
        suffix = Path(path).suffix.lower()
        profile = stack_profile.for_slug(str(task.get("project") or ""))
        allowed = base_allowed | _config_endings(profile)
        if any(path.lower().endswith(ending) for ending in allowed):
            continue
        hint = stack_profile.text(profile, "writable_hint") or \
            "configuration documents (.yml/.yaml/.properties)"
        errors.append(
            f"{task.get('id')}: its `path` '{path}' ends in {suffix or '(no suffix)'} - the pipeline "
            f"writes LANGUAGE SOURCES and {hint} "
            "only; no agent of this board authors template or text files. A unit planned "
            "there is a duty without a lawful channel: move the artifact INTO a source type "
            "the weaver lands (e.g. an AI prompt contract is a source type whose five members are "
            "tabled in ast_hints: version, role identity, input placeholders, output-schema "
            "reference, refusal text), or onto the configuration document that owns the key "
            "- do not re-emit hoping for a writer that does not exist")
    return errors

def _reserved_segment_errors(staged):
    errors = []
    projects = {str(t.get("project", "")) for t in staged if t.get("project")}
    for slug in sorted(projects):
        # reserved segments are per-stack DATA (stack profile); no profile -> skip
        reserved = set(stack_profile.words(stack_profile.for_slug(slug),
                                           "reserved_name_segments"))
        if not reserved:
            continue
        for task in staged:
            if str(task.get("project", "")) != slug:
                continue
            candidates = []
            package = str((task.get("ast_hints") or {}).get("package") or "")
            if package.strip():
                candidates.append(("ast_hints.package", package.split("."), package))
            export = str(task.get("export") or "")
            if "." in export:
                candidates.append(("export", export.split("."), export))
            path = str(task.get("path") or "")
            directories = [seg for seg in path.split("/")[:-1] if seg]
            # a folder name is an identifier only where the stack maps folders to namespaces
            if directories and stack_profile.words(stack_profile.for_slug(slug), "source_roots"):
                candidates.append(("path", directories, path))
            for field, segments, shown in candidates:
                hits = [seg for seg in segments
                        if str(seg).strip().lower() in reserved
                        or str(seg).strip() in reserved]
                if hits:
                    errors.append(
                        f"{task.get('id')}: {field} '{shown}' uses segment(s) "
                        f"{sorted(set(hits))} - reserved words in {slug}'s planned "
                        f"language: no artifact can ever compile or weave under them. "
                        "Rename the segment (for a driver layer, e.g. 'api' or 'adapters') "
                        "and re-emit once.")
    return errors

def _product_identity_errors(staged, world=None):
    """ONE PRODUCT, ONE NAME PER PROJECT TREE - the naming twin of the stage-0 family law.

    A record's `export` is the type the pipeline later queries: the scoped test selector,
    the red-phase attribution, a build's ownership demand and a sibling anchor all resolve a
    unit BY SIMPLE NAME. Two files of one project carrying one name makes every one of those
    joins answer twice for one question, and the answer it gives first is a coin toss: a
    green gate can then prove the wrong unit, a deferred unit can wait on a peer that never
    runs, and a repair pass renaming one half silently rewires a consumer.
    Concurrent drafting manufactures exactly this - two contexts each meet one cross-cutting
    need and each mint the obvious name, and neither session ever sees the other's table.
    The batch is the first place both names exist together, so the join lives here, in
    board facts only (id, stage, project, export): no language, no toolchain, no case.
    """
    seen = {}
    for record in list((world or {}).values()) + list(staged):
        if not isinstance(record, dict):
            continue
        if int(record.get("stage") or 0) not in (settings.TESTER_STAGE, settings.TDD_STAGE):
            continue
        name = tasks.exported_product(record)
        if not name:
            continue
        key = (str(record.get("project", "")), name.lower())
        entry = seen.setdefault(key, {})
        entry.setdefault(_unit_family(record), {})[int(record["stage"])] = record
    problems = []
    for (project, name), families in sorted(seen.items()):
        if len(families) < 2:
            continue
        holders = []
        for family, sides in sorted(families.items()):
            code = sides.get(settings.TDD_STAGE) or next(iter(sides.values()))
            holders.append(f"{code.get('id', '?')} ({code.get('path', '?')})")
        ids = sorted(str(side.get("id", "?")) for sides in families.values() for side in sides.values())
        problems.append(
            f"ERR [{', '.join(ids)}]: the project '{project}' gives the product name "
            f"'{name}' to {len(families)} different units - {', '.join(holders)}. One name "
            "resolves one file: the drain selects and attributes units by that name, so a "
            "plan with two owners of one name cannot say which unit a verdict belongs to. "
            "Decide once: the capability is ONE unit that every consumer pins through the "
            "symbol table (the context map's flow states its product name - a shared need "
            "is a shared unit, not two copies), or each context's own product carries a "
            "context-qualified name. Never leave both files on one tree under one name")
    return problems

def _stage0_family_errors(staged, world=None):
    """ONE scaffold and ONE build-manifest per domain: the
    per-context sessions share a single build file, so a coordinate two contexts each
    notice would be scheduled twice and the container would mutate the same file in two
    stage-0 sessions - last writer wins, first duty silently lost. The families are
    keyed by their export marker (never by path shape): a second task
    with the same family export in the same project is refused naming the FIRST one,
    because the lawful remedy is to amend that task (a repair pass may edit it; a
    planning session may not touch another context's draft) - or to read the symbol
    table's `build_manifest` before emitting at all."""
    seen = {}
    for record in list(staged) + list((world or {}).values()):
        if not isinstance(record, dict) or int(record.get("stage") or 0) != 0:
            continue
        export = str(record.get("export", "")).strip()
        if export not in (SCAFFOLD_EXPORT, BUILD_MANIFEST_EXPORT):
            continue
        ids = seen.setdefault((str(record.get("project", "")), export), [])
        tid = str(record.get("id", "?"))
        if tid not in ids:
            ids.append(tid)
    problems = []
    for (project, export), ids in sorted(seen.items()):
        if len(ids) > 1:
            problems.append(
                f"ERR [{', '.join(sorted(ids[1:]))}]: a second '{export}' stage-0 task for "
                f"project '{project}' - the domain ships ONE scaffold and ONE build-manifest "
                f"mutation of the build file (the first is {sorted(ids)[0]}); if its intent "
                "lacks a coordinate you need, report the gap and the repair pass amends the "
                "ONE task - never schedule a twin over the same file")
    return problems

# _SIB names are bound by the package __init__ once every submodule exists: module
# __getattr__ (PEP 562) does not intercept LOAD_GLOBAL inside a function, and a direct
# import would form a cycle.
