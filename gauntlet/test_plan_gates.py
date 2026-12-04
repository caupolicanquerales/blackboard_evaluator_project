"""test_plan_gates - the PLANNING boundary: what the board accepts.

Ported from the monolithic gauntlet (layer split, 2026-12-03). Every check runs
through a PUBLIC boundary - task_queue emit/lint/claim, the ddd spec gates, the
plan drivers - judged on returned refusal strings and files moved on the board.
No assertion reads witness source or profile prose: that class of check now lives
in the registry-driven test_agent_contracts.py and the SpecContract suite.
Sections keep their incident history inline."""

import contextlib
import io
import json
import shutil
import sys

from pathlib import Path
from pathlib import Path as _Path

_HERE = Path(__file__).resolve().parent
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
import pipeline
import prompts
import task_queue
import tasks as tasks_mod
import tdd_engine
import test_gate
import workspace



# --- shared builders and plan-shaped constants (module scope on purpose:

#     the sections are one chained incident suite; promoting the vocabulary

#     makes every chunk independently runnable and kills the duplicate defs

#     the AST split left behind) ---

FULL_FLOOR = {"correlation_key": "cid", "step_logs": ["packet received (IngressPacket)"],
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
    READS it seeds it first (2026-12-03: it was built inside section b, so c and d passed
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

_clm_t = gtask("T1-682", "Admit", 1, deps=("T0-681",), project=CLM,
               path="src/test/java/clm/AdmitTest.java", hints=_clm_h,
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
             "capability": "tenant-scoped-query", "unit_kind": "ownership-predicate"},
            {"spec_ref": "AZ-02", "obligation": "scope every read by the caller's tenant",
             "capability": "tenant-scoped-query", "unit_kind": "policy-adapter"},
            {"spec_ref": "SI-01", "obligation": "decide admission at the boundary, failing closed",
             "capability": "deny-by-default", "unit_kind": "policy-port"},
            {"spec_ref": "DC-01", "obligation": "mask classified fields on every egress surface",
             "capability": "log-redaction", "unit_kind": "redaction"},
            # 2026-11-24 principal law: an in-matrix principal's credential_capability must be
            # discharged by SOME duty (seed-002: bearer-jwt-proof had no duty, so no consumer
            # chain was ever scheduled and the scope-check guarded an unauthenticated road).
            {"spec_ref": "AZ-01", "obligation": "establish the device proof before any row decides",
             "capability": "device-credential-proof", "unit_kind": "credential-handling"}],
        "risks": [{"id": "R-01", "risk": "credential reuse", "likelihood": "medium",
                   "impact": "high", "mitigation": "SD-01 rotation", "residual": "rotation window"}],
        "open_questions": [],
    }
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

def z_board(entry_hints=Z_ENTRY_HINTS, entry_deps=("T1-672",), guard_stage=2, tester_intent=None):
    guard_intent = ("Enforce AZ-01 with the tenant-scoped-query ownership predicate at the lookup")
    if guard_stage == 3:
        guard = gtask("T3-673", "Guard", 3, deps=("T0-671",), intent=guard_intent,
                      project=Z_SLUG, path="src/main/java/surf/Guard.java", hints=Z_GUARD_HINTS)
    elif guard_stage == 1:
        guard = gtask("T1-673", "GuardTest", 1, deps=("T0-671",), intent=guard_intent,
                      project=Z_SLUG, path="src/test/java/surf/GuardTest.java",
                      hints=Z_GUARD_HINTS)
    else:
        guard = gtask("T2-673", "Guard", 2, deps=("T0-671",), intent=guard_intent,
                      project=Z_SLUG, path="src/main/java/surf/Guard.java", hints=Z_GUARD_HINTS)
        guard["observability"] = {"step_logs": ["packet received (IngressPacket)"]}
    entry_tester = gtask("T1-672", "EntryTest", 1, deps=("T0-671",),
                         intent=tester_intent or ("End-to-end request-path slice drives the "
                                                  "intake write surface and asserts the stored row"),
                         project=Z_SLUG, path="src/test/java/surf/EntryTest.java",
                         hints=entry_hints)
    entry = gtask("T2-672", "EntryHandler", 2, deps=entry_deps,
                  intent="POST /api/samples: the intake write surface accepts the device packet",
                  project=Z_SLUG, path="src/main/java/surf/EntryHandler.java",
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
                     path=f"src/test/java/voc/Facade{num}Test.java", hints=facade_hints)
    facade = gtask(f"T2-{num}", "Facade", 2, deps=(f"T1-{num}",), project=VOC_SLUG,
                   hints=facade_hints)
    cons_t = gtask(f"T1-{num + 1}", "UseCaseTest", 1, deps=("T0-640",), project=VOC_SLUG,
                   path=f"src/test/java/voc/UseCase{num + 1}Test.java",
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
             "capability": "prompt-contract", "unit_kind": "prompt-contract"},
            {"spec_ref": "AC-02", "obligation": "validate the output schema at the port",
             "capability": "structured-output-guard", "unit_kind": "output-validator"},
            {"spec_ref": "AM-01", "obligation": "ship the offline stand-in with the port",
             "capability": "offline-model-port", "unit_kind": "offline-stub"}],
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
         "capability": "agent-handoff", "unit_kind": "orchestration-router"},
        {"spec_ref": "AC-04", "obligation": "propose/execute split persisted",
         "capability": "human-approval-gate", "unit_kind": "approval-gate"},
        {"spec_ref": "AC-05", "obligation": "tools delegate only",
         "capability": "tool-call-guard", "unit_kind": "tool-guard"},
        {"spec_ref": "AM-02", "obligation": "governor counts turns on the cycle",
         "capability": "loop-budget-cap", "unit_kind": "loop-governor"}]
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


def test_g_api_contract_table(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    PROVIDER_HINTS = {"package": "com.demo.cfg", "implements": [], "dependencies": [],
                      "methods": [{"signature": "window()", "returns": "Duration"}]}
    provider = dict(task(tid="T2-704", export="Cfg", deps=()), ast_hints=PROVIDER_HINTS)
    (providers := settings.ROOT / "blackboard" / "draft-g0.json").write_text(json.dumps([provider]))
    check("G0 provider lands", task_queue.emit_tasks([str(providers)]) is None)
    HINTS = {"package": "com.demo.ledger", "implements": ["UseCase"],
             "dependencies": [{"type": "Cfg", "task_id": "T2-704"}],
             "methods": [{"signature": "record(SampleEvent e)", "returns": "Mono<Receipt>"}]}
    full2 = dict(task(tid="T2-700", export="Service", deps=()), ast_hints=HINTS)
    check("G1 complete contract table accepted at planning",
          tasks_mod.validate(full2, {}, planning=True) is None,
          str(tasks_mod.validate(full2, {}, planning=True)))
    check("G2 stage-2 task without the table refused at planning",
          "ast_hints" in str(tasks_mod.validate(task(tid="T2-701", export="Svc2", deps=()),
                                                {}, planning=True)))
    check("G3 resume mode still loads the legacy 11-key task",
          tasks_mod.validate(task(tid="T2-702", export="Svc3", deps=()), {}, planning=False) is None)
    no_surf = dict(full2); no_surf["ast_hints"] = {**HINTS, "methods": []}
    check("G4 implements-without-methods refused (single API truth)",
          "methods" in str(tasks_mod.validate(no_surf, {}, planning=True)))
    unpinned = dict(full2); unpinned["ast_hints"] = {**HINTS, "dependencies": ["Cfg"]}
    check("G5 unpinned collaborator refused",
          "dependencies" in str(tasks_mod.validate(unpinned, {}, planning=True)))
    draft.write_text(json.dumps([full2]))
    rc_g = task_queue.emit_tasks([str(draft)])
    check("G6 end-to-end emit accepts the compliant task",
          rc_g is None and (settings.QUEUE_DIR / "T2-700-p.json").is_file(), str(rc_g))
    bare = dict(task(tid="T2-703", export="Svc4", deps=()))
    draft.write_text(json.dumps([bare]))
    rc_g2 = task_queue.emit_tasks([str(draft)])
    check("G7 emit refuses the prose-only plan (the seed-002 shape)",
          bool(rc_g2) and "ast_hints" in str(rc_g2)
          and not (settings.QUEUE_DIR / "T2-703-p.json").is_file(), str(rc_g2))
    # cross-task: a pinned producer MUST spell its surface (the TelemetryProperties case)
    empty_provider = dict(task(tid="T2-705", export="Props", deps=()),
                          ast_hints={"package": "com.demo.cfg", "implements": [],
                                     "dependencies": [], "methods": []})
    consumer = dict(task(tid="T2-706", export="User", deps=("T2-705",)),
                    ast_hints={"package": "com.demo.app", "implements": [],
                               "dependencies": [{"type": "Props", "task_id": "T2-705"}],
                               "methods": [{"signature": "run()", "returns": "void"}]})
    draft.write_text(json.dumps([empty_provider, consumer]))
    rc_x = task_queue.emit_tasks([str(draft)])
    check("G8 pinned producer with empty methods refuses the whole batch",
          bool(rc_x) and "T2-705" in str(rc_x) and "methods is empty" in str(rc_x), str(rc_x))
    fixed_provider = dict(empty_provider)
    fixed_provider["ast_hints"] = {**fixed_provider["ast_hints"],
                                   "methods": [{"signature": "windowSeconds()", "returns": "long"}]}
    draft.write_text(json.dumps([fixed_provider, consumer]))
    rc_ok = task_queue.emit_tasks([str(draft)])
    check("G9 batch lands once the producer spells its surface",
          rc_ok is None and (settings.QUEUE_DIR / "T2-705-p.json").is_file(), str(rc_ok))
    dangling = dict(task(tid="T2-707", export="Later", deps=()),
                    ast_hints={"package": "com.demo.app", "implements": [],
                               "dependencies": [{"type": "Ghost", "task_id": "T2-899"}],
                               "methods": [{"signature": "go()", "returns": "void"}]})
    draft.write_text(json.dumps([dangling]))
    rc_d = task_queue.emit_tasks([str(draft)])
    check("G10 dangling collaborator pin refused at emit",
          bool(rc_d) and "T2-899" in str(rc_d), str(rc_d))
def test_g11_emit_refusals(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    global hints
    def encoding_pair(pid, param_type, test_intent):
        hints = {"package": "com.demo.ing", "implements": [], "dependencies": [],
                 "methods": [{"signature": f"receive({param_type} body)", "returns": "void"}]}
        t1 = gtask(f"T1-{pid}", "ReceiverTest", 1,
                   path=f"src/test/java/ing/ReceiverTest.java", intent=test_intent,
                   project=pid, hints=hints)
        t2 = gtask(f"T2-{pid}", "Receiver", 2, deps=(f"T1-{pid}",), project=pid, hints=hints)
        return [t1, t2]
    rc = emit(encoding_pair("740", "Flux<EventDto>", "POSTs a JSON array of DTOs, expects 202"))
    check("G11 Flux request parameter vs 'JSON array' test intent REJECTED at emit (D2)",
          bool(rc) and "streamed" in str(rc), str(rc))
    rc = emit(encoding_pair("741", "Flux<EventDto>", "sends streamed JSON documents, one per line"))
    check("G12 aligned pair accepted: Flux + streamed-document wording",
          rc is None and (settings.QUEUE_DIR / f"T2-741-741.json").is_file(), str(rc))
    rc = emit(encoding_pair("742", "List<EventDto>", "POSTs a single JSON array of DTOs"))
    check("G13 aligned pair accepted: List + array wording",
          rc is None, str(rc))
    rc = emit(encoding_pair("743", "List<EventDto>", "POSTs streamed JSON documents"))
    check("G14 List request parameter vs streamed-documents intent REJECTED",
          bool(rc) and "streamed documents" in str(rc), str(rc))
    HINT_NO_METHODS = {"package": "com.demo.cfg", "implements": [], "dependencies": [],
                       "methods": [{"signature": "reorderWindow()", "returns": "Duration"}]}
    cfg_only = gtask("T2-744", "IngestService", 2, project="cfgp", hints=HINT_NO_METHODS,
                     intent="bind operational values through @ConfigurationProperties")
    rc = emit([cfg_only])
    check("G15 config-duty without a config unit REJECTED (D3/L1-L3)",
          bool(rc) and "runtime configuration artifact" in str(rc), str(rc))
    cfg_ok = [dict(cfg_only),
              gtask("T2-745", "application", 2, project="cfgp", hints=HINT_NO_METHODS,
                    path="src/main/resources/application.yml",
                    intent="runtime configuration: reorder-window=60s and metric bounds exactly as "
                           "the seed states them (literal values live here, nowhere else)")]
    draft2 = settings.ROOT / "blackboard" / "draft-g15.json"
    draft2.write_text(json.dumps(cfg_ok))
    rc = task_queue.emit_tasks([str(draft2)])
    check("G16 same plan accepted once the config unit is scheduled with the literals",
          rc is None and (settings.QUEUE_DIR / "T2-745-cfgp.json").is_file(), str(rc))
    orphan_file = gtask("T2-746", "Writer", 2, project="ownp", hints=HINT_NO_METHODS,
                        intent="store events; Also provide application.yml entries for retention")
    rc = emit([orphan_file])
    check("G17 intent naming an UNOWNED file artifact REJECTED ('also provide' root pattern)",
          bool(rc) and "no task path owns" in str(rc), str(rc))
    sample_hints = {"package": "com.demo.dom", "implements": [], "dependencies": [],
                    "methods": [{"signature": "TelemetrySample(String deviceId, String status)",
                                 "returns": ""}]}
    null_plain = gtask("T2-747", "TelemetrySample", 2, project="nullp", hints=sample_hints,
                       intent="value object; compact constructor rejects blank deviceId and null status")
    rc = tasks_mod.validate(null_plain, {}, planning=True)
    check("G18 null-rejecting intent without semantics notes REJECTED (D1)",
          bool(rc) and "semantics" in str(rc), str(rc))
    null_marked = dict(null_plain)
    null_marked["ast_hints"] = {**sample_hints, "methods": [
        {**sample_hints["methods"][0],
         "semantics": "status is never null: pre-validation state is TelemetryStatus.UNVALIDATED, "
                      "the constant this unit ships"}]}
    check("G19 same contract accepted once semantics name the initial state",
          tasks_mod.validate(null_marked, {}, planning=True) is None,
          str(tasks_mod.validate(null_marked, {}, planning=True)))
    check("G20 methods entries stay shape-checked: unknown keys refused",
          "signature" in str(tasks_mod.validate_ast_hints(
              {**sample_hints, "methods": [{"signature": "go()", "returns": "void", "note": "x"}]})))
def test_p_shape_refusal(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- P. prose-vs-table SHAPE refusal (inspection 2026-11-13 F2: the T2-014 pair) ----
    UTILITY_TABLE = {"package": "com.demo.obs", "implements": [], "dependencies": [],
                     "methods": [{"signature": "String contextKey()", "returns": "String"},
                                 {"signature": "String headerName()", "returns": "String"}]}
    utility = dict(task(tid="T2-760", export="CorrelationContext", deps=(),
                        intent="Final utility class holding the correlation key contract. "
                               "Private constructor."),
                   ast_hints=UTILITY_TABLE)
    rc_p = tasks_mod.validate(utility, {}, planning=True)
    check("G21 prose pins a private constructor while the table binds instance members "
          "REJECTED at planning (seed-002 F2 impossible pair)", bool(rc_p) and "UNCONSTRUCTIBLE" in rc_p,
          str(rc_p))
    utility_static = dict(utility)
    utility_static["ast_hints"] = {**UTILITY_TABLE, "methods": [
        {"signature": "static String contextKey()", "returns": "String"},
        {"signature": "static String headerName()", "returns": "String"}]}
    check("G22 the same utility prose accepted once the table binds statics (coherent shape)",
          tasks_mod.validate(utility_static, {}, planning=True) is None,
          str(tasks_mod.validate(utility_static, {}, planning=True)))
    # cross-unit half: consumer prose in static form vs producer's instance table
    draft_p = settings.ROOT / "blackboard" / "draft-p.json"
    # SELF-SEEDED producer (2026-12-03): this section used to borrow T2-704 from the G0
    # section's queue record, so `pytest -k test_p_shape_refusal` refused on an
    # unresolvable dependsOn instead of judging the shape law it exists to judge.
    _p_provider = gtask("T2-770", "Cfg", 2, project="p",
                        intent="Configuration holder exposing the correlation window to "
                               "injected callers.",
                        hints={"package": "com.demo.cfg", "implements": [], "dependencies": [],
                               "methods": [{"signature": "window()", "returns": "Duration"}]})
    _p_prov_draft = settings.ROOT / "blackboard" / "draft-p0.json"
    _p_prov_draft.write_text(json.dumps([_p_provider]))
    _p_seed = task_queue.emit_tasks([str(_p_prov_draft)])
    check("G20 the producer this section pins lands on its own board (a section must run "
          "alone, not only in module order)", _p_seed is None, str(_p_seed)[:200])
    cons_bad = gtask("T2-763", "Reader", 2, project="p", deps=("T2-770",),
                     intent="reads the value via Cfg.window() at boot",
                     hints={"package": "com.demo.read", "implements": [],
                            "dependencies": [{"type": "Cfg", "task_id": "T2-770"}],
                            "methods": [{"signature": "read()", "returns": "int"}]})
    draft_p.write_text(json.dumps([cons_bad]))
    rc_p2 = task_queue.emit_tasks([str(draft_p)])
    check("G23 consumer prose calling a pinned producer's INSTANCE member in static form "
          "REJECTED at emit (the F2 call-shape drift)",
          bool(rc_p2) and "STATIC form" in str(rc_p2), str(rc_p2))
    cons_ok = gtask("T2-764", "Reader2", 2, project="p", deps=("T2-770",),
                    intent="reads the value from the injected cfg's window() at boot",
                    hints={"package": "com.demo.read", "implements": [],
                           "dependencies": [{"type": "Cfg", "task_id": "T2-770"}],
                           "methods": [{"signature": "read()", "returns": "int"}]})
    draft_p.write_text(json.dumps([cons_ok]))
    check("G24 same pair accepted when the prose names the injected instance call",
          task_queue.emit_tasks([str(draft_p)]) is None, str(rc_p2))
def test_v_step_log_claims_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- V. strategy step-log CLAIM coverage (2026-11-13: 5 planned, 0 owned, 0 logged,
    #    every gate green - vocabulary overlap proves nothing, a claim field can) ---------
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-sl.json").write_text(json.dumps(
        {"slug": "sl", "observability": {
            "correlation_key": "requestId",
            "step_logs": ["order accepted (outcome)", "stock reserved"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp",
                                              "correlationId"],
                            "port": "AuditTrail.record(AuditEntry)"},
            "metrics": [{"name": "orders.accepted", "type": "counter", "tags": ["outcome"]},
                        {"name": "stock.reserved", "type": "counter", "tags": []}],
            "export": {"logs": "structured ecs file sink", "metrics": "scrape endpoint",
                       "dependency_rule": "boot passes with the collector absent"}}}))
    sl_task = gtask("T2-790", "Orders", 2, project="sl", hints=sl_hints)
    rc_v = emit([sl_task])
    check("V1 a strategy promising step logs with ZERO claiming units is REJECTED at emit",
          bool(rc_v) and "claimed by NO stage-2 unit" in str(rc_v), str(rc_v))
    own_a = dict(gtask("T2-791", "Orders2", 2, project="sl", hints=sl_hints))
    own_a["observability"] = {"step_logs": ["Order Accepted (outcome)"]}   # normalized match
    own_b = dict(gtask("T2-792", "Stock2", 2, project="sl", hints=sl_hints))
    own_b["observability"] = {"step_logs": ["stock reserved"]}
    rc_v = emit([own_a, own_b])
    check("V2 full verbatim coverage (case/space-normalized) ACCEPTS the batch",
          rc_v is None and (settings.QUEUE_DIR / "T2-791-sl.json").is_file(), str(rc_v))
    own_c = dict(gtask("T2-793", "Ghost2", 2, project="sl", hints=sl_hints,
                       deps=("T2-791",)))
    own_c["observability"] = {"step_logs": ["ghost logged"]}
    rc_v = emit([own_c])
    check("V3 claiming a step log the strategy never planned is REJECTED",
          bool(rc_v) and "never planned" in str(rc_v), str(rc_v))
    dup_a = dict(gtask("T2-794", "DupA", 2, project="sl", hints=sl_hints))
    dup_a["observability"] = {"step_logs": ["order accepted (outcome)"]}
    dup_b = dict(gtask("T2-795", "DupB", 2, project="sl", hints=sl_hints))
    dup_b["observability"] = {"step_logs": ["order accepted (outcome)"]}
    rc_v = emit([dup_a, dup_b])
    check("V4 a double-claimed step log names both rivals and is REJECTED",
          bool(rc_v) and "exactly" in str(rc_v) and "one owner" in str(rc_v), str(rc_v))
    no_obs = gtask("T2-796", "Plain", 2, project="legacy", hints=sl_hints)
    check("V5 projects WITHOUT a promised step-log surface skip the rule (legacy-safe)",
          emit([no_obs]) is None)
    # V6 (live 2026-11-16 09:50): phase 1 emits the stage-0 scaffold task BEFORE any
    # decomposition exists. With claims demanded there, T0 is unemittable by construction -
    # the architect burned 19 calls (budget 12) and the run died [fatal] no scaffold task.
    # The floor check must STILL fire on a stage-0-only emit; only the claim layer waits.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-phase.json").write_text(
        json.dumps({"slug": "phase", "observability": FULL_FLOOR}))
    t0_phase = gtask("T0-801", "Scaffold", 0, project="phase")
    t0_phase["layer"] = "root"
    rc_v = emit([t0_phase])
    check("V6 a stage-0-only emit with ZERO stage-2 tasks on the board is ACCEPTED "
          "(phase-order hole: claims demanded before decomposition can exist killed the run)",
          rc_v is None and (settings.QUEUE_DIR / "T0-801-phase.json").is_file(), str(rc_v))



def test_v_step_log_claims_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    rc_v = emit([gtask("T2-802", "Unclean", 2, project="phase", hints=sl_hints)])
    check("V6b the first stage-2 emit arms the claim gate: an unclaimed step log is REJECTED",
          bool(rc_v) and "claimed by NO stage-2 unit" in str(rc_v), str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-nofloor.json").write_text(
        json.dumps({"slug": "nofloor", "bounded_contexts": ["x"]}))
    t0_nofloor = gtask("T0-803", "ScaffoldB", 0, project="nofloor")
    t0_nofloor["layer"] = "root"
    rc_v = emit([t0_nofloor])
    check("V6c the FLOOR layer is not weakened: a stage-0 emit whose strategy on disk has "
          "no observability object is still REJECTED (the agent CAN fix that in-session)",
          bool(rc_v) and "NO `observability` object" in str(rc_v), str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-resume.json").write_text(
        json.dumps({"slug": "resume", "observability": FULL_FLOOR}))
    _gap_a = pipeline._strategy_phase_gaps(["resume"])
    t0_ok = gtask("T0-805", "Scaffold", 0, project="resume")
    t0_ok["layer"] = "root"
    emit([t0_ok])
    _gap_b = pipeline._strategy_phase_gaps(["resume"])
    check("V9 a strategy on disk with NO scaffold task reads as an OPEN phase-1 gap (the "
          "resume state after V6's incident no longer silently skips then dies [fatal])",
          _gap_a == ["resume"] and _gap_b == [], f"{_gap_a} {_gap_b}")
    # V10+ (live 2026-11-16 10:15): the plan pinned the driver package `...intake.interface`
    # - a Java reserved word. The weaver can never render it, the frozen test can never
    # compile: 3 units + 3 evaluators quarantined, ~6 coder sessions spent on an
    # unfixable contract. Reserved segments must die at EMIT, in the planned language.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-kw.json").write_text(json.dumps(
        {"slug": "kw", "tech_stack": {"language": "Java 21"},
         "observability": FULL_FLOOR}))
    kw_hints = {"package": "com.demo.kw.interface", "implements": [], "dependencies": [],
                "methods": [{"signature": "go()", "returns": "void"}]}
    kw_bad = gtask("T2-810", "com.demo.kw.interface.Resp", 2, project="kw", hints=kw_hints)
    kw_bad["path"] = "src/main/java/com/demo/kw/interface/Resp.java"
    kw_bad["observability"] = {"step_logs": ["packet received (IngressPacket)"]}
    rc_v = emit([kw_bad])
    check("V10 a stage-2 task whose package segment is reserved in the PLANNED language "
          "(Java `interface`) is REFUSED at emit naming the field and the word",
          bool(rc_v) and "reserved words" in str(rc_v) and "interface" in str(rc_v), str(rc_v))
    kw_ok = json.loads(json.dumps(kw_bad))
    kw_ok["id"] = "T2-811"
    kw_ok["ast_hints"]["package"] = "com.demo.kw.api"
    kw_ok["export"] = "com.demo.kw.api.Resp"
    kw_ok["path"] = "src/main/java/com/demo/kw/api/Resp.java"
    rc_v = emit([kw_ok])
    check("V10b the renamed segment (api) is ACCEPTED - the gate refuses only the collision",
          rc_v is None, str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-py.json").write_text(json.dumps(
        {"slug": "py", "tech_stack": {"language": "Python 3.12"},
         "observability": {**FULL_FLOOR, "step_logs": ["x done"]}}))
    py_bad = gtask("T2-812", "app.src.lambda.handler", 2, project="py", hints={
        "package": "app.src.lambda", "implements": [], "dependencies": [],
        "methods": [{"signature": "go()", "returns": "None"}]})
    py_bad["path"] = "src/app/src/lambda/handler.py"
    py_bad["observability"] = {"step_logs": ["x done"]}
    rc_v = emit([py_bad])
    check("V11 the gate follows the strategy's language: `lambda` is reserved in Python "
          "and refused there, and PATH segments are checked too",
          bool(rc_v) and "lambda" in str(rc_v), str(rc_v))



def test_v_step_log_claims_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    py_ok = gtask("T2-813", "app.src.core.handler", 2, project="py", hints={
        "package": "app.src.core", "implements": [], "dependencies": [],
        "methods": [{"signature": "go()", "returns": "None"}]})
    py_ok["path"] = "src/app/src/core/handler.py"
    py_ok["observability"] = {"step_logs": ["x done"]}
    rc_v = emit([py_ok])
    check("V11b a legal Python path/package pair is ACCEPTED", rc_v is None, str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-ctx.json").write_text(json.dumps(
        {"slug": "ctx", "tech_stack": {"language": "Java 21"},
         "observability": {**FULL_FLOOR, "step_logs": ["x done"]}}))
    ctx_task = gtask("T2-814", "com.demo.ctx.record.Handler", 2, project="ctx", hints={
        "package": "com.demo.ctx.record", "implements": [], "dependencies": [],
        "methods": [{"signature": "go()", "returns": "void"}]})
    ctx_task["path"] = "src/main/java/com/demo/ctx/record/Handler.java"
    ctx_task["observability"] = {"step_logs": ["x done"]}
    rc_v = emit([ctx_task])
    check("V12 CONTEXTUAL Java identifiers stay legal (record/var/yield are NOT reserved "
          "words - over-refusing a valid plan is the same defect wearing the other uniform)",
          rc_v is None, str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-nolang.json").write_text(
        json.dumps({"slug": "nolang", "observability": {**FULL_FLOOR,
                                                        "step_logs": ["x done"]}}))
    nl_task = gtask("T2-815", "com.demo.nl.interface.X", 2, project="nolang", hints={
        "package": "com.demo.nl.interface", "implements": [], "dependencies": [],
        "methods": [{"signature": "go()", "returns": "void"}]})
    nl_task["path"] = "src/main/java/com/demo/nl/interface/X.java"
    nl_task["observability"] = {"step_logs": ["x done"]}
    rc_v = emit([nl_task])
    check("V12b a strategy with no language (legacy, unknown stack) SKIPS the gate",
          rc_v is None, str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-bare.json").write_text(
        json.dumps({"slug": "bare", "bounded_contexts": ["x"]}))
    rc_v = emit([gtask("T2-798", "Bare1", 2, project="bare", hints=sl_hints)])
    check("V7 THE FLOOR IS UNCONDITIONAL: a strategy with no observability object at all is "
          "REJECTED at task emit - the old skip was the loophole one layer deeper",
          bool(rc_v) and "NO `observability` object" in str(rc_v), str(rc_v))
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-half.json").write_text(json.dumps(
        {"slug": "half", "observability": {"correlation_key": "cid",
                                           "step_logs": ["x done"],
                                           "audit_trail": {"port": "Audit.record(A)"}}}))
    rc_v = emit([gtask("T2-799", "Half1", 2, project="half", hints=sl_hints)])
    check("V8 a half floor is rejected naming the missing surfaces - all five are mandatory",
          bool(rc_v) and "floor surfaces" in str(rc_v) and "metrics" in str(rc_v), str(rc_v))
    # V9 (2026-11-20 live board): agent-strategy-architect writes step_logs as the
    # per-context MAPPING {context: [logs]}; the claim gate read lists only and answered
    # CLEAN while FOUR distribution logs (event.consumed, window.buffered, window.broadcast,
    # window.overflow) had zero owners - the 2026-11-13 5-planned-0-owned class re-born in a
    # new spelling. The gate must flatten BOTH shapes before demanding coverage.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-sl.json").write_text(json.dumps(
        {"slug": "sl", "observability": {
            "correlation_key": "requestId",
            "step_logs": {"Legacy": ["order accepted (outcome)", "stock reserved"],
                          "Ingest": ["packet.received"],
                          "Stream": ["window.broadcast"]},
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"],
                            "port": "AuditTrail.record(AuditEntry)"},
            "metrics": [{"name": "orders.accepted", "type": "counter", "tags": ["outcome"]},
                        {"name": "stock.reserved", "type": "counter", "tags": []},
                        {"name": "packet.received", "type": "counter", "tags": []},
                        {"name": "window.broadcast", "type": "counter", "tags": []}],
            "export": {"logs": "structured ecs file sink", "metrics": "scrape endpoint",
                       "dependency_rule": "boot passes with the collector absent"}}}))
    v9_a = dict(gtask("T2-798", "Half", 2, project="sl", hints=sl_hints))
    v9_a["observability"] = {"step_logs": ["packet.received"]}
    rc_v = emit([v9_a])
    check("V9 a dict-shaped step-log floor is FLATTENED by the claim gate: half coverage of a "
          "per-context mapping is refused naming the exact unowned entry (the list-only reader "
          "skipped the whole law on the live board - 4 logs unowned, gate CLEAN, V1's promise "
          "broken by shape, not by will)",
          bool(rc_v) and "window.broadcast" in str(rc_v) and "claimed by NO stage-2 unit" in str(rc_v),
          str(rc_v)[:260])



