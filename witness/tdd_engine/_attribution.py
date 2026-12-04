"""tdd_engine._attribution: _note_on_quarantine, _peers_outstanding, _own_declared_supertypes, _peer_supertype_materialized, _peer_supertype_conflict ..."""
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
    '_package_demand_map': '_pending',
    '_pending_symbols_of': '_pending',
    '_queued_main_file_owners': '_pending',
    '_resolvable_types': '_pending',
    '_safe_read': '_terminal',
}


def _note_on_quarantine(task_id, notice):
    """Append a post-revert fact to the record already sent to error/: the quarantine
    reason is the operator's first read - a rolled-back artifact that holes the MAIN tree
    must live there, not only in the pass log."""
    file = next(iter(settings.ERROR_DIR.glob(f"{task_id}-*.json")), None)
    if file is None:
        return
    try:
        payload = json.loads(file.read_text(encoding="utf-8"))
        payload["error"] = str(payload.get("error", "")) + notice
        file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        return

def _peers_outstanding(task):
    """True when stage-2 tasks of the same domain are still in the queue (unevaluated peers)."""
    project = task.get("project", "")
    return any(settings.QUEUE_DIR.glob(f"T2-*-{project}.json"))

# Structural-compile phrases naming a SUPERTYPE signature conflict (javac:
# "does not override or implement a method from a supertype"; tsc: "incorrectly
# implements"). Generic text, like every other rule in this module.
def _own_declared_supertypes(task, result):
    """Supertype names the runner attributes to MY file (O1: the typed field is the
    ONLY source; the tool read the file's grammar, the engine never does)."""
    own = str(task.get("path", "")).split("/")[-1]
    return {str(s) for p in (result.get("problem_kinds") or [])
            if isinstance(p, dict) and p.get("file") == own and p.get("kind") == "supertype"
            for s in (p.get("supertypes") or [])}

def _peer_supertype_materialized(task, result):
    """Is a claimed supertype already a FILE on the tree (woven by its producer, gate or
    no gate)? A materialized port is concrete: the adapter can conform to it NOW, and
    the module cannot compile until someone does - so deferring BOTH the adapter (port
    'unresolved') and the producer (blame always foreign) deadlocks every gate on the
    same failure. Ledger caps (same-signature break, fed marker, grant cap) bound the
    churn if the port shape still moves."""
    declared = _own_declared_supertypes(task, result)
    if not declared:
        return False
    # (O2/O3 2026-11-25) A port is materialized when a COMPLETED task declares a
    # path that exists on disk and exports the name (registry fact), or the file is
    # simply on the tree (filesystem fact). Neither answer reads text.
    project = task["project"]
    root = workspace.project_root_for(project)
    for f in settings.COMPLETE_DIR.glob(f"T2-*-{project}.json"):
        rec = _safe_read(f)
        if not isinstance(rec, dict):
            continue
        export = str(tasks.exported_product(rec) or "")
        if (export in declared or export.split(".")[-1] in declared) \
                and workspace.task_path(rec.get("project", project),
                                        rec.get("path", "")).is_file():
            return True
    stems = {f.stem for f in test_gate.source_files(root)}
    return bool(declared & stems)

def _peer_supertype_conflict(task, result):
    """True when a structural failure in MY file blames a supertype another QUEUED
    unit still owns. While the port's producing task has not passed its own gate, its
    method set can still move; no payload of this adapter converges on a moving
    contract (observed once: seven paid sessions on one identical conflict). The remedy
    is the peer landing, not another coder session: defer.

    The runner's `problem_kinds` field owns every toolchain grammar (O1 - the engine
    decision input is typed; the prose fallback was deleted 2026-11-25 together with
    the phrase tables, since caches no longer accept pre-schema verdicts).
    """
    # (O1 2026-11-25) The tool classified MY positioned compile errors and carried the
    # blamed file's declared supertypes; the engine intersects with pending exports.
    # The message-phrase fallback is DELETED: memo/wave/verify caches refuse
    # pre-schema verdicts, so no decision path can ever see untyped text again.
    declared = _own_declared_supertypes(task, result)
    if not declared:
        return False
    return bool(declared & _pending_symbols_of(task.get("project", ""), task["id"]))

