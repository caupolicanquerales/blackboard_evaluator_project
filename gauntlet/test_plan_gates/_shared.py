"""test_plan_gates - the PLANNING boundary: what the board accepts.

Ported from the monolithic gauntlet. Every check runs
through a PUBLIC boundary - task_queue emit/lint/claim, the ddd spec gates, the
plan drivers - judged on returned refusal strings and files moved on the board.
No assertion reads witness source or profile prose: that class of check now lives
in the registry-driven test_agent_contracts.py and the SpecContract suite.
Sections state the behaviour they pin inline."""

import contextlib
import io
import json
import shutil
import sys

from pathlib import Path
from pathlib import Path as _Path

_HERE = Path(__file__).resolve().parents[1]
_REPO = _HERE.parent
sys.path.insert(0, str(_REPO / "witness"))
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_REPO / "watchers"))
SEC_REPO = _REPO

import settings
from gauntlet_lib import gtask, task
import assembly
import attempt_ledger
import ddd
import plan_obligations
import plan_wave
import prompts
import task_queue
import tasks as tasks_mod
import tdd_engine
import test_gate
import workspace



# --- shared builders and plan-shaped constants (module scope on purpose:

#     the sections are one chained suite; promoting the vocabulary

#     makes every chunk independently runnable and kills the duplicate defs

#     the AST split left behind) ---

FULL_FLOOR = {"correlation_key": "cid",
              "correlation": {"posture": "ambient"},
              "step_logs": ["packet received (IngressPacket)"],
              "audit_trail": {"port": "Audit.record(A)"},
              "metrics": [{"name": "packets.received", "type": "counter", "tags": []},
                          # placeholder counter so floors that swap in the generic
                          # "x done" step stay paired under rule (u) layer 1
                          {"name": "jobs.done", "type": "counter", "tags": []}],
              "export": {"logs": "ecs file sink"}}

sl_hints = {"package": "com.demo.sl", "implements": [], "dependencies": [],
            "methods": [{"signature": "go()", "returns": "void"}]}

sig_hints = {"package": "com.w", "implements": [], "dependencies": [],
             "methods": [{"signature": "boolean publish(Event e)", "returns": "boolean"}]}

xu_hints = {"package": "com.x", "implements": [], "dependencies": [],
            "methods": [{"signature": "record(E e)", "returns": "void"}]}

z_hints = {"package": "com.z", "implements": [], "dependencies": [],
           "methods": [{"signature": "ping()", "returns": "void"}]}

guard_hints = {"package": "com.voc.guard", "implements": [], "dependencies": [],
               "methods": [{"signature": "admits(String cid)", "returns": "boolean",
                            "semantics": "true admits the caller, false denies it"}],
               "routes": [{"method": "POST", "path": "/voc/ingest", "duty": "uses"}]}

Z_ENTRY_HINTS = {"package": "com.surf.entry", "implements": [], "dependencies": [],
                 "methods": [{"signature": "accept(byte[] payload)", "returns": "void",
                              "semantics": "acknowledges the packet"}],
                 "routes": [{"method": "POST", "path": "/api/samples", "duty": "serves"}]}

Z_ENTRY_PINNED = {"package": "com.surf.entry", "implements": [],
                  "dependencies": [{"type": "Guard", "task_id": "T2-673"}],
                  "methods": Z_ENTRY_HINTS["methods"],
                  "routes": [{"method": "POST", "path": "/api/samples", "duty": "serves"}]}

_clm_h = {"package": "com.clm.a", "implements": [], "dependencies": [],
          "methods": [{"signature": "run()", "returns": "void"}]}

_te_export = "com.x.TelemetryEvent"

SEC_SLUG = "sec"

SEC_FILE = settings.COMPLETE_DIR / f"security-spec-{SEC_SLUG}.json"

Z_SLUG = "surf"

VOC_SLUG = "voc"

CFG_SLUG = "cfg"

AIS = "ais"

PFS = "pfs"

CLM = "clm"


VOC_FACADE_OK = {"package": "com.voc.obs", "implements": [], "dependencies": [],
                 "methods": [{"signature": "accepted()", "returns": "void"}],
                 "meters": [{"name": "voc.accepted", "duty": "owns"}]}