def test_v_step_log_claims_d(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    v9_b = dict(gtask("T2-799", "Rest", 2, project="sl", hints=sl_hints))
    v9_b["observability"] = {"step_logs": ["packet.received", "window.broadcast"]}
    rc_v = emit([v9_b])
    check("V9b the SAME dict floor ACCEPTS once every entry has exactly one owner across both "
          "spellings (the legacy list entries' old claims on the board still count - coverage "
          "is over the whole board, not the batch)",
          rc_v is None, str(rc_v)[:220])
    # V10 (2026-11-20 root fix): the floor SHAPE law belongs at the strategy WRITE BOUNDARY -
    # a step_logs spelling no consumer can flatten must die in phase 1's post-check, not in a
    # downstream reader's silence (V9's silent skip was an ambiguous contract at the source).
    _v10_strat = settings.COMPLETE_DIR / "execution-strategy-shp.json"
    _v10_base = {"slug": "shp", "language": "Java 21", "bounded_contexts": ["A"],
                 "surfaces": [{"name": "in a", "kind": "http", "context": "A",
                               "operations": ["post"], "traced_from": "v10", "method": "POST", "path": "/x"}],
                 "contexts_without_inbound": [], "modules": [], "layers": [], "build_order": [],
                 "risks": [], "module_layout": {"base_package": "com.x", "packages": [],
                                                "integration": []},
                 "persistence": {"drivers": [], "data_model": [], "queries": [],
                                 "migration_plan": [], "backup_recovery": "",
                                 "open_questions": []}}
    _v10_floor = {"correlation_key": "cid", "audit_trail": {"record_fields": ["actor"]},
                  "metrics": [], "export": {}}
    _v10_strat.write_text(json.dumps(dict(
        _v10_base, observability=dict(_v10_floor, step_logs="packet received"))),
        encoding="utf-8")
    _v10_bad = ddd.validate_strategy("shp") or ""
    _v10_strat.write_text(json.dumps(dict(
        _v10_base, observability=dict(_v10_floor, step_logs={"A": ["packet received"]}))),
        encoding="utf-8")
    _v10_map = ddd.validate_strategy("shp")
    _v10_strat.write_text(json.dumps(dict(
        _v10_base, observability=dict(_v10_floor, step_logs=["packet received"]))),
        encoding="utf-8")
    _v10_list = ddd.validate_strategy("shp")
    _v10_strat.write_text(json.dumps(dict(
        _v10_base, observability=dict(_v10_floor, step_logs={"A": "packet received"}))),
        encoding="utf-8")
    _v10_nested = ddd.validate_strategy("shp") or ""
    _v10_strat.unlink()
    check("V10 the floor-shape law fires at the STRATEGY GATE: a step_logs spelled as a bare "
          "string, or a context mapped to a string, is refused at phase 1's post-check - while "
          "the two lawful shapes (flat list, {context: [logs]} of lists) pass: ambiguity dies "
          "where the file is still the only thing being written (root cause of V9's silent skip)",
          "step_logs" in _v10_bad and "shape" in _v10_bad
          and _v10_map is None and _v10_list is None
          and "step_logs[" in _v10_nested,
          f"bad={_v10_bad[:90]} nested={_v10_nested[:110]}")
    base_h = task(tid="T2-797", export="Hashing", deps=())
    h0 = attempt_ledger.contract_hash(base_h)
    h1 = attempt_ledger.contract_hash({**base_h, "observability": None})
    h2 = attempt_ledger.contract_hash({**base_h, "observability": {"step_logs": ["x"]}})
    check("U4 attempt-ledger continuity: an absent claim hashes IDENTICALLY to the pre-field "
          "contract (no budget reset on resumed boards); a real claim moves the contract",
          h0 == h1 and h2 != h0, f"{h0[:8]} {h1[:8]} {h2[:8]}")
def test_w_mechanized_rules_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- W. the MECHANIZED plan rules (k)/(m)/(n): the machine half of the 2026-11-16
    #    artifact findings (orphaned rule service F1, discarded boolean signal F2,
    #    double registration duty F8). Fixtures use the exact incident shapes.
    wl_hints = {"package": "com.w", "implements": [], "dependencies": [],
                "methods": [{"signature": "Flux<Event> out()", "returns": "Flux<Event>"}]}
    island = gtask("T2-900", "Feeder", 2, project="wl", path="src/main/java/w/Feeder.java",
                  hints=wl_hints)
    rc_w = emit([island])
    check("W1 a unit whose table PUBLISHES a stream and nobody pins it is REFUSED at emit "
          "(the F1 orphan: registered, green-tested, never executed)",
          bool(rc_w) and "PUBLISHES a stream" in str(rc_w), str(rc_w)[:200])
    envelope = gtask("T2-917", "StreamEnvelope", 2, project="wv",
                     path="src/main/java/w/StreamEnvelope.java", hints={
        "package": "com.w", "implements": [], "dependencies": [],
        "methods": [{"signature": "Mono<ResponseEntity<Flux<Event>>> stream()",
                     "returns": "Mono<ResponseEntity<Flux<Event>>>"}]})
    rc_w = emit([envelope])
    check("W1e the ENVELOPED publisher is caught too (2026-11-24 seed-002: an SSE endpoint "
          "wrapped as Mono<ResponseEntity<Flux<...>>> hid from the start-of-type match and "
          "passed the unconsumed-source gate - the repair pass called it a workaround): the "
          "stream type counts ANYWHERE in the return, so an envelope is no escape",
          bool(rc_w) and "PUBLISHES a stream" in str(rc_w), str(rc_w)[:200])
    consumer_hints = {"package": "com.w", "implements": [],
                      "dependencies": [{"type": "Feeder", "task_id": "T2-900"}],
                      "methods": [{"signature": "go()", "returns": "void"}]}
    consumer = gtask("T2-901", "Drain", 2, deps=("T2-900",), project="wl",
                     path="src/main/java/w/Drain.java", hints=consumer_hints)
    rc_w = emit([island, consumer])
    check("W2 the same source ACCEPTS once a real consumer pins it (dependency edge, "
          "not a mention)", rc_w is None, str(rc_w)[:200])
    wiring_hints = {"package": "com.w", "implements": [],
                    "dependencies": [{"type": "Feeder2", "task_id": "T2-902"}],
                    "methods": [{"signature": "Feeder2 feeder2()", "returns": "Feeder2"}]}
    island2 = gtask("T2-902", "Feeder2", 2, project="wm",
                      path="src/main/java/w/Feeder2.java", hints={
        "package": "com.w", "implements": [], "dependencies": [],
        "methods": [{"signature": "Flux<Event> out()", "returns": "Flux<Event>"}]})
    wiring = gtask("T2-903", "Wiring", 2, deps=("T2-902",), project="wm",
                   path="src/main/java/w/Wiring.java", hints=wiring_hints)
    rc_w = emit([island2, wiring])
    check("W2b a WIRING unit's pin does NOT count as consumption - the config unit that "
          "FACTORIES the orphan is exactly today's F1 shape (factory edge != consumer)",
          bool(rc_w) and "PUBLISHES a stream" in str(rc_w), str(rc_w)[:200])
    boundary = gtask("T2-904", "Feeder4", 2, project="wn",
                     path="src/main/java/w/Feeder4.java",
                     intent="Publishes the window Flux for out-of-process analytics "
                            "subscribers; no in-tree consumer.", hints={
                         "package": "com.w", "implements": [], "dependencies": [],
                         "methods": [{"signature": "Flux<Event> out()", "returns": "Flux<Event>"}]})
    rc_w = emit([boundary])
    check("W3 the boundary exemption is honored ONLY when the UNIT's own intent declares "
          "the out-of-process surface (rule (i)'s vocabulary, per source)",
          rc_w is None, str(rc_w)[:200])
    sig = gtask("T2-905", "Pub", 2, project="wp", path="src/main/java/w/Pub.java",
               hints=sig_hints)
    rc_w = emit([sig])
    check("W4 a tabled SIGNAL return (boolean / Mono<Boolean>) with no `semantics` naming "
          "both outcomes is REFUSED (F2: an unowned false branch is a silent drop)",
          bool(rc_w) and "SIGNAL" in str(rc_w), str(rc_w)[:200])



def test_w_mechanized_rules_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    fixed_hints = json.loads(json.dumps(sig_hints))
    fixed_hints["methods"][0]["semantics"] = ("true = buffered for the appender; false = the "
                                              "bounded sink dropped it, the caller must reject 503")
    rc_w = emit([gtask("T2-906", "Pub6", 2, project="wp", path="src/main/java/w/Pub6.java",
                   hints=fixed_hints)])
    check("W4b the same signal ACCEPTS once `semantics` spells both outcomes", rc_w is None,
          str(rc_w)[:200])
    mono_sig = {"package": "com.w", "implements": [], "dependencies": [],
                "methods": [{"signature": "Mono<Boolean> append(Event e)", "returns": "Mono<Boolean>"}]}
    rc_w = emit([gtask("T2-907", "App7", 2, project="wq", path="src/main/java/w/App7.java",
                   hints=mono_sig)])
    check("W4c the wrapped reactive form Mono<Boolean> is a signal too (the F3 dropped-"
          "duplicate path rode exactly this spelling)", bool(rc_w) and "SIGNAL" in str(rc_w),
          str(rc_w)[:200])
    owner8 = gtask("T2-908", "Widget8", 2, project="wr",
                   path="src/main/java/w/Widget8.java",
                   intent="Implementation unit; registers itself as a managed component.",
                   hints={"package": "com.w", "implements": [], "dependencies": [],
                          "methods": [{"signature": "go()", "returns": "void"}]})
    maker8 = gtask("T2-909", "Wiring8", 2, deps=("T2-908",), project="wr",
                   path="src/main/java/w/Wiring8.java", hints={
        "package": "com.w", "implements": [],
        "dependencies": [{"type": "Widget8", "task_id": "T2-908"}],
        "methods": [{"signature": "Widget8 widget8()", "returns": "Widget8"}]})
    rc_w = emit([owner8, maker8])
    check("W5 a product claimed by TWO registration duties (own intent registers itself + "
          "a wiring factory returns it) is REFUSED - factory XOR self-register (F8)",
          bool(rc_w) and "TWO registration" in str(rc_w), str(rc_w)[:200])
    owner8b = dict(owner8, id="T2-920", export="Widget9",
                   path="src/main/java/w/Widget9.java", intent="Plain unit; the wiring "
                   "unit is the only registration duty.")
    owner8b["ast_hints"] = json.loads(json.dumps(owner8["ast_hints"]))
    maker8b = dict(maker8, id="T2-921", export="Wiring9",
                   path="src/main/java/w/Wiring9.java")
    maker8b["dependsOn"] = ["T2-920"]
    maker8b["ast_hints"] = json.loads(json.dumps(maker8["ast_hints"]))
    maker8b["ast_hints"]["dependencies"][0] = {"type": "Widget9", "task_id": "T2-920"}
    maker8b["ast_hints"]["methods"][0] = {"signature": "Widget9 widget9()", "returns": "Widget9"}
    rc_w = emit([owner8b, maker8b])
    check("W5b ONE registration mechanism (factory only) is the accepted shape",
          rc_w is None, str(rc_w)[:200])
    # W6: range-claim -> constructor semantics (2026-11-16: `revision (>=1)` lived only in
    # the producer's intent prose; the collaborator TABLE is what consumer testers receive,
    # and four frozen fixtures fabricated revision=0 and died on a test nobody could edit).
    ctor_hints = {"package": "com.w", "implements": [], "dependencies": [],
                  "methods": [{"signature": "Sample6(int revision)", "returns": ""}]}
    claim = gtask("T2-922", "Sample6", 2, project="ws",
                  intent="record; revision (>=1, else IllegalArgumentException)",
                  path="src/main/java/w/Sample6.java", hints=ctor_hints)
    rc_w = emit([claim])
    check("W6 an intent stating a constructor ARGUMENT INVARIANT is refused when the "
          "constructor's table entry carries no `semantics` (the bound must reach the "
          "consumer units' injected collaborator table, not live only in prose)",
          bool(rc_w) and "semantics" in str(rc_w) and "Sample6" in str(rc_w), str(rc_w)[:200])
    claim_ok = gtask("T2-923", "Sample7", 2, project="ws",
                     intent="record; revision (>=1, else IllegalArgumentException)",
                     path="src/main/java/w/Sample7.java",
                     hints={"package": "com.w", "implements": [], "dependencies": [],
                            "methods": [{"signature": "Sample7(int revision)", "returns": "",
                                         "semantics": "revision >= 1; first revision is 1; "
                                                      "consumers build via received()"}]})
    rc_w = emit([claim_ok])
    check("W6b the same claim ACCEPTS once the constructor entry spells the bound in "
          "`semantics` (the tester-facing construction contract is complete)",
          rc_w is None, str(rc_w)[:200])



def test_w_mechanized_rules_c(engine_world, monkeypatch):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # W7: the MOCKABILITY gap (2026-11-16 15:17: an evaluator sealed an event interface and
    # the CONSUMER's seven stub-based tests died - the consumer burned its whole life budget
    # on a file it must not touch). Runner normalizes `mock_impossible`/failure.mock_type;
    # the engine charges the producer that CLOSED the type, never the mocking victim, and an
    # own-product closure stays the unit's own fault.
    (settings.ROOT / "blackboard" / "complete" / "T2-930-wt.json").write_text(json.dumps(
        gtask("T2-930", "EvtClosed", 2, project="wt", path="src/main/java/w/EvtClosed.java",
              hints={"package": "com.w", "implements": [], "dependencies": [],
                     "methods": [{"signature": "payload()", "returns": "String"}]})))
    (settings.ROOT / "blackboard" / "complete" / "T1-931-wt.json").write_text(json.dumps(
        gtask("T1-931", "StubberTest", 1, project="wt",
              path="src/test/java/w/StubberTest.java")))
    (settings.ROOT / "blackboard" / "complete" / "T2-931-wt.json").write_text(json.dumps(
        gtask("T2-931", "Stubber", 2, deps=("T1-931",), project="wt",
              path="src/main/java/w/Stubber.java", hints={
                  "package": "com.w", "implements": [],
                  "dependencies": [{"type": "EvtClosed", "task_id": "T2-930"}],
                  "methods": [{"signature": "go()", "returns": "void"}]})))
    mock_result = {"status": "assertion_failure", "exit_code": 1, "counts": {"run": 7, "errors": 7},
                   "mock_impossible": ["EvtClosed"],
                   "failures": [{"test": "w.StubberTest.stubs", "mock_type": "EvtClosed",
                                 "message": "Mockito cannot mock this class"}]}
    _stubber = json.load(open(settings.ROOT / "blackboard" / "complete" / "T2-931-wt.json"))
    check("W7 a mockability gap on a FOREIGN closed type defers the mocking unit and names "
          "its producer (_mock_impossible_owner -> T2-930, not the victim T2-931)",
          tdd_engine._mock_impossible_owner(mock_result, _stubber) == "T2-930"
          and tdd_engine._blocked_by_peers(mock_result, _stubber) is True)
    _self = json.load(open(settings.ROOT / "blackboard" / "complete" / "T2-930-wt.json"))
    check("W7b closing the type the unit ITSELF ships is its own contract's problem "
          "(no foreign owner -> charged normally)",
          tdd_engine._mock_impossible_owner(mock_result, _self) is None)
    (settings.ROOT / "blackboard" / "red-phase" / "T1-931.json").write_text(json.dumps(
        {"executed": True, "status": "compile_error",
         "command": "./mvnw -q -Dtest=StubberTest test"}))
    _mp1 = test_gate._tool_result = lambda root, command, timeout: (
    {"status": "passed", "exit_code": 0, "classes": {}, "counts": {}}
    if "compile" in command else
    {"status": "assertion_failure", "exit_code": 1, "counts": {"run": 7, "errors": 7},
     "classes": {"w.StubberTest": "failed"},
     "mock_impossible": ["EvtClosed"],
     "failures": [{"test": "w.StubberTest.stubs", "mock_type": "EvtClosed",
                   "message": "Mockito cannot mock this class"}],
     "excerpt": []})
    monkeypatch.setattr(test_gate, '_tool_result', _mp1)
    with contextlib.redirect_stdout(io.StringIO()):
        _wt_reopen = tdd_engine.terminal_suite_gate()
    check("W7c the terminal suite gate charges the CLOSED-type producer (T2-930 reopened) "
          "and leaves the victim's completed record (T2-931) alone",
          "T2-930" in _wt_reopen and "T2-931" not in _wt_reopen, str(_wt_reopen))
def test_x_substrate_gates_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- X. the REAL-SUBSTRATE / REQUEST-PATH / IDEMPOTENCY plan gates (2026-11-16
    #    second drain: mocked DatabaseClient hid an unpopulated NOT NULL PK while 186
    #    tests and a contextLoads boot stayed green).
    x_mockonly_t1 = gtask("T1-941", "com.x.AuditMock", 1, project="xu",
                          path="src/test/java/x/AuditMockTest.java",
                          intent="Test the audit adapter with a mocked database client.",
                          hints=xu_hints)
    x_mockonly_t2 = gtask("T2-941", "com.x.AuditMock", 2, deps=("T1-941",), project="xu",
                          path="src/main/java/x/AuditMock.java",
                          intent="INSERT INTO audit_trail (actor, action) VALUES ...",
                          hints=xu_hints)
    rc_x = emit([x_mockonly_t1, x_mockonly_t2])
    check("X1 an SQL-executing unit whose paired test intent lacks a real-substrate demand "
          "is REFUSED (the N1 class: mocked client proves shape, never schema fit)",
          bool(rc_x) and "REAL-SUBSTRATE" in str(rc_x), str(rc_x)[:200])
    x_real_t1 = gtask("T1-942", "com.x.AuditReal", 1, project="xu",
                      path="src/test/java/x/AuditRealTest.java",
                      intent="Execute the actual migration DDL against the embedded "
                             "substitute database and assert the durable row.", hints=xu_hints)
    x_real_t2 = gtask("T2-942", "com.x.AuditReal", 2, deps=("T1-942",), project="xu",
                      path="src/main/java/x/AuditReal.java",
                      intent="INSERT INTO audit_trail (actor, action) VALUES ...",
                      hints=xu_hints)
    rc_x = emit([x_real_t1, x_real_t2])
    check("X1b the same unit ACCEPTS once the paired test intent demands the real-substrate "
          "run against actual migration DDL", rc_x is None, str(rc_x)[:200])
    xv_t1 = gtask("T1-943", "com.x.Ping", 1, project="xv", path="src/test/java/x/PingTest.java",
                  intent="assert the controller delegates", hints=xu_hints)
    xv_t2 = gtask("T2-943", "com.x.Ping", 2, deps=("T1-943",), project="xv",
                  path="src/main/java/x/Ping.java",
                  intent="@PostMapping /api/ping request body handling", hints=xu_hints)
    rc_x = emit([xv_t1, xv_t2])
    check("X2 a plan with an inbound HTTP adapter but no end-to-end request-path slice is "
          "REFUSED (contextLoads + new-built unit tests never make the pieces AGREE)",
          bool(rc_x) and "request-path slice" in str(rc_x), str(rc_x)[:200])
    xw_front_hints = dict(xu_hints, routes=[{"method": "POST", "path": "/api/pong", "duty": "serves"}])
    xv_t1b = gtask("T1-944", "com.x.Pong", 1, project="xw", path="src/test/java/x/PongTest.java",
                   intent="assert the controller delegates", hints=xw_front_hints)
    xv_t2b = gtask("T2-944", "com.x.Pong", 2, deps=("T1-944",), project="xw",
                   path="src/main/java/x/Pong.java",
                   intent="@PostMapping /api/pong request body handling", hints=xw_front_hints)
    xv_e2e = gtask("T1-945", "com.x.EntrySliceTest", 1, project="xw",
                   path="src/test/java/x/EntrySliceTest.java",
                   intent="end-to-end request-path slice: drive the entry, assert durable rows",
                   hints=xu_hints)
    xv_e2e2 = gtask("T2-945", "com.x.EntrySliceSupport", 2, deps=("T1-945",), project="xw",
                    path="src/main/java/x/EntrySliceSupport.java",
                    intent="test support for the integration slice", hints=xu_hints)
    rc_x = emit([xv_t1b, xv_t2b, xv_e2e, xv_e2e2])
    check("X2b the same plan ACCEPTS once one integration-slice task is scheduled",
          rc_x is None, str(rc_x)[:200])
    xw2_chain_t1 = gtask("T1-946", "com.x.Ingest", 1, project="xx",
                         path="src/test/java/x/IngestTest.java",
                         intent="assert the store appends", hints=xu_hints)
    xw2_chain_t2 = gtask("T2-946", "com.x.Ingest", 2, deps=("T1-946",), project="xx",
                         path="src/main/java/x/Ingest.java",
                         intent="append-only revision store: nextRevision per delivery",
                         hints=xu_hints)
    xx_front_hints = dict(xu_hints, routes=[{"method": "POST", "path": "/api/ingest", "duty": "serves"}])
    xw2_in_t1 = gtask("T1-947", "com.x.Front", 1, project="xx",
                      path="src/test/java/x/FrontTest.java",
                      intent="assert the POST handler", hints=xx_front_hints)
    xw2_in_t2 = gtask("T2-947", "com.x.Front", 2, deps=("T1-947", "T2-946"), project="xx",
                      path="src/main/java/x/Front.java",
                      intent="@PostMapping /api/ingest request body, server-minted id",
                      hints=xx_front_hints)
    xw2_e2e = gtask("T1-948", "com.x.ChainSliceTest", 1, project="xx",
                    path="src/test/java/x/ChainSliceTest.java",
                    intent="end-to-end request-path slice for the ingress chain",
                    hints=xu_hints)
    xw2_e2e2 = gtask("T2-948", "com.x.ChainSliceSupport", 2, deps=("T1-948",), project="xx",
                     path="src/main/java/x/ChainSliceSupport.java",
                     intent="test support", hints=xu_hints)
    rc_x = emit([xw2_chain_t1, xw2_chain_t2, xw2_in_t1, xw2_in_t2, xw2_e2e, xw2_e2e2])
    check("X3 an at-least-once inbound over an append-only chain with NO idempotency duty "
          "on the chain is REFUSED (N4: a network retry must not mint a revision)",
          bool(rc_x) and "idempotency" in str(rc_x), str(rc_x)[:200])
    xw2_chain_t2b = dict(xw2_chain_t2)
    xw2_chain_t2b["intent"] = ("append-only revision store: dedup by the client-supplied "
                               "idempotency key (natural identity), nextRevision per new key")
    rc_x = emit([xw2_chain_t1, xw2_chain_t2b, xw2_in_t1, xw2_in_t2, xw2_e2e, xw2_e2e2])
    check("X3b the same chain ACCEPTS once the receiving store contract names the dedup key",
          rc_x is None, str(rc_x)[:200])



def test_x_substrate_gates_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    xs_tree()
    check("X4 the assembly gate REFUSES a delivered tree where no test ever sends a request "
          "(contextLoads-only boot, the N1 blind spot at delivered time)",
          bool(assembly._request_path_problems(xs, "java-springboot")))
    (xs / "src" / "test" / "java" / "com" / "a" / "EntrySliceTest.java").write_text(
        "package com.a;\n@SpringBootTest\nclass EntrySliceTest {\n"
        "  WebTestClient client;\n}\n")
    check("X4b one request-path slice satisfies the probe",
          not assembly._request_path_problems(xs, "java-springboot"))
    check("X5 the base document pinning the embedded substitute LITERALLY is REFUSED "
          "(N3 production fiction)", bool(assembly._base_config_problems(xs, "java-springboot")))
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  r2dbc:\n    url: ${DB_URL}\n  flyway:\n"
        "    locations: classpath:db/migration\n---\nspring:\n  config:\n"
        "    activate:\n      on-profile: test\n  r2dbc:\n    url: r2dbc:h2:mem:///db\n")
    check("X5b placeholder base + substitute isolated in the profile document ACCEPTS",
          not assembly._base_config_problems(xs, "java-springboot"))
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  r2dbc:\n    url: r2dbc:h2:mem:///xsdb\n")
    (xs / "src" / "test" / "java" / "com" / "a" / "ConfigPinTest.java").write_text(
        "package com.a;\nclass ConfigPinTest {\n  void baseUrl() {\n"
        "    assertThat(url).isEqualTo(\"r2dbc:h2:mem:///xsdb\");\n  }\n}\n")
    check("X5d the substitute probe goes SILENT when a delivered test pins the exact base "
          "value: the plan decided the embedded-default posture and the contract witnesses "
          "it (2026-11-17: the assembler obeyed the probe, broke the config unit's frozen "
          "test, and the terminal suite gate reopened the owner to undo it - the VALUE "
          "twin of the N8 location collision)",
          not assembly._base_config_problems(xs, "java-springboot"))
    (xs / "src" / "test" / "java" / "com" / "a" / "ConfigPinTest.java").unlink()
    check("X5e without the witness test the literal base substitute is REFUSED again "
          "(the exemption cannot be conjured by unrelated files)",
          bool(assembly._base_config_problems(xs, "java-springboot")))



def test_x_substrate_gates_c(engine_world, monkeypatch):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    xs_tree()
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  flyway:\n    locations: filesystem:db/migrations\n  r2dbc:\n"
        "    url: ${DB_URL}\n")
    (xs / "db" / "migrations").mkdir(parents=True, exist_ok=True)
    (xs / "db" / "migrations" / "V1__x.sql").write_text("CREATE TABLE t (id INT);")
    check("X5c a delivered config whose locations token is filesystem: NO LONGER fails the "
          "assembly gate - that check collided with the config unit's own frozen test and "
          "livelocked T4 (2026-11-16); portability of the SAME shape is refused at EMIT "
          "instead, where the architect can still fix it",
          not assembly._base_config_problems(xs, "java-springboot"),
          str(assembly._base_config_problems(xs, "java-springboot"))[:200])
    (_ROOT_proj := settings.ROOT / "proj" / "db" / "migrations").mkdir(parents=True, exist_ok=True)
    (_ROOT_proj / "V1__x.sql").write_text("CREATE TABLE t (id INT);")
    _mp1 = workspace.project_root_for = lambda slug: settings.ROOT / "proj"
    monkeypatch.setattr(workspace, 'project_root_for', _mp1)
    cfg_bad = gtask("T2-952", "AppCfg", 2, project="wh",
                    path="src/main/resources/application.yml",
                    intent="runtime application.yml: spring.flyway.locations filesystem:db/migrations, "
                           "clean ${DB_URL} placeholders for the datasource")
    rc_x = emit([cfg_bad])
    check("X6 an emit config unit that pins migration locations CWD-relative into the "
          "project is REFUSED at plan time (jar-portability, enforced where it is "
          "fixable - not at the assembly gate against a frozen test)",
          bool(rc_x) and "CWD-relative" in str(rc_x), str(rc_x)[:200])
    cfg_good = gtask("T2-953", "AppCfgOk", 2, project="wh",
                     path="src/main/resources/application.yml",
                     intent="runtime application.yml: spring.flyway.locations classpath:db/migration, "
                            "the scripts packaged under src/main/resources/db/migration",
                     hints={"package": "com.w", "implements": [], "dependencies": [],
                            "methods": []})
    rc_x = emit([cfg_good])
    check("X6b the packaged classpath form ACCEPTS", rc_x is None, str(rc_x)[:200])
    # X6c/X6d (2026-11-24 seed-002 v3): the (h) reader-connection leg went machine at emit -
    # the live draft tabled spring.flyway.locations but no datasource URL path (the URLs lived
    # only in an UNOWNED file the database agent wrote), the F5 fiction class reborn.
    _cfg_loc = gtask("T2-961", "AppLoc", 2, project="wj",
                     path="src/main/resources/application.yml",
                     intent="runtime config document seeding the reader locations and ceilings",
                     hints={"package": "com.w", "implements": [], "dependencies": [],
                            "methods": [], "meters": [], "routes": [],
                            "config": [{"path": "spring.flyway.locations", "kind": "value"},
                                       {"path": "spring.codec.max-in-memory-size", "kind": "value"}]})
    rc_x = emit([_cfg_loc])
    check("X6c a stage-2 config unit tableding a LOCATIONS-class path with NO URL-class path "
          "is REFUSED at emit (rule (h)'s connection leg, stack-neutral segment matching - no "
          "vendor name in the gate; an enabled reader with no tabled datasource migrates the "
          "auto-detected store while the app writes elsewhere)",
          bool(rc_x) and "LOCATIONS key" in str(rc_x), str(rc_x)[:200])
    _cfg_url = json.loads(json.dumps(_cfg_loc))
    _cfg_url["id"] = "T2-962"
    _cfg_url["export"] = "AppUrl"
    _cfg_url["ast_hints"]["config"] += [{"path": "spring.r2dbc.url", "kind": "value"},
                                        {"path": "spring.flyway.url", "kind": "value"}]
    rc_x = emit([_cfg_url])
    check("X6d the SAME unit ACCEPTS once the connection-URL paths are tabled (the gate "
          "refuses the gap, not the style)", rc_x is None, str(rc_x)[:200])
    for _q in (settings.ROOT / "blackboard" / "queue").glob("*-wj.json"):
        _q.unlink()
    check("X6e the planner brief's next-free numbers include T0 (2026-11-24: the manifest "
          "bootstrap id was hand-guessed because only stages 1-3 were printed)",
          set(pipeline._next_free_for("anything")) == {"T0", "T1", "T2", "T3"})



def test_x_substrate_gates_d(engine_world, monkeypatch):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    xs_tree()
    # X7: the terminal suite gate must read a red class whose owner is QUARANTINED as the
    # quarantine owning it - not as an ownerless mystery.
    (settings.ROOT / "blackboard" / "error" / "T2-954-wg.json").write_text(json.dumps(
        gtask("T2-954", "Holder954", 2, deps=("T1-954",), project="wg",
              path="src/main/java/g/Holder954.java")))
    (settings.ROOT / "blackboard" / "complete" / "T1-954-wg.json").write_text(json.dumps(
        gtask("T1-954", "Holder954Test", 1, project="wg",
              path="src/test/java/g/Holder954Test.java")))
    (settings.ROOT / "blackboard" / "red-phase" / "T1-954.json").write_text(json.dumps(
        {"executed": True, "status": "compile_error",
         "command": "./mvnw -q -Dtest=Holder954Test test"}))
    _mp1 = test_gate._tool_result = lambda root, command, timeout: (
    {"status": "passed", "exit_code": 0, "classes": {}, "counts": {}}
    if "compile" in command else
    {"status": "assertion_failure", "exit_code": 1, "counts": {"run": 3, "failures": 3},
     "classes": {"g.Holder954Test": "failed"},
     "failures": [{"test": "g.Holder954Test.works", "message": "expected 1 but was 2"}]})
    monkeypatch.setattr(test_gate, '_tool_result', _mp1)
    _buf7 = io.StringIO()
    with contextlib.redirect_stdout(_buf7):
        _wg_reopen = tdd_engine.terminal_suite_gate()
    check("X7 a red class whose owner is QUARANTINED reads as 'the quarantine already owns "
          "it' - not 'NO producing unit' (the owner map must see error/ records)",
          _wg_reopen == [] and "owner T2-954 is quarantined" in _buf7.getvalue(),
          f"{_wg_reopen} {_buf7.getvalue()[-220:]}")
    _mp2 = workspace.project_root_for = lambda project: settings.ROOT / "proj"
    monkeypatch.setattr(workspace, 'project_root_for', _mp2)
    # X8: plan rule (v) delivered machine half - structured config documents carry their
    # kind's NATIVE shape; flat dotted property keys inside a .yml are the properties
    # vocabulary smuggled into YAML (2026-11-16 tree finding: boot-green, test-green,
    # and reported as a bug by a human reader). FORMAT CARRIES NO VALUES, so the probe
    # demands re-serialization at the gate where the assembler can act - the argued
    # exception to (r)'s frozen-value doctrine.
    check("X8 the config-format probe keeps the nested-shape delivered document clean",
          not assembly._config_format_problems(xs, "java-springboot"))
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring.flyway.locations: filesystem:db/migrations\nspring.r2dbc.url: ${DB_URL}\n"
        "telemetry.boundaries[0].metric: HEART_RATE\n")
    rc_x8 = assembly._config_format_problems(xs, "java-springboot")
    check("X8b a flat dotted-key YAML document is FLAGGED for re-serialization "
          "(root-level dotted keys = flattened property paths, e.g. 'telemetry."
          "boundaries[0].metric')",
          bool(rc_x8) and "Re-SERIALIZE" in str(rc_x8), str(rc_x8)[:200])
    (xs / "src" / "main" / "resources" / "application.yml").write_text(
        "spring:\n  flyway:\n    locations: filesystem:db/migrations\n  r2dbc:\n"
        "    url: ${DB_URL}\ntelemetry:\n  boundaries:\n    - metric: HEART_RATE\n")
    check("X8c the re-serialized document (identical keys, identical values, nested "
          "shape + real SEQUENCE) passes - this is the exact fix the probe demands",
          not assembly._config_format_problems(xs, "java-springboot"))
    (xs / "src" / "main" / "resources" / "application.properties").write_text(
        "spring.application.name=demo\nspring.flyway.locations=filesystem:db/migrations\n")
    check("X8d flat dotted keys in a PROPERTIES artifact are their kind's native form - "
          "the probe never touches them",
          not assembly._config_format_problems(xs, "java-springboot"))