def _own_structural(result, own, locations=()):
    """A failure in MY file that is more than ripple from a foreign broken definition.

    (O1 2026-11-25) ONLY the runner's typed `problem_kinds` decide - anything but
    `missing-symbol` is structural. The cascade-shape prose table is deleted; the
    `locations` parameter survives for call compatibility and is never read."""
    return any(p.get("file") == own and p.get("kind") != "missing-symbol"
               for p in (result.get("problem_kinds") or []) if isinstance(p, dict))

def _own_type_member_demand(result, task):
    """True when the runner reported a missing method/constructor/member ON THE TYPE THIS
    UNIT EXPORTS. `member_demands` is the run-test-tool's normalized view of every
    compiler's receiver/location grammar (the tool owns the syntax, this engine reads a
    field) - so attribution asks no language question. It outranks the pending-peer-symbol
    deferral: if every unit defers because SOME missing name belongs to a peer, nobody
    repairs the additive member and the domain livelocks in shared compile errors
    (a demanded method that every peer defers to, unit by unit, while its owner waits
    idle, is the observed failure)."""
    export = tasks.exported_product(task) or ""
    if not export:
        return False
    resolvable = None
    for demand in (result.get("member_demands") or []):
        if not isinstance(demand, dict) or not _owner_matches_export(demand.get("owner", ""),
                                                                     export):
            continue
        kind = demand.get("kind")
        if kind in ("method", "constructor", "property", "attribute", "variable"):
            return True
        if kind == "class":
            # `symbol: class Foo located in Bar` reads two ways: Foo is a NESTED type of
            # Bar (Bar's producer owns it) or a plain missing top-level type USED inside
            # Bar (whose producer or import wiring owns it). Only the nested reading is
            # Bar's fault: if Foo is anywhere else resolvable in the domain - a pending
            # export, a declared type - the gap is not on Bar's surface.
            names = _identifier_tokens(str(demand.get("member") or ""))
            if not names:
                continue
            if resolvable is None:
                resolvable = _resolvable_types(task.get("project", ""), task["id"])
            if not names & resolvable:
                return True
    return False

def _own_test_file(task):
    """The basename of this unit's frozen test: resolved through its T1 record in the
    task index (red-phase records carry verdicts, not paths)."""
    index = task_queue.load_index()
    for dep in task.get("dependsOn") or []:
        t1 = index.get(str(dep))
        if (isinstance(t1, dict) and str(dep).startswith("T1-")
                and isinstance(t1.get("path"), str)):
            return t1["path"].split("/")[-1]
    return ""

def _warn_unrevertable_poison(task):
    """A quarantined unit whose payload WAS spliced but has no weave baseline cannot be
    reverted - the tree keeps its code and every peer gate pays a full build to rediscover
    the same mystery error (seed-002 rerun 13:42: four WOVEN-UNVERIFIED dependents of a
    failed metrics unit stayed poisoned in silence). Log the state and the remedy loudly."""
    payload = settings.ROOT / "blackboard" / "coder-changes" / f"{task['id']}.json"
    weave_result = settings.BLACKBOARD / "weave-results" / f"{task['id']}.json"
    if payload.is_file() and weave_result.is_file():
        print(f"[warn ] {task['id']}: payload was woven but NO baseline exists to revert to - "
              f"{task.get('path', '?')} stays in the tree; peers pay a full build per gate "
              "until --retry re-weaves this unit green or the operator restores the file")