VOC_CONS_OK = {"package": "com.voc.app", "implements": [],
               "dependencies": [{"type": "Facade", "task_id": "T2-641"}],
               "methods": [{"signature": "run()", "returns": "void"}],
               "meters": [{"name": "voc.accepted", "duty": "uses"}],
               "routes": [{"method": "POST", "path": "/voc/ingest", "duty": "serves"}]}

def cfg_scaffold():
    s = gtask("T0-631", "Scaffold", 0, project=CFG_SLUG, path="pom.xml",
              intent="Generate the cfg project root")
    s["layer"] = "root"
    s["export"] = task_queue.SCAFFOLD_EXPORT
    return s

xs = settings.ROOT / "xs-service"


def xs_tree():
    """The delivered Java service tree the substrate gates inspect. Every section that
    READS it seeds it first (building it inside one section would let others pass
    only in module order - a FileNotFoundError where a verdict belongs)."""
    for _d in ("src/main/java/com/a", "src/test/java/com/a", "src/main/resources"):
        (xs / _d).mkdir(parents=True, exist_ok=True)
    (xs / "pom.xml").write_text("<project><dependency>flyway-core</dependency></project>")
    (xs / "src" / "main" / "java" / "com" / "a" / "App.java").write_text(
        "package com.a;\n@SpringBootApplication\npublic class App {\n"
        "  public static void main(String[] a) {}\n}\n")
    (xs / "src" / "test" / "java" / "com" / "a" / "AppTests.java").write_text(
        "package com.a;\n@SpringBootTest\nclass AppTests {}\n")
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  r2dbc:\n    url: r2dbc:h2:mem:///db\n")
    return xs

Z_DUTY = {"spec_ref": "AZ-01", "obligation": "admit only rows the caller owns",
          "capability": "tenant-scoped-query", "unit_kind": "ownership-predicate"}

VOC_SCAFFOLD = gtask("T0-640", "Scaffold", 0, project=VOC_SLUG, path="pom.xml",
                     intent="Generate the voc project root")


Z_ROW = {"id": "AZ-01", "surface": "intake write", "operation": "POST",
         "principal_ids": ["P-01"], "roles": ["device"], "scopes": ["ingest"],
         "ownership_rule": "owner-and-tenant", "client_supplied_ids": ["device_key"],
         "decision_point": {"layer": "application", "component": "Intake"}, "default": "deny",
         "effect_on_deny": "unauthenticated", "fields_read": [], "fields_written": ["DC-01"],
         "audit_event": "intake-denied", "test_duty": "permitted, denied, cross-owner"}

Z_GUARD_HINTS = {"package": "com.surf.guard", "implements": [], "dependencies": [],
                 "methods": [{"signature": "permits(String tenantKey)", "returns": "boolean",
                              "semantics": "true admits, false denies at the boundary"}]}

Z_PERMIT_HINTS = {"package": "com.surf.permit", "implements": [], "dependencies": [],
                  "methods": [{"signature": "tryAcquireTurn(String sessionId)", "returns": "boolean",
                               "semantics": "true admits the turn, false denies it at capacity"}]}

_clm_t = gtask("T1-682", "Admit", 1, deps=("T0-681",), project=CLM,
               path="src/test/java/com/clm/a/AdmitTest.java", hints=_clm_h,
               intent="asserts admission")

_clm_u = gtask("T2-682", "Admit", 2, deps=("T1-682",), project=CLM, hints=_clm_h,
               intent="the guard admits the flow")

_clm_scaffold = gtask("T0-681", "Scaffold", 0, project=CLM, path="pom.xml",
                      intent="Generate the clm root")

_clm_steplog_claim = ["packet received (IngressPacket)"]