def flr_seed():
    """The (u)-layer strategy the Y3 refusals read, plus the stage-2 unit that claims its
    step logs. Every half of the Y chain seeds from here (2026-12-03), so a red Y3b means
    the floor moved - not that section Y3a never ran."""
    (settings.COMPLETE_DIR / "execution-strategy-flr.json").write_text(json.dumps(
        {"slug": "flr", "observability": {
            "correlation_key": "cid",
            "step_logs": ["order accepted", "stock reserved", "shipment broadcast downstream"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "orders.accepted", "type": "counter", "tags": ["outcome"]},
                        {"name": "stock.reserved", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    unit = dict(gtask("T2-966", "com.f.Service", 2, project="flr",
                      hints={"package": "com.mech", "implements": [], "dependencies": [],
                             "methods": [{"signature": "ingest(P p)", "returns": "void"}]}))
    unit["observability"] = {"step_logs": ["order accepted", "stock reserved",
                                           "shipment broadcast downstream"]}
    return unit


def test_y_refusal_classes_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- Y. the three refusal classes born from the 2026-11-16 EVENING inspection
    #    (PART III G2/G3/G4). Each Y-refusal reproduces, from plan records alone, one of
    #    the three residuals the third drain shipped GREEN - the same probe over the real
    #    v9 board names all four findings; these pins lock the machine cores.
    # Y1/Y1b: (s) a deduped chain over a CORRECTING history must state the value axis.
    ax_front_hints = dict(xu_hints, routes=[{"method": "POST", "path": "/api/ingest",
                                             "duty": "serves"}])
    y1_units = [
        gtask("T1-960", "com.x.CorStore", 1, project="ax",
              path="src/test/java/x/CorStoreTest.java",
              intent="assert the store dedups redelivered samples", hints=xu_hints),
        gtask("T2-960", "com.x.CorStore", 2, deps=("T1-960",), project="ax",
              path="src/main/java/x/CorStore.java",
              intent="append-only revision store; corrections append a new revision; dedup by "
                     "the natural identity (device, metric, t_device); nextRevision per delivery",
              hints=xu_hints),
        gtask("T1-961", "com.x.CorFront", 1, project="ax",
              path="src/test/java/x/CorFrontTest.java",
              intent="assert the POST handler", hints=ax_front_hints),
        gtask("T2-961", "com.x.CorFront", 2, deps=("T1-961", "T2-960"), project="ax",
              path="src/main/java/x/CorFront.java",
              intent="@PostMapping /api/ingest request body handling", hints=ax_front_hints),
        gtask("T1-962", "com.x.CorSlice", 1, project="ax",
              path="src/test/java/x/CorSliceTest.java",
              intent="end-to-end request-path slice for the ingress chain", hints=xu_hints),
        gtask("T2-962", "com.x.CorSliceSupport", 2, deps=("T1-962",), project="ax",
              path="src/main/java/x/CorSliceSupport.java",
              intent="test support for the integration slice", hints=xu_hints),
    ]
    rc_y = emit(y1_units)
    check("Y1 (s) a deduped chain whose history SPEAKS of corrections is REFUSED while no "
          "contract states the value axis (PART III G2: UNIQUE(device,metric,t_device) "
          "reclassified every value-correction as a duplicate no-op, suite green)",
          bool(rc_y) and "VALUE-AXIS" in str(rc_y), str(rc_y)[:250])
    y1_fixed = [dict(u) for u in y1_units]
    y1_fixed[1]["intent"] = (
        "append-only revision store; corrections append a new revision; dedup by the natural "
        "identity (device, metric, t_device) - the identity EXCLUDES the value, so a "
        "retry-vs-correction discriminator is required: the payload comparison duty rewrites "
        "a same-identity new-value resend as a revision append and never as a no-op; nextRevision "
        "per delivery")
    rc_y = emit(y1_fixed)
    check("Y1b the chain ACCEPTS once the receiving store contract states the VALUE-AXIS "
          "decision beside the identity (excluded + payload-comparison discriminator)",
          rc_y is None, str(rc_y)[:250])
    # Y1c/Y1d (2026-12-03 live board): the axis was DECIDED as "same key + different content
    # = conflict refused" and the law refused it anyway, because it enumerated only no-op and
    # revision. Refusal is the strongest of the three postures - nothing is dropped silently -
    # so it satisfies (s); the new branch stays narrow enough that plain input validation
    # still does not.
    # Y1c/Y1d (2026-12-03 live board): the axis was DECIDED as "same key + different content
    # = conflict refused" and rule (s) refused it anyway, because the pattern enumerated only
    # no-op and revision. Widened - and the widening is tested where it lives: on the pattern
    # itself, deterministically, not through a chain-closing emit whose corpus depends on which
    # records the board happens to hold. Y1/Y1b above still cover the law end to end.
    from task_rules import VALUE_AXIS_RE as _VA
    _y1_conflict_text = ("dedup by (sessionId, messageId); a resend of the same key with the "
                         "same payload is a no-op returning the stored record, and the same key "
                         "with a different payload is refused as a 409 conflict")
    _y1_validation_text = ("dedup by the natural identity (device, metric, t_device); a "
                           "malformed payload is rejected before insert")
    _y1_silence_text = ("append-only revision store; corrections append a new revision; dedup "
                        "by the natural identity (device, metric, t_device)")
    check("Y1c rule (s) accepts REFUSAL as an axis decision: the same key + a different "
          "payload + an explicit conflict/refusal in one segment satisfies the law, because a "
          "declined write cannot hide a dropped correction (the live board had decided exactly "
          "this and was refused for it)",
          bool(_VA.search(_y1_conflict_text)))
    check("Y1d and the branch stays narrow: plain input validation ('a malformed payload is "
          "rejected') never pairs a SAME key with a DIFFERENT payload, so it does NOT satisfy "
          "(s) - and neither does the unadorned corrections text; the widening cannot become a "
          "free pass",
          not _VA.search(_y1_validation_text) and not _VA.search(_y1_silence_text))

    # Y2/Y2b/Y2c: (t) a strategy-promised mechanism needs a scheduled, UNNEGATED install duty.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-mech.json").write_text(json.dumps(
        {"slug": "mech", "observability": {
            "correlation_key": "requestId carried in the async context and propagated to log "
                               "lines via context-propagation",
            "step_logs": ["packet received"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "packets.received", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    mech_hints = {"package": "com.mech", "implements": [], "dependencies": [],
                  "methods": [{"signature": "ingest(P p)", "returns": "void"}]}
    mech_claimer = dict(gtask("T2-963", "com.mech.Ingress", 2, project="mech", hints=mech_hints))
    mech_claimer["observability"] = {"step_logs": ["packet received"]}
    rc_y = emit([mech_claimer])
    check("Y2 (t) a strategy promising correlation 'via <mechanism>' with NO unit scheduling "
          "the install duty is REFUSED (PART III G3: promise and plan disagreed, every gate "
          "green because nothing compares a promise to a duty)",
          bool(rc_y) and "INSTALLS the mechanism" in str(rc_y), str(rc_y)[:250])
    mech_wiring = gtask("T2-964", "com.mech.Wiring", 2, project="mech",
                        intent="wiring unit: add the context-propagation dependency and enable "
                               "automatic context-propagation at boot", hints=mech_hints)
    rc_y = emit([mech_claimer, mech_wiring])
    check("Y2b the batch ACCEPTS once a unit declares the install duty with the strategy's own "
          "mechanism token", rc_y is None, str(rc_y)[:250])
    mech_negated = gtask("T2-965", "com.mech.Manual", 2, project="mech",
                         intent="correlation via manual argument passing: no context-propagation "
                                "library is used, log lines carry the key only when hand-passed",
                         hints=mech_hints)
    for _f in settings.QUEUE_DIR.glob("*-mech.json"):
        _f.unlink()  # the claim/duty layers read the whole board: clear Y2b's accepted tasks
    mech_claimer2 = dict(mech_claimer, id="T2-970")
    rc_y = emit([mech_claimer2, mech_negated])
    check("Y2c a NEGATED mention of the mechanism is the divergence, not the duty (the exact "
          "'no context-propagation library is used' sentence the v9 plan tabled)",
          bool(rc_y) and "INSTALLS the mechanism" in str(rc_y), str(rc_y)[:250])
    # Y2d-Y2f (2026-12-03 bench_live): (t) was a WALL, not a gate. The strategy architect
    # mints the scaffold task before the planner writes any stage-2 unit, so the promise was
    # judged against an empty duty set - unsatisfiable at that moment, and the watcher burned
    # three attempts re-emitting a record the gate could never accept. Separately the token
    # kept the connective that followed the mechanism ('Reactor Context and'), which a plan
    # naming the library correctly could never satisfy.
    for _f in settings.QUEUE_DIR.glob("*-mech.json"):
        _f.unlink()
    _mech_scaffold = gtask("T0-976", "Scaffold976", 0, project="mech", path="pom.xml",
                           intent="Generate the mech root")
    rc_y = emit([_mech_scaffold])
    check("Y2d a stage-0-only batch is NOT refused for a promise no stage-2 unit can answer "
          "yet (the scaffold must be mintable, or the plan phase deadlocks at its own first "
          "record)", "INSTALLS the mechanism" not in str(rc_y), str(rc_y)[:250])
    rc_y = emit([dict(mech_claimer, id="T2-977")])
    check("Y2e the SAME promise refuses once a stage-2 unit joins without the install duty "
          "(the law is deferred by one batch, never disabled)",
          bool(rc_y) and "INSTALLS the mechanism" in str(rc_y), str(rc_y)[:250])
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-mecht.json").write_text(
        json.dumps({"slug": "mecht", "observability": {
            "correlation_key": "traceId propagated via Reactor Context and micrometer "
                               "context-propagation",
            "step_logs": ["packet received"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "packets.received", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    _mecht_hints = {"package": "com.mecht", "implements": [], "dependencies": [],
                    "methods": [{"signature": "ingest(P p)", "returns": "void"}]}
    _mecht_duty = gtask("T2-978", "com.mecht.Wiring", 2, project="mecht",
                        intent="wiring unit: add the Reactor Context dependency and enable the "
                               "micrometer bridge at boot", hints=_mecht_hints)
    rc_y = emit([_mecht_duty])
    check("Y2f the extracted token is the MECHANISM, not the connective that followed it: a "
          "duty naming 'Reactor Context' satisfies a strategy promising 'via Reactor Context "
          "and micrometer context-propagation' (the live refusal demanded the literal words "
          "'Reactor Context and', which no honest plan can schedule)",
          "INSTALLS the mechanism" not in str(rc_y), str(rc_y)[:260])
    # Y3/Y3b/Y3c: (u) layer 1 - every promised boundary crossing is counted or exempted.
    flr_task = flr_seed()
    rc_y = emit([flr_task])
    check("Y3 (u) a strategy step log with no metric pairing ('shipment broadcast downstream') "
          "is REFUSED (PART III G4: the broadcast/windowed boundaries were logged, never counted "
          "- the floor looked complete because it only checked claims of what it promised)",
          bool(rc_y) and "broadcast" in str(rc_y) and "nobody" in str(rc_y), str(rc_y)[:250])


def test_y_refusal_classes_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    flr_task = flr_seed()          # self-seeded: this section ran only after _a before
    flr_fixed = json.loads((settings.ROOT / "blackboard" / "complete"
                            / "execution-strategy-flr.json").read_text())
    flr_fixed["observability"]["metrics"].append(
        {"name": "shipments.broadcast", "type": "counter", "tags": []})
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flr.json").write_text(
        json.dumps(flr_fixed))
    rc_y = emit([flr_task])
    check("Y3b the floor ACCEPTS once a counter pairs with every promised step "
          "(name-token overlap: shipments.broadcast <-> 'shipment broadcast downstream')",
          rc_y is None, str(rc_y)[:250])
    flr_exempt = json.loads((settings.ROOT / "blackboard" / "complete"
                             / "execution-strategy-flr.json").read_text())
    del flr_exempt["observability"]["metrics"][-1]
    flr_exempt["observability"]["uncounted_steps"] = [
        {"step": "shipment broadcast downstream", "reason": "bounded by the replay sink's own "
         "waterfall metric owned by the platform exporter"}]
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flr.json").write_text(
        json.dumps(flr_exempt))
    for _f in settings.QUEUE_DIR.glob("*-flr.json"):
        _f.unlink()  # clear Y3b's accepted task so its claims do not double with Y3c's
    flr_task2 = dict(flr_task, id="T2-971")
    rc_y = emit([flr_task2])
    check("Y3c an explicit `uncounted_steps` entry with its reason exempts the step "
          "(the honest posture becomes a recorded decision, not a silent hole)",
          rc_y is None, str(rc_y)[:250])
    # Y4/Y4b/Y4c: (u) layer 2 - no contracted failure outcome is unmetered.
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flm.json").write_text(json.dumps(
        {"slug": "flm", "observability": {
            "correlation_key": "cid",
            "step_logs": ["event enqueued"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "events.enqueued", "type": "counter", "tags": ["outcome"]}],
            "export": {"logs": "structured file sink"}}}))
    flm_hints = {"package": "com.flm", "implements": [], "dependencies": [],
                 "methods": [{"signature": "publish(E e)", "returns": "boolean",
                              "semantics": "TRUE=event enqueued; FALSE=event dropped after "
                                           "the FAILED audit (the subscriber keeps running)"}]}
    flm_task = dict(gtask("T2-967", "com.flm.Publisher", 2, project="flm", hints=flm_hints))
    flm_task["observability"] = {"step_logs": ["event enqueued"]}
    rc_y = emit([flm_task])
    check("Y4 (u) a tabled FALSE='dropped after the FAILED audit' signal with no counting "
          "meter is REFUSED (PART III G4: audited-but-uncounted failures - the losing pipeline "
          "that reports a healthy dashboard)",
          bool(rc_y) and "uncounted" in str(rc_y), str(rc_y)[:250])
    flm_metered = json.loads((settings.ROOT / "blackboard" / "complete"
                              / "execution-strategy-flm.json").read_text())
    flm_metered["observability"]["metrics"].append(
        {"name": "events.dropped", "type": "counter", "tags": ["stage"]})
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flm.json").write_text(
        json.dumps(flm_metered))
    rc_y = emit([flm_task])
    check("Y4b the plan ACCEPTS once the floor carries the paired drop counter "
          "(telemetry.pipeline.dropped{stage}'s abstract shape: events.dropped{stage})",
          rc_y is None, str(rc_y)[:250])
    flm_posture = json.loads((settings.ROOT / "blackboard" / "complete"
                              / "execution-strategy-flm.json").read_text())
    del flm_posture["observability"]["metrics"][-1]
    flm_posture["observability"]["uncounted_failures"] = (
        "per-event drops continue to be audit-only: accepted posture, the audit table is the "
        "operator surface, reason recorded with the owner sign-off")
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-flm.json").write_text(
        json.dumps(flm_posture))
    for _f in settings.QUEUE_DIR.glob("*-flm.json"):
        _f.unlink()  # clear Y4b's accepted task before the posture variant re-emits
    flm_posture_task = dict(flm_task, id="T2-972")
    rc_y = emit([flm_posture_task])
    check("Y4c a declared `uncounted_failures` posture ACCEPTS - the silence becomes a "
          "decision on the board", rc_y is None, str(rc_y)[:250])
    # Z1/Z1b/Z1c: (w) a stage-1 test task owns a TEST file. 2026-11-17 drain: the architect
    # emitted EVERY tester task with the paired production unit's path; the tester - bound to
    # "ONE unit test at task `path`" / "Only `path` writable" - wrote @Test classes into
    # src/main/java, where JUnit/AssertJ/Mockito/reactor-test are invisible to the main
    # classpath; the import-closure guard killed the drain at the first red close-out.
    z_t1 = gtask("T1-983", "Ping", 1, project="zw", path="src/main/java/z/Ping.java",
                 hints=z_hints)
    z_t2 = gtask("T2-983", "Ping", 2, deps=("T1-983",), project="zw",
                 path="src/main/java/z/Ping.java", hints=z_hints)
    rc_z = emit([z_t1, z_t2])
    check("Z1 (w) a stage-1 test task whose path IS the paired unit's production file is "
          "REFUSED at emit (one file cannot hold the frozen test and the woven unit)",
          bool(rc_z) and "stage-1 test path" in str(rc_z), str(rc_z)[:250])



def test_y_refusal_classes_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    z_test = gtask("T1-984", "Ping", 1, project="zw", path="src/test/java/z/PingTest.java",
                   hints=z_hints)
    z_impl = gtask("T2-984", "Ping", 2, deps=("T1-984",), project="zw",
                   path="src/main/java/z/Ping.java", hints=z_hints)
    rc_z = emit([z_test, z_impl])
    check("Z1b the pair ACCEPTS once the test task owns its own test artifact (the "
          "src/test/java convention every previous drain used)",
          rc_z is None, str(rc_z)[:250])
    z_owner = gtask("T2-985", "Ping", 2, project="zx", path="src/main/java/z/Ping.java",
                    hints=z_hints)
    z_leech = gtask("T1-985", "Pong", 1, project="zx", path="src/main/java/z/Ping.java",
                    hints=z_hints)
    for _f in settings.QUEUE_DIR.glob("*-zx.json"):
        _f.unlink()  # the pair of ids below reuses them; start the foreign-path case clean
    rc_z = emit([z_owner, z_leech])
    check("Z1c the rule is board-wide, not pair-local: a test task aimed at ANOTHER unit's "
          "production file is REFUSED too (foreign-file tests are the same poison)",
          bool(rc_z) and "T1-985" in str(rc_z), str(rc_z)[:250])
    # Z2/Z2b/Z2c: (x) a mapped inbound handler must name a registration its framework can
    # execute (2026-11-17 drain: the controller intent pinned "no scanning-registration
    # annotation: registered only by the wiring factory" - WebFlux's isHandler accepts only
    # @Controller classes (bytecode-verified), so the bean existed, boot was green and every
    # request answered 404; only the e2e slice caught it).
    (settings.ROOT / "blackboard" / "complete" / "execution-strategy-z2.json").write_text(json.dumps(
        {"slug": "z2", "tech_stack": {"language": "Java 21"}, "observability": {
            "correlation_key": "cid",
            "step_logs": ["probe accepted"],
            "audit_trail": {"record_fields": ["actor", "action", "outcome", "timestamp"]},
            "metrics": [{"name": "probes.accepted", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    z2_hints = {"package": "com.z2", "implements": [], "dependencies": [],
                "methods": [{"signature": "accept(P p)", "returns": "void"}]}
    z2_serve_hints = dict(z2_hints, routes=[{"method": "POST", "path": "/api/v1/probe",
                                             "duty": "serves"}])
    z2_uses_hints = dict(z2_hints, routes=[{"method": "POST", "path": "/api/v1/probe",
                                            "duty": "uses"}])
    z2_tester = gtask("T1-988", "ProbeController", 1, project="z2",
                      path="src/test/java/z2/ProbeControllerTest.java", hints=z2_serve_hints)
    z2_slice = gtask("T1-989", "EntrySlice", 1, project="z2",
                     path="src/test/java/z2/EntrySliceTest.java",
                     hints=z2_uses_hints,
                     intent="end-to-end request-path slice driving POST /api/v1/probe and "
                            "asserting the durable row")
    z2_pojo = dict(gtask("T2-988", "ProbeController", 2, deps=("T1-988",), project="z2",
                         hints=z2_serve_hints,
                         intent="POST /api/v1/probe endpoint handler. Declared via class-level "
                                "@RequestMapping with @ResponseBody methods and no scanning-"
                                "registration annotation: it is registered only by the wiring factory."),
                   layer="interface")
    z2_pojo["observability"] = {"step_logs": ["probe accepted"]}
    rc_z = emit([z2_tester, z2_slice, z2_pojo])
    check("Z2 (x) an inbound HANDLER unit forbidding the stack's marker while crediting the "
          "factory alone is REFUSED (the green boot answering 404 on its own endpoint)",
          bool(rc_z) and "404" in str(rc_z), str(rc_z)[:250])
    z2_marked = dict(z2_pojo,
                     intent="POST /api/v1/probe endpoint handler. Class-level @Controller + "
                            "@RequestMapping with @ResponseBody methods: it self-registers "
                            "through the marker (WebFlux maps only annotated classes); the "
                            "wiring unit supplies its collaborators and never re-produces it.")
    rc_z = emit([z2_tester, z2_slice, z2_marked])
    check("Z2b the batch ACCEPTS once the handler names its marker registration",
          rc_z is None, str(rc_z)[:250])
    z2f_tester = gtask("T1-992", "RequestAdmissionFilter", 1, project="z2",
                       path="src/test/java/z2/RequestAdmissionFilterTest.java", hints=z2_hints)
    z2_filter = gtask("T2-990", "RequestAdmissionFilter", 2, deps=("T1-992",), project="z2",
                      hints=z2_hints,
                      intent="WebFilter adopting the inbound request header into the Reactor "
                             "Context. No stereotype: it is registered only by the wiring "
                             "factory as a filter bean.")
    rc_z = emit([z2f_tester, z2_filter])
    check("Z2c the rule exempts NON-handler components: a factory-built WebFilter never needs "
          "the handler marker - refusing it would be the (r)-style gate-vs-gate trap",
          rc_z is None, str(rc_z)[:250])
def test_s_security_laws_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    sec_spec()
    # 2026-11-24 seed-002: the stream surface's principal carried credential_capability
    # bearer-jwt-proof and NO duty discharged it - duty coverage stayed complete while no
    # unit could ever authenticate the caller (the consumer chain was never scheduled).
    sec_spec(lambda s: s["duties"].pop(4))
    check("S1p an in-matrix principal whose credential_capability is discharged by no duty is "
          "REFUSED (a row addressed to a credential nothing establishes is a guard on an "
          "unbuilt road - the bearer-jwt-proof hole, machine-killed at the spec)",
          "credential_capability" in str(ddd.validate_security_spec(SEC_SLUG))
          and "device-credential-proof" in str(ddd.validate_security_spec(SEC_SLUG)))
    _sec_tokens = ddd._security_capability_tokens()
    _sec_map = (Path(__file__).resolve().parents[1]
                / ".opencode/skills/tech-stack-architect/spring-security-architect/SKILL.md").read_text()
    check("S1w the closed security set is PARSED LIVE from the skill's family table (not a "
          "second list to drift): the parser yields a non-empty set, it contains the posture "
          "anchor the whole seed relies on (deny-by-default), and EVERY parsed token has a "
          "row in the architect table - the closure the performance gate enforces since v4. "
          "The token list is NOT restated here: restating it is what made this check a third "
          "copy of the vocabulary (2026-12-03 decoupling - the set is law in the skill, this "
          "is a property of the parser)",
          bool(_sec_tokens) and "deny-by-default" in _sec_tokens
          and all(f"`{tok}`" in _sec_map for tok in _sec_tokens),
          str(sorted(_sec_tokens))[:220])
    sec_spec()
    # S1q (2026-11-24 seed-002 v2, the mirror hole): P-04 mutual-tls-proof addressed NO row -
    # the plan shipped a network identity with no route that ever admits it (SI-10 claimed on
    # the device chain, x509/ssl configured nowhere). Entry law, machine-killed at the spec.
    sec_spec(lambda s: [r.update(principal_ids=[]) for r in s["authorization_matrix"]])
    check("S1q a principal with authentication 'required' addressing NO authorization_matrix "
          "row is REFUSED (the consumer-entry law: an identity no declared face admits has "
          "nothing to enforce - the dangling mutual-tls/SI-10 class)",
          "addresses NO authorization_matrix row" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec()
    # DIG1 (2026-11-24 seed-002 v2): the digest matched an UNTABLED duty to a sibling row by
    # unit_kind (SI-03 append-only-write, kind policy-adapter, got scope-check's hasAuthority
    # mechanism) and the planner faithfully copied the manufactured poison. Row matching is
    # TOKEN-only now; a shape says WHERE a duty lives, never WHICH mechanism holds it.
    sec_spec(lambda s: s["duties"][1].update(capability="invented-write"))
    _dig_strategy = settings.COMPLETE_DIR / f"execution-strategy-{SEC_SLUG}.json"
    _dig_had_strategy = _dig_strategy.is_file()
    if not _dig_had_strategy:
        _dig_strategy.write_text(json.dumps({
            "slug": SEC_SLUG, "report_type": "execution-strategy",
            "bounded_contexts": ["Intake"],
            "surfaces": [{"name": r["surface"], "kind": "http", "context": "Intake",
                          "operations": ["x"], "traced_from": "sec", "method": "POST", "path": "/x"}
                         for r in json.loads(SEC_FILE.read_text())["authorization_matrix"]],
            "persistence": {}, "observability": {}}), encoding="utf-8")
    _dig_path, _dig_problems = ddd.write_phase2_digest(SEC_SLUG)
    _dig = json.loads(_dig_path.read_text(encoding="utf-8")) if _dig_path else {}
    _dig_duty = next((x for x in _dig.get("duties", []) if x.get("spec_ref") == "AZ-02"), {})
    _dig_gaps = (_dig.get("mechanisms", {}).get("security") or {}).get("unmapped_duties") or []
    if not _dig_had_strategy:
        _dig_strategy.unlink(missing_ok=True)
    check("DIG1 an untabled capability token NEVER inherits a sibling row through a unit_kind "
          "collision: the duty arrives with table_row null AND lands in unmapped_duties (the "
          "channel that lawfully sends the planner to the table - where an absent token is a "
          "reported flow defect, never a borrowed mechanism)",
          _dig_problems == [] and _dig_duty.get("table_row") is None
          and any(g.split(":", 1)[0] == "AZ-02" for g in _dig_gaps))



def test_s_security_laws_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    sec_spec()
    sec_spec(lambda s: s["authorization_matrix"][1].update(ownership_rule="none"))
    check("S3 a row addressed by client-supplied ids with no ownership predicate is REFUSED "
          "(the IDOR law, machine-checkable in the artifact)",
          "IDOR" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["duties"][0].update(spec_ref="AZ-99"))
    check("S4 a duty pointing at a rule the spec never declares is REFUSED (broken handoff)",
          "no entry" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["duties"].pop(1))
    check("S5 a matrix row that discharges no duty is REFUSED (a rule nobody schedules is prose)",
          "no owning duty" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["data_classification"][0].update(
        **{"class": "restricted", "log_visibility": "allowed"}))
    check("S6 restricted data visible anywhere is REFUSED (the disclosure law)",
          "disclosure" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["authorization_matrix"][0].update(principal_ids=["P-77"]))
    check("S7 a row granting an undeclared principal is REFUSED",
          "no principals entry" in str(ddd.validate_security_spec(SEC_SLUG)))



def test_s_security_laws_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    sec_spec(lambda s: s["authorization_matrix"][0].update(default="permit"))
    check("S8 deny-by-default is enforced, not advised",
          "must be 'deny'" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["duties"][0].update(capability="TenantScopedQuery"))
    check("S9 a capability token that is not an abstract token is REFUSED",
          "abstract token" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["duties"][0].update(unit_kind="web-filter"))
    check("S10 an invented duty kind is REFUSED (closed enumeration, not a suggestion)",
          "unit_kind" in str(ddd.validate_security_spec(SEC_SLUG)))
def test_sep_concerns(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    global mutate
    # --- the separation-of-concerns law: the spec may not decide the architect's job.
    for label, mutate, at_path in (
            ("a framework product name",
             lambda s: s["duties"][0].update(
                 obligation="Spring Security denies the row at the filter"), "duties[0].obligation"),
            ("an annotation",
             lambda s: s["authorization_matrix"][0].update(
                 test_duty="@PreAuthorize rejects the caller"), "authorization_matrix[0].test_duty"),
            ("a class with a framework suffix",
             lambda s: s["authorization_matrix"][0].update(
                 decision_point={"layer": "application", "component": "IntakeController"}),
             "authorization_matrix[0].decision_point.component"),
            ("a file name",
             lambda s: s["error_policy"].update(never_expose=["application.yml"]),
             "error_policy.never_expose[0]"),
            ("an assumption source citing an input FILE (the shape the reference itself used to "
             "teach: 2026-11-18 live - the agent obeyed '<input file or baseline rule>' and the "
             "gate refused it - only metadata.inputs may cite files)",
             lambda s: s["assumptions"][0].update(
                 source="domain-boundary-sec.json assumption: security required"),
             "assumptions[0].source"),
            ("a package path",
             lambda s: s["duties"][0].update(obligation="declare com.sec.intake.Admission"),
             "duties[0].obligation"),
            ("a task id",
             lambda s: s["duties"][0].update(obligation="claimed by T2-004"), "duties[0].obligation"),
            ("a stage number",
             lambda s: s["duties"][0].update(obligation="installed at stage 0 by the scaffold"),
             "duties[0].obligation"),
            ("an agent name",
             lambda s: s["duties"][0].update(obligation="agent-container wires the keystore"),
             "duties[0].obligation"),
    ):
        sec_spec(mutate)
        refused = str(ddd.validate_security_spec(SEC_SLUG))
        check(f"S11 the gate refuses {label} at {at_path} - realization vocabulary is the "
              "architect's, with the tech-stack skill",
              "REALIZATION" in refused and at_path in refused, refused[:200])
    sec_spec()
    spec = sec_spec()
    spec["duties"][0]["obligation"] = ("a traveller's passport number, a lab flask, the buffer queue, "
                                       "and how fast sensors react are all ordinary requirements")
    spec["error_policy"]["allowed_fields"] = ["code", "message", "correlation_key"]
    SEC_FILE.write_text(json.dumps(spec))
    check("S11z ordinary domain English that merely LOOKS technical stays legal (passport is PII, "
          "a flask is glassware, a queue is a buffer, react is a verb, a stage is a phase of work)",
          ddd.validate_security_spec(SEC_SLUG) is None, ddd.validate_security_spec(SEC_SLUG))
    print("== stage 0 identity and the emit gate")
    sec_reset()
    rc = emit(SEC_BOARD)
    check("S12 emit ACCEPTS a decomposition that claims every duty by token",
          rc is None or not any("security duty" in line for line in str(rc).splitlines()), str(rc)[:260])
    sec_reset()
    rc = emit([t for t in SEC_BOARD if t["id"] != "T2-502"])
    check("S13 an unclaimed security duty is REFUSED naming the token (the rule would ship in no "
          "unit while every per-unit gate stays green)",
          any("security duty AZ-02" in line for line in str(rc).splitlines()), str(rc)[:260])
    bare = [dict(t) for t in SEC_BOARD]
    bare[3]["intent"] = ("Enforce the read path per AZ-02 and DC-01 with a scoped query and masked "
                         "output")  # ids named, capability tokens paraphrased away
    sec_reset()
    rc = emit(bare)
    check("S14b a claim that cites the duty id but never names its capability token is REFUSED "
          "(a citation is not a mapping: the duty looks covered and nothing was realized)",
          any("citation, not a mapping" in line for line in str(rc).splitlines()), str(rc)[:280])
    shifted = [dict(t) for t in SEC_BOARD]
    shifted[3]["intent"] = "Enforce AZ-07 on the read path"
    sec_reset()
    rc = emit(shifted)
    check("S14 a spec_ref the spec never declared is REFUSED too (one plan, one vocabulary)",
          any("security entry AZ-07" in line for line in str(rc).splitlines()), str(rc)[:260])
    sec_reset()
    rc = emit([t for t in SEC_BOARD if int(t["stage"]) == 0])
    check("S15 skip (b): a stage-0-only batch is never refused for duties it cannot claim - the "
          "database step would otherwise livelock on a board whose spec arrived late",
          rc is None, str(rc)[:220])
    sec_reset()
    settings.QUEUE_DIR.joinpath(f"T0-501-{SEC_SLUG}.json").write_text(json.dumps(SEC_BOARD[0]))
    settings.QUEUE_DIR.joinpath(f"T0-509-{SEC_SLUG}.json").write_text(json.dumps(
        sec_task("T0-509", 0, "bootstrap-notes.md", "A dependency-free stage 0 sibling", "notes")))
    check("S16 the scaffold resolves by its export marker even beside another dependency-free "
          "stage 0 task (the shape heuristic alone would credit whichever id sorted first)",
          task_queue.scaffold_task_id(SEC_SLUG) == "T0-501", task_queue.scaffold_task_id(SEC_SLUG))
    sec_reset()
    settings.QUEUE_DIR.joinpath(f"T0-510-{SEC_SLUG}.json").write_text(json.dumps(
        sec_task("T0-510", 0, "pom.xml", "A board written before the marker was taught", "notes")))
    settings.QUEUE_DIR.joinpath(f"T0-511-{SEC_SLUG}.json").write_text(json.dumps(
        sec_task("T0-511", 0, "db/migrations/V1__x.sql", "A migration task", "V1__x", deps=("T0-510",))))
    check("S17 the legacy fallback still finds the dependency-free non-migrations task, and a "
          "migration task is never mistaken for the scaffold",
          task_queue.scaffold_task_id(SEC_SLUG) == "T0-510", task_queue.scaffold_task_id(SEC_SLUG))
def test_z_surface_join_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    settings.DOMAIN_DIR.mkdir(parents=True, exist_ok=True)
    (settings.DOMAIN_DIR / f"domain-boundary-{Z_SLUG}.json").write_text(json.dumps(
        {"bounded_contexts": [{"name": "Intake", "actors": ["IoT edge device"],
                               "consumes": ["Device transmissions (external)"]}]}))
    z_spec()
    z_strategy()
    check("Z1 a lawful strategy naming its inbound surfaces passes the phase-1 gate",
          ddd.validate_strategy(Z_SLUG) is None, str(ddd.validate_strategy(Z_SLUG))[:200])
    surfaceless = dict(z_strategy(), surfaces=None)
    (settings.ROOT / "blackboard" / "complete" / f"execution-strategy-{Z_SLUG}.json").write_text(
        json.dumps(surfaceless))
    check("Z2 a strategy that names NO inbound surface is REFUSED at phase 1 (Gap A: the spec can "
          "only table rows for surfaces it was told about, and rule (y) discharges only that spec)",
          "surfaces" in str(ddd.validate_strategy(Z_SLUG)), str(ddd.validate_strategy(Z_SLUG))[:120])
    z_strategy(surfaces=("intake write",), contexts=("Intake", "Archive"))
    check("Z3 a declared context in neither `surfaces` nor `contexts_without_inbound` is REFUSED "
          "(silence is not a decision)",
          "Archive" in str(ddd.validate_strategy(Z_SLUG)), str(ddd.validate_strategy(Z_SLUG))[:200])
    z_strategy(surfaces=("intake write",), contexts=("Intake", "Archive"),
               exempt=[{"context": "Archive", "reason": "store-only, no caller"}])
    check("Z4 the exemption with a reason ACCEPTS", ddd.validate_strategy(Z_SLUG) is None,
          str(ddd.validate_strategy(Z_SLUG))[:200])
    z_strategy(surfaces=("intake write", "sample read"))
    check("Z5 a declared surface with NO authorization row is refused by the SPEC gate - 'the table "
          "is not empty' was never the law 'one row per surface' (Gap A)",
          "sample read" in str(ddd.validate_security_spec(Z_SLUG)),
          str(ddd.validate_security_spec(Z_SLUG))[:220])
    z_strategy()
    z_spec(invariants=[{"id": "SI-01", "rule": "no lookup skips the tenant clause",
                        "capability": "tenant-scoped-query", "enforcement_layer": "application",
                        "owner_context": "Nowhere", "failure_mode": "closed",
                        "verification": "cross-owner refused"}],
           duties=[Z_DUTY, {"spec_ref": "SI-01", "obligation": "decide at the edge, failing closed",
                            "capability": "deny-by-default", "unit_kind": "policy-port"}])
    check("Z6 an invariant owned by a context the strategy never declared is REFUSED",
          "owner_context" in str(ddd.validate_security_spec(Z_SLUG)),
          str(ddd.validate_security_spec(Z_SLUG))[:200])



def test_z_surface_join_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    z_spec(invariants=())
    principals = [{"id": "P-01", "name": "operator", "kind": "human", "source": "Nightly operator",
                   "authentication": "required", "credential_capability": "bearer-jwt-proof",
                   "identity_claims": ["tenant_id"]}]
    z_spec(principals=principals)
    check("Z7 a principal whose source cites no `actors`/`external_systems` entry is REFUSED "
          "(the traceability law was prose)",
          "Nightly operator" in str(ddd.validate_security_spec(Z_SLUG)),
          str(ddd.validate_security_spec(Z_SLUG))[:200])
    z_spec(principals=None)
    z_spec(questions=["the read surface carries no row: no input declared it"])
    z_spec(questions=[])
    rc_z = emit(z_board())
    check("Z9 (y2 REACH) an island guard - every duty claimed, the entry unit never pins it - is "
          "REFUSED naming the surface and both units (2026-11-18 probe B1: this plan was accepted)",
          bool(rc_z) and "intake write" in str(rc_z) and "T2-672" in str(rc_z), str(rc_z)[:260])
    z_reset()
    rc_z = emit(z_board(entry_hints=Z_ENTRY_PINNED,
                        tester_intent=("End-to-end request-path slice drives the intake write "
                                       "surface: AZ-01 permitted, denied, and the cross-owner case "
                                       "where a key owned by another tenant is refused")))
    check("Z10 the SAME plan WIRED (entry pins the guard, its pair asserts the cross-owner case) is "
          "ACCEPTED - the law refuses the gap, not a style", rc_z is None, str(rc_z)[:260])
    z_reset()
    rc_z = emit(z_board(entry_deps=("T1-672", "T2-673"),
                        tester_intent=("End-to-end request-path slice drives the intake write "
                                       "surface: AZ-01 permitted, denied, cross-owner refused")))
    check("Z11 an ordering edge alone (dependsOn, no collaborator pin) satisfies reach - the drain "
          "schedules on `dependsOn`, so the guard lands before the surface is frozen",
          rc_z is None, str(rc_z)[:200])
    z_reset()
    rc_z = emit(z_board(entry_hints=Z_ENTRY_PINNED))
    check("Z12 (y3) wired but the paired stage-1 test never carries the CROSS-OWNER case: REFUSED "
          "- a rule proven only on its own unit test is a rule no request ever meets",
          bool(rc_z) and "CROSS-OWNER" in str(rc_z), str(rc_z)[:260])
    for bad_stage in (1, 3):
        z_reset()
        rc_z = emit(z_board(guard_stage=bad_stage))
        check(f"Z13 (y1) a duty claimed only by a stage-{bad_stage} unit is REFUSED: no "
              "implementation carries it (probe B4/B4b: both were accepted)",
              bool(rc_z) and "claimed only by" in str(rc_z), str(rc_z)[:260])
    z_reset()
    unowned = z_board(entry_hints=Z_ENTRY_PINNED,
                      tester_intent=("End-to-end request-path slice drives the intake write "
                                     "surface: AZ-01 permitted, denied, cross-owner refused"))
    unowned[0]["intent"] = "Generate the surf project root"
    for record in unowned:
        if record["id"] == "T2-672":
            record["intent"] = "POST /api/samples accepts the device packet body"  # name dropped
    rc_z = emit(unowned)
    check("Z17 SURFACE OWNERSHIP: a declared surface no inbound unit names is REFUSED - otherwise "
          "the reach law could be dodged by never mentioning the surface",
          bool(rc_z) and "named by NO inbound unit" in str(rc_z), str(rc_z)[:240])



def test_z_surface_join_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    z_strategy()
    _no_route = json.loads((settings.ROOT / "blackboard" / "complete"
                            / f"execution-strategy-{Z_SLUG}.json").read_text())
    for _s in _no_route["surfaces"]:
        if _s.get("kind") == "http":
            _s.pop("method", None)
            _s.pop("path", None)
    (settings.ROOT / "blackboard" / "complete" / f"execution-strategy-{Z_SLUG}.json").write_text(
        json.dumps(_no_route))
    check("Z18 ROUTE JOIN AUTHORITY: an `http` surface with no tabled method+path is REFUSED at "
          "phase 1 (2026-11-24 v4: the surfaces table named the streaming surface but no path, so "
          "the first session GUESSED `GET /telemetry/stream` and the owning session served `GET "
          "/telemetry/stream/windows` - the two guards then cited different literals and the "
          "batch ping-ponged two repair sessions into a fatal; the route is a phase-1 PLAN fact, "
          "not a per-session guess)",
          bool(ddd.validate_strategy(Z_SLUG)) and "method" in str(ddd.validate_strategy(Z_SLUG))
          and "path" in str(ddd.validate_strategy(Z_SLUG)),
          str(ddd.validate_strategy(Z_SLUG))[:200])
    z_strategy()
    check("Z19 the restored strategy with tabled routes passes the gate again (the refusal is the "
          "missing columns, not the surface)",
          ddd.validate_strategy(Z_SLUG) is None, str(ddd.validate_strategy(Z_SLUG))[:160])
    _inbound_units = getattr(task_queue, "_inbound_units")
    _adapter = gtask("T2-674", "EventAdapter", 2, deps=("T0-671",),
                     intent="Unit IS the surface 'Consume events': typed events arrive from the "
                            "publisher and are windowed",
                     project=Z_SLUG, path="src/main/java/surf/application/EventAdapter.java")
    _adapter["layer"] = "application"
    check("Z20 (y5) SURFACE ENTRY IS PER-KIND: the detector that enforces surface OWNERSHIP reads "
          "an internal-call surface's ENTRY as the adapter that NAMES it - layer-neutral (2026-11-24 "
          "v4: the batch demanded a controller-shaped entry for a route-less consumer, and the "
          "repair answered by relabeling the consumer 'interface' while its package stayed "
          "/application/ - an HTTP-only law does not close the hole, it writes a layer lie)",
          _adapter not in _inbound_units([_adapter])
          and _adapter in _inbound_units([_adapter], ["consume events"]),
          str(_inbound_units([_adapter]))[:120])
    z_reset()
    # The resumed-board shape: units already ON the board (they predate the gate, so they claim
    # nothing) - written straight to the queue, because the emit gate of today would refuse them.
    (settings.QUEUE_DIR / f"T0-671-{Z_SLUG}.json").write_text(json.dumps(
        z_board()[0]))
    (settings.QUEUE_DIR / f"T2-674-{Z_SLUG}.json").write_text(json.dumps(
        gtask("T2-674", "Reader", 2, deps=("T0-671",), intent="reads the stored rows back",
              project=Z_SLUG, path="src/main/java/surf/Reader.java",
              hints={"package": "com.surf.reader", "implements": [], "dependencies": [],
                     "methods": [{"signature": "rows()", "returns": "void"}]})))
    _gaps_z = task_queue.security_claim_gaps(Z_SLUG)
    check("Z14 security_claim_gaps reads the LIVE board (the resumed-board shape the emit gate "
          "structurally cannot police): duties no unit claims are reported for the pipeline to stop on",
          bool(_gaps_z) and any("security duty AZ-01" in line for line in _gaps_z),
          str(_gaps_z)[:200])
    z_reset()
    emit(z_board(entry_hints=Z_ENTRY_PINNED,
                 tester_intent=("End-to-end request-path slice drives the intake write surface: "
                                "AZ-01 permitted, denied, cross-owner refused")))
    # seed the scratch planning state of THIS domain: digests, a slice, a draft, symbols
    # - all scratch of the plan being archived, and replan must clear them (a next launch's
    # claim step must never number itself against a plan that no longer exists)
    ddd.phase2_digest_path(Z_SLUG).write_text("{}")
    ddd.phase2_slice_path(Z_SLUG, "intake").write_text("{}")
    (task_queue.draft_dir()).mkdir(parents=True, exist_ok=True)
    (task_queue.draft_dir() / f"{Z_SLUG}-intake.json").write_text("[]")
    (task_queue.draft_dir() / f"{Z_SLUG}-symbols-intake.json").write_text("{}")
    moved = task_queue.replan_domain(Z_SLUG)
    check("Z15 --replan archives the PLAN (strategy, spec, stage 1-3 records) and nothing else: "
          "stage 0 stays so the domain keeps its project root, the phases re-run because their "
          "inputs are gone, and the scratch planning state (digest, slices, drafts, symbols) "
          "is dropped with the plan it described (2026-11-20 split: those files number the next "
          "plan's ids, and stale bytes would silently pre-number a fresh domain)",
          moved["strategy"] and moved["spec"] and moved["tasks"]
          and not (settings.COMPLETE_DIR / f"execution-strategy-{Z_SLUG}.json").is_file()
          and not ddd.phase2_digest_path(Z_SLUG).exists()
          and not ddd.phase2_slice_path(Z_SLUG, "intake").exists()
          and not (task_queue.draft_dir() / f"{Z_SLUG}-intake.json").exists()
          and not (task_queue.draft_dir() / f"{Z_SLUG}-symbols-intake.json").exists()
          and (settings.ROOT / "blackboard" / "archive" / f"execution-strategy-{Z_SLUG}.json").is_file()
          and (settings.QUEUE_DIR / f"T0-671-{Z_SLUG}.json").is_file()
          and not (settings.QUEUE_DIR / f"T2-672-{Z_SLUG}.json").is_file()
          and not (settings.COMPLETE_DIR / f"T2-672-{Z_SLUG}.json").is_file()
          and not list((settings.COMPLETE_DIR / f"T2-673-{Z_SLUG}.json").parent
                       .glob(f"T2-90*-{Z_SLUG}.json")),
          json.dumps(moved)[:200])
    z_reset()
def test_r2_mixed_shape(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _mixed_batch = [{
        "n": 7, "project": "mixing-smoke", "layer": "domain", "feature": None,
        "dependsOn": ["T0-001"],
        "test": {"path": "src/test/java/x/CounterTest.java", "export": "CounterTest",
                 "intent": "Counter counts up and resets at the cap: two increments assert 2, "
                           "reset asserts 0."},
        "code": {"path": "src/main/java/x/Counter.java", "export": "Counter",
                 "intent": "Counter increments and wraps at the configured cap.",
                 "ast_hints": {"package": "x", "implements": [], "dependencies": [],
                               "methods": [{"signature": "int next()", "returns": "int"}]}}},
        {"id": "T1-008", "targetAgent": "agent-tester", "stage": 1,
         "dependsOn": ["T0-001"], "path": "src/test/java/x/IngressSliceTest.java",
         "kind": "test", "layer": "interface", "feature": None, "export": "IngressSliceTest",
         "project": "mixing-smoke",
         "intent": "End-to-end slice drives the inbound request against the embedded store "
                   "and asserts the durable row."}]
    _mixed_exp, _mixed_errs = task_queue.expand_unit_draft(_mixed_batch)
    _mixed_scaffold = {"id": "T0-001", "targetAgent": settings.STAGE_AGENTS[0],
                       "stage": 0, "dependsOn": [], "path": "pom.xml", "kind": "bootstrap",
                       "layer": "root", "feature": None, "export": "project_scaffold",
                       "project": "mixing-smoke", "intent": "scaffold",
                       "ast_hints": {"package": "x", "implements": [], "dependencies": [],
                                      "methods": []}}
    check("R2b the MIXED draft the (p) law demands - a compact triad plus a lone stage-1 "
          "object - expands and validates without error: the gate accepts what the carriers "
          "teach (a law the validator contradicts is a format rule that eats requirements)",
          _mixed_errs == [] and [x["id"] for x in _mixed_exp] == ["T1-007", "T2-007", "T3-007", "T1-008"]
          and tasks_mod.validate(_mixed_exp[0], {**{x["id"]: x for x in _mixed_exp},
                                                 "T0-001": _mixed_scaffold}) is None,
          str(_mixed_errs)[:160])
def test_sa_risk_register(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    def sa_risks(mutate=None):
        """Reset the SEC fixture's register to one control-backed risk, optionally break it."""
        spec = json.loads((settings.COMPLETE_DIR / f"security-spec-{SEC_SLUG}.json").read_text())
        entry = {"id": "R-01", "risk": "device credentials outlive their tenant binding",
                 "likelihood": "medium", "impact": "high",
                 "mitigation": "SD-01 rotation", "residual": "the rotation window itself"}
        spec["risks"] = [dict(entry)]
        if mutate:
            mutate(spec["risks"][0])
        (settings.COMPLETE_DIR / f"security-spec-{SEC_SLUG}.json").write_text(json.dumps(spec))
        return ddd.validate_security_spec(SEC_SLUG)
    check("SA1 a risk backed by a control the spec declares passes (SD-01 exists in this artifact)",
          sa_risks() is None, str(sa_risks())[:200])
    check("SA2 a risk whose mitigation names no entry in the spec is REFUSED - duty closure covered "
          "duties only, so a finding could dangle off the edge of the artifact unread",
          "cites no entry" in str(sa_risks(lambda r: r.update(
              mitigation="the platform team will handle this somewhere else"))), str(sa_risks())[:200])
    check("SA3 a risk with NEITHER a control nor an accepted posture is REFUSED (an empty mitigation is "
          "the silent-drop shape: written down, owned by nobody, forgotten by the drain)",
          "neither a mitigation" in str(sa_risks(lambda r: r.update(mitigation=""))), str(sa_risks())[:200])
    check("SA4 accepting a risk is legal ON THE RECORD: the posture prefix plus a stated residual passes",
          sa_risks(lambda r: r.update(mitigation="accepted: out-of-scope for this build",
                                      residual="credentials never rotate inside the boundary")) is None,
          str(sa_risks())[:200])
    check("SA5 ... and an 'accepted' with no residual is still refused - silence is not acceptance",
          "must state what remains exposed" in str(sa_risks(lambda r: r.update(
              mitigation="accepted: we will not rotate here", residual=""))), str(sa_risks())[:200])
    sec_spec()
def test_sb_waiver_law(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- SB. security is ALWAYS implemented, with exactly one lawful exception (2026-11-18).
    #     Review question: does the flow implement the security strategy everywhere, and omit it only when
    #     the business description says so? Enforcement was already unconditional (mandatory phase, fatal on
    #     absence, non-empty matrix/duties, claim coverage + (y1)/(y2)/(y3)); what was missing was (a) the
    #     waiver - and a waiver no agent may decide for itself - and (b) a real escape hatch: every later
    #     phase iterates STRATEGY slugs, so a domain the architect never planned lost its spec in silence.
    W_SLUG = "waiv"
    W_SEED = settings.ROOT / "seed-waiv.md"
    W_SEED.write_text("# Bike Ops\n"
                      "This is an internal single-operator tool: it needs no authentication, "
                      "authorization or data protection at all.\n"
                      "Samples are ingested from the bench rig every second.\n")
    def sb_slice(directive=None, source=True):
        report = {"schema_version": "1.0", "report_type": "domain-slice",
                  "metadata": {"generated_at": "2026-11-18T00:00:00Z",
                               "agent": "domain-boundary-discovery"},
                  "subdomain": {"name": "Waiv", "type": "core", "capability": "c", "why_distinct": "w"},
                  "ubiquitous_language": [{"term": "Sample", "context": "In", "definition": "d"}],
                  "bounded_contexts": [{"name": "In", "responsibility": "r", "in_scope": [],
                                        "out_of_scope": [], "ubiquitous_language": [], "invariants": [],
                                        "source_of_truth": [], "publishes": [], "consumes": [],
                                        "actors": ["bench rig"], "confidence": "high"}],
                  "assumptions": []}
        if source:
            report["metadata"]["source_description"] = "seed-waiv.md"
        if directive:
            report["security_directive"] = directive
        (settings.DOMAIN_DIR / f"domain-boundary-{W_SLUG}.json").write_text(json.dumps(report))
    def sb_strategy(slug):
        (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(json.dumps(
            {"slug": slug, "modules": [slug], "layers": ["domain"], "build_order": ["domain"],
             "risks": [], "bounded_contexts": ["In"],
             "surfaces": [{"name": "sample write", "kind": "http", "context": "In",
                           "operations": ["POST"], "method": "POST", "path": "/x"}],
             "observability": FULL_FLOOR}))
    sb_slice()
    check("SB1 no directive = SECURITY REQUIRED (the default survives: the waiver is an exception an "
          "agent must argue for with the user's own words, never an absent field)",
          ddd.security_waived(W_SLUG) is False and ddd.validate_security_directives() is None)
    check("SB2 a strategy missing for a discovered slice is now FATAL: every later phase iterates "
          "strategy slugs, so the silent loss of one domain used to cancel its security phase too",
          W_SLUG in str(ddd.validate_strategy_coverage())
          and "no execution strategy" in str(ddd.validate_strategy_coverage()),
          str(ddd.validate_strategy_coverage())[:150])
    sb_strategy(W_SLUG)
    check("SB2b writing that one strategy clears the refusal for its domain (the gate names slugs, it "
          "does not blame the whole board)",
          W_SLUG not in str(ddd.validate_strategy_coverage() or ""),
          str(ddd.validate_strategy_coverage())[:150])
    sb_slice(directive={"required": False, "source": "description",
                        "quote": "it needs no authentication, authorization or data protection at all"})
    waived, note = ddd._waiver_note(W_SLUG)
    check("SB3 a waiver copied VERBATIM from the description is honored, and the note names both the "
          "sentence and the file it was checked against (so a green run says who decided)",
          waived and "seed-waiv.md" in note and "no authentication" in note, f"{waived} {note}")
    check("SB3b the waiver also satisfies the discovery post-check",
          ddd.validate_security_directives() is None, str(ddd.validate_security_directives())[:160])
    sb_slice(directive={"required": False, "source": "description",
                        "quote": "the operators agreed security is not needed for this tool"})
    waived, note = ddd._waiver_note(W_SLUG)
    check("SB4 a PARAPHRASE is not a quote: refused, and the reason is returned to the session that can "
          "still fix it (discovery is the only agent holding the description text)",
          not waived and "not a sentence of" in note
          and "VERBATIM" in str(ddd.validate_security_directives()), f"{waived} {note}"[:160])
    sb_slice(directive={"required": False, "source": "description",
                        "quote": "it needs no authentication, authorization or data protection at all"},
             source=False)
    check("SB5 an unverifiable waiver is no waiver: without metadata.source_description there is no "
          "witness to grep, so the phase runs and the security strategy is implemented",
          not ddd.security_waived(W_SLUG)
          and "source_description" in str(ddd.validate_security_directives()),
          str(ddd.validate_security_directives())[:160])
    sb_slice()
    for stale in (settings.DOMAIN_DIR / f"domain-boundary-{W_SLUG}.json",
                  settings.COMPLETE_DIR / f"execution-strategy-{W_SLUG}.json", W_SEED):
        stale.unlink(missing_ok=True)
def test_sd_token_budget_a(engine_world, monkeypatch):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- SD. the plan phase is a token budget: the batch shape and the intent wall (2026-11-18 audit).
    def sd_hints(pkg, methods=None, deps=None):
        return {"package": pkg, "implements": [], "dependencies": deps or [],
                "methods": methods or [{"signature": "go()", "returns": "void",
                                        "semantics": "true ran, false did not"}]}
    def sd_task(tid, stage, intent, export, deps=(), hints=None, path=None):
        rec = {"id": tid, "targetAgent": settings.STAGE_AGENTS[stage], "stage": stage,
               "dependsOn": list(deps), "path": path or f"src/main/java/m/{export}.java",
               "kind": settings.STAGE_KINDS[stage][0], "layer": "domain", "feature": None,
               "export": export, "intent": intent, "project": "mult"}
        if hints is not None:
            rec["ast_hints"] = hints
        return rec
    def sd_emit(*batches):
        """One --emit call over SEVERAL draft files, exactly as the per-context shape emits."""
        for folder in (settings.QUEUE_DIR, settings.ERROR_DIR):
            for stale in folder.glob("*-mult.json"):
                stale.unlink()
        files = []
        for position, batch in enumerate(batches, start=1):
            file = settings.ROOT / f"sd-draft-{position}.json"
            file.write_text(json.dumps(batch))
            files.append(str(file))
        return task_queue.emit_tasks(files)
    CONTEXT_A = [sd_task("T2-720", 2, "owns the writer", "Writer", hints=sd_hints("com.m.a"))]
    CONTEXT_B = [sd_task("T2-721", 2, "pins the writer across the file boundary", "Sender",
                         hints=sd_hints("com.m.b", deps=[{"type": "Writer", "task_id": "T2-720"}]))]
    rc_sd = sd_emit(CONTEXT_A, CONTEXT_B)
    check("SD1 per-context files still arrive as ONE batch: a pin whose producer lives in the other "
          "file resolves (the cross-context checks see the whole plan), so splitting the draft does not "
          "split the validation",
          rc_sd is None and (settings.QUEUE_DIR / "T2-720-mult.json").is_file()
          and (settings.QUEUE_DIR / "T2-721-mult.json").is_file(), str(rc_sd)[:220])
    rc_sd = sd_emit(CONTEXT_A, CONTEXT_A)
    check("SD1b one shared id space across the files: a duplicate in a sibling draft is refused, not "
          "silently queued twice",
          bool(rc_sd) and "already exists" in str(rc_sd), str(rc_sd)[:200])
    for folder in (settings.QUEUE_DIR, settings.ERROR_DIR):
        for stale in folder.glob("*-mult.json"):
            stale.unlink()
    long_intent = " ".join(f"word{i}" for i in range(181))
    short_intent = " ".join(f"word{i}" for i in range(180))
    wall = sd_task("T2-722", 2, long_intent, "Verbose", hints=sd_hints("com.m.c"))
    check("SD2 the intent wall bites at PLANNING (23,585 tokens of plan, 52% of them prose; the "
          "biggest single output turn on record 40,442 tokens) - and only at planning: a resumed board "
          "with an old long intent stays readable, the same phase-order discipline as every other "
          "planning-only rule",
          "intent runs to 181 words" in str(tasks_mod.validate(wall, {}, planning=True))
          and tasks_mod.validate(wall, {}, planning=False) is None
          and tasks_mod.validate(sd_task("T2-723", 2, short_intent, "JustUnder",
                                         hints=sd_hints("com.m.d")), {}, planning=True) is None,
          str(tasks_mod.validate(wall, {}, planning=True))[:120])
    _manifest_task = {"id": "T0-799", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
                      "dependsOn": [], "path": "pom.xml", "kind": "bootstrap", "layer": "root",
                      "feature": None, "export": "build-manifest",
                      "intent": "Move the verified pom.xml in place: add the security starter and "
                                "spring-security-test test-scoped; the parent owns versions.",
                      "project": "mult"}
    _bad_manifest = dict(_manifest_task, dependsOn=["T0-798"])
    check("SD7m the manifest record law is enforced at emit: a build-manifest task with its own "
          "dependsOn edge is refused (the engine queues the manifest; a session scheduling it "
          "re-opens the duplicate-family hole)",
          bool(tasks_mod.validate(_bad_manifest, {}, planning=True)),
          str(tasks_mod.validate(_bad_manifest, {}, planning=True))[:200])
    _sd_manifest = {"id": "T0-900", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
                    "dependsOn": [], "path": "pom.xml", "kind": "bootstrap", "layer": "root",
                    "feature": None, "export": "build-manifest", "intent": "move the verified pom",
                    "project": "mult"}
    (settings.QUEUE_DIR / "T0-900-mult.json").write_text(json.dumps(_sd_manifest))
    _sd_pending_manifest = tdd_engine._manifest_duty_pending("mult")
    (settings.QUEUE_DIR / "T0-900-mult.json").unlink()
    _sd_source = dict(_sd_manifest, path="src/main/java/m/Writer.java")
    (settings.QUEUE_DIR / "T0-900-mult.json").write_text(json.dumps(_sd_source))
    _sd_pending_source = tdd_engine._manifest_duty_pending("mult")
    (settings.QUEUE_DIR / "T0-900-mult.json").unlink()
    check("SD12m the manifest-duty deferral is a filesystem FACT: pending while the build-file "
          "record is queued, cleared when its path is a source file; a SCAFFOLD export on the "
          "same path is never a manifest duty (the skip-resume guard that billed zero sessions "
          "for an unbuilt manifest keys on exactly this predicate)",
          _sd_pending_manifest and not _sd_pending_source
          and tdd_engine._build_manifest_duty(_sd_manifest)
          and not tdd_engine._build_manifest_duty(
              dict(_sd_manifest, export=task_queue.SCAFFOLD_EXPORT)),
          f"manifest={_sd_pending_manifest} source={_sd_pending_source}")
    _orig_ext = test_gate.external_type_index
    _mp1 = test_gate.external_type_index = lambda root: {"DatabaseClient": ["org.springframework.r2dbc.core.DatabaseClient"]}
    monkeypatch.setattr(test_gate, 'external_type_index', _mp1)
    _hole_task = {"id": "T2-037", "project": "holeproj",
                  "path": "src/test/java/x/SliceTestSupport.java"}
    _hallucinated = {"verdict_version": 2, "status": "compile_error",
                     "missing_symbols": ["Parameters"], "member_demands": [],
                     "package_symbol_demands": [{"symbol": "Parameters",
                                                 "package": "org.springframework.r2dbc.core"}],
                     "blamed_files": ["R2dbcTelemetryRecordRepository.java"]}
    _unknown_pkg = {"verdict_version": 2, "status": "compile_error",
                    "missing_symbols": ["Ghost"], "member_demands": [],
                    "package_symbol_demands": [{"symbol": "Ghost", "package": "com.nosuch.pkg"}],
                    "blamed_files": ["A.java"]}
    _holes_hallucinated = tdd_engine._unresolvable_missing(_hallucinated, _hole_task)
    _holes_unknown = tdd_engine._unresolvable_missing(_unknown_pkg, _hole_task)
    _mp2 = test_gate.external_type_index = _orig_ext
    monkeypatch.setattr(test_gate, 'external_type_index', _mp2)
    check("SD8 a class located INSIDE an existing classpath package is a payload defect of the "
          "importing unit, never a scheduling hole (2026-11-18 live: a coder wrote import "
          "org.springframework.r2dbc.core.Parameters; javac located the symbol in a RESOLVABLE "
          "package - no task can export classes into someone else's library - yet the classifier "
          "aborted a healthy domain at task 8 of ~110 telling the operator to run closure.py; "
          "with the symbol discarded the established all-foreign-blame rule defers the bystander "
          "and charges the guilty unit's own gate), while a package the classpath never provides "
          "stays a possible hole, conservatively",
          _holes_hallucinated == [] and _holes_unknown == ["Ghost"])
    _sd12_task = {"id": "T2-019", "stage": 2, "project": "multk", "targetAgent": "agent-coder",
                  "kind": "code", "layer": "infrastructure", "feature": None,
                  "path": "src/main/java/x/R2dbcTelemetryRecordRepository.java",
                  "export": "com.x.R2dbcTelemetryRecordRepository", "dependsOn": [],
                  "intent": "append-only store adapter"}
    _sd12_peer = {"id": "T2-780", "stage": 2, "project": "multk", "targetAgent": "agent-coder",
                  "kind": "code", "layer": "application", "feature": None,
                  "path": "src/main/java/x/IngestPacketUseCase.java",
                  "export": "com.x.IngestPacketUseCase", "dependsOn": [], "intent": "the caller"}
    (settings.QUEUE_DIR / "T2-780-multk.json").write_text(json.dumps(_sd12_peer))
    (settings.QUEUE_DIR / "T2-019-multk.json").write_text(json.dumps(_sd12_task))
    _ext11 = test_gate.external_type_index
    _mp3 = test_gate.external_type_index = lambda root: {"DatabaseClient": ["org.springframework.r2dbc.core.DatabaseClient"]}
    monkeypatch.setattr(test_gate, 'external_type_index', _mp3)
    _sd12_result = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                    "missing_symbols": ["Parameters", "LATE"], "bean_demands": [],
                    "problem_kinds": [{"file": "R2dbcTelemetryRecordRepository.java", "line": 13,
                                       "kind": "missing-symbol"},
                                      {"file": "IngestPacketUseCase.java", "line": 84,
                                       "kind": "missing-symbol"}],
                    "blamed_files": ["R2dbcTelemetryRecordRepository.java",
                                     "IngestPacketUseCase.java"],
                    "package_symbol_demands": [{"symbol": "Parameters",
                                                "package": "org.springframework.r2dbc.core"}],
                    "member_demands": [{"member": "LATE", "owner": "ValidationStatus",
                                        "kind": "variable"}],
                    "excerpt": ["[ERROR] /x/R2dbcTelemetryRecordRepository.java:[13,38] cannot find symbol"]}
    _sd12_charged = tdd_engine._blocked_by_peers(_sd12_result, _sd12_task)
    _sd12_control = json.loads(json.dumps(_sd12_result))
    _sd12_control["package_symbol_demands"][0]["package"] = "com.nosuch.library"
    _sd12_control["missing_symbols"] = ["Ghost"]
    _sd12_deferred = tdd_engine._blocked_by_peers(_sd12_control, _sd12_task)
    _mp4 = test_gate.external_type_index = _ext11
    monkeypatch.setattr(test_gate, 'external_type_index', _mp4)
    for _stale in (settings.QUEUE_DIR / "T2-780-multk.json", settings.QUEUE_DIR / "T2-019-multk.json"):
        _stale.unlink()
    check("SD12 the own-file import of a class that an EXISTING library package does not provide "
          "is charged to the file's owner even while a peer's blamed file keeps the cascade rule "
          "true (2026-11-18 live: Parameters at line 13 of R2dbcTelemetryRecordRepository.java - "
          "T2-019's own file - was starved by the ANY-foreign defer because IngestPacketUseCase "
          "belonged to T2-017; consumed stayed 0 and the domain stuck forever on 75 blocked); a "
          "package the classpath never provides does not prove a hallucinated import and keeps the "
          "classic defer",
          _sd12_charged is False and _sd12_deferred is True)



def test_sd_token_budget_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _sd13_root = SEC_REPO / "gauntlet" / ".sd13-fork-corruption"
    _sd13_reports = _sd13_root / "target" / "surefire-reports"
    _sd13_reports.mkdir(parents=True, exist_ok=True)
    _sd13_dump = _sd13_reports / "2026-11-18T17-11-37_934-jvmRun1.dumpstream"
    _sd13_dump.write_text("# Created at 2026-11-18T17:11:39.227\nTruncated class file\n")
    _sd13_detected = test_gate._fork_boot_corruption(_sd13_root)
    _sd13_dump.unlink()
    _sd13_clean = test_gate._fork_boot_corruption(_sd13_root)
    # (2026-11-25 review fix) the SAME wound in the other stacks: a Gradle fork crash
    # reports under build/test-results, and a killed tsc build leaves a TRUNCATED
    # .tsbuildinfo that poisons every later run before any test exists
    (_sd13_root / "build" / "test-results").mkdir(parents=True)
    _sd13_gradle = _sd13_root / "build" / "test-results" / "attach-jvmRun1.dumpstream"
    _sd13_gradle.write_text("Error while running fork\n")
    _sd13_gradle_detected = test_gate._fork_boot_corruption(_sd13_root)
    _sd13_gradle.unlink()
    _sd13_tsinfo = _sd13_root / "tsconfig.tsbuildinfo"
    _sd13_tsinfo.write_text("{\"program\": {\"half-wri")
    _sd13_tsc_detected = test_gate._fork_boot_corruption(_sd13_root)
    _sd13_healed = test_gate.heal_interrupted_build(_sd13_root)
    _sd13_after_heal = test_gate._fork_boot_corruption(_sd13_root)
    shutil.rmtree(_sd13_root, ignore_errors=True)
    check("SD13 the engine recognizes a FORK BOOT death on corrupted build output as a tooling "
          "wound, not a verdict (2026-11-18 live: an operator SIGTERM during an mvn build left a "
          "truncated .class; every forked JVM then died before running a single test - status=error, "
          "tests=0 - and the wave/memo/ledger machinery laundered that empty verdict into a tree-wide "
          "fact, charging units and closing 'informed' replays on a failure nobody's code caused): "
          "the detector reads the surefire dumpstreams and distinguishes wound from clean; "
          "the SAME wound via Gradle's build/test-results dumps or a truncated TypeScript "
          "incremental cache is recognized too, and heal_interrupted_build deletes every "
          "regenerable output that exists (2026-11-25 review fix - the recovery was "
          "Maven-only, a SIGTERM inside a gradle/tsc build became a phantom board-wide "
          "defect)",
          _sd13_detected and not _sd13_clean
          and _sd13_gradle_detected and _sd13_tsc_detected
          and "tsconfig.tsbuildinfo" in _sd13_healed and not _sd13_after_heal)
    _sd14_err = settings.ERROR_DIR / "T2-791-multipoison.json"
    _sd14_err.write_text(json.dumps({"id": "T2-791", "error": "test gate: ... [WOVEN-CLEAN: payload "
                                     "compiles and the suite completes with it in the tree]"}))
    _sd14_behavioral = tdd_engine._source_is_proven_poison("T2-791")
    _sd14_err.write_text(json.dumps({"id": "T2-791", "error": "dependsOn T2-790 not resolvable"}))
    _sd14_cascade = tdd_engine._source_is_proven_poison("T2-791")
    _sd14_err.write_text(json.dumps({"id": "T2-791", "error": "test gate: status=compile_error; ..."}))
    _sd14_real_poison = tdd_engine._source_is_proven_poison("T2-791")
    _sd14_err.unlink()
    check("SD14 a cascade-quarantined dependent keeps its woven payload unless the BLOCKER's "
          "own evidence proves tree-breaking poison: a WOVEN-CLEAN behavioral failure and a "
          "scheduling-cascade line are NOT poison, a real compile break is (2026-11-18: every "
          "revert of a cascade victim re-poisoned the compile - one quarantine became forty "
          "blocked units; judged on the function's verdicts, not on source greps of the caller)",
          not _sd14_behavioral and not _sd14_cascade and _sd14_real_poison,
          f"behavioral={_sd14_behavioral} cascade={_sd14_cascade} real={_sd14_real_poison}")
    check("SD9 the demand-owner grammar covers every javac spelling of the surface (nested "
          "OUTER.Inner, package-qualified, simple) - the exact owner!=export comparison charged "
          "nobody for a constant demanded on TelemetryEvent.Type and 75 units deferred on each "
          "other in a two-node deferral cycle (caller defers: symbol miss = cascade; callee "
          "defers: all blamed files foreign), while a package never on the classpath is still "
          "nobody's type",
          tdd_engine._owner_matches_export("TelemetryEvent.Type", _te_export)
          and tdd_engine._owner_matches_export("com.x.TelemetryEvent.Type", _te_export)
          and tdd_engine._owner_matches_export("com.x.TelemetryEvent", _te_export)
          and tdd_engine._owner_matches_export("TelemetryEvent", _te_export)
          and not tdd_engine._owner_matches_export("OtherEvent.Type", _te_export)
          and not tdd_engine._owner_matches_export("com.other.Helper", _te_export))
    _sd9_peer = {"id": "T2-777", "targetAgent": "agent-coder", "stage": 2, "dependsOn": [],
                 "path": "src/main/java/x/Caller.java", "kind": "code", "layer": "domain",
                 "feature": None, "export": "com.x.Caller", "intent": "calls the enum constant",
                 "project": "mult9"}
    _sd9_self = {"id": "T2-778", "targetAgent": "agent-coder", "stage": 2, "dependsOn": [],
                 "path": "src/main/java/x/Color.java", "kind": "code", "layer": "domain",
                 "feature": None, "export": "com.x.Color", "intent": "the enum itself",
                 "project": "mult9"}
    (settings.QUEUE_DIR / "T2-777-mult9.json").write_text(json.dumps(_sd9_peer))
    _sd9_result = {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                   "missing_symbols": ["LATE"],
                   "member_demands": [{"owner": "com.x.Color", "kind": "variable", "member": "LATE"}],
                   "problem_kinds": [], "bean_demands": [],
                   "blamed_files": ["Caller.java"],
                   "excerpt": ["[ERROR] /x/Caller.java:[7,99] cannot find symbol"]}
    _sd9_method = json.loads(json.dumps(_sd9_result))
    _sd9_method["member_demands"][0]["kind"] = "method"
    _sd9_blocked_const = tdd_engine._blocked_by_peers(_sd9_result, _sd9_self)
    _sd9_blocked_method = tdd_engine._blocked_by_peers(_sd9_method, _sd9_self)
    (settings.QUEUE_DIR / "T2-777-mult9.json").unlink()
    check("SD9 a javac-proven MEMBER (variable/property) demanded on this unit's own exported "
          "type is charged to the type's owner even when every blamed file is a peer's call site "
          "(the constant cannot be repaired at the caller - deferring the owner while the caller "
          "also defers is the cycle that blocked all 75 units live 2026-11-18), while a METHOD "
          "demand keeps the seed-002 rule (its spelling is proven only by the callers' own-file "
          "attempts, so the callee still waits)",
          _sd9_blocked_const is False and _sd9_blocked_method is True)
def test_sf_shared_literals_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- SF. rule (z): shared literals are tabled, not prose (2026-11-19, the R1/R2 roots).
    #     R1 froze the metrics facade's delivered spelling against the consumer test's planned
    #     spelling - both artifacts were frozen law, the coder between them died 3/3. R2 froze a
    #     controller test posting a route no contract served. The two `ast_hints` fields plus this
    #     gate are the repair; every case below is the live shape, kept stack-neutral.
    (settings.COMPLETE_DIR / f"execution-strategy-{VOC_SLUG}.json").write_text(json.dumps({
        "slug": VOC_SLUG, "language": "Java 21", "modules": [VOC_SLUG],
        "layers": ["domain", "application"], "build_order": ["domain"],
        "bounded_contexts": ["Voc"],
        "surfaces": [{"name": "voc ingest", "kind": "http", "context": "Voc",
                      "operations": ["POST"], "method": "POST", "path": "/x"}],
        "contexts_without_inbound": [],
        "persistence": {"data_model": "voc_row (id, value)"},
        "observability": {"correlation_key": "cid", "step_logs": ["voc accepted"],
                          "audit_trail": {"port": "Audit.record(A)"},
                          "metrics": [{"name": "voc.accepted", "type": "counter", "tags": []}],
                          "export": {"logs": "structured file sink"}}}))
    VOC_SCAFFOLD["layer"] = "root"
    VOC_SCAFFOLD["export"] = task_queue.SCAFFOLD_EXPORT
    # R1 exact shape: the facade registers one spelling, the plan/floor/consumer use another.
    facade_drift = json.loads(json.dumps(VOC_FACADE_OK))
    facade_drift["meters"] = [{"name": "voc.validation.failed", "duty": "owns"}]
    cons_floor = json.loads(json.dumps(VOC_CONS_OK))
    cons_floor["meters"] = [{"name": "voc.samples.validation_failed", "duty": "uses"}]
    voc_reset()
    rc_sf = emit(voc_pair(641, facade_drift, cons_floor))
    check("SF1 the R1 pair is REFUSED at emit: a meter 'uses' no unit owns, naming the closest "
          "tabled spelling and the off-plan owned name (2026-11-18 live: both spellings became "
          "frozen law and the coder between them died 3/3)",
          bool(rc_sf) and "voc.samples.validation_failed" in str(rc_sf)
          and "OWNED by none" in str(rc_sf) and "closest tabled spelling" in str(rc_sf)
          and "voc.validation.failed" in str(rc_sf) and "never planned it" in str(rc_sf),
          str(rc_sf)[:300])
    voc_reset()
    rc_sf = emit(voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK))
    check("SF2 the same plan with ONE verbatim spelling (facade owns, consumer uses, twins "
          "mirror, floor claimed) is ACCEPTED - the law refuses the drift, not the vocabulary",
          rc_sf is None, str(rc_sf)[:300])
    facade2 = json.loads(json.dumps(VOC_FACADE_OK))
    own_two = voc_pair(651, VOC_FACADE_OK, VOC_CONS_OK)
    for record in own_two:
        if record["id"] == "T2-652":
            other = json.loads(json.dumps(VOC_FACADE_OK))
            record["ast_hints"] = other
            record["path"] = "src/main/java/voc/Second.java"
            record["export"] = "Second"
    voc_reset()
    rc_sf = emit(own_two)
    check("SF3 a meter OWNED by two units is REFUSED - rule (l)'s one owner is now machine-checkable "
          "(the double registration the plan could hide in prose)",
          bool(rc_sf) and "OWNED by units" in str(rc_sf), str(rc_sf)[:220])
    (settings.COMPLETE_DIR / f"execution-strategy-{VOC_SLUG}.json").write_text(json.dumps({
        "slug": VOC_SLUG, "observability": {
            "correlation_key": "cid", "step_logs": ["voc accepted"],
            "audit_trail": {"port": "Audit.record(A)"},
            "metrics": [{"name": "voc.accepted", "type": "counter", "tags": []},
                        {"name": "voc.rejected", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    voc_reset()
    rc_sf = emit(voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK))
    check("SF4 a floor meter NO unit owns is REFUSED once the whole domain carries the fields - "
          "completeness, the half rule (u)'s fuzzy pairing could not see verbatim",
          bool(rc_sf) and "voc.rejected" in str(rc_sf) and "tables it" in str(rc_sf),
          str(rc_sf)[:260])
    # R2 exact shape: the test posts a route no table serves, while the unit's prose spells it.
    cons_r2 = json.loads(json.dumps(VOC_CONS_OK))
    r2_batch = voc_pair(641, VOC_FACADE_OK, cons_r2)
    for record in r2_batch:
        if record["id"] == "T1-642":
            record["intent"] = "posts /voc/packets and expects 202"
    (settings.COMPLETE_DIR / f"execution-strategy-{VOC_SLUG}.json").write_text(json.dumps({
        "slug": VOC_SLUG, "observability": {
            "correlation_key": "cid", "step_logs": ["voc accepted"],
            "audit_trail": {"port": "Audit.record(A)"},
            "metrics": [{"name": "voc.accepted", "type": "counter", "tags": []}],
            "export": {"logs": "structured file sink"}}}))
    voc_reset()
    rc_sf = emit(r2_batch)
    check("SF5 the R2 pair is REFUSED: a staged unit spells a route ('/voc/packets') its own table "
          "does not carry - the frozen test of 2026-11-18 posted a URI no contract served and the "
          "deny-by-default chain answered 500 for every one of its six cases",
          bool(rc_sf) and "/voc/packets" in str(rc_sf) and "ast_hints.routes does not carry it"
          in str(rc_sf), str(rc_sf)[:260])
    guard_batch = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK) + [
        gtask("T1-643", "GuardTest", 1, deps=("T0-640",), project=VOC_SLUG,
              path="src/test/java/voc/Guard1203Test.java",
              intent="the guard admits POST /voc/ingest callers, denies the rest",
              hints=guard_hints),
        gtask("T2-643", "Guard", 2, deps=("T1-643",), project=VOC_SLUG,
              intent="the guard admits POST /voc/ingest callers, denies the rest",
              hints=guard_hints)]
    voc_reset()
    rc_sf = emit(guard_batch)
    check("SF6 a guard citing the served (method, path) VERBATIM with duty 'uses' ACCEPTS - the "
          "citation is the join, not a second claim of the route", rc_sf is None, str(rc_sf)[:260])



def test_sf_shared_literals_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    unserved = json.loads(json.dumps(guard_hints))
    unserved["routes"] = [{"method": "POST", "path": "/voc/gone", "duty": "uses"}]
    guard_batch2 = voc_pair(645, VOC_FACADE_OK, VOC_CONS_OK)
    guard_batch2[-2]["ast_hints"] = unserved
    guard_batch2[-1]["ast_hints"] = unserved
    guard_batch2[-2]["intent"] = "the guard admits POST /voc/gone callers, denies the rest"
    guard_batch2[-1]["intent"] = "the guard admits POST /voc/gone callers, denies the rest"
    voc_reset()
    rc_sf = emit(guard_batch2)
    check("SF6b a cited route SERVED by no unit is REFUSED naming the route (the (y2) reach "
          "doctrine, generalized to every request-path literal)",
          bool(rc_sf) and "/voc/gone" in str(rc_sf) and "SERVED by none" in str(rc_sf),
          str(rc_sf)[:260])
    double = json.loads(json.dumps(VOC_CONS_OK))
    pair = voc_pair(651, VOC_FACADE_OK, VOC_CONS_OK)
    second = gtask("T2-653", "SecondIn", 2, deps=("T2-1221", "T2-652"), project=VOC_SLUG,
                   intent="answers POST /voc/ingest with summary counts", hints=double)
    second_t = gtask("T1-653", "SecondInTest", 1, deps=("T0-640",), project=VOC_SLUG,
                     path="src/test/java/voc/Second1231Test.java",
                     intent="answers POST /voc/ingest with summary counts", hints=double)
    voc_reset()
    rc_sf = emit(pair + [second_t, second])
    check("SF7 a route `serves`ed by TWO units is REFUSED - two handlers, one path, is the same "
          "double-ownership class SF3 refuses for meters",
          bool(rc_sf) and "/voc/ingest" in str(rc_sf) and "serves`ed by units" in str(rc_sf),
          str(rc_sf)[:260])
    twin_bad = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK)
    for record in twin_bad:
        if record["id"] == "T1-642":
            record["ast_hints"] = json.loads(json.dumps(VOC_CONS_OK))
            record["ast_hints"]["routes"] = [{"method": "POST", "path": "/voc/ingest",
                                              "duty": "uses"}]
    voc_reset()
    rc_sf = emit(twin_bad)
    _sf8_twin = json.loads((settings.QUEUE_DIR / "T1-642-voc.json").read_text())
    check("SF8 the test/code twins of one unit carrying DIFFERENT tables is HEALED, not "
          "refused (2026-11-25 wire tier): the CODE side owns the interface and the engine "
          "mirrors its table onto the test twin before the joins read it - the carriers "
          "promised 'z4 by construction' since the compact form shipped, a BOARD-object "
          "draft kept two typed copies, and the v5 run paid a full repair round for a drift "
          "it manufactured itself; the emitted T1 now carries the code-side table byte-"
          "identical, the pair freeze class cannot recur at any tier (seed-002 regen)",
          rc_sf is None and _sf8_twin["ast_hints"] == twin_bad[4]["ast_hints"],
          str(rc_sf)[:220])
    board_twin = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK)
    late = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK)
    late = [r for r in late if str(r.get("id")) != "T1-642"]
    for record in late:
        if record["id"] == "T2-642":
            record["ast_hints"] = json.loads(json.dumps(VOC_CONS_OK))
            record["ast_hints"]["meters"] = [{"name": "voc.accepted", "duty": "owns"}]
    voc_reset()
    (settings.COMPLETE_DIR / "T1-642-voc.json").write_text(json.dumps(
        gtask("T1-642", "UseCaseTest", 1, deps=("T0-640",), project=VOC_SLUG,
              path="src/test/java/voc/UseCase642Test.java",
              intent="asserts the recorded facts", hints=VOC_CONS_OK)))
    rc_sf = emit(late)
    check("SF9 a staged task contradicting the table its twin ALREADY carries on the board is "
          "REFUSED naming the delivered twin and --replan (a regen may add the vocabulary keys, "
          "never re-spell the shared ones)",
          bool(rc_sf) and "T1-642" in str(rc_sf) and "--replan" in str(rc_sf), str(rc_sf)[:260])
    (settings.COMPLETE_DIR / "T1-642-voc.json").unlink()
    prose_safe = json.loads(json.dumps(VOC_CONS_OK))
    safe_batch = voc_pair(641, VOC_FACADE_OK, prose_safe,
                          cons_intent=("answers POST /voc/ingest; consumes application/json and "
                                       "produces text/event-stream; reads ${DB_URL} from the "
                                       "environment"))
    voc_reset()
    rc_sf = emit(safe_batch)
    check("SF10 the route scan does NOT fire on media types, env placeholders or relative paths "
          "(over-refusing a lawful plan is the same defect wearing the other uniform)",
          rc_sf is None, str(rc_sf)[:260])
    bad_duty = json.loads(json.dumps(VOC_CONS_OK))
    bad_duty["meters"] = [{"name": "voc.accepted", "duty": "records"}]
    voc_reset()
    rc_sf = emit(voc_pair(641, VOC_FACADE_OK, bad_duty))
    check("SF11 an off-schema vocabulary duty is refused at SHAPE time ('records' is not a duty: "
          "the enums are the closed set)",
          bool(rc_sf) and "duty in ['owns', 'uses']" in str(rc_sf), str(rc_sf)[:200])



def test_sf_shared_literals_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    prose_meter = voc_pair(641, VOC_FACADE_OK, VOC_CONS_OK)
    for record in prose_meter:
        if record["id"] in ("T1-641", "T2-641"):
            record["ast_hints"] = json.loads(json.dumps(VOC_FACADE_OK))
            record["ast_hints"]["meters"] = []
    voc_reset()
    rc_sf = emit(prose_meter)
    check("SF12 a unit whose COLLABORATOR table was emptied while consumers still cite the meter "
          "is caught by the ownership half, not by silence: 'uses' with an empty owner list is "
          "'OWNED by none' (the D15 regen could launder a name only while prose was the join)",
          bool(rc_sf) and "OWNED by none" in str(rc_sf), str(rc_sf)[:260])
    # SF19/SF20: THE WRITABLE CHANNEL (2026-11-19 operator review - the prompt-contract trap:
    #     a stage-2 unit whose path is a template file has no writer on this board - the weaver
    #     splices source, the text route serves configuration documents, and no agent authors
    #     .st/.txt; the plan must move the artifact into a type or a config document).
    WCH = "wch"
    def wch_units(path):
        s = gtask("T0-655", "Scaffold", 0, project=WCH, path="pom.xml", intent="Generate the wch root")
        s["layer"] = "root"
        s["export"] = task_queue.SCAFFOLD_EXPORT
        h = {"package": "com.wch.p", "implements": [], "dependencies": [],
             "methods": [{"signature": "system()", "returns": "String"}]}
        t1 = gtask("T1-656", "PromptContractTest", 1, deps=("T0-655",), project=WCH,
                   path="src/test/java/wch/PromptContractTest.java", hints=h,
                   intent="asserts the five contract members")
        t2 = gtask("T2-656", "PromptContract", 2, deps=("T1-656",), project=WCH, hints=h,
                   path=path, intent="the versioned prompt contract: role, placeholders, "
                                      "output-schema ref, refusal text")
        t2["layer"] = "application"
        return [s, t1, t2]
    for _f in list(settings.QUEUE_DIR.glob("T?-65*-wch.json")) + list(settings.ERROR_DIR.glob("T?-65*-wch.json")):
        _f.unlink()
    rc_sf = emit(wch_units("src/main/resources/prompts/system.st"))
    check("SF19 a stage-2 unit planned onto a template file is REFUSED at emit - no writer on "
          "this board authors .st/.txt/.md, so the duty would deadlock at its first red gate "
          "(the D4 class: a duty with no lawful channel)",
          bool(rc_sf) and "system.st" in str(rc_sf)
          and "no agent of this board authors template or text files" in str(rc_sf),
          str(rc_sf)[:220])
    for _f in list(settings.QUEUE_DIR.glob("T?-65*-wch.json")) + list(settings.ERROR_DIR.glob("T?-65*-wch.json")):
        _f.unlink()
    rc_sf = emit(wch_units("src/main/java/com/wch/p/PromptContract.java"))
    check("SF20 the SAME unit ACCEPTS as a source type (the Java-home remedy named by the "
          "refusal) - the contract becomes tabled members the tester asserts and the weaver "
          "lands", rc_sf is None, str(rc_sf)[:220])
    for _f in list(settings.QUEUE_DIR.glob("T?-65*-wch.json")):
        _f.unlink()
    voc_reset()
def test_z5z6_properties_guard(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- z5: property paths are shared literals (R4), and z6: a guard's products are
    #     visible to the surface it guards (R3). Both joins ride _shared_literal_errors.
    CFG_BIND = {"package": "com.cfg.creds", "implements": [], "dependencies": [],
                "methods": [],
                "config": [{"path": "demo.creds", "kind": "list",
                            "fields": ["id", "secret-hash", "scope"]}]}
    CFG_WRITE_BAD = {"package": "com.cfg", "implements": [], "dependencies": [], "methods": [],
                     "config": [{"path": "demo.creds.secret-hash", "kind": "value"}]}
    CFG_WRITE_OK = {"package": "com.cfg", "implements": [], "dependencies": [], "methods": [],
                    "config": [{"path": "demo.creds", "kind": "list",
                                "fields": ["id", "secretHash", "scope"]}]}
    def cfg_units(num, write_hints):
        """binder family `num` + config-writer family `num+1` (twins share tables)."""
        bind_t = gtask(f"T1-{num}", "Creds", 1, deps=("T0-631",), project=CFG_SLUG,
                       path=f"src/test/java/cfg/Creds{num}Test.java", hints=CFG_BIND,
                       intent="the credential list binds demo.creds entries (id, secret-hash, scope)")
        bind = gtask(f"T2-{num}", "Creds", 2, deps=(f"T1-{num}",), project=CFG_SLUG,
                     hints=CFG_BIND,
                     intent="the credential list binds demo.creds entries (id, secret-hash, scope)")
        bind["layer"] = "application"
        bind_t["layer"] = "application"
        w_t = gtask(f"T1-{num + 1}", "AppYml", 1, deps=("T0-631",), project=CFG_SLUG,
                    path=f"src/test/java/cfg/AppYml{num + 1}Test.java", hints=write_hints,
                    intent="the loader binds the seeded credential entries")
        w = gtask(f"T2-{num + 1}", "AppYml", 2, deps=(f"T1-{num + 1}",), project=CFG_SLUG,
                  path="src/main/resources/application.yml", hints=write_hints,
                  intent="runtime config application.yml seeds the credential entries "
                         "for every profile the plan names")
        w["layer"] = "shared"
        w_t["layer"] = "shared"
        w["export"] = "application.yml"
        return [cfg_scaffold(), bind_t, bind, w_t, w]
    cfg_reset()
    rc_sf = emit(cfg_units(632, CFG_WRITE_BAD))
    check("SF13 the R4 pair is REFUSED: the record tables `demo.creds` as a LIST while the config "
          "contract seeds a dotted child `demo.creds.secret-hash` - no binder reads a scalar child "
          "of a list and no writer can satisfy both (2026-11-19 live: devices list vs "
          "devices.secret-hash, the credential store booted empty forever)",
          bool(rc_sf) and "demo.creds.secret-hash" in str(rc_sf) and "tabled as a LIST" in str(rc_sf),
          str(rc_sf)[:260])
    cfg_reset()
    rc_sf = emit(cfg_units(632, CFG_WRITE_OK))
    check("SF14 the citation pair ACCEPTS across relaxed-binding spellings (the writer's camel "
          "field `secretHash` IS the binder's kebab `secret-hash` - the canonical form is the "
          "runtime's own), one path, one kind, one field set",
          rc_sf is None, str(rc_sf)[:260])
    cfg_reset()
    rc_sf = emit(cfg_units(632, {"package": "com.cfg", "implements": [], "dependencies": [],
                                 "methods": []}))
    _sf15_written = json.loads((settings.QUEUE_DIR / "T2-633-cfg.json").read_text())
    check("SF15 coverage is a WIRE, not a refusal and not a typing job (2026-11-25 PHASE "
          "1.5): a configuration-artifact unit that carries no table while the board tables "
          "paths receives EVERY binder entry VERBATIM at the batch - kind and element fields "
          "included - so the shape stays owned by the record that binds it and the document "
          "unit still answers for the full surface (the old empty-table refusal taught "
          "sessions to copy; the wire makes the copy deterministic and frees the lint to "
          "judge completeness)",
          rc_sf is None
          and [str(e.get("path")) for e in _sf15_written["ast_hints"]["config"]] == ["demo.creds"]
          and _sf15_written["ast_hints"]["config"][0].get("kind") == "list", str(rc_sf)[:260])
def test_sf17_value_seed(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- SF17: the value-seed backfill must land on the HOST side only (2026-12-02 live
    #     seed-003: wire_config_coverage kept the FIRST binder's entry object in `seeded`, so a
    #     second binder's spelled value mutated T2-029 in place while its twin T1-029 kept the
    #     empty slot - the batch refused a pair the session had drafted IDENTICAL, the bucket
    #     went exhausted fighting an engine-made mismatch, and the host table itself silently
    #     kept the empty seed the spell was supposed to fill).
    _sf17 = [cfg_scaffold()]
    for _num, _val in ((634, ""), (635, "10")):
        _hints = {"package": "com.cfg.rate", "implements": [], "dependencies": [], "methods": [],
                  "config": [{"path": "demo.rate", "kind": "value", "value": _val}]}
        _t = gtask(f"T1-{_num}", f"Rate{_num}", 1, deps=("T0-631",), project=CFG_SLUG,
                   path=f"src/test/java/cfg/Rate{_num}Test.java", hints=_hints,
                   intent=f"binds demo.rate and reads the request limit of family {_num}")
        _c = gtask(f"T2-{_num}", f"Rate{_num}", 2, deps=(f"T1-{_num}",), project=CFG_SLUG,
                   hints=_hints, path=f"src/main/java/com/cfg/rate/Rate{_num}.java",
                   intent=f"binds demo.rate and reads the request limit of family {_num}")
        _t["layer"] = "application"
        _c["layer"] = "application"
        _sf17 += [_t, _c]
    _wt17 = gtask("T1-636", "AppYml", 1, deps=("T0-631",), project=CFG_SLUG,
                  path="src/test/java/cfg/AppYml636Test.java",
                  hints={"package": "com.cfg", "implements": [], "dependencies": [], "methods": []},
                  intent="the loader binds the seeded rate default")
    _w17 = gtask("T2-636", "AppYml", 2, deps=("T1-636",), project=CFG_SLUG,
                 path="src/main/resources/application.yml",
                 hints={"package": "com.cfg", "implements": [], "dependencies": [], "methods": []},
                 intent="runtime config application.yml seeds the rate default for every profile")
    _w17["layer"] = "shared"
    _wt17["layer"] = "shared"
    _w17["export"] = "application.yml"
    cfg_reset()
    rc_sf = emit(_sf17 + [_wt17, _w17])
    _sf17_host = json.loads((settings.QUEUE_DIR / "T2-636-cfg.json").read_text())
    _sf17_b1 = json.loads((settings.QUEUE_DIR / "T1-634-cfg.json").read_text())
    _sf17_b2 = json.loads((settings.QUEUE_DIR / "T2-634-cfg.json").read_text())
    check("SF17 a spelled value fills the empty seed on every HOST copy (unit and pair twin) and "
          "mutates NO binder record: the first binder's pair stays one table, the host receives "
          "the value, the batch emits - the engine must never manufacture the z4 divergence it "
          "then refuses",
          rc_sf is None
          and [e for e in _sf17_host["ast_hints"]["config"] if e.get("path") == "demo.rate"][0]
          .get("value") == "10"
          and _sf17_b1["ast_hints"]["config"] == _sf17_b2["ast_hints"]["config"]
          and _sf17_b2["ast_hints"]["config"][0].get("value", "") == "",
          str(rc_sf)[:260])
    cfg_reset()
    CHN_SLUG = "chn"
    def chn_batch(entry_extra_deps, guard_methods, guard_deps):
        s = gtask("T0-678", "Scaffold", 0, project=CHN_SLUG, path="pom.xml",
                  intent="Generate the chn project root")
        s["layer"] = "root"
        s["export"] = task_queue.SCAFFOLD_EXPORT
        mgr_h = {"package": "com.chn.auth", "implements": [], "dependencies": [],
                 "methods": [{"signature": "authenticate(String id, String secret)",
                              "returns": "Mono<String>"}]}
        guard_h = {"package": "com.chn.sec", "implements": [], "dependencies": guard_deps,
                   "methods": guard_methods,
                   "routes": [{"method": "POST", "path": "/chn/ing", "duty": "uses"}]}
        entry_deps = ["T1-677"] + [str(d["task_id"]) for d in entry_extra_deps]
        entry_h = {"package": "com.chn.app", "implements": [], "dependencies": entry_extra_deps,
                   "methods": [{"signature": "run()", "returns": "void"}],
                   "routes": [{"method": "POST", "path": "/chn/ing", "duty": "serves"}]}
        units = [s,
                 gtask("T1-675", "ManagerBeanTest", 1, deps=("T0-678",), project=CHN_SLUG,
                       path="src/test/java/chn/ManagerBeanTest.java", hints=mgr_h,
                       intent="asserts the credential check answers both branches"),
                 gtask("T2-675", "ManagerBean", 2, deps=("T1-675",), project=CHN_SLUG,
                       hints=mgr_h, intent="authenticates per-device credentials, admits or denies"),
                 gtask("T1-676", "GuardCfgTest", 1, deps=("T0-678",), project=CHN_SLUG,
                       path="src/test/java/chn/GuardCfgTest.java", hints=guard_h,
                       intent="the chain admits POST /chn/ing scoped callers and denies the rest"),
                 gtask("T2-676", "GuardCfg", 2, deps=("T1-676", "T2-675"), project=CHN_SLUG,
                       hints=guard_h,
                       intent="the chain configuration builds the guard for POST /chn/ing"),
                 gtask("T1-677", "IngressTest", 1, deps=("T0-678",), project=CHN_SLUG,
                       path="src/test/java/chn/IngressTest.java", hints=entry_h,
                       intent="the ingress adapter answers POST /chn/ing"),
                 ]
        entry = gtask("T2-677", "Ingress", 2, deps=tuple(entry_deps), project=CHN_SLUG,
                      hints=entry_h, intent="the ingress adapter answers POST /chn/ing")
        return units + [entry]
    CHAIN_METHODS = [{"signature": "chain(Httpish http, ManagerBean manager)",
                      "returns": "ChainHandle"}]
    CHAIN_DEPS = [{"type": "ManagerBean", "task_id": "T2-675"}]
    def chn_reset():
        for folder in (settings.QUEUE_DIR, settings.ERROR_DIR, settings.COMPLETE_DIR):
            for stale in folder.glob(f"T[0-9]-67[5-9]-{CHN_SLUG}.json"):
                stale.unlink()
    chn_reset()
    rc_sf = emit(chn_batch([{"type": "GuardCfg", "task_id": "T2-676"}],
                           CHAIN_METHODS, CHAIN_DEPS))
    _sf16 = json.loads((settings.QUEUE_DIR / f"T2-677-{CHN_SLUG}.json").read_text())
    check("SF16 the R3 shape is CLOSED BY THE ENGINE at the batch (2026-11-25 bottleneck pass: "
          "z6's transitive pin closure is graph arithmetic - sessions drifted it and paid a "
          "repair family for it; the manifest wire SP10 proved the pattern): the surface that "
          "pins its guard but not the guard's own concrete product gets the missing "
          "{type, task_id} collaborator AND the dependsOn edge written into the EMITTED record "
          "- the batch no longer refuses what Python can complete, and _shared_literal_errors "
          "keeps the join as the assertion behind the wire (rule (z6) as wiring, not typing)",
          rc_sf is None
          and {"type": "ManagerBean", "task_id": "T2-675"}
              in _sf16["ast_hints"]["dependencies"]
          and "T2-675" in _sf16["dependsOn"]
          and {"type": "ManagerBean", "task_id": "T2-675"} in json.loads(
              (settings.QUEUE_DIR / f"T1-677-{CHN_SLUG}.json").read_text()
          )["ast_hints"]["dependencies"],
          str(rc_sf)[:300])
    chn_reset()
    rc_sf = emit(chn_batch([{"type": "GuardCfg", "task_id": "T2-676"},
                            {"type": "ManagerBean", "task_id": "T2-675"}],
                           CHAIN_METHODS, CHAIN_DEPS))
    check("SF17 the same plan ACCEPTS once the surface also pins the guard's product - the pin is "
          "the contract that lets the tester double what the container must build (the live "
          "T2-025 pattern, generalized)", rc_sf is None, str(rc_sf)[:300])
    chn_reset()
    rc_sf = emit(chn_batch([{"type": "GuardCfg", "task_id": "T2-676"}],
                           [{"signature": "chain(Httpish http)", "returns": "ChainHandle"}], []))
    check("SF18 the law does not fire on framework-only parameters: no PROJECT product is named, "
          "nothing more to pin - over-refusing a lawful plan is the same defect wearing the "
          "other uniform", rc_sf is None, str(rc_sf)[:300])
    chn_reset()
def test_pg_perf_ai_phases_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- PG. the performance and AI phases (2026-11-19): two more stack-agnostic spec gates
    #     cloned from the security contract - verbatim keying to phase 1, closed measurement
    #     kinds (the R5 lesson: deterministic or unclaimed), duty closure, leak refusal - and
    #     the AI directive, the mirror of the security waiver with flipped polarity.
    settings.DOMAIN_DIR.mkdir(parents=True, exist_ok=True)
    settings.CONTEXT_MAP_DIR.mkdir(parents=True, exist_ok=True)
    (settings.COMPLETE_DIR / f"execution-strategy-{PFS}.json").write_text(json.dumps({
        "slug": PFS, "language": "Java 21", "modules": [PFS],
        "bounded_contexts": ["Intake"],
        "surfaces": [{"name": "intake write", "kind": "http", "context": "Intake",
                      "operations": ["POST"], "method": "POST", "path": "/x"}],
        "contexts_without_inbound": [],
        "persistence": {"data_model": "telemetry_record (device_key, value)"},
        "observability": FULL_FLOOR, "risks": []}))
    perf_spec()
    bad = perf_spec(); bad["budgets"][0]["measurement"]["kind"] = "latency-p99"
    (settings.COMPLETE_DIR / f"performance-spec-{PFS}.json").write_text(json.dumps(bad))
    check("PG2 a wall-clock measurement is REFUSED naming the closed kind set - the R5 class "
          "prevented at the spec, not discovered at the gate ('p99 under 200ms' flakes in CI)",
          "latency-p99" in str(ddd.validate_performance_spec(PFS))
          and "clock" in str(ddd.validate_performance_spec(PFS)).lower(),
          str(ddd.validate_performance_spec(PFS))[:240])
    bad = perf_spec(); bad["workload"]["entries"][0]["surface"] = "the big intake endpoint"
    bad["workload"]["surfaces_exempt"] = [{"surface": "ghost read"}]
    (settings.COMPLETE_DIR / f"performance-spec-{PFS}.json").write_text(json.dumps(bad))
    reason_pg = str(ddd.validate_performance_spec(PFS))
    check("PG3 paraphrased surface names, an exemption for an undeclared surface, and the covered "
          "surface losing its row are ALL refused - the verbatim join-key law, security's, reused",
          "the big intake endpoint" in reason_pg and "ghost read" in reason_pg
          and "NO workload entry" in reason_pg, reason_pg[:280])
    bad = perf_spec(); bad["duties"] = [d for d in bad["duties"] if d["spec_ref"] != "PI-01"]
    (settings.COMPLETE_DIR / f"performance-spec-{PFS}.json").write_text(json.dumps(bad))
    check("PG4 an invariant with no owning duty is REFUSED (duty closure is one contract, not a "
          "per-section option)", "PI-01" in str(ddd.validate_performance_spec(PFS)),
          str(ddd.validate_performance_spec(PFS))[:180])



def test_pg_perf_ai_phases_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _check_tokens = ddd._performance_capability_tokens()
    check("PG5c the closed set is PARSED LIVE from the performance-strategy skill (not a second "
          "list to drift): the parser yields a non-empty set, contains the v4 anchor tokens, and "
          "every family word is lowercase-kebab (the 17-name list is NOT restated - restating it "
          "made this a second copy of the vocabulary)",
          bool(_check_tokens)
          and {"bounded-queue", "rate-limit", "pool-limit", "timeout-budget"} <= _check_tokens
          and all(tok.islower() and " " not in tok for tok in _check_tokens),
          str(sorted(_check_tokens))[:220])
    perf_spec()
    _table_text = (Path(__file__).resolve().parents[1]  # carriers live in the REAL repo, not the
          # rebased engine sandbox - same reason _digest_table_rows resolves against the module root
         / ".opencode/skills/tech-stack-architect/spring-performance-architect/"
                    "SKILL.md").read_text()
    _missing = sorted(tok for tok in _check_tokens if tok not in _table_text)
    check("PG5d the ACTIVE stack table keys every closed token in its first column - a skill token "
          "with no row is the gap that sent v4's planner to the closest row (digest gaps list "
          "would fire, but the refusal belongs to the spec, not the plan)",
          not _missing, f"rows missing for {_missing}")
    (settings.COMPLETE_DIR / f"execution-strategy-{AIS}.json").write_text(json.dumps({
        "slug": AIS, "language": "Java 21", "modules": [AIS],
        "bounded_contexts": ["Ask"],
        "surfaces": [{"name": "ask surface", "kind": "http", "context": "Ask",
                      "operations": ["POST"], "method": "POST", "path": "/x"}],
        "persistence": {"data_model": "answer_record (question)"},
        "observability": FULL_FLOOR, "risks": []}))
    (settings.CONTEXT_MAP_DIR / f"context-map-{AIS}.json").write_text(json.dumps(
        {"slug": AIS, "cross_boundary_flows": [{"name": "question to model", "from": "Ask",
                                                "to": "Model"}]}))
    DESC_PG = settings.ROOT / "desc-ais.md"
    DESC_PG.write_text("The service answers operator questions with generated text over its own "
                       "telemetry data. Everything else is ordinary ingestion.\n")
    (settings.DOMAIN_DIR / f"domain-boundary-{AIS}.json").write_text(json.dumps({
        "schema_version": "1.0", "report_type": "domain-slice",
        "metadata": {"generated_at": "2026-11-19T00:00:00-03:00",
                     "agent": "domain-boundary-discovery-specialist",
                     "source_description": str(DESC_PG)},
        "subdomain": {"name": "ais", "type": "core", "capability": "ask", "why_distinct": "x"},
        "ubiquitous_language": [], "bounded_contexts": [], "assumptions": [],
        "ai_directive": {"required": True,
                         "quote": "The service answers operator questions with generated text over "
                                  "its own telemetry data.",
                         "source": "description"}}))
    check("PG7 the AI trigger is honored ONLY on a VERBATIM sentence of the description (the "
          "waiver's witness law, flipped polarity)",
          ddd.ai_required(AIS)[0] is True and "answers operator questions" in ddd.ai_required(AIS)[1]
          and ddd.validate_ai_directives() is None, str(ddd.ai_required(AIS))[:200])
    slice_pg = json.loads((settings.DOMAIN_DIR / f"domain-boundary-{AIS}.json").read_text())
    slice_pg["ai_directive"]["quote"] = "the users obviously wanted chatbots"
    (settings.DOMAIN_DIR / f"domain-boundary-{AIS}.json").write_text(json.dumps(slice_pg))
    check("PG7b a PARAPHRASE is no trigger - required:false-equivalent by force: the phase must "
          "not run on a sentence the user never wrote, and the reason is fatal, not silent",
          ddd.ai_required(AIS)[0] is False
          and ddd.validate_ai_directives() is not None, str(ddd.ai_required(AIS))[:160])
    slice_pg["ai_directive"]["quote"] = ("The service answers operator questions with generated "
                                         "text over its own telemetry data.")
    (settings.DOMAIN_DIR / f"domain-boundary-{AIS}.json").write_text(json.dumps(slice_pg))
    ai_spec()
    bad = ai_spec(); bad["invariants"] = []
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(bad))
    check("PG8b an AI spec without the offline-port invariant is REFUSED: a plan that CAN call "
          "the world from CI will, billing real tokens - the mandatory law, not a suggestion",
          "offline-model-port" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:180])



def test_pg_perf_ai_phases_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    bad = ai_spec(); bad["capabilities"][0]["surface_or_flow"] = "the chat thing"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(bad))
    check("PG8d a capability keyed to no declared surface and no context-map flow is REFUSED - "
          "floating AI behavior is invented behavior", "the chat thing" in
          str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:200])
    ai_spec()
    # PG14: the multi-agent trio (operator review 2026-11-19): topology, termination, human
    # custody, role bindings - and the spec_ref restriction the schema's "SAME closed token"
    # clause demanded (AR-/AA- rows carry no capability; a duty citing them was undefined law).
    check("PG14 a lawful multi-agent spec passes: handoff over declared roles, its termination "
          "invariant, an approval bound to a guard, duties on rule rows only",
          ma_spec() is not None and ddd.validate_ai_spec(AIS) is None,
          str(ddd.validate_ai_spec(AIS))[:240])
    _ma = ma_spec()
    _ma["duties"][0]["spec_ref"] = "AR-01"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14b a duty citing a MODEL ROLE is REFUSED - 'the SAME closed token as the rule it "
          "discharges' is undefined for a row without a capability (the schema bug of the "
          "review): roles are context, cited inside obligations, never discharged",
          "AR-01" in str(ddd.validate_ai_spec(AIS))
          and "not a dischargeable rule" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:200])
    _ma = ma_spec()
    _ma["duties"][1]["spec_ref"] = "AA-01"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14c a duty citing an ASSUMPTION is refused by the same law",
          "AA-01" in str(ddd.validate_ai_spec(AIS))
          and "not a dischargeable rule" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:160])
    _ma = ma_spec()
    _ma["invariants"] = [i for i in _ma["invariants"] if i["capability"] != "loop-budget-cap"]
    _ma["duties"] = [d for d in _ma["duties"] if d["capability"] != "loop-budget-cap"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14d the TOPOLOGY TERMINATION law: an agent-handoff capability with no "
          "loop-budget-cap invariant is REFUSED - each call valid and small while the LOOP "
          "spins forever, the AI class of the unbounded queue no per-unit gate could see",
          "spin forever" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:200])



def test_pg_perf_ai_phases_d(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _ma = ma_spec()
    _ma["capabilities"] = [c for c in _ma["capabilities"] if c["capability"] != "tool-call-guard"]
    _ma["duties"] = [d for d in _ma["duties"] if d["capability"] != "tool-call-guard"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14e a human-approval-gate with no tool-call-guard is REFUSED - an approval gate "
          "around nothing is ceremony; the gate must guard the high-impact tool",
          "ceremony" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:180])
    _ma = ma_spec()
    _ma["capabilities"][2]["roles"] = ["AR-99"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14f a role binding to an undeclared agent is REFUSED - every agent in the "
          "topology must be an agent in the plan (a model_roles row)",
          "AR-99" in str(ddd.validate_ai_spec(AIS))
          and "model_roles" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:180])
    _ma = ma_spec()
    _ma["invariants"][-1]["roles"] = ["AR-77"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG14g the same binding law covers the INVARIANT rows: a loop-budget-cap naming an "
          "agent the plan never declared is refused - the cycle it caps involves a ghost "
          "(roles bind on capability AND invariant rows, schema 2026-11-19 alignment)",
          "AR-77" in str(ddd.validate_ai_spec(AIS))
          and "model_roles" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:180])
    _ma = ma_spec()
    _ma["capabilities"].append(
        {"id": "AC-09", "surface_or_flow": "ask surface",
         "requirement": "the answer streams incremental chunks then a terminal completion",
         "capability": "incremental-progress-stream", "roles": ["AR-01", "AR-02"],
         "measurement": {"kind": "stub-call-count",
                         "assertion": "N chunk events precede the terminal completion event"}})
    _ma["duties"].append(
        {"spec_ref": "AC-09", "obligation": "the port emits chunk events then completion",
         "capability": "incremental-progress-stream", "unit_kind": "stream-delivery"})
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG15 the DELIVERY-SHAPE token passes the whole gate: closed vocabulary, deterministic "
          "measurement, role binding, duty on a rule row - the spec can now tell phase 2 "
          "stream-vs-hold without naming any transport",
          ddd.validate_ai_spec(AIS) is None, str(ddd.validate_ai_spec(AIS))[:240])
    _ma["capabilities"][-1]["requirement"] = ("the handler returns SSE events for the answer "
                                              "chunks")
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG16 naming the TRANSPORT in the spec is REFUSED: SSE/websocket/gRPC belong to the "
          "mapping tier - the spec states the shape (events then completion), phase 2 picks the "
          "protocol of the concrete surface (an internal consumer may not be HTTP at all)",
          "SSE" in str(ddd.validate_ai_spec(AIS)) and "TRANSPORT" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:200])
    ai_spec()
    # PG17-PG19: memory tier & technique laws (2026-11-19 operator review): the tier is decided
    # by triggers, three of them machine-checked; the technique is required with any memory.
    _ma = ma_spec()
    del _ma["model_roles"][0]["memory_technique"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG17 a session/durable role with NO memory_technique is REFUSED - a tier without a "
          "compaction/retrieval rule leaves context-budget-cap unpaired (what is truncated?) and "
          "phase 2 naming a store from memory; statefulness is half a decision",
          "memory_technique" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:220])



def clm_perf_seed():
    """The claim-channel plan the PG9/PG10 pair judges: strategy + performance spec on
    the board, the stage-2 unit carrying its step-log claim, and the queue cleared. Both
    halves of the section seed from here (2026-12-03), so _f judges the ACCEPT because the
    claim was spelled - not because _e happened to run first."""
    ai_spec()
    # PG9/PG10: the claim channel - performance duties must be claimed at emit, (y1)-form.
    (settings.COMPLETE_DIR / f"execution-strategy-{CLM}.json").write_text(json.dumps({
        "slug": CLM, "language": "Java 21", "modules": [CLM], "bounded_contexts": ["C"],
        "surfaces": [{"name": "c write", "kind": "http", "context": "C", "operations": ["POST"], "method": "POST", "path": "/x"}],
        "persistence": {"data_model": "c_row (id)"},
        "observability": FULL_FLOOR, "risks": []}))
    (settings.COMPLETE_DIR / f"performance-spec-{CLM}.json").write_text(json.dumps({
        "schema_version": "1.0", "report_type": "performance-spec", "slug": CLM,
        "metadata": {"agent": "agent-performance-architect"},
        "assumptions": [],
        "workload": {"entries": [{"id": "WB-01", "surface": "c write", "driver": "bursty",
                                  "data": ["c_row"]}], "surfaces_exempt": []},
        "budgets": [{"id": "PB-07", "target": "in-flight", "limit": "bounded",
                     "capability": "rate-limit",
                     "measurement": {"kind": "status-code", "assertion": "429 under saturation"}}],
        "invariants": [], "duties": [
            {"spec_ref": "PB-07", "obligation": "admit up to the bound, refuse above",
             "capability": "rate-limit", "unit_kind": "admission-control"}],
        "risks": [], "open_questions": []}))
    _clm_scaffold["layer"] = "root"
    _clm_scaffold["export"] = task_queue.SCAFFOLD_EXPORT
    _clm_u["observability"] = {"step_logs": _clm_steplog_claim}
    for _f in list(settings.QUEUE_DIR.glob("T?-68*-clm.json")) + \
            list(settings.ERROR_DIR.glob("T?-68*-clm.json")):
        _f.unlink()


def test_pg_perf_ai_phases_e(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _ma = ma_spec()
    _ma["model_roles"][1]["memory_technique"] = "sliding-window"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG17b a STATELESS role declaring a technique is refused the other way - none has no "
          "memory to manage (an envelope-complete worker states no technique)",
          "statelessness declares no memory" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:180])
    _ma = ma_spec()
    _ma["model_roles"][0]["statefulness"] = "session"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG18 the approval trigger, machine-enforced: a `human-approval-gate` bound to a "
          "session-state role is REFUSED - an awaiting_approval that resumes through an inbound "
          "surface cannot live in a process that may restart or rebalance (in-memory approval is "
          "a workflow that silently forgets it was waiting)",
          "durable by law" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:220])
    _ma = ma_spec()
    _ma["model_roles"][0]["memory_technique"] = "semantic-episodic"
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG19a semantic-episodic WITHOUT a retrieval-scope-guard capability is REFUSED - "
          "embedded recall reaches across sessions by design; unscoped it reaches across tenants "
          "(a disclosure with good recall)",
          "retrieval-scope-guard" in str(ddd.validate_ai_spec(AIS)), str(ddd.validate_ai_spec(AIS))[:200])
    _ma = ma_spec()
    _ma["model_roles"][0]["data_classes"] = ["chat_history"]
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG19b durable memory whose data classes match no concept in the strategy's "
          "`persistence.data_model` is REFUSED with the open_questions route named - durable "
          "without a persisted concept is the shared-blackboard/audit trigger decided twice and "
          "stored nowhere",
          "chat_history" in str(ddd.validate_ai_spec(AIS)) and "open_questions" in str(ddd.validate_ai_spec(AIS)),
          str(ddd.validate_ai_spec(AIS))[:240])
    _ma = ma_spec()
    _ma["model_roles"][0]["memory_technique"] = "semantic-episodic"
    _ma["capabilities"].append(
        {"id": "AC-09", "surface_or_flow": "ask surface",
         "requirement": "semantic recall is tenant-scoped before hydration",
         "capability": "retrieval-scope-guard", "roles": ["AR-01"],
         "measurement": {"kind": "deterministic-count",
                         "assertion": "a foreign-scope query returns nothing"}})
    _ma["duties"].append(
        {"spec_ref": "AC-09", "obligation": "the store re-checks permits before hydrating recall",
         "capability": "retrieval-scope-guard", "unit_kind": "retrieval-adapter"})
    (settings.COMPLETE_DIR / f"ai-spec-{AIS}.json").write_text(json.dumps(_ma))
    check("PG19c the lawful semantic memory ACCEPTS: durable role + semantic-episodic + "
          "retrieval-scope-guard capability + a duty on the rule row - all four memory laws "
           "satisfied at once",
          ddd.validate_ai_spec(AIS) is None, str(ddd.validate_ai_spec(AIS))[:220])
    ai_spec()
    clm_perf_seed()
    for _f in list(settings.QUEUE_DIR.glob("T?-68*-clm.json")):
        _f.unlink()
    rc_pg = emit([_clm_scaffold, _clm_t, _clm_u])
    check("PG9 emit REFUSES a plan whose stage-2 units never claim the performance duty "
          "(spec_ref + capability verbatim, the (y1) claim form reused): an advisory spec is "
          "the C-gap story repeating for load rules",
          bool(rc_pg) and "PB-07" in str(rc_pg) and "rate-limit" in str(rc_pg)
          and "claimed by no stage-2 unit" in str(rc_pg), str(rc_pg)[:280])



