"""ddd._specs: _performance_capability_tokens, performance_spec_path, ai_spec_path, _spec_open_questions, performance_open_questions ..."""
import sys
from importlib import import_module as _im
import json
from pathlib import Path
import re
import subprocess
import sys
import settings
import vocab_loader
from task_rules import STACK_KEYS, stack_table, stack_terms, strategy_layers
from ._vocab import (
    AI_CAPABILITY_TOKENS,
    AI_HANDOFF_TOKEN,
    AI_MEASUREMENT_KINDS,
    AI_MEMORY_TECHNIQUES,
    AI_REQUIRED_INVARIANT,
    AI_SPEC_KEYS,
    AI_SPEC_PREFIX,
    AI_STATEFULNESS,
    AI_UNIT_KINDS,
    PERFORMANCE_MEASUREMENT_KINDS,
    PERFORMANCE_SPEC_KEYS,
    PERFORMANCE_SPEC_PREFIX,
    PERFORMANCE_UNIT_KINDS,
    SECURITY_CAPABILITY_RE,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_read_json': '_paths',
    'context_map_path': '_paths',
    'norm_surface': '_paths',
    'strategy_contexts': '_paths',
    'strategy_for': '_paths',
    'strategy_surfaces': '_paths',
    '_security_leaks': '_security',
    '_security_risk_errors': '_security',
}


def _performance_capability_tokens():
    """The CLOSED performance capability vocabulary, parsed live from the
    performance-strategy skill's Budgets paragraph (carrier, not board state - resolve
    against the module repo root like _digest_table_rows does). The skill
    named the families but left some tokens unnamed, spec agents coined their own, the
    table missed them, and "closest row" mapping poisoned duties with foreign
    mechanisms. The skill NAMES every
    token; the engine refuses any token that paragraph does not name. If the paragraph
    cannot be parsed the check FAILS OPEN - the skill text stays the single source."""
    if _performance_capability_tokens.cache is None:
        _performance_capability_tokens.cache = vocab_loader.tokens("performance")
    return _performance_capability_tokens.cache

def performance_spec_path(slug):
    return settings.COMPLETE_DIR / f"{PERFORMANCE_SPEC_PREFIX}{slug}.json"

def ai_spec_path(slug):
    return settings.COMPLETE_DIR / f"{AI_SPEC_PREFIX}{slug}.json"

def _spec_open_questions(path):
    spec = _read_json(path)
    if spec is None:
        return []
    questions = spec.get("open_questions")
    return [str(question).strip() for question in questions if str(question).strip()] \
        if isinstance(questions, list) else []

def performance_open_questions(slug):
    return _spec_open_questions(performance_spec_path(slug))

def ai_open_questions(slug):
    return _spec_open_questions(ai_spec_path(slug))

def _spec_risks(path):
    spec = _read_json(path)
    if spec is None:
        return []
    risks = spec.get("risks")
    return [entry for entry in risks if isinstance(entry, dict)] if isinstance(risks, list) else []

def performance_risks(slug):
    return _spec_risks(performance_spec_path(slug))

def ai_risks(slug):
    return _spec_risks(ai_spec_path(slug))

def _spec_shell_errors(spec, slug, expect_type, keys):
    problems = []
    if spec.get("report_type") != expect_type:
        problems.append(f"report_type must be {expect_type!r}, found {spec.get('report_type')!r}")
    if spec.get("slug") != slug:
        problems.append(f"slug must be {slug!r}, found {spec.get('slug')!r}")
    missing = [key for key in keys if key not in spec]
    if missing:
        problems.append(f"missing keys {missing}")
    for location, token in _security_leaks(spec)[:6]:
        problems.append(f"{location}: names {token!r}, a REALIZATION - keep the requirement "
                        "and its capability token; the architect maps tokens to mechanisms "
                        "with the tech-stack skill")
    return problems