def _payload_proven_harmless(task):
    """True when a quarantine-time payload is PROVEN not to poison the shared tree.

    The proof is the just-adjudicated verdict itself (fresh memo on current bytes):
    status=assertion_failure means the whole module COMPILED and the suite RAN TO
    COMPLETION with this payload spliced in, and the unit's own test class was the
    one adjudicated red. Reverting such a payload deletes a type other units' files
    import - it holes the shared tree and freezes every gate (the live T2-003
    domain freeze: same-signature quarantine -> revert -> `missing=SampleValidator`
    -> all 10 peers deferred, forever). A compile_error/not_run/timeout verdict (or
    no fresh memo at all) keeps the classic revert: poison proven or unproven.
    """
    payload = settings.ROOT / "blackboard" / "coder-changes" / f"{task['id']}.json"
    weave_result = settings.ROOT / "blackboard" / "weave-results" / f"{task['id']}.json"
    if not (payload.is_file() and weave_result.is_file()):
        return False
    memo = test_gate.last_adjudicated(task)
    if not isinstance(memo, dict):
        return False
    result = memo.get("result")
    return isinstance(result, dict) and result.get("status") == "assertion_failure"

def _pending_bean_demand(result, task):
    """True when a context-boot failure demands a bean a PENDING PEER must bring.
    `bean_demands` is the runner's normalized 'the application context needs a bean
    of type X' fact (every toolchain keeps its phrasing inside the tool). A boot-wide
    frozen test can only pass once the WHOLE bean graph exists: while a demanded bean
    is a queued/quarantined peer's exported product, no payload here can converge -
    defer (zero cost: the payload stays woven, the tree keeps compiling, and an
    auto-grant recharges this unit informed when the world moves). Charged instead
    when the demanded bean IS this unit's own exported type (making that type a bean
    is its contract's work), when the demanded CLASS is already materialized on the
    tree (what is missing is REGISTRATION - a @Bean/@Component in someone's own file,
    the plan's wiring unit; deferring every demanding unit deadlocks the domain on
    one boot failure - observed live: 19 units blocked on SampleValidator while its
    woven-but-locked class sat in the tree; the ledger caps bound bystander churn),
    or when NO pending peer owns it at all (surfacing, not deadlock).
    """
    beans = result.get("bean_demands") if isinstance(result, dict) else None
    if not beans:
        return False
    simple = {str(bean).rsplit(".", 1)[-1] for bean in beans}
    if tasks.exported_product(task) in simple:
        return False
    materialized = {f.stem for f in
                    test_gate.source_files(workspace.project_root_for(task.get("project", "")))}
    if simple & materialized:
        return False
    owners = _queued_main_file_owners(task.get("project", ""))
    pending = set()
    for name, owner_id in owners.items():
        if owner_id and owner_id != task["id"]:
            pending.add(name.rsplit(".", 1)[0] if "." in name else name)
    return bool(simple & pending)

def _mock_impossible_owner(result, task):
    """The id of a FOREIGN unit whose exported type a frozen test can no longer stub
    (`mock_impossible` = the runner's normalized Mockito sealed/final gap). The mocking
    unit owns no editable surface for that fact - its test is frozen and the closure
    lives in the collaborator's file - so the producer that closed the type is charged
    (2026-11-16: an evaluator sealed an event interface and the CONSUMER's 7 stub-based
    tests died; T2-023 burned its whole life budget on a file it must not touch).
    None when the closed type IS this unit's own product: keeping a collaborator it
    itself ships stubbable is part of ITS contract, and it gets charged normally."""
    names = result.get("mock_impossible") if isinstance(result, dict) else None
    if not names:
        return None
    own = tasks.exported_product(task)
    for tid, rec in sorted(task_queue.load_index(include_error=True).items()):
        if (str(rec.get("project", "")) == str(task.get("project", ""))
                and int(rec.get("stage") or 0) == settings.TDD_STAGE
                and tasks.exported_product(rec) in set(names)
                and tasks.exported_product(rec) != own):
            return tid
    return None