def sec_spec(mutate=None):
    """One lawful spec in the shape references/security-spec.schema.json tables (trimmed to
    the fields these gates read; Q1 pins the full key contract against the engine)."""
    spec = {
        "schema_version": "1.0", "report_type": "security-spec", "slug": SEC_SLUG,
        "metadata": {"generated_at": "2026-11-17T00:00:00-03:00",
                     "agent": "agent-security-architect", "inputs": ["execution-strategy"],
                     "confidence": "high"},
        "assumptions": [{"id": "AS-01", "text": "callers arrive authenticated",
                         "source": "context-map", "excludes": "anonymous intake"}],
        "trust_boundaries": [{"id": "TB-01", "name": "caller to intake", "from": "device",
                              "to": "Intake", "untrusted_inputs": ["payload"],
                              "controls": ["AZ-01"]}],
        "principals": [{"id": "P-01", "name": "device", "kind": "device", "source": "actors",
                        "authentication": "required", "credential_capability": "device-credential-proof",
                        "identity_claims": ["tenant_id"]}],
        "data_classification": [{"id": "DC-01", "concept": "location", "class": "confidential",
                                 "pii": True, "secret": False, "fields": ["latitude"],
                                 "at_rest": "envelope-encryption", "in_transit": "tls",
                                 "masking": "partial", "retention": "90d", "deletion": "hard",
                                 "log_visibility": "masked", "error_visibility": "forbidden",
                                 "export_visibility": "masked", "reason": "tracks a person"}],
        "authorization_matrix": [
            {"id": "AZ-01", "surface": "intake write", "operation": "POST",
             "principal_ids": ["P-01"], "roles": ["device"], "scopes": ["ingest"],
             "ownership_rule": "owner-and-tenant", "client_supplied_ids": ["device_key"],
             "decision_point": {"layer": "application", "component": "Intake"}, "default": "deny",
             "effect_on_deny": "unauthenticated", "fields_read": [], "fields_written": ["DC-01"],
             "audit_event": "intake-denied", "test_duty": "permitted, denied, cross-owner"},
            {"id": "AZ-02", "surface": "sample read", "operation": "GET", "principal_ids": ["P-01"],
             "roles": ["device"], "scopes": ["read"], "ownership_rule": "tenant",
             "client_supplied_ids": ["sample_id"],
             "decision_point": {"layer": "application", "component": "Query"}, "default": "deny",
             "effect_on_deny": "forbidden-not-found", "fields_read": ["DC-01"],
             "fields_written": [], "audit_event": "read-denied", "test_duty": "foreign tenant refused"}],
        "invariants": [{"id": "SI-01", "rule": "no lookup by a client key skips the tenant clause",
                        "capability": "tenant-scoped-query", "enforcement_layer": "application",
                        "owner_context": "Intake", "failure_mode": "closed",
                        "verification": "cross-owner refused"}],
        "secrets": {"inventory": [{"id": "SD-01", "name": "device credential", "owner": "Intake",
                                   "custody": "external-key-store", "rotation": "90d",
                                   "must_not_appear_in": ["source", "logs"]}],
                    "handling_rules": ["never logged"]},
        "error_policy": {"allowed_fields": ["code", "message", "correlation_key"],
                         "never_expose": ["stack traces"], "security_audit_events": []},
        "duties": [
            {"spec_ref": "AZ-01", "obligation": "admit only rows the caller owns within its tenant",
             "capability": "tenant-scoped-query", "unit_kind": "ownership-predicate",
             "owner_context": "Intake"},
            {"spec_ref": "AZ-02", "obligation": "scope every read by the caller's tenant",
             "capability": "tenant-scoped-query", "unit_kind": "policy-adapter",
             "owner_context": "Intake"},
            {"spec_ref": "SI-01", "obligation": "decide admission at the boundary, failing closed",
             "capability": "deny-by-default", "unit_kind": "policy-port",
             "owner_context": "Intake"},
            {"spec_ref": "DC-01", "obligation": "mask classified fields on every egress surface",
             "capability": "log-redaction", "unit_kind": "redaction", "owner_context": "Intake"},
            # principal law: an in-matrix principal's credential_capability must be
            # discharged by SOME duty (with none, no consumer
            # chain is scheduled and the scope-check guards an unauthenticated road).
            {"spec_ref": "AZ-01", "obligation": "establish the device proof before any row decides",
             "capability": "device-credential-proof", "unit_kind": "credential-handling",
             "owner_context": "Intake"}],
        "risks": [{"id": "R-01", "risk": "credential reuse", "likelihood": "medium",
                   "impact": "high", "mitigation": "SD-01 rotation", "residual": "rotation window"}],
        "open_questions": [],
    }
    # a section may have installed its own strategy for this slug: the duty join keys against
    # THAT vocabulary, so the fixture follows it instead of asserting a name of its own
    _ctx = None
    try:
        _strat = json.loads((settings.COMPLETE_DIR / f"execution-strategy-{SEC_SLUG}.json")
                            .read_text(encoding="utf-8"))
        _ctx = [str(c).strip() for c in (_strat.get("bounded_contexts") or []) if str(c).strip()]
    except (OSError, ValueError):
        _ctx = None
    if _ctx:
        for duty in spec["duties"]:
            duty["owner_context"] = _ctx[0]
    if mutate:
        mutate(spec)
    SEC_FILE.write_text(json.dumps(spec))
    return spec