def _duty_closure_errors(spec, declared):
    problems = []
    duties = [duty for duty in (spec.get("duties") or []) if isinstance(duty, dict)]
    if not duties:
        problems.append("duties is empty: nothing in the spec reaches a scheduled unit")
    claimed = set()
    for duty in duties:
        ref = str(duty.get("spec_ref", "")).strip()
        if ref not in declared:
            problems.append(f"duty {ref or '?'}: spec_ref resolves to no entry in this spec")
        claimed.add(ref)
        for covered in (duty.get("covers") or []):
            cid = str(covered).strip()
            if cid not in declared:
                problems.append(f"duty {ref or '?'}: covers entry {cid!r} resolves to no entry "
                                "in this spec")
            claimed.add(cid)
        token = str(duty.get("capability", "")).strip()
        if not SECURITY_CAPABILITY_RE.match(token):
            problems.append(f"duty {ref or '?'}: capability {token!r} is not an abstract token "
                            "(lowercase kebab, one to four words)")
    return problems, claimed

def duty_owner_errors(spec, slug):
    """EVERY DUTY NAMES THE BOUNDED CONTEXT THAT OWNS ITS MECHANISM.

    The digest assigns a duty by its `owner_context`, and an unassigned one falls to the
    FIRST pass - the root pass, the one session that runs serially before every context and
    drafts the domain's singletons. Left unnamed, the domain's cross-cutting capabilities
    therefore pile into one session's single call budget and one draft file, the context
    that actually holds the mechanism never sees the duty in its slice, and the plan's
    longest serial step grows with the number of rows nobody claimed. The remedy belongs to
    the spec author, who is the only phase that knows the owner: name the context, or write
    one duty per context (the (capability, unit_kind, owner) uniqueness law already treats
    them as distinct rows). A board whose strategy declares no contexts is left alone -
    there is no vocabulary to demand a name from.
    """
    problems = []
    contexts = strategy_contexts(slug)
    if not contexts:
        return problems
    for duty in (spec.get("duties") or []):
        if not isinstance(duty, dict):
            continue
        ref = str(duty.get("spec_ref", "")).strip() or "?"
        owner = str(duty.get("owner_context", "")).strip()
        if not owner:
            problems.append(
                f"duty {ref}: names no `owner_context` - an unowned duty is drafted by nobody: "
                "the digest hands it to the first pass (the serial root session, one call "
                "budget for the whole domain) instead of the context that holds the mechanism. "
                f"Name one of {sorted(contexts)}, spelled exactly; a capability two contexts "
                "need is two duties, one per context")
        elif owner not in contexts:
            problems.append(f"duty {ref}: owner_context {owner!r} is not one of the strategy's "
                            f"bounded_contexts {sorted(contexts)} - spell it exactly, or the "
                            "duty has no slice to land in")
    return problems


def _measurement_errors(entries, kinds, what):
    problems = []
    for entry in entries:
        eid = str(entry.get("id", "?"))
        measurement = entry.get("measurement")
        kind = str((measurement or {}).get("kind") or "").strip() if isinstance(measurement, dict) else ""
        assertion = str((measurement or {}).get("assertion") or "").strip() if isinstance(measurement, dict) else ""
        if not kind or not assertion:
            problems.append(f"{eid}: {what} needs a measurement {{kind, assertion}} - a rule "
                            "with no deterministic proof is a wish, not a contract")
            continue
        if kind not in kinds:
            timing = re.search(r"(ms|millis|second|latency|p9[59]|wall|duration|slow|fast)",
                               kind, re.I)
            problems.append(
                f"{eid}: measurement.kind {kind!r} is not one of {list(kinds)}"
                + (" - and no clock kind exists ON PURPOSE: a wall-clock assertion flakes in "
                   "CI and proves nothing a stage-1 gate can enforce; express the limit as a "
                   "count, a bounded config key, a rejection status or a payload size"
                   if timing else ""))
    return problems

def _spec_absent(path, phase):
    try:
        shown = str(settings.display_path(path))
    except ValueError:
        shown = str(path)
    return f"{phase} spec not found: {shown}"