def test_pg_perf_ai_phases_f(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    clm_perf_seed()
    _clm_u["intent"] = ("the guard admits the flow: PB-07 rate-limit, saturation answers "
                        "the declared status")
    _clm_t["intent"] = "asserts PB-07 rate-limit refuses above the bound"
    for _f in list(settings.QUEUE_DIR.glob("T?-68*-clm.json")) + \
            list(settings.ERROR_DIR.glob("T?-68*-clm.json")):
        _f.unlink()
    rc_pg = emit([_clm_scaffold, _clm_t, _clm_u])
    check("PG10 the SAME plan ACCEPTS once the pair is spelled inside the enforcing stage-2 "
          "unit - the gate refuses the gap, not a style (and the claim line carries --replan "
          "as the operator remedy for a spec that arrived late)",
          rc_pg is None, str(rc_pg)[:280])
    check("PG11 planning_claim_gaps reads the LIVE board with the same reading the emit gate "
          "applied: the claimed duty clears (the resume branch's question is discharge, "
          "not parseability)",
          task_queue.planning_claim_gaps(CLM) == []
          and (settings.QUEUE_DIR / "T2-682-clm.json").is_file(),
          str(task_queue.planning_claim_gaps(CLM))[:200])
def test_dg_duty_digest(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- DG. the phase-2 duty digest (2026-11-20): the engine must join duties to their rule
    #     rows BEFORE the architect session, so one read replaces three specs + three tables.
    #     Uses the SEC fixture plus a throwaway strategy (deleted after): the join is what the
    #     architect pays turns for, and a digest that misses a join is a silent recall invitation.
    sec_spec()
    _dg_strategy = settings.COMPLETE_DIR / f"execution-strategy-{SEC_SLUG}.json"
    _sec_data = json.loads(SEC_FILE.read_text())
    _dg_ctx = sorted({str(inv.get("owner_context") or "").strip() for inv in _sec_data.get("invariants", [])
                      if str(inv.get("owner_context") or "").strip()} | {"Intake"})
    _dg_strategy.write_text(json.dumps({
        "schema_version": "1.0", "report_type": "execution-strategy", "slug": SEC_SLUG,
        "bounded_contexts": _dg_ctx,
        "surfaces": [{"name": r["surface"], "kind": "http", "context": _dg_ctx[0],
                      "operations": ["post"], "traced_from": "sec", "method": "POST", "path": "/x"}
                     for r in _sec_data["authorization_matrix"] if r.get("surface")],
        "contexts_without_inbound": [], "modules": [], "layers": [], "build_order": [],
        "risks": [], "module_layout": {"base_package": "com.example.sec", "packages": [],
                                       "integration": []},
        "persistence": {"drivers": [], "data_model": [], "queries": [], "migration_plan": [],
                        "backup_recovery": "", "open_questions": []},
        "observability": {"contexts": _dg_ctx, "correlation_key": "trace",
                          "step_logs": {_dg_ctx[0]: ["sample.received"],
                                        _dg_ctx[-1]: ["window.emitted"]},
                          "audit_trail": {}, "metrics": [],
                          "export": {"schema": "jsonl", "sink": "logs/app.ndjson"}},
    }, ), encoding="utf-8")
    try:
        _dg_path, _dg_problems = ddd.write_phase2_digest(SEC_SLUG)
        _dg = json.loads(_dg_path.read_text(encoding="utf-8")) if _dg_path and _dg_path.is_file() else {}
        check("DG1 the digest carries duty->rule joins (test_duty arrives attached), expanded "
              "covers ids, and ONLY the mapping rows the duties claim - written to the scratch "
              "channel so the "
              "tasks phase reads one file where it read six (the context-blow-up root fix)",
              _dg_problems == [] and _dg.get("duties") and _dg.get("rules")
              and all(d["spec_ref"] in _dg["rules"] for d in _dg["duties"])
              and all(cid in _dg["rules"] for d in _dg["duties"] for cid in d["covers"])
              and any("test_duty" in (r.get("entry") or {}) for r in _dg["rules"].values())
              and _dg.get("mechanisms", {}).get("security", {}).get("rows")
              and _dg_path.parent == Path(settings.TMP_BASE)
              and _dg_path.name.startswith("phase2-digest-")
              and _dg["specs"]["security"] == "present",
              str(_dg_problems)[:200])
        _dg2path, _dg2problems = ddd.write_phase2_digest("no-such-domain")
        check("DG2 a domain without a strategy reports a problem instead of a half digest - the "
              "pipeline stops on it before billing an architect session that would hunt files",
              _dg2problems and "no readable execution strategy" in " ".join(_dg2problems))

        # DG3-DG5: the 2026-11-20 split made the digest PER-CONTEXT and made the MECHANISM
        # TRAVEL with the duty - the planner copies a row, it does not read a table.
        _dg_duties = _dg.get("duties") or []
        check("DG3 every duty arrives pre-joined to its matched mapping-table row (the cells "
              "the intent copies - identifier + config key), the honest None marks exactly the "
              "duties listed as unmapped, and the table's Build-coordinates ride the digest - "
              "so a lawful plan never opens a mapping table (item 3: the digest IS the "
              "pre-filtered skill read)",
              _dg_duties
              and all("table_row" in d for d in _dg_duties)
              and any((d.get("table_row") or {}).get("cells") for d in _dg_duties)
              and all(bool((d.get("table_row") or {}).get("cells"))
                      == (f"{d['spec_ref']}:{str(d.get('capability', '')).lower()}/"
                          f"{str(d.get('unit_kind', '')).lower()}"
                          not in (_dg.get("mechanisms", {}).get("security", {})
                                  .get("unmapped_duties") or []))
                      for d in _dg_duties if d["spec"] == "security")
              and _dg.get("build_coordinates", {}).get("security", {}).get("rows")
              and "starter-security" in json.dumps(_dg.get("build_coordinates")))
        _dg_first = _dg.get("draft_order")[0]
        ddd.phase2_slice_path(SEC_SLUG, "ghost-context").write_text("{}", encoding="utf-8")
        ddd.strategy_slice_path(SEC_SLUG, "ghost-context").write_text("{}", encoding="utf-8")
        _sl_path, _sl_problems = ddd.write_phase2_digest_slice(SEC_SLUG, _dg_first)
        _sl = json.loads(_sl_path.read_text(encoding="utf-8")) if _sl_path else {}
        _sl_other = ddd.write_phase2_digest_slice(SEC_SLUG, _dg.get("draft_order")[-1])[0]
        _sl_other_d = json.loads(_sl_other.read_text(encoding="utf-8")) if _sl_other else {}
        check("DG4 the per-context digest slice is PURE ACTIONABLE RECORDS (2026-11-20 audit "
              "round 2: the slice carried a 5.2KB rules map duplicating what the duties already "
              "joined, plus observability/data_model bytes that belong to the strategy slice): "
              "every duty arrives with its join keys ON the duty (surface/test_duty/measurement "
              "merged off the rule row), duty keys stay inside the declared set, table_rows are "
              "cells-only, mechanisms carry no rows array, and the slice holds NO rules, "
              "surfaces, data_model or observability keys - those ride the strategy slice or the "
              "full digest (the repair pass's input); attribution and the first-slice home still "
              "hold, and BOTH slice prefixes prune superseded context names",
              _sl_problems == [] and _sl.get("context") == _dg_first
              and len(_sl["duties"]) == len([d for d in _dg_duties
                                             if ddd._duty_context(d, _dg["rules"],
                                                                  _dg["surfaces"]) == _dg_first])
              and _dg_duties
              and len(json.loads(
                  ddd.write_phase2_digest_slice(SEC_SLUG, ddd.ROOT_CONTEXT)[0]
                  .read_text(encoding="utf-8"))["duties"]) == len([d for d in _dg_duties
                                                                   if ddd._duty_context(
                                                                       d, _dg["rules"],
                                                                       _dg["surfaces"]) is None])
              and all(ddd._duty_context(d, _dg["rules"], _dg["surfaces"]) is None
                      for d in json.loads(
                          ddd.write_phase2_digest_slice(SEC_SLUG, ddd.ROOT_CONTEXT)[0]
                          .read_text(encoding="utf-8"))["duties"])
              and all(set(d.keys()) <= set(ddd.SLICE_DUTY_KEYS) for d in _sl["duties"])
              and all(("surface" in d and "test_duty" in d) for d in _sl["duties"]
                      if d.get("spec") == "security"
                      and str(d.get("spec_ref", "")).startswith("AZ"))
              and all(not (d.get("table_row") or {}).get("header") for d in _sl["duties"])
              and all("rows" not in m for m in _sl.get("mechanisms", {}).values())
              and not any(k in _sl for k in ("rules", "surfaces", "data_model", "observability"))
              # the ROOT slice is the DOCUMENTED exemption: it owns the whole-domain keys
              and all(k in json.loads(ddd.write_phase2_digest_slice(
                  SEC_SLUG, ddd.ROOT_CONTEXT)[0].read_text(encoding="utf-8"))
                  for k in ("rules", "surfaces"))
              and not ddd.phase2_slice_path(SEC_SLUG, "ghost-context").exists()
              and not ddd.strategy_slice_path(SEC_SLUG, "ghost-context").exists()
              and (_dg.get("draft_order")[-1] == _dg_first
                   or _sl_other_d.get("duties") == []
                   or all(ddd._duty_context(d, _dg["rules"], _dg["surfaces"]) in
                          (None, _dg.get("draft_order")[-1]) for d in _sl_other_d["duties"])))
        _ss = json.loads(ddd.strategy_slice_path(SEC_SLUG, _dg_first).read_text(encoding="utf-8"))
        check("DG6 the strategy slice is what lets the session STOP reading the full plan: it "
              "carries exactly this context's surfaces, an observability block whose step_logs "
              "are keyed to this context alone, and persistence only when the domain owns a "
              "store (this fixture declares none - the slice says null instead of shipping "
              "Flyway lines the streaming context never plans against); the operator-facing "
              "phase-1 output (risks, build_order) is not planning input and stays out "
              "(2026-11-20 audit: the full 8.6KB strategy, other contexts included, rode every "
              "per-context session's every turn)",
              all(str(s.get("context", "")).strip() == _dg_first for s in _ss.get("surfaces") or [])
              and list((_ss.get("observability") or {}).get("step_logs") or {}) == [_dg_first]
              and _ss.get("persistence") is None
              and "risks" not in _ss and "build_order" not in _ss
              and _ss.get("slug") == SEC_SLUG and _ss.get("context") == _dg_first
              and set(_ss.keys()) <= {"slug", "context", "project_root", "tech_stack", "layers",
                                      "module_layout", "surfaces", "contexts_without_inbound",
                                      "persistence", "observability",
                                      "composition_root_surfaces", "rules"}
              # 2026-11-24: the root tables ride WHOLE on purpose - an entry-wide admission unit
              # decides every route of the composition root (the gateway chain's "rest denied"
              # sealed a stream route the filtered view had dropped), and the strategy's rule
              # values are the planner's only copy of the description's literals.
              and len(_ss.get("composition_root_surfaces") or []) == len(_dg.get("surfaces") or [])
              and {str(s.get("context", "")).strip()
                   for s in _ss.get("composition_root_surfaces") or []} ==
                  {str(s.get("context", "")).strip() for s in _dg.get("surfaces") or []}
              and isinstance(_ss.get("rules"), list))
        _order = _dg.get("draft_order") or []
        check("DG5 the draft order is a permutation of the bounded contexts (provider edges from "
              "the context map decide the sequence; no context dropped, none invented) - the "
              "symbol table of the drafted prefixes is therefore the ONLY pin source a session "
              "can ever legitimately need for backward references",
              sorted(_order) == sorted(_dg.get("bounded_contexts") or [])
              and ddd.context_draft_order("no-such-domain") == [])

        # BC. the build_coordinates edge (2026-11-24 operator review): the key the planner brief
        # promises must be UNCONDITIONAL (a key that sometimes exists is a field every session
        # pays to hunt and disprove), EMPTY lawful on stacks that ship no external manifest, and
        # never filled with another stack's coordinates by the table resolution.
        def _bc_fixture(slug, tech_stack):
            (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(json.dumps({
                "schema_version": "1.0", "report_type": "execution-strategy", "slug": slug,
                "bounded_contexts": ["Ctx"],
                "surfaces": [{"name": "S1", "kind": "http", "context": "Ctx",
                              "operations": ["post"], "traced_from": "x", "method": "POST", "path": "/x"}],
                "contexts_without_inbound": [], "modules": [], "layers": [], "build_order": [],
                "risks": [], "rules": [], "tech_stack": tech_stack,
                "module_layout": {"base_package": "p", "packages": [], "integration": []},
                "persistence": {}, "observability": {"contexts": ["Ctx"], "correlation_key": "t",
                    "step_logs": {"Ctx": ["a.received"]}, "audit_trail": {}, "metrics": [],
                    "export": {"schema": "jsonl", "sink": "l.ndjson"}}}), encoding="utf-8")
            (settings.COMPLETE_DIR / f"security-spec-{slug}.json").write_text(json.dumps({
                "schema_version": "1.0", "report_type": "security-spec", "slug": slug,
                "metadata": {}, "assumptions": [], "trust_boundaries": [],
                "principals": [{"id": "P-01", "name": "dev", "kind": "device", "source": "actors",
                                "authentication": "required", "credential_capability": "proof",
                                "identity_claims": []}],
                "data_classification": [],
                "authorization_matrix": [{"id": "AZ-01", "surface": "S1", "operation": "POST",
                    "principal_ids": ["P-01"], "roles": [], "scopes": [], "ownership_rule": "public",
                    "client_supplied_ids": [], "decision_point": {"layer": "application",
                    "component": "C"}, "default": "deny", "effect_on_deny": "unauthenticated",
                    "fields_read": [], "fields_written": [], "audit_event": "x",
                    "test_duty": "permitted, denied, cross-owner"}],
                "invariants": [], "secrets": {"inventory": [], "handling_rules": []},
                "error_policy": {"allowed_fields": ["code"], "never_expose": [],
                                 "security_audit_events": []},
                "duties": [{"spec_ref": "AZ-01", "obligation": "prove the device", "capability": "proof",
                            "unit_kind": "credential-handling", "owner_context": "Ctx"}],
                "risks": [], "open_questions": []}), encoding="utf-8")
        _bc_files = []
        try:
            _bc_results = {}
            for _bc_slug, _bc_ts in (("bcjava", {"language": "Java 21",
                                                "framework": "Spring Boot 3 WebFlux"}),
                                     ("bcpy", {"language": "Python 3.12", "framework": "FastAPI 0.115"}),
                                     ("bclegacy", {})):
                _bc_files += [settings.COMPLETE_DIR / f"execution-strategy-{_bc_slug}.json",
                              settings.COMPLETE_DIR / f"security-spec-{_bc_slug}.json"]
                _bc_fixture(_bc_slug, _bc_ts)
                _dp, _dprob = ddd.write_phase2_digest(_bc_slug)
                _full = json.loads(_dp.read_text(encoding="utf-8"))
                _sp, _sprob = ddd.write_phase2_digest_slice(_bc_slug, "Ctx")
                _slice = json.loads(_sp.read_text(encoding="utf-8"))
                _bc_results[_bc_slug] = (_dprob, _sprob, _full, _slice)
            _bj_p, _bj_sp, _bfull, _bslice = _bc_results["bcjava"]
            _py_p, _py_sp, _pfull, _pslice = _bc_results["bcpy"]
            _lg_p, _lg_sp, _lfull, _lslice = _bc_results["bclegacy"]
            check("BC1 build_coordinates is UNCONDITIONAL on both the whole digest and every "
                  "per-context slice (2026-11-24: the brief promises the key; a digest that "
                  "omitted it on a stack with no mapping table would send the planner hunting a "
                  "field it cannot prove absent) - Java keeps its table's coordinates, the "
                  "Python-shaped plan gets the key PRESENT AS EMPTY plus table:null plus every "
                  "duty under unmapped_duties (never Spring rows copied into a non-Java plan), "
                  "and a strategy with no tech_stack keeps the historical default map",
                  _bj_p == [] and _py_p == [] and _lg_p == [] and _bj_sp == [] and _py_sp == []
                  and "build_coordinates" in _bfull and _bfull["build_coordinates"].get("security", {})
                  and "build_coordinates" in _bslice and _bslice["build_coordinates"].get("security")
                  and "build_coordinates" in _pfull and _pfull["build_coordinates"] == {}
                  and "build_coordinates" in _pslice and _pslice["build_coordinates"] == {}
                  and _pfull["mechanisms"]["security"]["table"] is None
                  and _pslice["mechanisms"]["security"]["unmapped_duties"]
                  and "spring" not in json.dumps(_pslice).lower()
                  and "build_coordinates" in _lslice and _lslice["build_coordinates"].get("security"))

        finally:
            for _bcf in _bc_files:
                _bcf.unlink(missing_ok=True)
            for _slug in ("bcjava", "bcpy", "bclegacy"):
                for _pat in (f"phase2-digest-{_slug}.json", f"phase2-slice-{_slug}-*.json",
                             f"strategy-slice-{_slug}-*.json"):
                    for _f in ddd.tmp_base().glob(_pat):
                        _f.unlink(missing_ok=True)


        # EXP/CTX/TOOL. the 2026-11-24 planner performance pass: compact-unit expansion is
        # deterministic, the session context arrives pre-concatenated, and the profile grants
        # no search tools the brief already forbids.
        _ex_units = [
            {"n": 5, "project": "expp", "layer": "domain", "feature": None,
             "dependsOn": {"test": ["T0-001"], "code": ["T2-002"]},
             "test": {"path": "src/test/java/d/CTest.java", "export": "CTest", "intent": "i1"},
             "code": {"path": "src/main/java/d/C.java", "export": "C", "intent": "i2",
                      "ast_hints": {"package": "com.d", "implements": [], "dependencies": [],
                                    "methods": [{"signature": "go()", "returns": "void"}],
                                    "meters": [], "routes": [], "config": []},
                      "observability": {"step_logs": ["c.tick"]}}},
            {"n": 7, "project": "expp", "layer": "application", "feature": None,
             "test": {"path": "src/test/java/d/UTest.java", "export": "UTest", "intent": "u1"},
             "code": {"path": "src/main/java/d/U.java", "export": "U", "intent": "u2"}}]
        _ex_tasks, _ex_errs = task_queue.expand_unit_draft(_ex_units)
        _ex_by = {str(t.get("id")): t for t in _ex_tasks}
        check("EXP1 the compact UNIT form expands DETERMINISTICALLY (2026-11-24 performance pass):"
              " 2 units -> 6 canonical records; stage/agent/kind derived (tester/test, coder/code,"
              " evaluator/refactor); the ONE ast_hints lands byte-identical on T1 and T2 (z4 by"
              " construction); T2 dependsOn prepends its own T1 before the listed producers; T3"
              " shares the code path with a generated default intent when none is given; the unit's"
              " observability rides the STAGE-2 record; canonical records pass through untouched and"
              " malformed units are refused with ERR pointers, not crashes",
              _ex_errs == [] and len(_ex_tasks) == 6
              and _ex_by["T1-005"]["targetAgent"] == "agent-tester"
              and _ex_by["T2-005"]["targetAgent"] == "agent-coder"
              and _ex_by["T3-005"]["targetAgent"] == "agent-evaluator"
              and _ex_by["T3-005"]["kind"] == "refactor" and _ex_by["T3-005"]["path"] == "src/main/java/d/C.java"
              and _ex_by["T1-005"]["ast_hints"] == _ex_by["T2-005"]["ast_hints"]
              and _ex_by["T2-005"]["dependsOn"] == ["T1-005", "T0-001", "T2-002"]
              and _ex_by["T1-005"]["dependsOn"] == ["T0-001"]
              and _ex_by["T3-007"]["intent"] and "no behavior" in _ex_by["T3-007"]["intent"]
              and _ex_by["T2-005"]["observability"] == {"step_logs": ["c.tick"]}
              and "ast_hints" not in _ex_by["T1-007"]
              and task_queue.expand_unit_draft([{"stage": 1, "id": "T1-001"}])[0][0].get("id") == "T1-001"
              and bool(task_queue.expand_unit_draft([{"n": "x"}])[1]))
        def _ex_unit(deps):
            return {"n": 9, "project": "expp", "layer": "domain", "feature": None,
                    "dependsOn": deps,
                    "test": {"path": "t/XT.java", "export": "XT", "intent": "i"},
                    "code": {"path": "s/X.java", "export": "X", "intent": "j",
                             "ast_hints": {"package": "a", "implements": [], "dependencies": [],
                                            "methods": [], "meters": [], "routes": [],
                                            "config": []}}}
        _ex_manifest = tq1, tq2 = task_queue.expand_unit_draft(
            [_ex_unit({"test": ["T1-001"], "code": ["T0-006", "T2-002"]})])[0][:2]
        _ex_flat = task_queue.expand_unit_draft([_ex_unit(["T0-001", "T0-006"])])[0][:2]
        _ex_testonly = task_queue.expand_unit_draft(
            [_ex_unit({"test": ["T0-001", "T1-001"], "code": ["T2-002"]})])[0][:2]
        check("EXP2 stage-0 bootstrap ids are UNIT facts, not side facts (2026-11-24 edge case):"
              " a build-manifest or scaffold id listed only under code propagates to the TEST"
              " record too (the tester's first red compiles against the same classpath - the"
              " manifest-precedes-compile law survives compact dependsOn), a test-only T0 id"
              " propagates to code, a FLAT dependsOn list is honored unit-wide rather than"
              " dropped, and side-specific T1-/T2- pins never migrate across sides",
              tq1["dependsOn"] == ["T0-006", "T1-001"]
              and "T0-006" in tq2["dependsOn"] and tq2["dependsOn"][0] == "T1-009"
              and "T1-001" not in tq2["dependsOn"] and "T2-002" not in tq1["dependsOn"]
              and _ex_flat[0]["dependsOn"] == ["T0-001", "T0-006"]
              and _ex_flat[1]["dependsOn"] == ["T1-009", "T0-001", "T0-006"]
              and _ex_testonly[0]["dependsOn"] == ["T0-001", "T1-001"]
              and "T0-001" in _ex_testonly[1]["dependsOn"]
              and "T2-002" not in _ex_testonly[0]["dependsOn"])
        _ctx_dir = settings.COMPLETE_DIR
        _ctx_strategy = _ctx_dir / "execution-strategy-expc.json"
        _ctx_strategy.write_text(json.dumps({"slug": "expc", "tech_stack": {}}), encoding="utf-8")
        _ctx_ss = ddd.tmp_base() / "strategy-slice-expc-Ctx.json"
        _ctx_ds = ddd.tmp_base() / "phase2-slice-expc-Ctx.json"
        _ctx_ss.write_text('{"surfaces": []}', encoding="utf-8")
        _ctx_ds.write_text('{"duties": []}', encoding="utf-8")
        _ctx_msg = prompts.build_planner_prompt(
            "/root", "r.py", "expc", "Ctx", str(ddd.tmp_base() / "tasks" / "expc-Ctx.json"),
            str(_ctx_ds), None, {1: "T1-900"}, [],
            str(ddd.tmp_base() / "tasks" / "expc-Ctx.gaps.json"), strategy_slice_path=_ctx_ss)
        _ctx_file = ddd.tmp_base() / "planner-context-expc-ctx.md"
        _ctx_text = _ctx_file.read_text(encoding="utf-8") if _ctx_file.is_file() else ""
        check("CTX1 the engine pre-concatenates the session input: build_planner_prompt writes"
              " ONE planner-context file carrying the marked STRATEGY SLICE, DIGEST SLICE, SYMBOL"
              " TABLE and CONTRACT QUICKREF sections (the 4-6 sequential reads collapse into one"
              " round-trip), and the brief routes the session to that file while still printing"
              " the provenance paths",
              _ctx_file.is_file()
              and "SECTION: STRATEGY SLICE" in _ctx_text and "SECTION: DIGEST SLICE" in _ctx_text
              and "SECTION: SYMBOL TABLE" in _ctx_text and "SECTION: CONTRACT QUICKREF" in _ctx_text
              and "surfaces" in _ctx_text and "duties" in _ctx_text
              and str(_ctx_file) in _ctx_msg)
        _ctx_file.unlink(missing_ok=True)
        _ctx_ss.unlink(missing_ok=True); _ctx_ds.unlink(missing_ok=True)
        _ctx_strategy.unlink(missing_ok=True)
        # --- SP. the per-context PLANNING lifecycle (claim / lint / symbols / batch emit).
        _SP_SLUG = "splx"
        task_queue.clear_drafts(_SP_SLUG)
        _sp_alpha = task_queue.draft_path(_SP_SLUG, "Alpha")
        _sp_beta = task_queue.draft_path(_SP_SLUG, "Beta")
        _sp_alpha.parent.mkdir(parents=True, exist_ok=True)

        def _sp_task(tid, stage, export, deps=(), pins=()):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[stage], "stage": stage,
                    "dependsOn": list(deps), "path": f"src/main/java/m/{export}.java",
                    "kind": settings.STAGE_KINDS[stage][0], "layer": "domain", "feature": None,
                    "export": export, "project": _SP_SLUG,
                    "intent": f"{export} owns its state and answers through the tabled methods.",
                    "ast_hints": {"package": "com.m.splx", "implements": [],
                                  "dependencies": [{"type": t, "task_id": p} for t, p in pins],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        _sp_a1 = task_queue.next_task_id(2)  # stage 2 units: stage-correct ids from the start
        _sp_a2 = f"T2-{int(_sp_a1.split('-')[1]) + 1:03d}"
        _sp_alpha.write_text(json.dumps([
            _sp_task(_sp_a1, 2, "AlphaOne"),
            _sp_task(_sp_a2, 2, "AlphaTwo", deps=[_sp_a1])]), encoding="utf-8")
        _sp_p1, _sp_ren1 = task_queue.claim_draft(_SP_SLUG, "Alpha")
        # Beta is numbered AS IF IT WERE THE FIRST CONTEXT - the miscount the split makes
        # possible, and the arithmetic Python owns: claim renumbers Beta, never Alpha.
        _sp_beta.write_text(json.dumps([
            _sp_task(_sp_a1, 2, "BetaOne"),
            _sp_task(_sp_a2, 2, "BetaTwo", deps=[_sp_a1], pins=[("AlphaOne", _sp_a1)])]),
            encoding="utf-8")
        _sp_p2, _sp_ren2 = task_queue.claim_draft(_SP_SLUG, "Beta")
        _sp_beta_after = json.loads(_sp_beta.read_text(encoding="utf-8"))
        check("SP1 claim_draft joins a draft's ids to the board's number space IN PYTHON: a "
              "colliding id is renumbered and the file's own dependsOn and pin references "
              "follow, the earlier context keeps its ids, Beta's VALID backward pin to Alpha "
              "is NOT rewritten (it was never a collision), and no repair session is ever "
              "billed for arithmetic the machine can do",
              _sp_p1 == [] and _sp_ren1 == {}
              and set(_sp_ren2) == {_sp_a1, _sp_a2}
              and _sp_p2 == []
              and {t["id"] for t in _sp_beta_after} == set(_sp_ren2.values())
              and json.loads(_sp_alpha.read_text(encoding="utf-8"))[0]["id"] == _sp_a1
              and _sp_beta_after[1]["dependsOn"] == [_sp_ren2[_sp_a1]]
              and _sp_beta_after[1]["ast_hints"]["dependencies"][0]["task_id"] == _sp_a1)
        _sp_fwd = task_queue.draft_path(_SP_SLUG, "Gamma")
        _sp_g1 = task_queue.next_task_id(2)  # after the claims: a real 3-digit successor
        _sp_d1 = f"T2-{int(_sp_g1.split('-')[1]) + 1:03d}"
        _sp_fwd.write_text(json.dumps([
            _sp_task(_sp_g1, 2, "GammaOne", deps=["T9-999"])]), encoding="utf-8")
        _sp_lint = task_queue.lint_draft(_sp_fwd)
        _sp_ok = task_queue.draft_path(_SP_SLUG, "Delta")
        _sp_ok.write_text(json.dumps([_sp_task(_sp_d1, 2, "DeltaOne")]), encoding="utf-8")
        _sp_lint_ok = task_queue.lint_draft(_sp_ok)
        check("SP2 --lint is the deterministic single-file gate: a dangling reference (an id no "
              "drafted context or file holds - here one not even numbered right) is refused "
              "with an ERR pointer naming the unit and field, a clean file gets LINT-CLEAN "
              "with the batch laws explicitly DEFERRED (the claims a later context owns are not "
              "this file's verdict), and the refusal teaches the split's law - pin the symbol "
              "table or the queue, never a guessed or forward id",
          _sp_lint.startswith("ERR [")
          and any(line.startswith("ERR [") and "dependsOn" in line
                  for line in _sp_lint.splitlines())
          and ("not yet drafted" in _sp_lint.lower() or "cannot be pinned" in _sp_lint.lower())
          and _sp_lint_ok.startswith("LINT-CLEAN") and "DEFERRED" in _sp_lint_ok)
        _sp_batch_reason = task_queue.emit_draft_batch(_SP_SLUG, ["Alpha", "Beta"])
        check("SP3 the ENGINE-side batch emit still validates the plan as ONE unit across the "
              "per-context files (Beta's renumbered unit resolves its cross-file pin against "
              "Alpha in the same batch), and any refusal it prints is a batch of `ERR "
              "[pointer]` lines with the edit-not-rewrite remedy - the batch law F1 bought "
              "survives the split with zero sessions spent on it",
          (_sp_batch_reason is None
           or ("references no task" not in str(_sp_batch_reason)
               and all(line.startswith("ERR [") or line.startswith("Fix EVERY") or ":" not in line
                       for line in str(_sp_batch_reason).splitlines() if line.strip()))))
        _sp_symbols_path = task_queue.draft_dir() / "splx-symbols.json"
        _, _sp_sym_problems = task_queue.draft_symbol_table(
            _SP_SLUG, ["Alpha", "Beta"], _sp_symbols_path)
        _sp_syms = json.loads(_sp_symbols_path.read_text(encoding="utf-8"))
        check("SP4 the symbol table gives the NEXT context exactly its lawful pin vocabulary: "
              "every exported unit of the drafted contexts by id, signature and shared-literal "
              "tables, plus the next-free numbers - the brief's third input, built in Python so "
              "no session pays to re-read the drafts it joins against",
              _sp_sym_problems == []
              and _sp_syms["drafted_contexts"] == ["Alpha", "Beta"]
              and {u["export"] for u in _sp_syms["units"]} >= {"AlphaOne", "BetaTwo"}
              and all(v.startswith(f"{k}-") for k, v in _sp_syms["next_free"].items())
              and len(_sp_syms["units"]) == 4)

        # SP5/SP6: the stage-0 family law for the split (2026-11-20 operator edge case).
        # Every context's session shares ONE build file; two contexts may each notice a
        # missing coordinate. The domain ships ONE scaffold and ONE build-manifest - the
        # linter and the batch emit refuse the twin naming the first, and the symbol table
        # carries the scheduled manifest with its VERBATIM intent so a later context never
        # re-schedules a coordinate it already carries.
        def _sp_manifest(mid):
            return {"id": mid, "targetAgent": "agent-container", "stage": 0, "dependsOn": [],
                    "path": "pom.xml", "kind": "bootstrap", "layer": "root", "feature": None,
                    "export": "build-manifest", "project": _SP_SLUG,
                    "intent": "Add spring-boot-starter-security and spring-security-test "
                              "test-scoped to the build file; the parent owns versions."}

        _sp_m1 = task_queue.next_task_id(0)
        _sp_eps = task_queue.draft_path(_SP_SLUG, "Epsilon")
        # SP10's law now governs this fixture too: with a manifest scheduled, the stage-2
        # unit MUST reach it transitively - the lawful shape the new gate demands
        _sp_eps.write_text(json.dumps([
            _sp_manifest(_sp_m1),
            _sp_task(task_queue.next_task_id(2), 2, "EpsilonOne", deps=[_sp_m1])]),
            encoding="utf-8")
        _sp_l_eps = task_queue.lint_draft(_sp_eps)
        _sp_m2 = f"T0-{int(_sp_m1.split('-')[1]) + 1:03d}"
        _sp_m3 = f"T0-{int(_sp_m1.split('-')[1]) + 2:03d}"
        _sp_zeta = task_queue.draft_path(_SP_SLUG, "Zeta")
        _sp_zeta.write_text(json.dumps([_sp_manifest(_sp_m2)]), encoding="utf-8")
        _sp_l_zeta = task_queue.lint_draft(_sp_zeta)
        _sp_twin = task_queue.draft_path(_SP_SLUG, "Twin")
        _sp_twin.write_text(json.dumps([_sp_manifest(_sp_m2), _sp_manifest(_sp_m3)]),
                            encoding="utf-8")
        _sp_l_twin = task_queue.lint_draft(_sp_twin)
        _sp_emit_eps = task_queue.emit_draft_batch(_SP_SLUG, ["Epsilon"])
        _sp_emit_twin = task_queue.emit_tasks([str(_sp_twin)])
        check("SP5 the ONE-stage-0-family law is machine-enforced at BOTH tiers: the first "
              "build-manifest drafts and emits clean, a second context's manifest is refused at "
              "lint naming the FIRST task, a twin inside one file is refused too, and the batch "
              "emit carries the same refusal (2026-11-20 edge: the split shares one build file "
              "across sessions - without this gate both manifests run and last-write-wins picks "
              "the delivered pom while the first duty silently vanishes)",
          _sp_l_eps.startswith("LINT-CLEAN")
          and _sp_l_zeta.startswith("ERR") and "second 'build-manifest'" in _sp_l_zeta
          and _sp_m1 in _sp_l_zeta
          and "second 'build-manifest'" in _sp_l_twin
          and _sp_emit_eps is None
          and _sp_emit_twin and "second 'build-manifest'" in _sp_emit_twin)
        _sp_syms2_path = task_queue.draft_dir() / "splx-symbols-2.json"
        _, _sp_sym2_problems = task_queue.draft_symbol_table(
            _SP_SLUG, ["Epsilon"], _sp_syms2_path)
        _sp_syms2 = json.loads(_sp_syms2_path.read_text(encoding="utf-8"))
        check("SP6 the symbol table answers the duplication before it happens: `build_manifest` "
              "carries the scheduled task's id and VERBATIM intent (the session's own coordinate "
              "check), stage-0 tasks stay OUT of the pin vocabulary (a scaffold/manifest is not "
              "a collaborator), and the brief teaches consult-first / report-dont-duplicate "
              "(AS4f pins the carriers; this pins the data)",
          _sp_sym2_problems == []
          and [m["id"] for m in _sp_syms2["build_manifest"]] == [_sp_m1]
          and "spring-boot-starter-security" in _sp_syms2["build_manifest"][0]["intent"]
          and {u["stage"] for u in _sp_syms2["units"]} == {2})

        # SP7 (PHASE 1.5, 2026-11-25 root restructure): the ONE stage-0 build manifest is
        # ENGINE data. plan_build_manifest reads the digest's build_coordinates rows (the
        # stack table's machine rows), filters conditional SCOPE cells against the PLANNED
        # capability set, and queues the single task before any session runs - the first-
        # drafter bootstrap, the missing_coordinates channel and the asymmetric first-
        # context load are all deleted. Conditional rows test the safe direction: a planned
        # capability schedules its row, an unplanned one does not, and the unconditional
        # plus test-scope rows always land (an under-included coordinate kills the first
        # red compile; an over-included one costs one inert dependency).
        _SP7_SLUG = "sply"
        task_queue.clear_drafts(_SP7_SLUG)

        def _sp7_digest_file(slug, rows, caps):
            ddd.phase2_digest_path(slug).write_text(json.dumps({
                "slug": slug,
                "duties": [{"spec": "security", "spec_ref": f"AZ-{i:02d}", "capability": c}
                           for i, c in enumerate(caps, 1)],
                "build_coordinates": {"security": {"table": "t.md", "rows": rows}},
            }), encoding="utf-8")

        _sp7_rows = [["org.example:starter-security", "compile"],
                     ["org.example:starter-bearer",
                      "compile, ONLY when `bearer-jwt-proof` is planned"],
                     ["org.example:starter-validation", "compile, with `boundary-validation`"],
                     ["org.example:test-lib", "**test**"]]
        (settings.QUEUE_DIR / f"T0-730-{_SP7_SLUG}.json").write_text(json.dumps(
            {"id": "T0-730", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
             "dependsOn": [], "path": "pom.xml", "kind": settings.STAGE_KINDS[0][0],
             "layer": "root", "feature": None, "export": "project_scaffold",
             "project": _SP7_SLUG, "intent": "Generate the project root"}))
        _sp7_real = ddd.write_phase2_digest
        try:
            ddd.write_phase2_digest = lambda slug: (
                ddd.phase2_digest_path(slug), [])
            _sp7_digest_file(_SP7_SLUG, _sp7_rows,
                             ["device-credential-proof", "bearer-jwt-proof"])
            _sp7_id, _sp7_notes, _sp7_probs = ddd.plan_build_manifest(_SP7_SLUG)
            _sp7_rec = json.loads((settings.QUEUE_DIR
                                   / f"{_sp7_id}-{_SP7_SLUG}.json").read_text())
            _sp7_again_id, _sp7_again_notes, _ = ddd.plan_build_manifest(_SP7_SLUG)
            _sp7_bytes2 = (settings.QUEUE_DIR
                           / f"{_sp7_id}-{_SP7_SLUG}.json").read_text()
            _sp7_digest_file("splm", [], [])
            _sp7_none_id, _sp7_none_notes, _sp7_none_probs = ddd.plan_build_manifest("splm")
            _sp7_digest_file("spqz", [["org.example:starter-security", "compile"]],
                             ["device-credential-proof"])
            _sp7_scaffoldless_id, _, _sp7_scaffoldless_probs = ddd.plan_build_manifest("spqz")
            check("SP7 the ONE stage-0 build manifest is PHASE 1.5 ENGINE data: the "
                  "unconditional row and the test-scope row are always scheduled, a "
                  "conditional row lands exactly when its capability is planned and stays "
                  "out when it is not, the queued record is the stage-0 bootstrap shape at "
                  "the scaffold's own build-file path, a second call keeps the already-"
                  "queued record byte-exact and names it (resume idempotence), an empty "
                  "row set schedules NOTHING with a disclosed note, and rows with no "
                  "scaffold on the board STOP naming phase 1 - no session ever schedules "
                  "or patches the manifest again (2026-11-25: before this move 'whichever "
                  "context drafts first' owned it and siblings patched through gaps files)",
              _sp7_probs == [] and _sp7_id is not None
              and _sp7_rec["export"] == "build-manifest" and _sp7_rec["path"] == "pom.xml"
              and _sp7_rec["stage"] == 0
              and _sp7_rec["targetAgent"] == settings.STAGE_AGENTS[0]
              and "org.example:starter-security" in _sp7_rec["intent"]
              and "org.example:starter-bearer" in _sp7_rec["intent"]
              and "org.example:test-lib" in _sp7_rec["intent"]
              and "starter-validation" not in _sp7_rec["intent"]
              and _sp7_again_id == _sp7_id
              and any("already" in n for n in _sp7_again_notes)
              and _sp7_bytes2 == (settings.QUEUE_DIR
                                  / f"{_sp7_id}-{_SP7_SLUG}.json").read_text()
              and _sp7_none_id is None and _sp7_none_probs == []
              and any("NO manifest" in n for n in _sp7_none_notes)
              and _sp7_scaffoldless_id is None and _sp7_scaffoldless_probs
              and "phase 1" in _sp7_scaffoldless_probs[0],
              f"{_sp7_probs} {_sp7_none_notes} {_sp7_scaffoldless_probs} "
              + json.dumps(_sp7_rec)[:200])
        finally:
            ddd.write_phase2_digest = _sp7_real
        _sp7_legacy = task_queue.apply_coordinate_gaps(_SP7_SLUG, ["Ghost"])
        check("SP7b the deleted gap channel stays callable as an honest no-op: "
              "apply_coordinate_gaps returns ([], []) for any input, so a resume that "
              "still holds an old .gaps.json can neither ghost-patch nor ghost-refuse",
          _sp7_legacy == ([], []))

        # SP8 (2026-11-20 resume economics; RE-HOMED 2026-11-25 to CONTENT HASHES - R2;
        # FACT/LAW SPLIT 2026-11-26): freshness is a FACT contract - strategy + specs.
        # The contract SKILL.md is LAW prose and is deliberately NOT hashed: a prose edit
        # must never re-bill compliant drafts (live 2026-11-26: two SKILL.md edits rotated
        # every sidecar and re-drafted 8 billed sessions). Law moves ride the explicit
        # LAW_VERSION constant and only trigger FREE re-validation (draft_state ->
        # "unjudged" -> the claim gate), never a re-draft by construction.
        import os as _os
        _SP8b_SLUG = "splw"
        task_queue.clear_drafts(_SP8b_SLUG)
        _sp8_strategy = settings.COMPLETE_DIR / f"execution-strategy-{_SP8b_SLUG}.json"
        _sp8_strategy.write_text(json.dumps({"slug": _SP8b_SLUG}), encoding="utf-8")
        _sp8_draft = task_queue.draft_path(_SP8b_SLUG, "Alpha")
        _sp8_bytes = json.dumps([{"id": "T2-950", "project": _SP8b_SLUG}])
        _sp8_draft.write_text(_sp8_bytes, encoding="utf-8")
        task_queue.stamp_draft_meta(_SP8b_SLUG, "Alpha")
        _sp8_kept = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
        _sp8_strategy.write_text(json.dumps({"slug": _SP8b_SLUG, "rewritten": True}),
                                 encoding="utf-8")
        _sp8_stale = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
        _sp8_strategy.write_text(json.dumps({"slug": _SP8b_SLUG}), encoding="utf-8")
        _sp8_rehashed_back = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
        _sp8_draft.unlink()
        _sp8_missing = task_queue.draft_state(_SP8b_SLUG, "Alpha") != "absent"
        # the map/contract hierarchy (2026-11-26): NEITHER QUICKREF nor SKILL.md is a hashed
        # FACT - a wording or law-prose edit re-bills NOTHING; a LAW change that alters
        # verdicts is an explicit LAW_VERSION bump, and the state machine maps it to
        # "unjudged": free re-validation at the claim gate, escalation only on refusal.
        _sp8_dag = SEC_REPO / ".opencode/skills/architect-practices/task-decomposition-dag"
        _sp8_qr = _sp8_dag / "QUICKREF.md"
        _sp8_sk = _sp8_dag / "SKILL.md"
        _sp8_qr_orig, _sp8_sk_orig = _sp8_qr.read_bytes(), _sp8_sk.read_bytes()
        _sp8_draft.write_text(_sp8_bytes, encoding="utf-8")
        task_queue.stamp_draft_meta(_SP8b_SLUG, "Alpha")
        try:
            _sp8_qr.write_bytes(_sp8_qr_orig + b"\n")
            _sp8_map_edit = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
            _sp8_qr.write_bytes(_sp8_qr_orig)
            _sp8_sk.write_bytes(_sp8_sk_orig + b"\n")
            _sp8_contract_edit = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
            _sp8_sk.write_bytes(_sp8_sk_orig)
            import plan_drafts as _pdr
            _saved_law, _pdr.LAW_VERSION = _pdr.LAW_VERSION, _pdr.LAW_VERSION + ".probe"
            _sp8_law_move = task_queue.draft_state(_SP8b_SLUG, "Alpha")
            _pdr.LAW_VERSION = _saved_law
        finally:
            _sp8_qr.write_bytes(_sp8_qr_orig)
            _sp8_sk.write_bytes(_sp8_sk_orig)
        _sp8_restored = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
        check("SP8 draft_state is the resume gate on the FACT/LAW/VERDICT split: a claimed "
              "draft whose fact hashes match is kept, a rewritten strategy flips it and "
              "re-writing the old bytes back re-heals it (hashes, not clocks), NEITHER a "
              "QUICKREF nor a SKILL.md content edit re-bills anything (prose is not a fact - "
              "the coupling that burned 8 sessions on 2026-11-26 is refused by construction), "
              "a LAW_VERSION move re-VALIDATES for free ('unjudged', never a session), an "
              "absent draft is 'absent', and the loop clears ONLY stale/broken bytes while "
              "kept drafts are claimed without spawning a session",
          _sp8_kept and not _sp8_stale and _sp8_rehashed_back and not _sp8_missing
          and _sp8_map_edit and _sp8_contract_edit and _sp8_restored
          and _sp8_law_move == "unjudged",
          f"kept={_sp8_kept} stale={_sp8_stale} back={_sp8_rehashed_back} "
          f"map={_sp8_map_edit} contract={_sp8_contract_edit} law={_sp8_law_move} rest={_sp8_restored}")
        _sp8_strategy.unlink(missing_ok=True)

        # SP9 the symbol-table fold (2026-11-20 context audit: 46K of symbols for one
        # provider context = 57 entries carrying 23 tables three times each; the T1/T2 pair
        # is IDENTICAL by law (z4), so the pair's table rides ONCE on the stage-2 entry and
        # the twin becomes a pointer):
        _SP9_SLUG = "spfk"
        task_queue.clear_drafts(_SP9_SLUG)
        _sp9_hint = {"package": "com.m.f", "implements": [], "dependencies": [],
                     "methods": [{"signature": "go()", "returns": "void"}],
                     "meters": [{"name": "f.meter", "duty": "owns"}],
                     "routes": [{"method": "POST", "path": "/f", "duty": "serves"}],
                     "config": [{"path": "f.limit", "kind": "value"}]}
        _sp9_units = [
            {"id": "T1-960", "targetAgent": "agent-tester", "stage": 1, "dependsOn": [],
             "path": "src/test/java/m/GoTest.java", "kind": "test", "layer": "domain",
             "feature": None, "export": "GoTest", "project": _SP9_SLUG, "intent": "t",
             "ast_hints": _sp9_hint},
            {"id": "T2-960", "targetAgent": "agent-coder", "stage": 2, "dependsOn": ["T1-960"],
             "path": "src/main/java/m/Go.java", "kind": "code", "layer": "domain",
             "feature": None, "export": "Go", "project": _SP9_SLUG, "intent": "c",
             "ast_hints": _sp9_hint},
            {"id": "T3-960", "targetAgent": "agent-evaluator", "stage": 3,
             "dependsOn": ["T2-960"], "path": "src/main/java/m/Go.java", "kind": "refactor",
             "layer": "domain", "feature": None, "export": "Go", "project": _SP9_SLUG,
             "intent": "r", "ast_hints": _sp9_hint}]
        task_queue.draft_path(_SP9_SLUG, "Fold").write_text(json.dumps(_sp9_units),
                                                           encoding="utf-8")
        _sp9_sym = task_queue.draft_dir() / "spfk-symbols.json"
        _, _sp9_problems = task_queue.draft_symbol_table(_SP9_SLUG, ["Fold"], _sp9_sym)
        _sp9 = json.loads(_sp9_sym.read_text(encoding="utf-8"))
        _sp9_by_id = {u["id"]: u for u in _sp9["units"]}
        check("SP9 the symbol-table fold is lossless for pins and heavy-byte for tables: the "
              "stage-2 entry is the table's ONE home (methods/meters/routes/config as plain "
              "lists), the twin stage-1 and stage-3 entries carry a `table_of` pointer instead "
              "of a third copy, every id a session may pin is still present, and the pair law "
              "(z4) is what makes this lossless - a symbol table a session cannot read is "
              "context, a symbol table that reads like the draft is waste",
          _sp9_problems == []
          and _sp9_by_id["T2-960"]["meters"] == ["f.meter"]
          and _sp9_by_id["T2-960"]["routes"] == ["POST /f"]
          and _sp9_by_id["T2-960"]["config"] == ["f.limit"]
          and _sp9_by_id["T2-960"]["methods"] == ["go()"]
          and _sp9_by_id["T1-960"].get("table_of") == "T2-960"
          and _sp9_by_id["T3-960"].get("table_of") == "T2-960"
          and "ast_hints" not in json.dumps(_sp9_by_id["T1-960"])
          and {"T1-960", "T2-960", "T3-960"} <= {u["id"] for u in _sp9["units"]})
        # SP10 (2026-11-20 root fix, AS15's prose law promoted to the machine tier): a
        # scheduled build-manifest adds coordinates to the module's build file, and a module
        # test compile pulls the WHOLE module classpath in every stack (Maven, Gradle, npm,
        # pip alike) - so EVERY stage-1/2 task of the project must reach the manifest
        # through dependsOn, transitively. The gate reads ONLY board structure: the export
        # marker and the dependency closure - zero framework vocabulary.
        _SP10_SLUG = "spo"
        task_queue.clear_drafts(_SP10_SLUG)

        def _sp10_task(tid, stage, deps, export_suffix=""):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[stage], "stage": stage,
                    "dependsOn": list(deps),
                    "path": ("src/test/java/m/GTest.java" if stage == 1
                             else "src/main/java/m/G.java"),
                    "kind": settings.STAGE_KINDS[stage][0], "layer": "domain",
                    "feature": None, "export": "G" + export_suffix, "project": _SP10_SLUG,
                    "intent": f"G stage {stage} obeys the manifest ordering",
                    "ast_hints": {"package": "com.m.spo", "implements": [],
                                  "dependencies": [],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        _sp10_m = task_queue.next_task_id(0)
        _sp10_t1 = task_queue.next_task_id(1)
        _sp10_t2 = task_queue.next_task_id(2)
        _sp10_manifest = {"id": _sp10_m, "targetAgent": "agent-container", "stage": 0,
                          "dependsOn": [], "path": "pom.xml", "kind": "bootstrap",
                          "layer": "root", "feature": None, "export": "build-manifest",
                          "project": _SP10_SLUG, "intent": "Add org.example:starter-x"}
        _sp10_draft = task_queue.draft_path(_SP10_SLUG, "Draft")
        _sp10_draft.write_text(json.dumps([
            _sp10_manifest,
            _sp10_task(_sp10_t1, 1, []),
            _sp10_task(_sp10_t2, 2, [_sp10_t1])]), encoding="utf-8")
        _sp10_rej = task_queue.emit_tasks([str(_sp10_draft)])
        # 2026-11-24 tier split: the BATCH emit wires the missing manifest edge mechanically
        # (a manifest scheduled by a LATER context could never be pinned by the first draft -
        # refusing billed a repair session to type an id into a list), and the emitted record
        # carries the edge; single-file lint still refuses the same shape at drafting time.
        _sp10_wired = None
        for _p in settings.QUEUE_DIR.glob(f"*-{_SP10_SLUG}.json"):
            _rec = json.loads(_p.read_text())
            if _rec.get("id") == _sp10_t1:
                _sp10_wired = _sp10_m in _rec.get("dependsOn", [])
        _sp10_lint = task_queue.lint_draft(_sp10_draft)
        for _q in list(settings.QUEUE_DIR.glob(f"*-{_SP10_SLUG}.json")) + \
                  list(settings.COMPLETE_DIR.glob(f"*-{_SP10_SLUG}.json")):
            _q.unlink()
        # lawful shape: T1 depends on the manifest; T2 reaches it THROUGH T1 - transitive
        _sp10_draft.write_text(json.dumps([
            _sp10_manifest,
            _sp10_task(_sp10_t1, 1, [_sp10_m]),
            _sp10_task(_sp10_t2, 2, [_sp10_t1])]), encoding="utf-8")
        _sp10_ok = task_queue.emit_tasks([str(_sp10_draft)])
        _sp10_draft.unlink(missing_ok=True)
        for _q in list(settings.QUEUE_DIR.glob("*-spo.json")) + \
                  list(settings.COMPLETE_DIR.glob("*-spo.json")):
            _q.unlink()
        check("SP10 the manifest-precedes-compile gate is machine-enforced, each tier with the "
              "remedy its actor can execute (2026-11-20 law; 2026-11-24 tier split): a single-file "
              "lint BEFORE the batch REFUSES a stage-2 with no path to the scheduled "
              "build-manifest naming both ids (drafting-time hygiene the session fixes itself), "
              "while the BATCH emit WIRES the edge mechanically and accepts - the emitted unit "
              "now dependsOn the manifest (the manifest may arrive with a LATER context, so the "
              "first draft could never pin it; the 2026-11-24 batch refused 46 objects into a "
              "billed repair pass to type ids into lists); transitive reach counts (the T2 "
              "reaching the manifest through its T1 accepts), and a project without a manifest "
              "is never touched - the law is board structure, identical for Maven, Gradle, npm "
              "and pip, with no annotation or artifact name anywhere in the check",
          _sp10_rej is None and _sp10_wired
          and _sp10_lint.startswith("ERR") and "build-manifest" in _sp10_lint
          and _sp10_ok is None)
        # SP11 (2026-11-25, PHASE 1.5 coverage wire): the ONE configuration-artifact unit
        # is scheduled by the ROOT pass and its table is COMPLETED by the engine: every
        # path any stage-2 unit of the project tables is copied VERBATIM from the binder
        # into the config unit's ast_hints.config at the batch emit (values included), so
        # no session ever seeds another context's keys and no gaps file exists to patch
        # them. The refusals that remain are the ones Python cannot invent data for: NO
        # config unit at all, and one path with two different values.
        _SP11_SLUG = "spm"
        task_queue.clear_drafts(_SP11_SLUG)

        def _sp11_task(tid, export, cfg=()):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": [],
                    "path": ("src/main/resources/application.yml" if export == "AppConfig"
                             else f"src/main/java/m/{export}.java"),
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain", "feature": None,
                    "export": export, "project": _SP11_SLUG,
                    "intent": (f"{export} seeds the externalized configuration surface."
                               if export == "AppConfig" else
                               f"{export} binds and reads its own tabled property paths."),
                    "ast_hints": {"package": "com.m.spm", "implements": [], "dependencies": [],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [],
                                  "config": [dict(c) for c in cfg]}}

        _sp11_alpha = task_queue.draft_path(_SP11_SLUG, "Alpha")
        _sp11_beta = task_queue.draft_path(_SP11_SLUG, "Beta")
        _sp11_alpha.write_text(json.dumps([
            _sp11_task("T2-756", "AppConfig"),
            _sp11_task("T2-757", "AlphaOne",
                       cfg=[{"path": "telemetry.alpha.rate", "kind": "value",
                             "value": "25"}])]), encoding="utf-8")
        _sp11_beta.write_text(json.dumps([
            _sp11_task("T2-758", "BetaOne",
                       cfg=[{"path": "telemetry.beta.window-seconds", "kind": "value",
                             "value": "60"}])]), encoding="utf-8")
        _sp11_emit = task_queue.emit_draft_batch(_SP11_SLUG, ["Alpha", "Beta"])
        _sp11_host = json.loads((settings.QUEUE_DIR / f"T2-756-{_SP11_SLUG}.json").read_text())
        _sp11_paths = sorted(str(e.get("path")) for e in _sp11_host["ast_hints"]["config"])
        # the refusal shapes: no host at all, and two values for one path
        _SP11b_SLUG = "spn"
        task_queue.clear_drafts(_SP11b_SLUG)
        _sp11n_alpha = task_queue.draft_path(_SP11b_SLUG, "Alpha")
        _sp11n_alpha.write_text(json.dumps([
            _sp11_task("T2-751", "OrphanBinder",
                       cfg=[{"path": "telemetry.orphan.key", "kind": "value"}])]),
            encoding="utf-8")
        __sp11n_alpha_batch = json.loads(_sp11n_alpha.read_text())
        for _t in __sp11n_alpha_batch:
            _t["project"] = _SP11b_SLUG
        _sp11n_alpha.write_text(json.dumps(__sp11n_alpha_batch), encoding="utf-8")
        _sp11n_refused = task_queue.emit_draft_batch(_SP11b_SLUG, ["Alpha"]) or ""
        _SP11c_SLUG = "spr"
        task_queue.clear_drafts(_SP11c_SLUG)
        _sp11c_alpha = task_queue.draft_path(_SP11c_SLUG, "Alpha")
        _sp11c_alpha.write_text(json.dumps([
            _sp11_task("T2-761", "AppConfig"),
            _sp11_task("T2-762", "BinderOne",
                       cfg=[{"path": "telemetry.shared.cap", "kind": "value",
                             "value": "10000"}]),
            _sp11_task("T2-763", "BinderTwo",
                       cfg=[{"path": "telemetry.shared.cap", "kind": "value",
                             "value": "5000"}])]), encoding="utf-8")
        __sp11c_alpha_batch = json.loads(_sp11c_alpha.read_text())
        for _t in __sp11c_alpha_batch:
            _t["project"] = _SP11c_SLUG
        _sp11c_alpha.write_text(json.dumps(__sp11c_alpha_batch), encoding="utf-8")
        _sp11c_refused = task_queue.emit_draft_batch(_SP11c_SLUG, ["Alpha"]) or ""
        check("SP11 config coverage is a WIRE, not a typing job and not a channel: the "
              "batch copies every binder's {path, kind, value} VERBATIM into the ONE "
              "configuration-artifact unit before the joins read it (no session seeds "
              "another context's key, no gaps file patches anything), the batch then "
              "passes with both paths on the emitted config record; a board with bound "
              "paths and NO config unit is refused naming the path and the ROOT pass, "
              "and one path tabled with two different values is refused naming the "
              "conflicting VALUES (rule (l)'s impossible pair made machine-visible by "
              "(z5)'s value field)",
          _sp11_emit is None
          and _sp11_paths == ["telemetry.alpha.rate", "telemetry.beta.window-seconds"]
          and any(str(e.get("path")) == "telemetry.beta.window-seconds"
                  and str(e.get("value")) == "60" for e in _sp11_host["ast_hints"]["config"])
          and "telemetry.orphan.key" in _sp11n_refused
          and "configuration-artifact unit" in _sp11n_refused
          and "telemetry.shared.cap" in _sp11c_refused and "VALUES" in _sp11c_refused,
          f"emit={str(_sp11_emit)[:200]} paths={_sp11_paths} "
          f"orphan={_sp11n_refused[:160]} vals={_sp11c_refused[:200]}")

        # SP12 (2026-11-25 bleeding stop, v6 live): the batch is ONE unit of truth - a
        # record in the FIRST file of the batch may pin an id the LAST file defines. Staging
        # used to validate file-by-file as it loaded, so the forward sibling read
        # "dependsOn T2-038 not resolvable", the rejected record skipped `staged`, the z4
        # mirror and coverage wires skipped IT, its twin then refused as a phantom
        # "delivered" drift, and the repair session answered the ordering artifact by
        # hand-inventing pins into other drafts. Batch-first indexing makes file order
        # incapable of manufacturing refusals.
        _SP12_SLUG = "spf"
        task_queue.clear_drafts(_SP12_SLUG)

        def _sp12_task(tid, export, deps):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": list(deps),
                    "path": f"src/main/java/m/{export}.java",
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain",
                    "feature": None, "export": export, "project": _SP12_SLUG,
                    "intent": f"{export} owns its tabled behavior and pins its producer.",
                    "ast_hints": {"package": "com.m.spf", "implements": [],
                                  "dependencies": [],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        _sp12_scaffold = {"id": "T0-840", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
                          "dependsOn": [], "path": "pom.xml",
                          "kind": settings.STAGE_KINDS[0][0], "layer": "root",
                          "feature": None, "export": "project_scaffold",
                          "project": _SP12_SLUG, "intent": "Generate the project root"}
        _sp12_gate = _sp12_task("T2-841", "Gate", ["T0-840", "T2-842"])
        _sp12_gate["ast_hints"]["dependencies"] = [{"type": "Controller", "task_id": "T2-842"}]
        _sp12_a = task_queue.draft_path(_SP12_SLUG, "Alpha")
        _sp12_b = task_queue.draft_path(_SP12_SLUG, "Beta")
        _sp12_a.write_text(json.dumps([_sp12_scaffold, _sp12_gate]), encoding="utf-8")
        _sp12_b.write_text(json.dumps([_sp12_task("T2-842", "Controller", ["T0-840"])]),
                           encoding="utf-8")
        _sp12_emit = task_queue.emit_draft_batch(_SP12_SLUG, ["Alpha", "Beta"])
        check("SP12 batch-first indexing: a draft that pins an id its SIBLING file (staged "
              "later in the same batch) defines resolves - file order cannot manufacture "
              "'not resolvable' refusals, the rejected-record cascade (skipped mirror, "
              "phantom twin-drift, hand-invented repair pins) is structurally dead, and the "
              "batch emits clean",
          _sp12_emit is None
          and (settings.QUEUE_DIR / f"T2-841-{_SP12_SLUG}.json").is_file()
          and (settings.QUEUE_DIR / f"T2-842-{_SP12_SLUG}.json").is_file(),
          str(_sp12_emit)[:260])

        # SP13/SH8 (2026-11-25 task audit): the classes the batch structurally could not
        # see - a pin without its dependsOn edge, a request-path slice naming no isolation
        # choice - are now a wire and a lint refusal, and the map + brief carry the law
        # sentence. SP13 pins the wire; SH8 pins the refusal; the carrier sentences are
        # pinned in the skills suite.
        _SP13_SLUG = "spg"
        task_queue.clear_drafts(_SP13_SLUG)
        _sp13_alpha = task_queue.draft_path(_SP13_SLUG, "Alpha")
        _sp13_beta = task_queue.draft_path(_SP13_SLUG, "Beta")

        def _sp13_rec(tid, export, deps=(), pins=()):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": list(deps),
                    "path": f"src/main/java/m/{export}.java",
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain",
                    "feature": None, "export": export, "project": _SP13_SLUG,
                    "intent": f"{export} owns its tabled behavior.",
                    "ast_hints": {"package": "com.m.spg", "implements": [],
                                  "dependencies": [{"type": t, "task_id": p} for t, p in pins],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        # Beta drafted FIRST in its file, pinning a producer that only Alpha's later file
        # defines AND omitting the edge - the exact v7 T2-005 shape
        _sp13_beta.write_text(json.dumps([_sp13_rec("T2-851", "Consumer",
                                                    pins=[("Facade", "T2-850")])]),
                              encoding="utf-8")
        _sp13_alpha.write_text(json.dumps([_sp13_rec("T2-850", "Facade")]), encoding="utf-8")
        _sp13_reason = task_queue.emit_draft_batch(_SP13_SLUG, ["Alpha", "Beta"])
        _sp13_written = json.loads((settings.QUEUE_DIR / f"T2-851-{_SP13_SLUG}.json").read_text())
        check("SP13 pin-edge closure is a WIRE: a stage-2 that pins a producer without the "
              "dependsOn edge gets the edge appended mechanically at the batch (and at claim), "
              "disclosed like every other mechanical join - the payload contract's 'the "
              "producer must also be in dependsOn' survived three carriers and no gate, and "
              "the v7 audit found the missed edge shipping (2026-11-25)",
          _sp13_reason is None and "T2-850" in [str(d) for d in _sp13_written["dependsOn"]],
          str(_sp13_reason)[:200])
        for _q in list(settings.QUEUE_DIR.glob(f"*-{_SP13_SLUG}.json")):
            _q.unlink()
        task_queue.clear_drafts(_SP13_SLUG)

        _SH8_SLUG = "shy8"
        task_queue.clear_drafts(_SH8_SLUG)
        _sh8_draft = task_queue.draft_path(_SH8_SLUG, "Solo")

        def _sh8_slice(intent):
            return [{"id": "T1-860", "targetAgent": settings.STAGE_AGENTS[1], "stage": 1,
                     "dependsOn": [], "path": "src/test/java/m/SliceTest.java",
                     "kind": settings.STAGE_KINDS[1][0], "layer": "interface",
                     "feature": None, "export": "SliceTest", "project": _SH8_SLUG,
                     "intent": intent,
                     "ast_hints": {"package": "com.m.shy8", "implements": [],
                                   "dependencies": [],
                                   "methods": [{"signature": "go()", "returns": "void"}],
                                   "meters": [],
                                   "routes": [{"method": "POST", "path": "/sh",
                                              "duty": "serves"}],
                                   "config": []}},
                    {"id": "T2-860", "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                     "dependsOn": ["T1-860"], "path": "src/main/java/m/Controller.java",
                     "kind": settings.STAGE_KINDS[2][0], "layer": "interface",
                     "feature": None, "export": "Controller", "project": _SH8_SLUG,
                     "intent": "Controller answers POST /sh and appends the durable row.",
                     "ast_hints": {"package": "com.m.shy8", "implements": [],
                                   "dependencies": [],
                                   "methods": [{"signature": "go()", "returns": "void"}],
                                   "meters": [],
                                   "routes": [{"method": "POST", "path": "/sh",
                                              "duty": "serves"}],
                                   "config": []}}]

        _sh8_draft.write_text(json.dumps(_sh8_slice(
            "End-to-end request-path slice drives POST /sh and asserts the appended row "
            "and the counted meter.")), encoding="utf-8")
        _sh8_lint = task_queue.lint_draft(str(_sh8_draft))
        _sh8_draft.write_text(json.dumps(_sh8_slice(
            "End-to-end request-path slice drives POST /sh; each case seeds a UNIQUE "
            "device id and asserts only its own appended row.")), encoding="utf-8")
        _sh8_lint_ok = task_queue.lint_draft(str(_sh8_draft))
        _sh8_noname = task_queue.lint_draft(str(task_queue.draft_path(_SH8_SLUG, "Ghost")))
        task_queue.clear_drafts(_SH8_SLUG)
        check("SH8 the slice isolation law has its machine leg at LINT: a stage-1 that "
              "spells a slice marker without naming UNIQUE identity / RELATIVE delta / "
              "CLEANUP is refused with the exact choice sentence (naming one passes); a "
              "draft with no slice is untouched by the check; and a missing file stays a "
              "clean refusal",
          _sh8_lint.startswith("ERR") and "isolation choice" in _sh8_lint
          and "UNIQUE" in _sh8_lint and _sh8_lint_ok.startswith("LINT-CLEAN")
          and _sh8_noname.startswith("ERR"), f"{_sh8_lint[:200]} | {_sh8_lint_ok[:120]}")

        # SP14 (2026-11-25 bleeding stop): the engine injects the domain's REAL slug into
        # the worked example. The static exemplar's fake `"project": "telemetry"` was
        # copied faithfully by live sessions, each then burning sed/edit rounds (and a
        # whole repair session) rewriting the field - a placeholder a session cannot know
        # belongs to the engine, printed exactly like every other concrete.
        _sp14_real = prompts._resolved_stack_skills
        _sp14_root = settings.ROOT
        prompts._resolved_stack_skills = lambda slug: (
            [".opencode/skills/tech-stack/java-springboot3/SKILL.md"], None, None)
        settings.ROOT = SEC_REPO  # the example is read from the REAL skill tree
        try:
            _sp14_out = prompts.worked_draft_example("spexample")
        finally:
            settings.ROOT = _sp14_root
            prompts._resolved_stack_skills = _sp14_real
        check("SP14 worked_draft_example prints the domain's slug: every record's `project` "
              "is the real slug at brief-build time, the fake exemplar slug never reaches a "
              "session, and the example still parses as the two-unit owner+consumer pair",
          '"project": "spexample"' in _sp14_out and '"project": "telemetry"' not in _sp14_out
          and _sp14_out.count('"n": 21') == 1 and _sp14_out.count('"n": 22') == 1,
          _sp14_out[:160])
        # SP18 (2026-12-03 live deadlock): the strategy's stack table was read by three
        # separate call sites, each tolerating its own spellings, and none accepted `stack` -
        # the key the model actually wrote. The engine therefore saw NO stack on a strategy
        # that named Java 21 / Spring Boot 3.4.0, the planner brief resolved no tech-stack
        # skill, and the wave refused to draft. One accessor now; this pin holds both halves:
        # tolerant of spelling, and still empty when the plan really names no stack.
        _sp18 = {}
        for _stk_slug, _payload in (("stk1", {"tech_stack": {"language": "Java 21"}}),
                                    ("stk2", {"stack": {"language": "Python 3.12"}}),
                                    ("stk3", {}),
                                    ("stk4", {"tech stack": {"language": "TypeScript 5"}})):
            _doc = {"slug": _stk_slug, "report_type": "execution-strategy",
                    "schema_version": "1.0", "bounded_contexts": ["C"], "layers": ["domain"],
                    "surfaces": [], "modules": [], "persistence": {}, "observability": {},
                    "build_order": []}
            _doc.update(_payload)
            _sp18_path = settings.COMPLETE_DIR / f"execution-strategy-{_stk_slug}.json"
            _sp18_path.write_text(json.dumps(_doc), encoding="utf-8")
            _saved_root = settings.ROOT
            settings.ROOT = SEC_REPO          # the skill tree is the real repo's
            try:
                _docs, _cp, _tb = prompts._resolved_stack_skills(_stk_slug)
            finally:
                settings.ROOT = _saved_root
            _sp18[_stk_slug] = (ddd.stack_table(ddd.strategy_for(_stk_slug)).get("language"),
                                tasks_mod.strategy_language(_stk_slug), bool(_docs), bool(_cp))
            _sp18_path.unlink()
        check("SP18 the stack table has ONE reader and survives the plan's spelling: a strategy "
              "written with tech_stack, with stack, or with 'tech stack' all resolve a language, "
              "a skill document and an architect counterpart - while a strategy that names no "
              "stack at all resolves nothing and the language-keyed rules skip exactly as before "
              "(no invented default)",
          _sp18["stk1"][0] == "Java 21" and _sp18["stk1"][1] == "java"
          and _sp18["stk1"][2] and _sp18["stk1"][3]
          and _sp18["stk2"][0] == "Python 3.12" and _sp18["stk2"][1] == "python"
          and _sp18["stk2"][2]
          and _sp18["stk4"][1] == "typescript" and _sp18["stk4"][2]
          and _sp18["stk3"] == (None, "", False, False),
          str(_sp18)[:400])
        # SP18b: the GATE and the READERS must agree (2026-12-03: a first version of the new
        # strategy gate demanded a `tech_stack` TABLE while every reader still accepted the
        # pre-split top-level `language` - it would have made legal plans unlawful and parked
        # the wave on its own gate). One accessor, asserted from both ends.
        _sp18b = {}
        for _stk_slug, _payload in (("stk5", {"language": "Java 21"}),
                                    ("stk6", {"tech_stack": {"language": "Kotlin 2"}}),
                                    ("stk7", {"language": "   "})):
            _doc = {"slug": _stk_slug, "report_type": "execution-strategy",
                    "schema_version": "1.0", "bounded_contexts": ["C"], "layers": ["domain"],
                    "surfaces": [{"name": "s in", "kind": "http", "context": "C",
                                  "operations": ["POST"], "method": "POST", "path": "/s"}],
                    "modules": [], "persistence": {}, "observability": FULL_FLOOR,
                    "build_order": [], "risks": []}
            _doc.update(_payload)
            _p = settings.COMPLETE_DIR / f"execution-strategy-{_stk_slug}.json"
            _p.write_text(json.dumps(_doc), encoding="utf-8")
            _saved_root = settings.ROOT
            settings.ROOT = SEC_REPO
            try:
                _sp18b[_stk_slug] = (ddd.validate_strategy(_stk_slug),
                                     ddd.stack_terms(_doc)[0],
                                     bool(prompts._resolved_stack_skills(_stk_slug)[0]))
            finally:
                settings.ROOT = _saved_root
            _p.unlink()
        check("SP18b the strategy gate asks for exactly what the readers use and no more: a "
              "legacy top-level `language` stays LAWFUL and still resolves a tech-stack skill, a "
              "`tech_stack.language` does the same, and a blank language is REFUSED naming the "
              "field to fix - the gate never outstricts the code it protects (no framework is "
              "demanded: it only unlocks the mapping tables)",
          _sp18b["stk5"][0] is None and _sp18b["stk5"][1] == "Java 21" and _sp18b["stk5"][2]
          and _sp18b["stk6"][0] is None and _sp18b["stk6"][1] == "Kotlin 2"
          and not _sp18b["stk6"][2]
          and _sp18b["stk7"][0] is not None and "language" in _sp18b["stk7"][0],
          str(_sp18b)[:300])


        # SP15 (2026-11-25 robustness primitives R1/R2/R3/R4): the four behaviors that
        # make a fresh launch unable to die from LAST launch's damage, from clock luck,
        # from whole-domain repair churn, or from hand-typed boilerplate.
        _SP15_SLUG = "spq"
        _sp15_dir = settings.COMPLETE_DIR
        _sp15_strategy = _sp15_dir / f"execution-strategy-{_SP15_SLUG}.json"
        _sp15_good = json.dumps({"slug": _SP15_SLUG, "language": "Java 21",
                                  "bounded_contexts": ["Alpha"],
                                 "surfaces": [{"name": "in", "kind": "http",
                                                "context": "Alpha", "method": "POST",
                                                "path": "/q", "operations": ["accept"]}],
                                 "observability": {"correlation_key": "c",
                                                   "step_logs": ["s"], "audit_trail": ["a"],
                                                   "metrics": [], "export": "file"},
                                 "rules": [], "contexts_without_inbound": []})
        _sp15_strategy.write_text(_sp15_good, encoding="utf-8")
        task_queue.snapshot_plan_inputs(_SP15_SLUG)
        _bad = json.loads(_sp15_good)
        _bad["surfaces"][0]["invented_key"] = "session restructured phase 1"
        _sp15_strategy.write_text(json.dumps(_bad), encoding="utf-8")
        _sp15_restored, _ = task_queue.verify_plan_inputs(_SP15_SLUG)
        _sp15_is_good = json.loads(_sp15_strategy.read_text()) == json.loads(_sp15_good)
        _lawful = json.loads(_sp15_good)
        _lawful["surfaces"][0]["operations"] = ["accept, consumed out-of-process by analytics"]
        _sp15_strategy.write_text(json.dumps(_lawful), encoding="utf-8")
        _, _sp15_amended = task_queue.verify_plan_inputs(_SP15_SLUG)
        _sp15_text_kept = "out-of-process" in _sp15_strategy.read_text()
        _sp15_strategy.write_text(_sp15_good, encoding="utf-8")

        # R3 routing
        _sp15_a = task_queue.draft_path(_SP15_SLUG, "Alpha")
        _sp15_b = task_queue.draft_path(_SP15_SLUG, "Beta")
        _sp15_a.write_text(json.dumps([{"id": "T2-901", "project": _SP15_SLUG, "stage": 2}]),
                           encoding="utf-8")
        _sp15_b.write_text(json.dumps([{"id": "T2-902", "project": _SP15_SLUG, "stage": 2}]),
                           encoding="utf-8")
        _sp15_routed, _scope = task_queue.route_refusals(
            "\n".join(["ERR [T2-901]: bad thing one", "   detail belongs to Alpha",
                        "ERR [T2-902]: bad thing two",
                        "ERR [spq]: domain-wide step log 'z' claimed by NO stage-2 unit",
                        "ERR [T2-999]: unknown id is nobody's draft blame"]),
            _SP15_SLUG, ["Alpha", "Beta"])

        # R4 completion at claim: T1 without a table, no T3 at all
        _sp15c = task_queue.draft_path(_SP15_SLUG, "Alpha")
        _sp15c.write_text(json.dumps([
            {"id": "T1-903", "project": _SP15_SLUG, "stage": 1,
             "targetAgent": settings.STAGE_AGENTS[1], "dependsOn": [],
             "path": "src/test/java/m/DoneTest.java", "kind": "test", "layer": "domain",
             "feature": None, "export": "DoneTest", "intent": "tests the tabled contract"},
            {"id": "T2-903", "project": _SP15_SLUG, "stage": 2,
             "targetAgent": settings.STAGE_AGENTS[2], "dependsOn": ["T1-903"],
             "path": "src/main/java/m/Done.java", "kind": "code", "layer": "domain",
             "feature": None, "export": "Done",
             "intent": "Done owns its tabled behavior and nothing else.",
             "ast_hints": {"package": "m", "implements": [], "dependencies": [],
                           "methods": [{"signature": "go()", "returns": "void"}],
                           "meters": [], "routes": [], "config": []}}]), encoding="utf-8")
        _sp15_cp, _ = task_queue.claim_draft(_SP15_SLUG, "Alpha")
        _sp15_claimed = json.loads(_sp15c.read_text())
        _sp15_fams = {t["id"]: t for t in _sp15_claimed}
        check("SP15 the four robustness primitives hold at the unit tier: an UNLAWFUL "
              "input mutation is restored to the snapshot (and the file is phase-1 bytes "
              "again), a LAWFUL text amendment survives verify and is reported as amended; "
              "refusals route to the owning draft file, unknown ids and domain-wide lines "
              "go to the domain bucket; claim COMPLETES a board draft - T1's table mirrored "
              "from T2, the missing T3 issued with the code path - and STAMPS the hash "
              "sidecar that makes freshness a content property, not a clock race",
          _sp15_restored == [f"execution-strategy-{_SP15_SLUG}.json"] and _sp15_is_good
          and _sp15_amended and _sp15_text_kept
          and _sp15_routed.get("Alpha") and _sp15_routed.get("Beta")
          and len(_sp15_routed.get("domain", [])) == 2
          and _sp15_cp == []
          and "T3-903" in _sp15_fams
          and _sp15_fams["T1-903"].get("ast_hints") == _sp15_fams["T2-903"]["ast_hints"]
          and _sp15_fams["T3-903"]["kind"] == "refactor"
          and task_queue.draft_meta_path(_SP15_SLUG, "Alpha").is_file()
          and task_queue.draft_is_fresh(_SP15_SLUG, "Alpha"),
          f"restored={_sp15_restored} good={_sp15_is_good} amended={_sp15_amended} "
          f"routed={_sp15_routed} claim={_sp15_cp} ids={sorted(_sp15_fams)}")
        _sp15_strategy.unlink(missing_ok=True)
        task_queue.clear_drafts(_SP15_SLUG)
        (settings.BLACKBOARD / "snapshots" / f"{_SP15_SLUG}-plan-inputs.json").unlink(missing_ok=True)
        # SP16 (2026-11-25 verdict-contract redesign O1-O5): the orchestrator stopped
        # being a semantic recovery layer. The law: every decision that can bill a token
        # binds ONLY to typed verdict fields, registry lookups, or filesystem facts.
        # Prose survives for display (_blame_lines, coder feedback digest) - never blame.

        # O1: the tool stamps the schema; the engine's phrase tables are DEAD TEXT.
        # Behavior doors (fixtures A19/A23/A25/C1-C3 already prove the typed read):
        # a pre-schema memo and a pre-schema wave are refused, never re-decided.
        _sp16_task = task(tid="T2-960", export="Door", project="sp16")
        test_gate._write_memo(_sp16_task, "red", {"status": "compile_error", "exit_code": 1,
                                                  "failures": [], "counts": {}})
        _sp16_unversioned_dropped = test_gate._read_memo(_sp16_task) is None
        test_gate._write_memo(_sp16_task, "red", {"verdict_version": 2, "status": "compile_error",
                                                  "exit_code": 1, "failures": [], "counts": {}})
        _sp16_versioned_kept = test_gate._read_memo(_sp16_task) is not None

        # O2: an ambiguous selector->class join (unit_match without a class_key) falls to
        # the scoped build - the engine may NOT fuzzy-match a stem to force an answer.
        _sp16_calls = []
        _sp16_real = test_gate._tool_result
        def _sp16_fake(root, command, timeout):
            _sp16_calls.append(command)
            return {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                    "classes": {"a.AmbTest": "failed", "b.AmbTest2": "failed"},
                    "unit_match": {"selector": "Amb", "class_key": None, "candidates": 2},
                    "missing_symbols": [], "failures": [], "counts": {}, "excerpt": []}
        test_gate._tool_result = _sp16_fake
        try:
            _sp16_ambiguous = test_gate.wave_gate_verdict(
                task(tid="T2-961", project="sp16b"), "./mvnw -Dtest=Amb test")
        finally:
            test_gate._tool_result = _sp16_real

        check("SP16 the verdict-contract doors are BEHAVIORAL: a pre-schema memo is "
              "refused while a v2 memo replays, and an ambiguous typed selector falls "
              "to the scoped build instead of a stem guess. (The former source-list "
              "clauses - deleted phrase tables, tool grammar presence - are retired per "
              "the contract-only rule: the tool's grammar belongs to the skill suite's "
              "executed tests, and these doors belong to the engine.)",
          _sp16_unversioned_dropped and _sp16_versioned_kept
          and _sp16_ambiguous is None
          and len(_sp16_calls) >= 1
          and any("test" in (c if isinstance(c, str) else " ".join(map(str, c)))
                  for c in _sp16_calls),
          f"unversioned={_sp16_unversioned_dropped} versioned={_sp16_versioned_kept} "
          f"ambiguous={_sp16_ambiguous} calls={len(_sp16_calls)}")

        # SP17 (2026-11-25 cold6 audit, DC closure): the security gate must PROVE that a
        # PII data class whose masking posture promises work is discharged by a duty.
        # The live board was lawful but UNCHECKED - duties closed every DC row through
        # `covers` by convention; one spec regeneration that drops a covers list loses
        # a redaction obligation silently. Convention is not a contract.
        _sp17_orig = SEC_FILE.read_text(encoding="utf-8")
        try:
            _sp17_spec = json.loads(_sp17_orig)
            _sp17_spec["data_classification"] = list(_sp17_spec.get("data_classification") or [])
            _sp17_spec["data_classification"].append({
                "id": "DC-90", "concept": "Device Credential", "pii": True, "class": "confidential",
                "fields": ["credential"], "at_rest": "encrypted", "in_transit": "TLS",
                "retention": "operator-defined", "deletion": "operator-defined",
                "masking": "partial", "log_visibility": "masked", "export_visibility": "masked",
                "error_visibility": "code-only", "reason": "pin"})
            SEC_FILE.write_text(json.dumps(_sp17_spec), encoding="utf-8")
            _sp17_unclaimed = str(ddd.validate_security_spec(SEC_SLUG) or "")
            # claim it the lawful way: an existing duty adds the class to its `covers`
            for d in _sp17_spec["duties"]:
                if str(d.get("spec_ref")) == "AZ-01":
                    d["covers"] = list(d.get("covers") or []) + ["DC-90"]
                    break
            SEC_FILE.write_text(json.dumps(_sp17_spec), encoding="utf-8")
            _sp17_after = str(ddd.validate_security_spec(SEC_SLUG) or "")
            # masking 'none' is a SELF-DECIDED posture - no duty needed
            for d in _sp17_spec["duties"]:
                if "DC-90" in (d.get("covers") or []):
                    d["covers"] = [c for c in d["covers"] if c != "DC-90"]
            _sp17_spec["data_classification"][-1]["masking"] = "none"
            SEC_FILE.write_text(json.dumps(_sp17_spec), encoding="utf-8")
            _sp17_none = str(ddd.validate_security_spec(SEC_SLUG) or "")
        finally:
            SEC_FILE.write_text(_sp17_orig, encoding="utf-8")
        _sp17_clean = ddd.validate_security_spec(SEC_SLUG)
        check("SP17 the PII-masking duty-closure is a MACHINE edge, not convention: a "
              "data_classification row with pii=True and masking 'partial' claimed by no "
              "duty is REFUSED naming the row and the remedy, the identical row claimed "
              "through a duty's `covers` passes, masking 'none' is a self-decided posture "
              "needing no duty, and the fixture is restored pristine afterward",
          "DC-90" in _sp17_unclaimed and "discharged by no duty" in _sp17_unclaimed.lower()
          and "DC-90" not in _sp17_after and _sp17_after != _sp17_unclaimed
          and "DC-90" not in _sp17_none and _sp17_clean is None,
          f"unclaimed={'DC-90' in _sp17_unclaimed} claimed={'DC-90' not in _sp17_after} "
          f"none={'DC-90' not in _sp17_none} restored={_sp17_clean}")
        # SP19 (2026-11-25 cold6 audit, z7 budget-assertion closure): the performance
        # spec's measurement blocks are machine-readable promises - kind + assertion
        # text per budget. Enforcement was joined to stage-2 units; the ASSERTION tier
        # had no law, and the cold6 board proved two limits (PB-05 append batch,
        # PB-06 page size) asserted by no frozen test at all. The join now refuses that
        # at both tiers: inside the drafting session (lint, named by the enforcing unit)
        # and at the batch.
        _sp19_slug = "spn"
        (settings.COMPLETE_DIR / f"performance-spec-{_sp19_slug}.json").write_text(json.dumps({
            "report_type": "performance-spec", "slug": _sp19_slug, "schema_version": 1,
            "workload": [{"surface": "ingress inbound", "expected": "1k/s"}],
            "budgets": [{"id": "PB-01", "target": "batch size", "limit": "at most 100",
                         "capability": "batch-load",
                         "measurement": {"kind": "deterministic-count",
                                         "assertion": "records per write never exceed limit"}}],
            "risks": [], "open_questions": [], "assumptions": [], "invariants": [],
            "duties": [], "metadata": {}}), encoding="utf-8")
        _sp19_unasserted = [
            {"id": "T2-940", "stage": 2, "project": _sp19_slug, "kind": "code", "layer": "domain",
             "export": "BatchWriter", "path": "src/main/java/x/BatchWriter.java",
             "intent": "PB-01 batch writer: writes at most 100 records per call.",
             "dependsOn": ["T1-940"]},
            {"id": "T1-940", "stage": 1, "project": _sp19_slug, "kind": "test", "layer": "domain",
             "export": "BatchWriterTest", "path": "src/test/java/x/BatchWriterTest.java",
             "intent": "writes rows and reads them back", "dependsOn": []}]
        _sp19_err = task_queue._perf_budget_closure_errors(_sp19_slug, _sp19_unasserted, {})
        _sp19_asserted = [dict(r) for r in _sp19_unasserted]
        _sp19_asserted[1]["intent"] = ("BatchWriterTest proves the bound PB-01: records per write "
                                       "never exceed 100 (deterministic count)")
        _sp19_ok = task_queue._perf_budget_closure_errors(_sp19_slug, _sp19_asserted, {})
        _sp19_scaffold = [{"id": "T0-941", "stage": 0, "project": _sp19_slug, "kind": "bootstrap",
                           "layer": "root", "export": task_queue.SCAFFOLD_EXPORT,
                           "path": "pom.xml", "intent": "Generate the spn root",
                           "dependsOn": []}]
        _sp19_scaffold_index = {r["id"]: r for r in _sp19_scaffold}
        # 2026-12-03: the emit tier lacked the lint tier's "nothing enforces it yet" guard, so
        # a stage-0-only batch was refused for a test only the planner can schedule - the
        # strategy architect could never mint T0 and the board deadlocked at stage 0.
        _sp19_stage0 = task_queue._perf_budget_closure_errors(
            _sp19_slug, _sp19_scaffold, _sp19_scaffold_index)
        _sp19_after = task_queue._perf_budget_closure_errors(
            _sp19_slug, _sp19_unasserted, _sp19_scaffold_index)
        check("SP19 z7 budget-assertion closure bites at both tiers: a spec-tabled "
              "measurement enforced by a stage-2 unit but cited by no stage-1 is refused "
              "naming the enforcing id, the measurement kind and assertion, and the twin "
              "test citing the PB id passes; the whole-board (emit) pool extends to every "
              "drafted record, so a budget asserted in ANY context's tests is closed - and a "
              "batch with no stage-2 enforcer anywhere is NOT refused (the scaffold must be "
              "mintable), while the same unasserted pair refuses again the moment the "
              "enforcer joins",
          len(_sp19_err) == 1 and "T2-940" in _sp19_err[0] and "PB-01" in _sp19_err[0]
          and "deterministic-count" in _sp19_err[0] and _sp19_ok == []
          and _sp19_stage0 == [] and len(_sp19_after) == 1,
          f"err={_sp19_err[:1]} ok={_sp19_ok} stage0={_sp19_stage0} after={len(_sp19_after)}")
        (settings.COMPLETE_DIR / f"performance-spec-{_sp19_slug}.json").unlink()


        # SH (2026-11-25 bottleneck pass): the HYDRATE tier - sessions REFERENCE shared
        # facts (uses_meters / uses_routes / uses_config / claims_steps / root_gate) and the
        # engine tables the canonical entries at claim; an unresolvable reference dies at
        # lint naming the closest tabled spelling, never in a billed repair guess.
        _SH_SLUG = "shy"
        task_queue.clear_drafts(_SH_SLUG)
        _sh_strategy = settings.COMPLETE_DIR / f"execution-strategy-{_SH_SLUG}.json"
        _sh_strategy.write_text(json.dumps({
            "slug": _SH_SLUG,
            "surfaces": [
                {"name": "ingress inbound", "context": "Alpha", "kind": "http",
                 "method": "POST", "path": "/ing"},
                {"name": "stream inbound", "context": "Beta", "kind": "http",
                 "method": "GET", "path": "/stream"}],
            "observability": {"correlation_key": "cid",
                              "step_logs": ["packet received"],
                              "audit_trail": ["actor/outcome"],
                              "metrics": [{"name": "shy.received"}],
                              "export": "file"}}), encoding="utf-8")
        settings.QUEUE_DIR.joinpath("T0-734-shy.json").write_text(json.dumps(
            {"id": "T0-734", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
             "dependsOn": [], "path": "pom.xml",
             "kind": settings.STAGE_KINDS[0][0], "layer": "root", "feature": None,
             "export": "scaffold", "project": _SH_SLUG,
             "intent": "Generate the project root"}))

        def _sh_unit(n, export, layer, t_intent, c_intent, hints, refs=None):
            code = {"path": f"src/main/java/m/{export}.java", "export": export,
                    "intent": c_intent, "ast_hints": hints}
            code.update(refs or {})
            return {"n": n, "project": _SH_SLUG, "layer": layer, "feature": None,
                    "dependsOn": {"test": ["T0-734"], "code": ["T0-734"]},
                    "test": {"path": f"src/test/java/m/{export}Test.java",
                             "export": f"{export}Test", "intent": t_intent},
                    "code": code}

        def _sh_hints(deps=None, meters=None, routes=None):
            return {"package": "com.m.shy", "implements": [],
                    "dependencies": deps or [],
                    "methods": [{"signature": "go()", "returns": "void"}],
                    "meters": meters or [], "routes": routes or [], "config": []}

        _sh_alpha = task_queue.draft_path(_SH_SLUG, "Alpha")
        _sh_alpha.write_text(json.dumps([
            _sh_unit(735, "Facade", "infrastructure",
                     "FacadeTest proves the tabled contract both ways",
                     "Facade owns its tabled behavior and nothing else.",
                     _sh_hints(meters=[{"name": "shy.received", "duty": "owns"}])),
            _sh_unit(736, "Admission", "infrastructure",
                     "AdmissionTest proves the tabled contract both ways",
                     "Admission owns its tabled behavior and nothing else.",
                     _sh_hints(deps=[{"type": "Facade", "task_id": "T2-735"}]),
                     refs={"uses_meters": ["shy.received"],
                           "uses_routes": ["GET /stream"],
                           "claims_steps": ["packet received"],
                           "root_gate": True})]), encoding="utf-8")
        _sh_beta = task_queue.draft_path(_SH_SLUG, "Beta")
        _sh_beta.write_text(json.dumps([
            _sh_unit(737, "Stream", "interface",
                     "End-to-end request-path slice drives GET /stream and asserts the "
                     "durable effect",
                     "Stream owns its tabled behavior and nothing else.",
                     _sh_hints(deps=[{"type": "Admission", "task_id": "T2-736"}],
                               routes=[{"method": "GET", "path": "/stream",
                                        "duty": "serves"}]))]), encoding="utf-8")
        _sh_alpha2 = json.loads(_sh_alpha.read_text())
        _sh_alpha2.append(_sh_unit(738, "Ingress", "interface",
                                   "IngressTest proves the tabled contract both ways",
                                   "Ingress owns its tabled behavior and nothing else.",
                                   _sh_hints(routes=[{"method": "POST", "path": "/ing",
                                                      "duty": "serves"}])))
        _sh_alpha.write_text(json.dumps(_sh_alpha2), encoding="utf-8")
        _sh_lint = task_queue.lint_draft(str(_sh_alpha))
        _sh_claims = task_queue.claim_draft(_SH_SLUG, "Alpha")
        _sh_beta_claim = task_queue.claim_draft(_SH_SLUG, "Beta")
        _sh_after = json.loads(_sh_alpha.read_text())
        _sh_guard = [t for t in _sh_after if t["id"] == "T2-736"][0]
        _sh_twin = [t for t in _sh_after if t["id"] == "T1-736"][0]
        _sh_emit = task_queue.emit_draft_batch(_SH_SLUG, ["Alpha", "Beta"])

        _SH2_SLUG = "shz"
        task_queue.clear_drafts(_SH2_SLUG)
        (settings.COMPLETE_DIR / f"execution-strategy-{_SH2_SLUG}.json").write_text(
            json.dumps({"slug": _SH2_SLUG, "surfaces": [],
                        "observability": {"correlation_key": "cid",
                                          "step_logs": ["packet received"],
                                          "audit_trail": ["a"],
                                          "metrics": [{"name": "shy.received"}],
                                          "export": "file"}}), encoding="utf-8")
        _sh2_draft = task_queue.draft_path(_SH2_SLUG, "Solo")
        _sh2_draft.write_text(json.dumps([_sh_unit(
            738, "Drifter", "infrastructure",
            "DrifterTest proves the drift refusal",
            "Drifter references two facts nobody owns.",
            {"package": "com.m.shz", "implements": [], "dependencies": [],
             "methods": [{"signature": "go()", "returns": "void"}],
             "meters": [], "routes": [], "config": []},
            refs={"uses_meters": ["shy.rejected"],
                  "claims_steps": ["packet recived"]})]), encoding="utf-8")
        _sh2_lint = task_queue.lint_draft(str(_sh2_draft))

        _sh3_path = task_queue.draft_path(_SH_SLUG, "Gamma")
        _sh3_path.write_text(json.dumps([_sh_unit(
            739, "Gate", "infrastructure",
            "GateTest proves the second gate refuses",
            "A second gate collides with the ONE gate law.",
            _sh_hints(), refs={"root_gate": True})]), encoding="utf-8")
        _sh3_problems, _ = task_queue.claim_draft(_SH_SLUG, "Gamma")

        check("SH1 the hydrate tier works end-to-end: references pass LINT-CLEAN; claim "
              "hydrates the canonical entries - the meter from the owner's spelling, the "
              "sibling context's route from the strategy surface table, the step log "
              "VERBATIM from the floor, BOTH root addresses from the composition-root "
              "table - the shorthand keys are gone from the claimed bytes, the T1 twin "
              "carries the identical table (z4 by construction), root_gate STAYS as the "
              "machine marker, and the batch emit of both contexts passes every literal "
              "join",
          _sh_lint.startswith("LINT-CLEAN")
          and _sh_claims[0] == [] and _sh_beta_claim[0] == []
          and all(k not in _sh_guard for k in ("uses_meters", "uses_routes",
                                               "claims_steps"))
          and {"name": "shy.received", "duty": "uses"} in _sh_guard["ast_hints"]["meters"]
          and {"method": "GET", "path": "/stream", "duty": "uses"}
              in _sh_guard["ast_hints"]["routes"]
          and {"method": "POST", "path": "/ing", "duty": "uses"}
              in _sh_guard["ast_hints"]["routes"]
          and _sh_guard["observability"]["step_logs"] == ["packet received"]
          and _sh_guard.get("root_gate") is True
          and _sh_twin["ast_hints"] == _sh_guard["ast_hints"]
          and _sh_emit is None,
          f"lint={_sh_lint[:160]} claims={_sh_claims} beta={_sh_beta_claim} "
          f"emit={str(_sh_emit)[:220]}")
        check("SH2 an unresolvable reference is a deterministic lint refusal naming the "
              "closest tabled spelling - the drift the repair rounds used to pay for is "
              "refused BEFORE any claim",
          _sh2_lint.startswith("ERR") and "shy.rejected" in _sh2_lint
          and "closest" in _sh2_lint.lower() and "packet" in _sh2_lint,
          _sh2_lint[:300])
        check("SH3 ONE GATE PER ROOT is machine-checked by the marker: a second root_gate "
              "unit is refused naming the first, so no session can install two root-wide "
              "admissions (the v4 fatal, closed by the data path rather than by prose)",
          any("root gate" in str(p) and "T2-736" in str(p) for p in _sh3_problems),
          str(_sh3_problems)[:300])

        for _sp_p in (_sp_alpha, _sp_beta, _sp_fwd, _sp_ok, _sp_symbols_path,
                      _sp_eps, _sp_zeta, _sp_twin, _sp_syms2_path,
                      _sp8_strategy, _sp8_draft,
                      task_queue.draft_path(_SP9_SLUG, "Fold"), _sp9_sym,
                      _sh_alpha, _sh_beta, _sh_strategy, _sh2_draft,
                      _sh3_path, settings.QUEUE_DIR / "T0-734-shy.json",
                      settings.COMPLETE_DIR / "execution-strategy-shz.json",
                      ddd.phase2_digest_path("sply"), ddd.phase2_digest_path("splm"),
                      ddd.phase2_digest_path("spqz"),
                      settings.QUEUE_DIR / "T0-730-sply.json"):
            _sp_p.unlink(missing_ok=True)
        for _sp_s in ("sply", "splm", "spqz", _SP11_SLUG, _SP11b_SLUG, _SP11c_SLUG, _SP12_SLUG):
            task_queue.clear_drafts(_sp_s)
            for _sp_q in list(settings.QUEUE_DIR.glob(f"*-{_sp_s}.json")) + \
                          list(settings.COMPLETE_DIR.glob(f"*-{_sp_s}.json")):
                _sp_q.unlink(missing_ok=True)
        for _q in list(settings.QUEUE_DIR.glob("*-splx.json")) + \
                  list(settings.COMPLETE_DIR.glob("*-splx.json")):
            _q.unlink()
    finally:
        _dg_strategy.unlink(missing_ok=True)
        if SEC_FILE.exists():
            sec_spec()



# --- LAW: the layer vocabulary belongs to the PLAN, not the engine ------------
def test_layer_law_is_plan_declared(engine_world):
    """Process-strict, structure-permissive: the emit gate no longer owns an
    architectural vocabulary. A task's layer must be a name the plan's own strategy
    declares - a kernel/plugins seed passes untouched, a task citing a layer the plan
    never declared is refused (that IS a process break: the board would carry units
    no module layout can host). Legacy plans that declare no `layers` keep the
    historical default set (backward-compatible, never silently widened)."""
    W = engine_world
    check = W.check
    s = W.settings
    s.COMPLETE_DIR.mkdir(parents=True, exist_ok=True)
    (s.COMPLETE_DIR / "execution-strategy-layq.json").write_text(json.dumps({
        "slug": "layq",
        "layers": ["kernel", "plugins", "edge"],
        "tech_stack": {"language": "java"},
    }), encoding="utf-8")

    def unit(tid, layer, project):
        t = gtask(tid, "Box" + layer[:2].upper() + project[-1:], 2, deps=(), project=project)
        t["layer"] = layer
        t["ast_hints"] = {"package": "com.demo.ing", "implements": [], "dependencies": [],
                          "methods": [{"signature": "go()", "returns": "void"}]}
        return t

    ok = tasks_mod.validate(unit("T2-780", "kernel", "layq"), {}, planning=True)
    flat_ok = tasks_mod.validate(unit("T2-781", "plugins", "layq"), {}, planning=True)
    bad = str(tasks_mod.validate(unit("T2-782", "domain", "layq"), {}, planning=True) or "")
    legacy = tasks_mod.validate(unit("T2-783", "domain", "layz"), {}, planning=True)
    legacy_bad = str(tasks_mod.validate(unit("T2-784", "kappa", "layz"), {}, planning=True) or "")
    check("LAY1 a layer the strategy declares is ACCEPTED even when it names no "
          "hexagon word (kernel/plugins - the seed owns the architecture)",
          ok is None and flat_ok is None, f"{ok} {flat_ok}")
    check("LAY2 a layer the plan never declares is REFUSED naming the declared set "
          "(self-consistency, not convention)",
          "not declared by this plan" in bad and "kernel" in bad, bad[:180])
    check("LAY3 a strategy that declares no layers keeps the historical default set "
          "(legacy boards stay emittable) while unknown words still refuse",
          legacy is None and "not declared" in legacy_bad, f"{legacy} {legacy_bad[:120]}")
    for f in ("execution-strategy-layq.json",):
        (s.COMPLETE_DIR / f).unlink(missing_ok=True)
    # (records were validated in-memory only - the queue never saw them)


# --- LAW: stack conventions are seed-scoped or claim-triggered, never global ---
def test_conventions_follow_the_seed_declaration(engine_world):
    """The treadmill-killer property, stated once: a rule keyed to a STACK may only
    fire when the PLAN declares that stack (language-keyed maps skip unknown/other
    languages), and a rule keyed to a CLAIM may fire for any stack because it grades
    the unit's own words (a 'INSERT INTO' intent demands an un-mocked store in
    Python as much as in Java). A seed is never blocked by a convention it never
    chose."""
    W = engine_world
    check = W.check
    s = W.settings
    s.COMPLETE_DIR.mkdir(parents=True, exist_ok=True)
    (s.COMPLETE_DIR / "execution-strategy-pyq.json").write_text(json.dumps({
        "slug": "pyq",
        "layers": ["api", "models"],
        "tech_stack": {"language": "python (fastapi)"},
        "surfaces": [{"name": "health", "protocol": "http"}],
    }), encoding="utf-8")

    def unit(tid, layer, project, intent, path):
        t = gtask(tid, "BoxQ", 2, deps=(), project=project, intent=intent)
        t["layer"] = layer
        t["path"] = path
        t["ast_hints"] = {"package": "app." + layer, "implements": [], "dependencies": [],
                          "methods": [{"signature": "go()", "returns": "None"}]}
        return t

    flat = tasks_mod.validate(unit("T2-790", "api", "pyq", "pins the surface",
                                   "app/api/health.py"), {}, planning=True)
    reserved_java_only = tasks_mod.validate(
        unit("T2-791", "api", "pyq", "handler holds class-style state",
             "app/api/interface/health.py"), {}, planning=True)
    claim_fired = tasks_mod.plan_consistency(
        [unit("T2-792", "models", "pyq",
              "persists via INSERT INTO orders directly", "app/models/orders.py"),
         gtask("T1-792", "OrdersTest", 1, project="pyq",
               path="app/models/orders_test.py", intent="Mocks the database client "
               "and asserts the INSERT call shape")], {})
    check("CON1 a python plan emits under ITS OWN layer words and flat paths - no "
          "java tuple, no java layout assumption blocks it", flat is None, str(flat)[:160])
    check("CON2 the java reserved-segment law SKIPS the python plan (language-keyed "
          "maps are seed-scoped: 'interface' is a java keyword, not a python crime)",
          reserved_java_only is None, str(reserved_java_only)[:200])
    check("CON3 the claim-triggered honesty rule still fires for ANY stack (a DML "
          "intent with a mocked store is the same defect in every language) - the "
          "gate grades promises, not conventions",
          bool(claim_fired) and any("substrate" in str(e).lower() or "mock" in str(e).lower()
                                    for e in claim_fired), str(claim_fired)[:220])
    (s.COMPLETE_DIR / "execution-strategy-pyq.json").unlink()


def test_pc_task_path_coordinates(engine_world):
    """PC: the 2026-12-04 coordinate law. Task `path` is PROJECT-relative through ONE
    accessor (workspace.task_path); a repo-spelled copy is normalized by provable
    prefix arithmetic only; emit queues canonically. The live defect: the database
    carrier names the runtime directory in repo spelling, a session copied it into a
    stage-0 record, and every join resolved services/<slug>/services/<slug>/... - a
    file that can never exist, silently blocking the planner's migration gate forever.
    This section EXECUTES the seam (emit + reload), never greps it."""
    W = engine_world
    check = W.check
    slug = "pcx"
    root = workspace.project_root_for(slug)
    rel = "src/main/resources/db/migration/V1__pin.sql"
    (root / "src" / "main" / "resources" / "db" / "migration").mkdir(parents=True,
                                                                     exist_ok=True)
    (root / rel).write_text("-- expand-only\n", encoding="utf-8")
    repo = f"{settings.PROJECTS_SUBDIR}/{slug}/{rel}"
    check("PC1 the canonical project-relative coordinate resolves and exists",
          workspace.task_path(slug, rel) == root / rel and workspace.task_path(slug, rel).is_file())
    check("PC2 a repo-spelled copy normalizes to the SAME file through the accessor - "
          "never the doubled prefix that hung the live planner",
          workspace.task_path(slug, repo) == workspace.task_path(slug, rel))
    check("PC3 a LOOKALIKE opening (same first segment, different project) is NOT "
          "stripped: the normalization is arithmetic on the project's own directory, "
          "never a string heuristic",
          workspace.task_path(slug, f"{settings.PROJECTS_SUBDIR}/other/V9.sql")
          == root / f"{settings.PROJECTS_SUBDIR}/other/V9.sql")
    check("PC4 a foreign absolute spelling is left alone (never re-rooted by guessing)",
          str(workspace.task_path(slug, "/etc/hosts")) == "/etc/hosts")
    # the emit seam: a draft record spelled repo-style must QUEUE project-relative
    scaf = gtask("T0-760", "Scaffold", 0, project=slug, path="pom.xml",
                 intent="Generate the pcx project root")
    scaf["layer"] = "root"
    scaf["export"] = task_queue.SCAFFOLD_EXPORT
    (root / "pom.xml").write_text("<project/>\n", encoding="utf-8")
    d1 = settings.ROOT / "blackboard" / "draft-pcx-s.json"
    d1.write_text(json.dumps([scaf]), encoding="utf-8")
    check("PC5 scaffold seed record emits (world precondition)",
          task_queue.emit_tasks([str(d1)]) is None)
    db = gtask("T0-761", "V1__pin.sql", 0, deps=("T0-760",), project=slug, path=repo,
               intent="Expand-only migration script for the pinned table (task path)")
    db["layer"] = "root"
    d2 = settings.ROOT / "blackboard" / "draft-pcx-d.json"
    d2.write_text(json.dumps([db]), encoding="utf-8")
    r = task_queue.emit_tasks([str(d2)])
    check("PC6 the stage-0 emit seam accepts the record", r is None, str(r)[:180])
    rec = task_queue.load_index().get("T0-761") or {}
    check("PC7 the QUEUED record carries the canonical coordinate - the double prefix "
          "is impossible for any join downstream to meet",
          rec.get("path") == rel, str(rec.get("path")))