def _owner_matches_export(owner, export):
    """Does a javac demand-owner spell THIS unit's exported type?

    `tasks.exported_product` is the SIMPLE name; the toolchains print owners as simple,
    package-qualified (`com.x.Color`), or the NESTED `OUTER.Inner` / `com.x.OUTER.Inner`
    shape - the outer segment owns the surface. The old exact `owner != export` comparison
    matched none of the qualified spellings, so demands on `TelemetryEvent.Type` charged
    nobody and every unit of the domain deferred on it (observed live 2026-11-18 15:20).
    """
    if not owner or not export:
        return False
    owner, export = str(owner).strip(), str(export).strip()
    if owner == export:
        return True
    o_parts = owner.split(".")
    e_simple = export.split(".")[-1]
    if o_parts[-1] == e_simple:
        return True
    return len(o_parts) >= 2 and o_parts[-2] == e_simple and o_parts[-1][:1].isupper()

def _unambiguous_member_demand(result, task):
    """A javac-proven statement about THIS type's own surface, independent of any caller.

    `symbol: variable LATE located in class ValidationStatus` cannot be repaired at the call
    site - the constant either exists on the enum or it does not - so it does not need the
    peer-call-site adjudication the method demands wait for. Method/constructor demands stay
    guarded: their spelling is only proven by the callers' own-file attempts.
    """
    export = tasks.exported_product(task) or ""
    for demand in (result.get("member_demands") or []):
        if isinstance(demand, dict) and demand.get("kind") in ("variable", "property", "attribute") \
                and _owner_matches_export(demand.get("owner", ""), export):
            return True
    return False

def _own_hallucinated_import(result, task, locations=()):
    """True when a symbol miss IN MY FILE names a class inside an EXISTING external package.

    Such an import references a type no task of this domain can ever produce and no peer edit
    can conjure: javac proves it against the classpath, so it is structural to MY payload, not
    a cascade. Without this edge the ANY-cascade rule defers the owner of the bad import as
    long as some other blamed file belongs to a peer (2026-11-18 live:
    import org.springframework.r2dbc.core.Parameters sat in line 13 of the repository's OWN
    file while IngestPacketUseCase.java belonged to T2-017 - T2-019 never got charged,
    consumed stayed 0, and the domain re-fatals on stuck passes forever).
    """
    own = str(task.get("path", "")).split("/")[-1]
    if own not in set(result.get("blamed_files") or []):
        return False
    located = _package_demand_map(result)
    if not located:
        return False
    ext = test_gate.external_type_index(workspace.project_root_for(task.get("project", "")))
    ext_packages = {fqn.rsplit(".", 1)[0] for names in ext.values() for fqn in names}
    return any(pkg in ext_packages for pkgs in located.values() for pkg in pkgs)

