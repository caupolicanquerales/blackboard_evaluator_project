"""artifact_schemas - the FOUR handoff artifacts as machine-readable contracts,
derived from the SAME live constants the gates judge with (no second vocabulary):

    plan-contract   one task record            <- settings.REQUIRED_KEYS / STAGE_KINDS /
                                                 ALLOWED_AGENTS / ID_PATTERN / AST_HINT_KEYS
    emit-payload    one draft batch file       <- array of plan contracts (minItems 1)
    spec-contract   security/performance/ai    <- ddd.*_SPEC_KEYS / report_type literals
    ledger-state    attempts / park / lock /   <- the exact fields watchers/_lib writes
                    swarm ledger lines

Why derive instead of hand-write: the failure mode this suite keeps paying for is a
rule living TWICE (English in a prompt, regex in a test). Here the schema and the
gate read one constant, so a rename in the gate renames the schema the same day, and
a schema edit without the gate fails the equality pins in test_agent_contracts.

Use points: (1) the gauntlet validates every fixture and every emitted record, so a
hallucinated or missing field is REFUSED BY SCHEMA before any semantic law runs;
(2) a future structured-output wiring can hand these dicts straight to a tool
definition (they are plain JSON); (3) the smoke fixtures assert against them instead
of prose. Semantic laws (verbatim surface keys, closed vocabularies parsed from
skill tables, duty closure) stay in ddd/tasks - schema_check is STRUCTURE only.
"""
import settings
import schema_check


# ---------------------------------------------------------------- plan contract
_ID = settings.ID_PATTERN.pattern                     # "^T([0-4])-(\\d{3})$"

PLAN_CONTRACT = {
    "type": "object",
    "required": list(settings.REQUIRED_KEYS),
    "properties": {
        "id": {"type": "string", "pattern": _ID},
        "targetAgent": {"type": "string", "enum": list(settings.ALLOWED_AGENTS)
                        + [settings.ARCHITECT_STRATEGY_AGENT,
                           settings.ARCHITECT_PLANNER_AGENT,
                           settings.DATABASE_AGENT, settings.SECURITY_AGENT,
                           settings.PERFORMANCE_AGENT, settings.AI_AGENT]},
        "stage": {"type": "integer"},
        "dependsOn": {"type": "array", "items": {"type": "string", "pattern": _ID}},
        "kind": {"type": "string"},
        "pairs": {"type": "string", "pattern": "^T1-\\d{3}$"},
        "layer": {"type": "string"},
        "export": {"type": "string"},
        "path": {"type": "string"},
        "project": {"type": "string"},
        "intent": {"type": "string"},
        "build_coordinates": {"type": "array", "items": {"type": "object",
                                                         "required": ["coordinate"]}},
        "ast_hints": {"type": "object",
                      "required": list(settings.AST_HINT_KEYS),
                      "properties": {
                          "package": {"type": "string"},
                          "implements": {"type": "array", "items": {"type": "string"}},
                          "dependencies": {"type": "array", "items": {"type": "object",
                                                                      "required": ["task_id"]}},
                          "methods": {"type": "array", "items": {"type": "object",
                                                                 "required": ["signature"]}},
                          "test_rows": {"type": "array", "items": {"type": "object",
                                                                   "required": ["ref", "case"]}},
                          "files": {"type": "array", "items": {"type": "string"}},
                          "security": {"type": "array", "items": {"type": "object",
                                                                  "required": ["ref", "capability"]}},
                          "installs": {"type": "array", "items": {"type": "string"}},
                      }},
    },
}

EMIT_PAYLOAD = {"type": "array", "items": PLAN_CONTRACT, "minItems": 1}

# ------------------------------------------------------------- spec contracts
_SPEC_COMMON = {
    "schema_version": {"type": "string"},
    "report_type": {"type": "string"},
    "slug": {"type": "string"},
    "metadata": {"type": "object"},
    "duties": {"type": "array"},
    "risks": {"type": "array"},
    "open_questions": {"type": "array", "items": {"type": "string"}},
}
_SPEC_REPORT_TYPES = {"security": "security-spec",
                      "performance": "performance-spec",
                      "ai": "ai-spec"}


def spec_contract(name):
    """One spec artifact's structural shape, required-Sections live from ddd."""
    import ddd
    keys = {"security": ddd.SECURITY_SPEC_KEYS,
            "performance": ddd.PERFORMANCE_SPEC_KEYS,
            "ai": ddd.AI_SPEC_KEYS}[name]
    body = {k: dict(_SPEC_COMMON.get(k, {"type": ["string", "array", "object", "number",
                                                   "boolean", "integer"]}))
            for k in keys}
    return {"type": "object", "required": list(keys), "properties": body}


def spec_names():
    return tuple(_SPEC_REPORT_TYPES)


# ------------------------------------------------------------- ledger state
LEDGER_STATES = {
    "attempts": {
        "type": "object", "required": ["attempts", "last"],
        "properties": {"attempts": {"type": "integer"}, "last": {"type": "number"},
                       "inflight": {"type": "number"}, "crashes": {"type": "integer"},
                       "released": {"type": "integer"}},
    },
    "park": {
        "type": "object", "required": ["parked_at", "facts", "reason"],
        "properties": {"parked_at": {"type": "number"},
                       "facts": {"type": "object"},
                       "reason": {"type": "string"},
                       "law_fp": {"type": "string"},
                       "released": {"type": "integer"}},
    },
    "lock": {
        "type": "object", "required": ["pid", "token", "at", "ttl"],
        "properties": {"pid": {"type": "integer"}, "token": {"type": "string"},
                       "at": {"type": "number"}, "ttl": {"type": "number"},
                       "heartbeat": {"type": "number"}},
    },
    "ledger_line": {
        "type": "object", "required": ["ts", "event"],
        "properties": {"ts": {"type": "string"},
                       "event": {"type": "string",
                                 "enum": ["claim", "launch", "done", "refused", "parked",
                                          "unparked", "replanned", "retasked"]},
                       "role": {"type": ["string", "null"]},
                       "key": {"type": ["string", "null"]}},
    },
}


# ---------------------------------------------------------------- public API
def validate_artifact(kind, doc, name=None):
    """kind in {"plan", "emit", "spec", "attempts", "park", "lock", "ledger_line"}.
    Returns the violation list ([] = valid) - the same shape the gates return, so
    callers add errors, never replace them."""
    if kind == "plan":
        return schema_check.validate(PLAN_CONTRACT, doc)
    if kind == "emit":
        return schema_check.validate(EMIT_PAYLOAD, doc)
    if kind == "spec":
        return schema_check.validate(spec_contract(name), doc)
    if kind in LEDGER_STATES:
        return schema_check.validate(LEDGER_STATES[kind], doc)
    raise KeyError(f"unknown artifact kind {kind!r} "
                   f"(have: plan, emit, spec, {', '.join(LEDGER_STATES)})")