def sec_task(tid, stage, path, intent, export, deps=(), hints=None, layer=None):
    record = {"id": tid, "targetAgent": settings.STAGE_AGENTS[stage], "stage": stage,
              "dependsOn": list(deps), "path": path, "kind": settings.STAGE_KINDS[stage][0],
              "layer": layer or ("root" if stage == 0 else "application"), "feature": None,
              "export": export, "intent": intent, "project": SEC_SLUG}
    if hints is not None:
        record["ast_hints"] = hints
    return record

def sec_reset():
    """Clear this section's board only: ids are refused twice, and deleting another
    project's records would break pin closures the earlier sections still assert."""
    for folder in (settings.QUEUE_DIR, settings.ERROR_DIR):
        for stale in folder.glob(f"*-{SEC_SLUG}.json"):
            stale.unlink()

def z_spec(rows=(), duties=(), principals=None, invariants=(), questions=()):
    spec = sec_spec()   # the lawful S-block shape, retargeted at this section's slug
    spec.update({"slug": Z_SLUG, "authorization_matrix": list(rows) or [Z_ROW],
                 "duties": list(duties) or [Z_DUTY], "invariants": list(invariants),
                 "principals": principals if principals is not None else spec["principals"],
                 "open_questions": list(questions)})
    spec["trust_boundaries"] = []
    (settings.COMPLETE_DIR / f"security-spec-{Z_SLUG}.json").write_text(json.dumps(spec))
    return spec

def z_strategy(surfaces=("intake write",), contexts=("Intake",), exempt=None):
    strat = {"slug": Z_SLUG, "language": "Java 21", "modules": [Z_SLUG],
             "layers": ["domain", "application", "interface"], "build_order": ["domain"],
             "bounded_contexts": list(contexts),
             "surfaces": [{"name": name, "kind": "http", "context": contexts[0],
                           "operations": ["POST"], "method": "POST", "path": "/x"} for name in surfaces],
             "persistence": {"data_model": "telemetry_record (tenant_id, device_key, value)"},
             "observability": FULL_FLOOR, "risks": []}
    if exempt:
        strat["contexts_without_inbound"] = exempt
    (settings.ROOT / "blackboard" / "complete" / f"execution-strategy-{Z_SLUG}.json").write_text(
        json.dumps(strat))
    return strat

def put_strategy(slug, ingress=None):
    """Declare the typed strategy `ingress` for SLUG in an emit-level test. The rules read it
    through `task_rules._strategy_ingress`; patching that reader keeps these emit tests off the
    strategy file (a strategy file would drag in the unconditional observability floor, which
    is not what they judge). The file-level read is pinned by TY9/TY10."""
    import task_rules
    if not hasattr(task_rules, "_real_strategy_ingress"):
        task_rules._real_strategy_ingress = task_rules._strategy_ingress
    real = task_rules._real_strategy_ingress
    task_rules._strategy_ingress = (lambda s, _slug=slug, _ing=ingress or {}:
                                    _ing if s == _slug else real(s))


def drop_strategy(slug):
    """Deliberately a no-op: the chain this declaration covers STAYS on the board for the rest
    of the module (its records are in the queue), and a chain without a declared identity is
    refused by every later emit that touches its project."""