def _blocked_by_peers(result, task):
    """True when a red stage-2 gate is NOT this unit's own fault.

    Surefire compiles the whole source set: a missing peer (or a test that will
    only compile once other tasks land) fails every task of the domain. The only
    compile failure worth retrying is one STRUCTURALLY located in this unit's own file
    (every toolchain prints "file:line: message"); a cascade of foreign symbol misses
    is a peer problem the coder cannot fix, so defer instead of burning the attempts.
    """
    if not isinstance(result, dict):
        return False
    if _pending_bean_demand(result, task):
        return True              # runtime wiring gap: a pending peer's bean is demanded
    if _mock_impossible_owner(result, task):
        return True              # a peer CLOSED a type this unit's frozen test stubs
    if result.get("status") not in ("compile_error", "error"):
        return False
    owners = _queued_main_file_owners(task.get("project", ""))
    own = str(task.get("path", "")).split("/")[-1]
    blamed = set(result.get("blamed_files") or [])      # O1: typed, no text scan
    main_names = blamed & set(owners)
    if own in main_names:
        # OWN FILE FIRST: a structural error in this unit's own file is always fixable
        # by its payload, no matter which peer symbols are missing - deferring on the
        # pending-peers rule while the own file is structurally broken forms a
        # two-node deferral CYCLE (wiring unit waits for the class, class owner waits
        # for the wiring file - observed live 14:58, both sides provably idle).
        # A "cannot find symbol" in the own file is still a cascade from a foreign
        # broken definition, which no payload of this unit can repair - defer.
        own_structural = _own_structural(result, own)
        if own_structural and _peer_supertype_conflict(task, result) \
                and not _peer_supertype_materialized(task, result):
            return True    # the supertype is not on the tree yet: nothing to adapt to, defer
                           # (materialized port: fall through to charge - deferral would
                           # deadlock both gates on the same module-wide compile failure)
        if not own_structural and any(owners.get(name) != task["id"] for name in main_names) \
                and not _own_hallucinated_import(result, task):
            return True
        return False                       # the own file is structurally broken: real retry
    if _own_type_member_demand(result, task):
        # A demand on MY exported type usually means MY payload must add the member.
        # But when EVERY blamed main file belongs to another still-live queued unit
        # and my own file is not blamed at all, the "missing member" is proven only
        # through THEIR (unadjudicated, possibly malformed) call sites - charging the
        # demand owner burned 3 attempts on T2-017 for the wiring unit's syntax while
        # the wiring file itself stayed the true defect (seed-002 rerun 14:03).
        # Let the peers' own-file attempts resolve their call sites first; if the gap
        # is genuinely mine, my frozen test will charge me afterwards.
        if main_names and all(owners.get(name) != task["id"] for name in main_names) \
                and not _unambiguous_member_demand(result, task):
            return True
        return False             # additive member demanded on MY exported type: nothing defers it
    if result.get("status") == "compile_error":
        missing_tokens = _identifier_tokens(" ".join(str(item) for item in (result.get("missing_symbols") or [])))
        if missing_tokens & _pending_symbols_of(task["project"], task["id"]):
            return True          # a queued peer will resolve this symbol; do not burn attempts
    if main_names and all(owners.get(name) != task["id"] for name in main_names):
        return True              # every blamed production file belongs to other queued units
    if blamed and not main_names:
        # 1) A compile error in a frozen test is FIRST the contract duty of that test's
        #    OWN implementer (the stage-2 unit whose T1 record points at this test file):
        #    its payload must make the call its own contract shows compile - add the
        #    overload/factory the log names. "incompatible types" pair defects land here
        #    for the service unit, not for the units whose types merely APPEAR in the
        #    message (an earlier drain charged the argument type's owner for a call its
        #    file does not declare).
        my_test = _own_test_file(task)
        if my_test and my_test in blamed:
            return False                   # my contract's own test file fails: real retry
        # 2) Otherwise only DEMANDS attribute: `member_demands` is the runner's normalized
        #    "type X lacks member m" fact (the tool owns every compiler's phrasing; the
        #    engine reads the field). The task exporting the located type retries.
        #    Conversion/arity defects without a demand name types only as incidental
        #    arguments - blaming those units charges bystanders.
        demands = [d for d in (result.get("member_demands") or []) if isinstance(d, dict)]
        if not demands:
            return True
        located = {str(d.get("owner") or "") for d in demands if str(d.get("owner") or "").strip()}
        named = {owner_id for name, owner_id in owners.items()
                 if any(_owner_matches_export(owner, name.removesuffix(".java"))
                        or _owner_matches_export(owner, name) for owner in located)}
        if task["id"] in named:
            return False                   # the gap sits in MY exported type: real retry
        return True                        # another queued unit owns the named type: defer
    if result.get("status") != "compile_error":
        return False
    export = tasks.exported_product(task) or ""
    items = result.get("missing_symbols") or []
    if export and export in _identifier_tokens(" ".join(str(item) for item in items)):
        return False
    # Structured evidence only: symbols still expected from the tree, or an open demand
    # somewhere, means the compile failure is not this unit's own defect yet.
    return bool(items) or bool(result.get("member_demands"))

def _identifier_tokens(text):
    import re
    return set(re.findall(r"[A-Za-z_$][\w$]*", text))

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