def validate_performance_spec(slug):
    """Gate for the performance spec: the load model, the budgets and their DETERMINISTIC
    proofs. Keyed VERBATIM to phase 1's `surfaces` table (the same join key the security
    row uses), with an exemption channel - a surface with no load duty is declared with a
    reason, never left silent."""
    path = performance_spec_path(slug)
    if not path.is_file():
        return _spec_absent(path, "performance")
    spec = _read_json(path)
    if spec is None:
        return f"{path.name} is not a readable JSON object"
    problems = _spec_shell_errors(spec, slug, "performance-spec", PERFORMANCE_SPEC_KEYS)
    surfaces = strategy_surfaces(slug) or []
    declared_names = {norm_surface(s.get("name")) for s in surfaces if isinstance(s, dict)}
    declared_names.discard("")
    workload = spec.get("workload") if isinstance(spec.get("workload"), dict) else {}
    entries = [e for e in (workload.get("entries") or []) if isinstance(e, dict)]
    exempt = [e for e in (workload.get("surfaces_exempt") or []) if isinstance(e, dict)]
    covered = set()
    for entry in entries + exempt:
        name = norm_surface(entry.get("surface"))
        if name and name not in declared_names:
            problems.append(f"workload {entry.get('id', entry.get('surface', '?'))}: surface "
                            f"{entry.get('surface')!r} is not a strategy `surfaces[].name` "
                            "- copy the declared name VERBATIM, or an undeclared load source "
                            "goes to open_questions (phase 1 owns the surface table)")
        covered.add(name)
    for entry in exempt:
        if not str(entry.get("reason", "")).strip():
            problems.append(f"surfaces_exempt {entry.get('surface', '?')}: an exemption with no "
                            "reason is silence wearing a table row")
    for surface in sorted(declared_names - covered):
        if surface:
            problems.append(
                f"surface {surface!r} carries NO workload entry and NO exemption - every "
                "inbound surface the strategy declares is either load-modeled or exempt on "
                "the record (the contexts_without_inbound idiom: a boundary nobody sized is "
                "sized by whatever the framework defaults to)")
    budgets = [b for b in (spec.get("budgets") or []) if isinstance(b, dict)]
    if not budgets:
        problems.append("budgets is empty: an unbounded plan is a plan that has not decided "
                        "what enough is")
    problems.extend(_measurement_errors(budgets, PERFORMANCE_MEASUREMENT_KINDS, "budget"))
    invariants = [e for e in (spec.get("invariants") or []) if isinstance(e, dict)]
    if not invariants:
        problems.append("invariants is empty: at least one load-side rule must hold ALWAYS "
                        "(e.g. no unbounded queue on any path) - budgets bound the expected, "
                        "invariants bound the worst case")
    for entry in invariants:
        token = str(entry.get("capability", "")).strip()
        if not SECURITY_CAPABILITY_RE.match(token):
            problems.append(f"invariant {entry.get('id', '?')}: capability {token!r} is not an "
                            "abstract token (lowercase kebab, one to four words)")
    declared = {str(entry.get("id")).strip()
                for section in (workload.get("entries"), budgets, invariants,
                                spec.get("assumptions"))
                for entry in (section or [])
                if isinstance(entry, dict) and str(entry.get("id", "")).strip()}
    duty_problems, claimed = _duty_closure_errors(spec, declared)
    problems.extend(duty_problems)
    problems.extend(duty_owner_errors(spec, slug))
    pair_owner = {}
    for duty in (d for d in (spec.get("duties") or []) if isinstance(d, dict)):
        kind = str(duty.get("unit_kind", "")).strip()
        if kind not in PERFORMANCE_UNIT_KINDS:
            problems.append(f"duty {duty.get('spec_ref', '?')}: unit_kind {kind!r} must be "
                            f"one of {list(PERFORMANCE_UNIT_KINDS)}")
        ref = str(duty.get("spec_ref", "")).strip()
        cap = str(duty.get("capability", "")).strip()
        closed = _performance_capability_tokens()
        if closed and cap and cap not in closed:
            problems.append(
                f"duty {ref}: capability {cap!r} is outside the closed performance token set "
                "parsed from the performance-strategy skill's Budgets paragraph - a token the "
                "skill does not name has no mapping-table row, and 'closest row' is how a duty "
                "gets a foreign mechanism. Name an existing token, or file the "
                "unbounded thing as a risk/accepted posture, never coin a term")
        if ref.startswith("PA-"):
            problems.append(f"duty {ref}: a baseline assumption is CONTEXT, never a duty "
                            "target - the budgets derived from it carry the duties")
        # one duty per unique obligation, same law as the security spec: budgets are the
        # duty rows; rules sharing (capability, unit_kind) IN THE SAME owner context join
        # the discharging duty's `covers`; the same pair in DIFFERENT contexts is two
        # duties - one semaphore per bounded context, each naming its owner_context.
        owner = str(duty.get("owner_context", "")).strip()
        if owner and owner not in strategy_contexts(slug):
            problems.append(f"duty {ref}: owner_context {owner!r} is not one of the strategy's "
                            "bounded_contexts - spell the name exactly: a duty has ONE owner "
                            "context, and a capability two contexts need is two duties")
        pair = (str(duty.get("capability", "")).strip(), kind, owner)
        if all(pair[:2]) and pair in pair_owner:
            problems.append(f"duty {ref}: repeats the (capability, unit_kind, owner_context) "
                            f"{pair} of duty {pair_owner[pair]} - discharge both rules from "
                            "ONE duty: keep the primary spec_ref and list the other rule ids "
                            "in its `covers`")
        else:
            pair_owner.setdefault(pair, ref)
    for entry in invariants:
        rid = str(entry.get("id", "")).strip()
        if rid and rid not in claimed:
            problems.append(f"{rid}: rule with no owning duty - a load rule nobody schedules "
                            "is prose until a budget pays for it")
    for budget in budgets:
        rid = str(budget.get("id", "")).strip()
        if rid and rid not in claimed:
            problems.append(f"{rid}: budget with no owning duty - an unenforced ceiling is a "
                            "number in a document")
    problems.extend(_security_risk_errors(spec, declared))
    return "; ".join(problems) if problems else None

