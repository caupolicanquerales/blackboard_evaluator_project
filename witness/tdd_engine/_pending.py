"""tdd_engine._pending: _pending_symbols_of, _resolvable_types, _package_demand_map, _unresolvable_missing, _queued_main_file_owners ..."""
import sys
from importlib import import_module as _im
import heapq
import json
import re
import shutil
import time
from pathlib import Path
import attempt_ledger
import assembly
import dispatchers
import refactor_audit
import settings
import task_queue
import test_gate
import tasks
import telemetry
import verification
import workspace
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_identifier_tokens': '_attribution',
}


def _pending_symbols_of(project, exclude_id):
    """Types a sibling task still has to produce for this domain.

    Includes tasks quarantined in error/: a class whose owner waits there is a RESTORE
    problem (--retry), not a scheduling hole - consumers must defer, never abort the
    domain over it. Strict by design: only a task's EXPORT counts - intent-named types
    have no file and no producer, and counting them made the deferral rule wait forever
    on a symbol nobody would ever write.
    """
    names = set()
    for folder in (settings.QUEUE_DIR, settings.ERROR_DIR):
        for f in folder.glob(f"T2-*-{project}.json"):
            try:
                peer = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(peer, dict) and peer.get("id") != exclude_id:
                name = tasks.exported_product(peer)
                if name:
                    names.add(name)
    return names

def _resolvable_types(project, exclude_id):
    """Types the domain can still legitimately grow: exports of units in flight (queue
    or quarantine — a class whose owner waits in error/ is a RESTORE problem (--retry),
    not a hole) and names declared on disk. File stems AND nested declarations count:
    a collaborator woven as a NESTED type (record Row inside Box.java) is
    declared; visibility/import mismatches across units are code defects the retry loop
    fixes, not holes. source_files() is layout- and extension-agnostic."""
    resolvable = _pending_symbols_of(project, exclude_id)
    project_root = workspace.project_root_for(project)
    resolvable |= {f.stem for f in test_gate.source_files(project_root)}
    for src in test_gate.source_files(project_root):
        try:
            resolvable |= set(re.findall(r"\b(?:class|interface|enum|record)\s+([A-Z]\w*)",
                                         src.read_text(encoding="utf-8", errors="ignore")))
        except OSError:
            continue
    return resolvable

def _package_demand_map(result):
    """{symbol: {packages}} for classes missing from packages that RESOLVE.

    (O1 2026-11-25) This used to be a javac pairing scan over the excerpt text; the
    tool now normalizes `symbol:` + `location: package` into package_symbol_demands,
    and the engine reads the field. javac prints `location: package X` ONLY when X
    RESOLVES - the package exists on the classpath and merely lacks the class. That
    is a payload defect of the importing file: no planner can schedule a unit that
    exports a class into someone else's library, and the importing unit's own gate
    must bounce its coder (2026-11-18 live: a coder wrote import
    org.springframework.r2dbc.core.Parameters; the classification read the bare token
    as a scheduling hole and aborted a healthy domain at task 8 of ~110).
    """
    out = {}
    for d in (result.get("package_symbol_demands") or []):
        if not isinstance(d, dict):
            continue
        symbol = str(d.get("symbol") or "").split("<")[0]
        pkg = str(d.get("package") or "")
        if symbol and pkg:
            out.setdefault(symbol.split(".")[-1], set()).add(pkg)
    return out

def _unresolvable_missing(result, task):
    """Missing symbols no queued task exports and no source on disk declares.

    These are scheduling holes, not code defects: deferring on them livelocks the
    domain (the owner may be quarantined, or may never have existed). The orchestrator
    aborts loudly instead of spinning, and names the remedy.
    """
    if not isinstance(result, dict):
        return []
    # Fully qualified JDK names inside javac method signatures (the arity description of
    # `cannot find symbol: method of(java.lang.String,java.time.Instant,double)`) tokenize
    # into bare type names: strip them, then subtract the known JDK short names, or a
    # contract-arity defect reads as a scheduling hole and aborts a healthy run.
    raw = " ".join(str(item) for item in (result.get("missing_symbols") or []))
    raw = re.sub(r"\b(?:java|javax|jakarta)\.[\w.]*", "", raw)
    # Only TYPE-shaped symbols can be scheduling holes. Lowercase tokens are javac
    # method/variable mismatches between woven units: real code defects the normal
    # retry loop fixes with the javac log, not aborts.
    tokens = {t for t in _identifier_tokens(raw) if t[:1].isupper() and tasks.is_type_shape(t)}
    tokens -= test_gate.java_lang_names() | set(test_gate.JDK_TYPES)
    if not tokens:
        return []
    resolvable = _resolvable_types(task.get("project", ""), task["id"])
    # A symbol the log attaches to a resolvable surface (a nested type located in
    # class Box, a method located on a variable of type Box<T>) comes
    # with that surface once its producer lands or is charged: conditional, not a hole.
    for demand in (result.get("member_demands") or []):
        if isinstance(demand, dict) and (demand.get("owner") in resolvable
                                         or demand.get("owner") == tasks.exported_product(task)):
            tokens -= _identifier_tokens(str(demand.get("member") or ""))
    # A class the log locates INSIDE an existing classpath package is a code defect of the
    # importing unit, never a schedulable type (see _package_demand_map). Only a
    # package that is itself unknown is left as a possible planning hole, conservatively.
    located = _package_demand_map(result)
    if located:
        ext = test_gate.external_type_index(workspace.project_root_for(task.get("project", "")))
        ext_packages = {fqn.rsplit(".", 1)[0] for names in ext.values() for fqn in names}
        for token in list(tokens):
            for pkg in located.get(token, ()):
                if pkg in ext_packages:
                    tokens.discard(token)
                    break
    return sorted(tokens - resolvable)