def z_board(entry_hints=Z_ENTRY_HINTS, entry_deps=("T1-672",), guard_stage=2, tester_intent=None):
    guard_intent = ("Enforce AZ-01 with the tenant-scoped-query ownership predicate at the lookup")
    if guard_stage == 3:
        guard = gtask("T3-673", "Guard", 3, deps=("T0-671",), intent=guard_intent,
                      project=Z_SLUG, path="src/main/java/com/surf/guard/Guard.java", hints=Z_GUARD_HINTS)
    elif guard_stage == 1:
        guard = gtask("T1-673", "GuardTest", 1, deps=("T0-671",), intent=guard_intent,
                      project=Z_SLUG, path="src/test/java/com/surf/guard/GuardTest.java",
                      hints=Z_GUARD_HINTS)
    else:
        guard = gtask("T2-673", "Guard", 2, deps=("T0-671",), intent=guard_intent,
                      project=Z_SLUG, path="src/main/java/com/surf/guard/Guard.java", hints=Z_GUARD_HINTS)
        guard["observability"] = {"step_logs": ["packet received (IngressPacket)"]}
    # a test intent that spells the cross-owner case ALSO carries it as the typed `test_rows`
    # entry (M5: the CROSS_OWNER prose scraper is deleted; the field is the claim)
    tester_hints = dict(entry_hints)
    if tester_intent and "cross-owner" in tester_intent.lower():
        tester_hints["test_rows"] = [{"ref": "AZ-01", "case": "cross-owner"}]
    entry_tester = gtask("T1-672", "EntryTest", 1, deps=("T0-671",),
                         intent=tester_intent or ("End-to-end request-path slice drives the "
                                                  "intake write surface and asserts the stored row"),
                         project=Z_SLUG, path="src/test/java/com/surf/entry/EntryTest.java",
                         hints=tester_hints)
    entry = gtask("T2-672", "EntryHandler", 2, deps=entry_deps,
                  intent="POST /api/samples: the intake write surface accepts the device packet",
                  project=Z_SLUG, path="src/main/java/com/surf/entry/EntryHandler.java",
                  hints=entry_hints)
    entry["layer"] = "interface"
    scaffold = gtask("T0-671", "Scaffold", 0, project=Z_SLUG, path="pom.xml",
                     intent="Generate the surf project root and build scaffold")
    scaffold["layer"] = "root"
    scaffold["export"] = task_queue.SCAFFOLD_EXPORT
    return [scaffold, guard, entry_tester, entry]

def z_reset():
    """Task records only: the section's strategy and spec must survive between cases, and
    a wildcard here would delete them with the board (they live in complete/ too)."""
    for folder in (settings.QUEUE_DIR, settings.ERROR_DIR, settings.COMPLETE_DIR):
        for stale in folder.glob(f"T[0-9]-*-{Z_SLUG}.json"):
            stale.unlink()

def voc_pair(num, facade_hints, cons_hints, cons_intent=None, cons_sem=None):
    cons_intent = cons_intent or ("answers POST /voc/ingest, counting each accepted sample")
    facade_t = gtask(f"T1-{num}", "FacadeTest", 1, deps=("T0-640",), project=VOC_SLUG,
                     path=f"src/test/java/{facade_hints['package'].replace('.', '/')}/Facade{num}Test.java",
                     hints=facade_hints)
    facade = gtask(f"T2-{num}", "Facade", 2, deps=(f"T1-{num}",), project=VOC_SLUG,
                   hints=facade_hints)
    cons_t = gtask(f"T1-{num + 1}", "UseCaseTest", 1, deps=("T0-640",), project=VOC_SLUG,
                   path=f"src/test/java/{cons_hints['package'].replace('.', '/')}/UseCase{num + 1}Test.java",
                   intent=cons_intent, hints=cons_hints)
    cons = gtask(f"T2-{num + 1}", "UseCase", 2, deps=(f"T1-{num + 1}", f"T2-{num}"),
                 project=VOC_SLUG, intent=cons_intent, hints=cons_hints)
    cons["observability"] = {"step_logs": ["voc accepted"]}
    return [VOC_SCAFFOLD, facade_t, facade, cons_t, cons]