def validate_ai_spec(slug):
    """Gate for the AI spec: roles, capabilities and their DETERMINISTIC proofs, keyed
    VERBATIM to phase 1's surfaces / the context map's flows. Two laws security does not
    need: the capability vocabulary is CLOSED (each token has a stack-table row or the
    plan has no lawful realization), and the offline-port invariant is MANDATORY (no gate
    may ever reach a live model endpoint - a drain that bills real tokens on CI is a
    design defect, not a cost)."""
    path = ai_spec_path(slug)
    if not path.is_file():
        return _spec_absent(path, "AI")
    spec = _read_json(path)
    if spec is None:
        return f"{path.name} is not a readable JSON object"
    problems = _spec_shell_errors(spec, slug, "ai-spec", AI_SPEC_KEYS)
    surfaces = {norm_surface(s.get("name")) for s in (strategy_surfaces(slug) or [])
                if isinstance(s, dict) and str(s.get("name") or "").strip()}
    map_report = _read_json(context_map_path(slug))
    flows = norm_surface(json.dumps((map_report or {}).get("cross_boundary_flows") or {}))
    capabilities = [e for e in (spec.get("capabilities") or []) if isinstance(e, dict)]
    if not capabilities:
        problems.append("capabilities is empty: an AI capability no unit holds is a feature "
                        "request, not a plan")
    for entry in capabilities:
        cid = str(entry.get("id", "AC-??"))
        token = str(entry.get("capability", "")).strip()
        if token not in AI_CAPABILITY_TOKENS:
            problems.append(f"{cid}: capability {token!r} is outside the closed AI vocabulary "
                            f"{list(AI_CAPABILITY_TOKENS)} - an unmappable token has no "
                            "realization channel; describe the requirement with one of these "
                            "or move the undecided part to open_questions")
        key = norm_surface(entry.get("surface_or_flow"))
        if not key:
            problems.append(f"{cid}: surface_or_flow must name a strategy surface or a "
                            "context-map flow VERBATIM - a floating capability is claimed by no unit")
        elif key not in surfaces and key not in flows and flows.find(key) < 0:
            problems.append(f"{cid}: {entry.get('surface_or_flow')!r} matches no declared "
                            "surface and no context-map flow - name the input's entry "
                            "verbatim, or an AI behavior no input declared goes to "
                            "open_questions, never invented")
    problems.extend(_measurement_errors(capabilities, AI_MEASUREMENT_KINDS, "capability"))
    invariants = [e for e in (spec.get("invariants") or []) if isinstance(e, dict)]
    # transport-free law: the DELIVERY SHAPE belongs to the
    # spec (incremental events + terminal completion, non-blocking); the TRANSPORT (SSE,
    # websockets, gRPC streams, queues) is phase 2's mapping onto the concrete surface -
    # naming it here would decide an entry adapter's protocol from the requirements tier.
    for entry in capabilities + invariants:
        text = " ".join(str(entry.get(field, "")) for field in
                        ("requirement", "rule", "measurement"))
        hit = re.search(r"\b(SSE|server[- ]sent events?|websocket\(s\)?|web socket|grpc"
                        r"|long[- ]polling|websocket)\b", text, re.I)
        if hit:
            problems.append(
                f"{entry.get('id', '?')}: names {hit.group(0)!r}, a TRANSPORT - state the "
                "delivery SHAPE (incremental events then a terminal completion, or a declared "
                "polled-completion posture); the surface's protocol is the architect's "
                "mapping-table choice, not a spec requirement")
    # roles bound to rules: AC/AM rows may name the AR ids they involve; a dangling
    # binding is the floating capability in another dress.
    role_ids = {str(e.get("id")).strip() for e in (spec.get("model_roles") or [])
                if isinstance(e, dict) and str(e.get("id", "")).strip()}
    for entry in capabilities + invariants:
        for rid in (entry.get("roles") or []):
            if str(rid).strip() not in role_ids:
                problems.append(f"{entry.get('id', '?')}: roles binds {rid!r}, which no "
                                "model_roles entry declares - an agent in the topology that "
                                "is no agent in the plan")
    # TOPOLOGY TERMINATION: delegation without a cycle budget
    # is the AI class of the unbounded queue - every hop valid, the loop infinite, no
    # deterministic test that could ever catch it. A handoff edge ARMS the duty; the proof
    # channel already exists (stub-call-count).
    if any(str(e.get("capability", "")).strip() == AI_HANDOFF_TOKEN for e in capabilities):
        if not any(str(e.get("capability", "")).strip() == "loop-budget-cap"
                   for e in invariants):
            problems.append(
                "the topology delegates (an agent-handoff capability) but NO invariant "
                "carries loop-budget-cap - a multi-agent flow without a max-turns/"
                "cycle-break bound can spin forever on individually-valid calls; declare "
                "the termination bound (measured by stub-call-count) or remove the edge")
    if any(str(e.get("capability", "")).strip() == "human-approval-gate" for e in capabilities):
        if not any(str(e.get("capability", "")).strip() == "tool-call-guard"
                   for e in capabilities):
            problems.append(
                "a human-approval-gate exists but no tool-call-guard is declared - an "
                "approval gate around nothing is ceremony: the gate guards the high-impact "
                "tools; bind them (the guarded tool is what splits into propose/execute)")
    roles = [e for e in (spec.get("model_roles") or []) if isinstance(e, dict)]
    if not roles:
        problems.append("model_roles is empty: name each model/embedding role, its "
                        "statefulness, and the data classes it may touch")
    # MEMORY TIER & TECHNIQUE laws. Three of the four
    # "durable is mandatory" triggers are decidable from the artifact itself and enforced
    # here; cross-session continuity stays an author decision, made visible by the field
    # the three decidable laws read.
    role_by_id = {str(e.get("id", "")).strip(): e for e in roles}
    _approval = [e for e in capabilities
                 if str(e.get("capability", "")).strip() == "human-approval-gate"]
    for entry in _approval:
        for rid in (entry.get("roles") or []):
            role = role_by_id.get(str(rid).strip())
            if role is not None and str(role.get("statefulness", "")).strip() != "durable":
                problems.append(
                    f"{entry.get('id', 'AC-??')}: the approval gate binds {rid}, whose "
                    f"statefulness is {role.get('statefulness')!r} - an `awaiting_approval` "
                    "pause that resumes through an inbound surface must outlive the process "
                    "that made it (in-memory state dies on restart or rebalancing): the "
                    "waiting role is durable by law")
    if any(str(e.get("memory_technique") or "").strip() == "semantic-episodic"
           for e in roles):
        if not any(str(e.get("capability", "")).strip() == "retrieval-scope-guard"
                   for e in capabilities):
            problems.append(
                "a role remembers semantically (semantic-episodic) but no retrieval-scope-"
                "guard capability is declared - embedded recall reaches across sessions by "
                "design; unscoped it reaches across tenants: bind every semantic memory read "
                "behind the same predicate the human path carries (or choose another "
                "technique)")

    strategy_mem = strategy_for(slug) or {}
    persistence = strategy_mem.get("persistence") if isinstance(strategy_mem, dict) else None
    data_model = str((persistence or {}).get("data_model") or "") if isinstance(persistence, dict) else ""
    for entry in roles:
        rid = str(entry.get("id", "AR-??"))
        state = str(entry.get("statefulness", "")).strip()
        tech = str(entry.get("memory_technique") or "").strip()
        if state in ("session", "durable") and tech not in AI_MEMORY_TECHNIQUES:
            problems.append(
                f"{rid}: statefulness {state!r} without a memory_technique - a tier with no "
                "compaction/retrieval rule leaves context-budget-cap unpaired (what is "
                "truncated?) and phase 2 naming a store from memory: declare one of "
                f"{list(AI_MEMORY_TECHNIQUES)}")
        if state == "none" and tech:
            problems.append(f"{rid}: statelessness declares no memory to manage - drop "
                            "memory_technique (an isolated worker receives its whole context "
                            "in the task envelope)")
        if state == "durable" and data_model.strip():
            classes = [norm_surface(d) for d in (entry.get("data_classes") or [])
                       if str(d).strip()]
            if classes and not any(c in norm_surface(data_model) for c in classes):
                problems.append(
                    f"{rid}: durable memory touches {entry.get('data_classes')}, but the "
                    "strategy's `persistence.data_model` declares no such concept - history "
                    "that must outlive the process needs a persisted concept (or the "
                    "decision goes to open_questions for phase 1 / the database step to "
                    "own: the shared-blackboard and auditability triggers both land here)")
    for entry in roles:
        state = str(entry.get("statefulness", "")).strip()
        if state not in AI_STATEFULNESS:
            problems.append(f"model role {entry.get('id', 'AR-??')}: statefulness {state!r} "
                            f"must be one of {list(AI_STATEFULNESS)} - where a model may "
                            "remember is a memory-boundary decision, never an accident")
        if not [d for d in (entry.get("data_classes") or []) if str(d).strip()]:
            problems.append(f"model role {entry.get('id', 'AR-??')}: no data_classes - a role "
                            "that may touch unnamed data touches all of it")
    if not any(str(e.get("capability", "")).strip() == AI_REQUIRED_INVARIANT
               for e in invariants):
        problems.append(
            f"no invariant carries the {AI_REQUIRED_INVARIANT!r} capability: every model/"
            "embedding access is a PORT with an offline stand-in, and no unit gate or slice "
            "may reach a live endpoint - the drain runs without network truth, and a plan "
            "that can call the world from a test will")
    rule_ids = {str(entry.get("id")).strip()
                for entry in (capabilities + invariants)
                if str(entry.get("id", "")).strip()}
    context_ids = {(str(entry.get("id")).strip())
                   for entry in (roles + [e for e in (spec.get("assumptions") or [])
                                          if isinstance(e, dict)])
                   if str(entry.get("id", "")).strip()}
    # spec_ref law (the schema's "SAME closed token as the rule it discharges" made this
    # necessary): only rows that CARRY a capability - AC/AM - can be discharged. A model
    # role is a SUBJECT realized through the capabilities that bind it; an assumption is
    # the record of a decision. A duty citing them leaves "the same token" undefined, so
    # the reference space is the rule rows; roles/assumptions are cited inside the
    # obligation text, never as the duty's target.
    for duty in (d for d in (spec.get("duties") or []) if isinstance(d, dict)):
        ref = str(duty.get("spec_ref", "")).strip()
        if ref in context_ids:
            problems.append(
                f"duty {ref}: cites a model role / assumption - not a dischargeable rule "
                "(only AC-/AM- rows carry a capability to match); the role is realized by "
                "the capabilities that bind it via `roles`: name the rule that does the "
                "work and cite this context inside its obligation")
    declared = rule_ids | context_ids
    duty_problems, claimed = _duty_closure_errors(spec, rule_ids)
    problems.extend(duty_problems)
    problems.extend(duty_owner_errors(spec, slug))
    for duty in (d for d in (spec.get("duties") or []) if isinstance(d, dict)):
        kind = str(duty.get("unit_kind", "")).strip()
        if kind not in AI_UNIT_KINDS:
            problems.append(f"duty {duty.get('spec_ref', '?')}: unit_kind {kind!r} must be "
                            f"one of {list(AI_UNIT_KINDS)}")
    for entry in capabilities + invariants:
        rid = str(entry.get("id", "")).strip()
        if rid and rid not in claimed:
            problems.append(f"{rid}: rule with no owning duty - an AI capability nobody "
                            "schedules ships as prose in a README")
    problems.extend(_security_risk_errors(spec, declared))
    return "; ".join(problems) if problems else None

_performance_capability_tokens.cache = None

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