def _queued_main_file_owners(project):
    """{production file basename: task id} for one domain, queued OR quarantined.

    A stage-2 task's `path` IS the production file it writes - in every layout and
    language - so ownership needs no extension or src/main assumption: it comes from
    the task records themselves. Quarantined owners count: their file is pending a
    --retry restore, and a consumer whose blame names one defers instead of burning
    its own attempts on a symbol that will return.
    """
    owners = {}
    for folder in (settings.QUEUE_DIR, settings.ERROR_DIR):
        for f in folder.glob(f"T2-*-{project}.json"):
            try:
                peer = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            path = str(peer.get("path", "")).replace("\\", "/")
            if path:
                owners[path.split("/")[-1]] = peer.get("id")
    return owners

def _sibling_payloads_pending(task):
    """Ids of same-domain stage-2 tasks still without a woven payload.

    Surefire compiles every test source of the module, so a gate run while a sibling unit is
    still un-implemented can only fail on that sibling's symbols. Weaving is cheap and the
    gate is not: the orchestrator defers the gate until every payload of the domain exists,
    then one wave of gates decides the units. Without this, a pass costs one full build per
    unit and the domain never converges, because each unit's failure belongs to a peer that
    was never run.

    A QUARANTINED sibling with its payload DISCARDED counts too: its class is absent from
    the tree exactly like an unwoven one, and the restore loop gives it a re-emit attempt -
    charging peers for the hole in the meantime is the storm the ledger then feeds (measured
    live 2026-11-12: three mutually-referencing units cycled restore -> 3 blind charges ->
    discard -> repeat, while every bystander's gate ran against the partial tree).
    """
    project = task.get("project", "")
    pending = [pid for pid in dispatchers.payloadless_t2_ids(project) if pid != task["id"]]
    for f in settings.ERROR_DIR.glob(f"T2-*-{project}.json"):
        pid = f.name.split("-")[0] + "-" + f.name.split("-")[1]
        if pid != task["id"] and not (settings.ROOT / "blackboard" / "coder-changes"
                                      / f"{pid}.json").is_file():
            pending.append(pid)
    return pending

def _testless_peers(task):
    """This task plus same-domain stage-1 tasks whose test file is not on disk yet.
    Writing distinct test files cannot race (the shared target/ risk is the RUN, and
    each unit still runs its own red probe); the batch message carries each unit's
    collaborator table, so testers share the cold start - skills, manifest, baseline -
    that a per-unit session pays twenty times over."""
    root = workspace.project_root_for(task["project"])
    same = []
    for f in sorted(settings.QUEUE_DIR.glob(f"T1-*-{task['project']}.json")):
        try:
            peer = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(peer, dict) or peer.get("id") == task["id"]:
            continue
        path = str(peer.get("path", ""))
        if path and not workspace.task_path(task["project"], path).is_file():
            same.append(peer)
    return [task] + sorted(same, key=lambda p: str(p.get("path")))

def _payloadless_peers(task):
    """This task plus same-domain stage-2 tasks still lacking a coder payload."""
    mine = dispatchers.payloadless_t2_ids(task.get("project", ""))
    same = []
    for peer_id in sorted(mine):
        if peer_id == task["id"]:
            continue
        for f in settings.QUEUE_DIR.glob(f"{peer_id}-*.json"):
            try:
                peer = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(peer, dict) and peer.get("project") == task.get("project"):
                same.append(peer)
    ordered = [task] + sorted((p for p in same if p.get("id") != task["id"]),
                              key=lambda p: str(p.get("path")))
    return ordered

class DeferredTask(Exception):
    """Stage-2 verification blocked by not-yet-implemented peer tasks; retry next pass."""

class FatalPipeline(Exception):
    """A deterministic check found a failure no agent can fix; abort before spending more tokens.

    Example: tests import packages absent from the scaffold's classpath. Only the build file
    can add them, and stage 2 may not edit it, so every gate of the domain would fail forever.
    """

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