def voc_reset():
    for folder in (settings.QUEUE_DIR, settings.ERROR_DIR, settings.COMPLETE_DIR):
        for stale in folder.glob(f"T[0-4]-6[45][0-9]-{VOC_SLUG}.json"):
            stale.unlink()

def cfg_reset():
    for folder in (settings.QUEUE_DIR, settings.ERROR_DIR, settings.COMPLETE_DIR):
        for stale in folder.glob(f"T[0-9]-63[0-9]-{CFG_SLUG}.json"):
            stale.unlink()

def ai_spec(**over):
    spec = {
        "schema_version": "1.0", "report_type": "ai-spec", "slug": AIS,
        "metadata": {"generated_at": "2026-11-19T00:00:00-03:00",
                     "agent": "agent-ai-architect", "inputs": ["execution-strategy"],
                     "confidence": "high"},
        "assumptions": [{"id": "AA-01", "text": "answers cite only the caller-visible rows",
                         "source": "ask surface"}],
        "model_roles": [{"id": "AR-01", "role": "answer generation",
                         "statefulness": "session", "memory_technique": "sliding-window", "data_classes": ["answer_record"]}],
        "capabilities": [{"id": "AC-01", "surface_or_flow": "ask surface",
                          "requirement": "every prompt is the versioned contract, never an "
                                         "ad-hoc string",
                          "capability": "prompt-contract",
                          "measurement": {"kind": "stub-call-count",
                                          "assertion": "the stub port is called exactly once "
                                                       "per request"}},
                         {"id": "AC-02", "surface_or_flow": "question to model",
                          "requirement": "model output is schema-validated before trusted",
                          "capability": "structured-output-guard",
                          "measurement": {"kind": "schema-validation",
                                          "assertion": "a violating output answers the declared "
                                                       "refusal"}}],
        "invariants": [{"id": "AM-01",
                        "rule": "no test path reaches a live endpoint; every port answers "
                                "from its stub",
                        "capability": "offline-model-port"}],
        "duties": [
            {"spec_ref": "AC-01", "obligation": "own the versioned prompt contract",
             "capability": "prompt-contract", "unit_kind": "prompt-contract",
             "owner_context": "Ask"},
            {"spec_ref": "AC-02", "obligation": "validate the output schema at the port",
             "capability": "structured-output-guard", "unit_kind": "output-validator",
             "owner_context": "Ask"},
            {"spec_ref": "AM-01", "obligation": "ship the offline stand-in with the port",
             "capability": "offline-model-port", "unit_kind": "offline-stub",
             "owner_context": "Ask"}],
        "risks": [], "open_questions": []}
    spec.update(over)
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(spec))
    return spec

def ma_spec():
    spec = json.loads(json.dumps(ai_spec()))
    spec["model_roles"][0]["statefulness"] = "durable"
    spec["model_roles"] += [
        {"id": "AR-02", "role": "worker generation", "statefulness": "none",
         "data_classes": ["answer_record"]}]
    spec["capabilities"] += [
        {"id": "AC-03", "surface_or_flow": "ask surface",
         "requirement": "delegation edges are closed",
         "capability": "agent-handoff", "roles": ["AR-01", "AR-02"],
         "measurement": {"kind": "deterministic-count",
                         "assertion": "an unlisted edge is refused by the router"}},
        {"id": "AC-04", "surface_or_flow": "ask surface",
         "requirement": "irreversible actions wait for approval",
         "capability": "human-approval-gate", "roles": ["AR-01"],
         "measurement": {"kind": "status-code",
                         "assertion": "unapproved execution refused"}},
        {"id": "AC-05", "surface_or_flow": "ask surface",
         "requirement": "tools stay guarded while gated", "capability": "tool-call-guard",
         "measurement": {"kind": "deterministic-count",
                         "assertion": "only enumerated operations run"}}]
    spec["invariants"] += [
        {"id": "AM-02", "rule": "at most 8 turns, then the declared cycle-break outcome",
         "capability": "loop-budget-cap", "roles": ["AR-01", "AR-02"]}]
    spec["duties"] += [
        {"spec_ref": "AC-03", "obligation": "the router enumerates AR-01 -> AR-02 edges",
         "capability": "agent-handoff", "unit_kind": "orchestration-router",
         "owner_context": "Ask"},
        {"spec_ref": "AC-04", "obligation": "propose/execute split persisted",
         "capability": "human-approval-gate", "unit_kind": "approval-gate",
         "owner_context": "Ask"},
        {"spec_ref": "AC-05", "obligation": "tools delegate only",
         "capability": "tool-call-guard", "unit_kind": "tool-guard",
         "owner_context": "Ask"},
        {"spec_ref": "AM-02", "obligation": "governor counts turns on the cycle",
         "capability": "loop-budget-cap", "unit_kind": "loop-governor",
         "owner_context": "Ask"}]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(spec))
    return spec

def perf_spec(**over):
    spec = {
        "schema_version": "1.0", "report_type": "performance-spec", "slug": PFS,
        "metadata": {"generated_at": "2026-11-19T00:00:00-03:00",
                     "agent": "agent-performance-architect", "inputs": ["execution-strategy"],
                     "confidence": "high"},
        "assumptions": [{"id": "PA-01", "text": "bursty device traffic, tenfold peaks",
                         "source": "intake write"}],
        "workload": {"entries": [{"id": "WB-01", "surface": "intake write",
                                  "driver": "peak arrival, bounded payload",
                                  "data": ["telemetry_record"]}],
                     "surfaces_exempt": []},
        "budgets": [{"id": "PB-01", "target": "in-flight packets per instance",
                     "limit": "a finite admission bound with a declared rejection",
                     "capability": "rate-limit",
                     "measurement": {"kind": "status-code",
                                     "assertion": "saturation answers the declared status"}}],
        "invariants": [{"id": "PI-01", "rule": "no unbounded queue or buffer on any path",
                        "capability": "drop-policy"}],
        "duties": [
            {"spec_ref": "PB-01", "obligation": "admit up to the bound, refuse above",
             "capability": "rate-limit", "unit_kind": "admission-control"},
            {"spec_ref": "PI-01", "obligation": "every queue ships with its bound and policy",
             "capability": "drop-policy", "unit_kind": "resource-ceiling"}],
        "risks": [], "open_questions": []}
    spec.update(over)
    (settings.COMPLETE_DIR / f"performance-spec-{PFS}.json").write_text(json.dumps(spec))
    return spec

draft = settings.ROOT / "blackboard" / "draft-g.json"

def emit(batch):
    _draft = settings.BLACKBOARD / "draft-g.json"
    _draft.write_text(json.dumps(batch))
    return task_queue.emit_tasks([str(_draft)])
SEC_HINTS = {"package": "com.sec", "implements": [], "dependencies": [],
             "methods": [{"signature": "permits(String tenantKey)", "returns": "boolean",
                          "semantics": "true admits the caller, false rejects at the boundary"}]}
SEC_BOARD = [
    sec_task("T0-501", 0, "pom.xml", "Generate the sec project root and build scaffold",
             task_queue.SCAFFOLD_EXPORT),
    sec_task("T1-501", 1, "src/test/java/sec/AdmissionTest.java",
             "Test AZ-01: permitted caller, denied caller, and the cross-owner case where a "
             "valid key owned by another tenant is refused", "AdmissionTest", ("T0-501",),
             SEC_HINTS),
    sec_task("T2-501", 2, "src/main/java/sec/Admission.java",
             "Enforce AZ-01, SI-01 and the proof-of-possession credential-handling: the device "
             "secret is verified before the tenant-scoped-query predicate plus deny-by-default, "
             "applied inside the lookup, so a foreign key admits nothing and answers like a "
             "missing row", "Admission", ("T1-501",), SEC_HINTS),
    sec_task("T2-502", 2, "src/main/java/sec/Reader.java",
             "Enforce AZ-02 and DC-01: tenant-scoped-query on every read, log-redaction on "
             "egress fields", "Reader", ("T1-501",), SEC_HINTS),
]
