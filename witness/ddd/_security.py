"""ddd._security: _risk_is_accepted, security_risks, _security_risk_errors, security_open_questions, validate_strategy ..."""
import sys
from importlib import import_module as _im
import json
from pathlib import Path
import re
import subprocess
import sys
import settings
import vocab_loader
from task_rules import STACK_KEYS, correlation_declaration, stack_table, stack_terms, strategy_layers
from ._specs import duty_owner_errors
from ._vocab import (
    RISK_ACCEPTED_PREFIXES,
    SECURITY_CAPABILITY_RE,
    SECURITY_ID_SECTIONS,
    SECURITY_LAYER_WORDS,
    SECURITY_LEAK_RE,
    SECURITY_SOURCE_SECTIONS,
    SECURITY_SPEC_KEYS,
    SECURITY_SPEC_PREFIX,
    SECURITY_UNIT_KINDS,
    SECURITY_VISIBILITY_FIELDS,
    SURFACE_KEYS,
    SURFACE_KINDS,
    SURFACE_OPTIONAL_KEYS,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_read_json': '_paths',
    '_security_strings': '_paths',
    'domain_path': '_paths',
    'norm_surface': '_paths',
    'security_spec_path': '_paths',
    'strategy_contexts': '_paths',
    'strategy_for': '_paths',
    'strategy_path': '_paths',
    'strategy_surfaces': '_paths',
}


def _risk_is_accepted(mitigation):
    """True when a risk is closed by an explicit accepted posture rather than by a control."""
    return str(mitigation or "").strip().lower().startswith(RISK_ACCEPTED_PREFIXES)

def security_risks(slug):
    """The spec's risk register, [] when absent or malformed.

    The pipeline prints every entry: a risk that is only WRITTEN DOWN is a risk nobody read, and the
    whole point of the security phase is that nothing lawful in it stays invisible to the phases
    behind it (the same reason `open_questions` now stops the run instead of filing away)."""
    spec = _read_json(security_spec_path(slug))
    if spec is None:
        return []
    risks = spec.get("risks")
    return [entry for entry in risks if isinstance(entry, dict)] if isinstance(risks, list) else []

def _security_risk_errors(spec, declared):
    """Every risk cites a control this spec declares, or owns its exposure out loud.

    `mitigation` is the field that ties a finding back to a rule, so it must be resolved:
    otherwise only `duties[].spec_ref` was required to point at a declared entry, so a risk could dangle off
    the edge of the artifact - invisible to duty closure, invisible to the claim gate, invisible to
    the drain. Accepting a risk is legal (it is the posture rule's own "never weaken a control to fit
    an implementation: record the conflict" branch), but it must be marked as accepted and state what
    stays exposed, so the run reports the exposure instead of reading as defended.
    """
    problems = []
    for entry in [risk for risk in (spec.get("risks") or []) if isinstance(risk, dict)]:
        rid = str(entry.get("id", "R-??"))
        mitigation = str(entry.get("mitigation", "")).strip()
        residual = str(entry.get("residual", "")).strip()
        if not mitigation:
            problems.append(f"{rid}: neither a mitigation naming a control in this spec nor an "
                            "accepted posture - a risk with nothing behind it is a finding this run "
                            "will forget")
            continue
        if _risk_is_accepted(mitigation):
            if not residual:
                problems.append(f"{rid}: an accepted posture must state what remains exposed "
                                "(`residual`) - the pipeline prints it; silence is not acceptance")
            continue
        if not any(re.search(r"\b" + re.escape(entry_id) + r"\b", mitigation) for entry_id in declared):
            problems.append(f"{rid}: mitigation {mitigation[:80]!r} cites no entry this spec declares "
                            "and is not an accepted posture (accepted: / none: / operator: with a "
                            "residual) - name the control or own the exposure")
    return problems

def security_open_questions(slug):
    """The spec's unanswered questions. Nothing in the spec author's session can answer
    them (they name an input that was never written), so no gate refuses on them: the
    pipeline routes them back to phase 1 instead of letting them be filed away."""
    spec = _read_json(security_spec_path(slug))
    if spec is None:
        return []
    questions = spec.get("open_questions")
    return [str(question).strip() for question in questions if str(question).strip()] \
        if isinstance(questions, list) else []

def _strategy_v2_problems(strategy, name):
    """The OPTIONAL strategy v2 fields (dual-read: a v1 strategy carries none of them and is
    judged exactly as before; rules (q)/(s)/(t) read them FIRST and their prose second):
    `schema_version` (1 or 2), `ingress {delivery, dedup_key, correction_policy}` and
    `observability.correlation.mechanism`."""
    problems = []
    version = strategy.get("schema_version")
    # "1.0" (what v1 strategies carry), 1, "2", "2.0", 2 ... : the MAJOR is the generation
    major = str(version).strip().split(".")[0] if version is not None else None
    if version is not None and major not in {str(v) for v in settings.STRATEGY_SCHEMA_VERSIONS}:
        problems.append(f"{name}: schema_version {version!r} must be one of "
                        f"{list(settings.STRATEGY_SCHEMA_VERSIONS)}")
    ingress = strategy.get("ingress")
    if ingress is not None:
        if not isinstance(ingress, dict) or not set(ingress) <= {"delivery", "dedup_key",
                                                                 "correction_policy"}:
            problems.append(f"{name}: `ingress` must be an object with only delivery, "
                            "dedup_key, correction_policy")
        else:
            if ingress.get("delivery") not in settings.INGRESS_DELIVERIES:
                problems.append(f"{name}: ingress.delivery must be one of "
                                f"{list(settings.INGRESS_DELIVERIES)}")
            if "dedup_key" in ingress and not (isinstance(ingress["dedup_key"], str)
                                               and ingress["dedup_key"].strip()):
                problems.append(f"{name}: ingress.dedup_key must be a non-empty string "
                                "(omit it when the posture is at-most-once)")
            if "correction_policy" in ingress \
                    and ingress["correction_policy"] not in settings.INGRESS_CORRECTION_POLICIES:
                problems.append(f"{name}: ingress.correction_policy must be one of "
                                f"{list(settings.INGRESS_CORRECTION_POLICIES)}")
            # THE DEDUP IDENTITY OPENS THE VALUE-AXIS QUESTION - decide it HERE, at the phase
            # that owns the typed posture. A plan-level law can only ask the plan for what a
            # plan can answer, and the axis lives in THIS object: with a dedup key and the
            # description's own correction vocabulary, an empty correction_policy means every
            # resent payload with a changed value resolves as a duplicate - the exact silence
            # the emit-level rule (s) refuses. Judged at the batch and taught nowhere, that
            # refusal bills repair rounds that cannot lawfully answer it; the answer is a
            # strategy field only the strategy phase may type.
            if str(ingress.get("dedup_key") or "").strip() \
                    and settings.CORRECTION_VOCAB_RE.search(json.dumps(strategy)) \
                    and not str(ingress.get("correction_policy") or "").strip():
                problems.append(f"{name}: ingress.dedup_key types a dedup identity while the "
                                "strategy speaks of corrections/backfills/supersedes - type "
                                "ingress.correction_policy (the posture that separates a "
                                "retry from a correction: revision|no-op|reject) or state why "
                                "the axis is moot and drop the key")
    obs = strategy.get("observability")
    # The carrier may be the sibling `observability.correlation` object OR nested inside a
    # `correlation_key` object (`{name, correlation{...}}` - the shape a session reaches for when
    # it writes the key as an object). ONE resolver answers both, so this gate, the install-duty
    # law (rule (t)) and the typed-field binding all see the same carrier. Tolerating WHERE the
    # architect wrote the mechanism never invents WHETHER one exists: a key with no carrier on
    # either path is still refused below, and the sibling shape is still validated where present.
    correlation_key, correlation = correlation_declaration(obs)
    if isinstance(obs, dict) and obs.get("correlation") is not None \
            and not isinstance(obs.get("correlation"), dict):
        problems.append(f"{name}: `observability.correlation` must be an object with only "
                        "mechanism and posture")
    if isinstance(correlation, dict):
        unknown = sorted(set(correlation) - {"mechanism", "posture"})
        if unknown:
            problems.append(f"{name}: observability.correlation declares unknown keys "
                            f"{unknown} - only mechanism and posture are its vocabulary")
        mechanism = str(correlation.get("mechanism") or "").strip()
        if "mechanism" in correlation and not mechanism:
            problems.append(f"{name}: observability.correlation.mechanism must be a non-empty string")
        posture = str(correlation.get("posture") or "").strip()
        if posture and posture not in settings.CORRELATION_POSTURES:
            problems.append(f"{name}: observability.correlation.posture must be one of "
                            f"{list(settings.CORRELATION_POSTURES)}")
        if posture == "installed" and not mechanism:
            problems.append(f"{name}: posture 'installed' says a unit schedules the carrier, so "
                            "name the carrier: `mechanism` is the field the plan-level duty law "
                            "schedules the install from")
        if posture == "ambient" and mechanism:
            problems.append(f"{name}: `mechanism` names a carrier while posture says the "
                            "platform needs none - state one carrier story")
    # THE CORRELATION KEY OPENS THE CARRIER QUESTION - decide it HERE, at the phase that
    # types the floor. The floor makes a correlation key mandatory; the plan-level duty law
    # can only ask a plan to install a mechanism it can READ, and this is the object that
    # states it. Left optional, that law fires exactly when an architect volunteers the field
    # and sleeps on every strategy that spells the key alone - which is the hole it was
    # written for (a key stamped on log lines by hand, never carried across the async
    # boundary, every gate green). So the carrier is declared, never inferred: name the
    # mechanism (posture installed, or the mechanism alone), or declare that the platform
    # carries the key with nothing to install (posture ambient).
    if correlation_key and not (isinstance(correlation, dict)
                                and (str(correlation.get("mechanism") or "").strip()
                                     or str(correlation.get("posture") or "").strip())):
        problems.append(
            f"{name}: the strategy's observability floor names a correlation key "
            f"('{correlation_key}') but states no carrier for it - "
            "type `observability.correlation`: `mechanism` (the stack's own word for what "
            "carries the key across the plan's async boundaries, and the field the "
            "plan-level law schedules the install duty from), or `posture: ambient` when the "
            "platform carries it with nothing to install. A key with no declared carrier is a "
            "promise no unit is obliged to keep; the plan cannot be graded against a spelling "
            "it was never shown")
    return problems


def validate_strategy(slug):
    """Gate for one domain's phase-1 strategy - the security step's only INPUT.

    Existence was all the pipeline ever checked here, so an underspecified plan flowed
    straight into the security phase: a strategy whose `modules` name the service and no
    inbound surface leaves the spec nothing to table a permission row from, and rule (y)
    later discharges only the duties that spec happens to contain. The hole is upstream of
    every downstream gate, so it is closed upstream:

    (1) the strategy declares a `surfaces` table - one entry per inbound surface, kind from
        a closed set, operations non-empty; a context that receives nothing from outside is
        declared in `contexts_without_inbound` WITH a reason (the same
        `uncounted_steps` idiom: the decision must be visible, silence is not a decision);
    (2) every surface belongs to a declared bounded context, by exact name;
    (3) every declared bounded context appears in one table or the other - a context that
        is neither surfaced nor exempted is a surface nobody will ever defend.
    """
    path = strategy_path(slug)
    if not path.is_file():
        return None  # phase-1 existence is the caller's post-check; nothing to judge
    strategy = _read_json(path)
    if strategy is None:
        return f"{path.name} is not readable JSON"
    language = stack_terms(strategy)[0]
    if language.strip():
        import stack_profile
        if not stack_profile.for_text(language):
            note = (f"{slug}: declared language {language!r} resolves to no tech-stack "
                    "profile - every profile-driven plan law is silent for this domain")
            if settings.STRICT_STACK_RESOLUTION:
                return note
            print(f"[warn ] {note}")
            import attempt_ledger
            attempt_ledger.write(f"strategy-{slug}", event="warned",
                                 warning=note, language=language)
    # (0) THE STACK IS NAMED IN A FIELD THE ENGINE READS, not only in prose. Three consumers
    # resolve from it: the planner brief's tech-stack skill paths, the phase-2 mapping-table
    # map, and the language-keyed plan rules. A strategy that describes its stack in
    # strategy and omit it; the planner then resolves no tech-stack skill and the wave
    # parks. This asks that A stack be NAMED, never WHICH
    # stack: the values come from the description or the chosen tech-stack skill.
    contexts = [str(name).strip() for name in (strategy.get("bounded_contexts") or [])
                if str(name).strip()] if isinstance(strategy.get("bounded_contexts"), list) else []
    surfaces = strategy.get("surfaces")
    exempt = strategy.get("contexts_without_inbound")
    if not isinstance(surfaces, list):
        return (f"{path.name} declares no `surfaces` array: the security step tables ONE "
                "authorization row per inbound surface and classifies what those surfaces "
                "carry, so a strategy that names only modules and packages hides exactly the "
                "surfaces that need permissions - add `surfaces` (name, kind, context, "
                "operations) for every inbound surface, or `contexts_without_inbound` with a "
                "reason for a context that receives nothing from outside")
    problems = []
    if not contexts:
        problems.append(
            f"{path.name} declares no `bounded_contexts`: surfaces, principals and invariant "
            "owners bind to a context by exact name, and without that list the security step "
            "has nothing to attach a permission to (the slice names them - copy them)")
    seen = set()
    for position, surface in enumerate(surfaces, start=1):
        label = f"surfaces[{position}]"
        if not isinstance(surface, dict):
            problems.append(f"{label} must be an object")
            continue
        missing = [key for key in SURFACE_KEYS if not str(surface.get(key) or "").strip()
                   and not (key == "operations" and surface.get("operations"))]
        if missing:
            problems.append(f"{label} is missing or empty: {missing} "
                            f"(required keys {list(SURFACE_KEYS)})")
            continue
        unexpected = sorted(set(surface) - set(SURFACE_KEYS) - set(SURFACE_OPTIONAL_KEYS))
        if unexpected:
            problems.append(f"{label} has unsupported key(s) {unexpected}")
        name = norm_surface(surface["name"])
        if name in seen:
            problems.append(f"{label}: surface name {surface['name']!r} is declared twice - "
                            "one row per inbound surface, so one entry per name")
        seen.add(name)
        if str(surface["kind"]).strip() not in SURFACE_KINDS:
            problems.append(f"{label}: kind {surface['kind']!r} must be one of "
                            f"{list(SURFACE_KINDS)}")
        if contexts and str(surface["context"]).strip() not in contexts:
            problems.append(f"{label}: context {surface['context']!r} is not one of the "
                            f"strategy's bounded_contexts {contexts}")
        if not isinstance(surface["operations"], list) or not surface["operations"]:
            problems.append(f"{label}.operations must be a non-empty list "
                            "(GET, POST, consume, schedule, cli, internal-call, ...)")
        # ROUTE JOIN AUTHORITY: per-context sessions must cite the
        # SAME route spelling or the batch literal-join dies on the difference - so the
        # table, not each session's guess, is the authority. An `http` surface without a
        # tabled method+path cannot be planned honestly by two sessions.
        if str(surface["kind"]).strip() == "http":
            if not str(surface.get("method") or "").strip():
                problems.append(f"{label}: kind 'http' tables no `method` - the verb is a "
                                "plan fact, not a per-session guess (two sessions that guess "
                                "different routes for one surface kill the batch)")
            if not str(surface.get("path") or "").strip().startswith("/"):
                problems.append(f"{label}: kind 'http' tables no `path` starting with '/' "
                                "- the full path is a plan fact owned by phase 1")
    covered = {norm_surface(surface.get("context")) for surface in surfaces
               if isinstance(surface, dict)}
    covered |= {norm_surface((entry or {}).get("context") if isinstance(entry, dict) else entry)
                for entry in (exempt if isinstance(exempt, list) else [])}
    for context in contexts:
        if norm_surface(context) not in covered:
            problems.append(f"bounded context {context!r} declares no inbound surface and no "
                            "`contexts_without_inbound` reason: a context nobody surfaced "
                            "gets no authorization row, and an undefended surface is found "
                            "by its first caller, not by this run")
    # STEP-LOG FLOOR SHAPE LAW: the floor may be spelled as a flat
    # list of step strings OR as the per-context mapping {context: [logs]} - and NOTHING
    # ELSE. Every consumer flattens both shapes, but an ambiguous contract at the WRITE
    # boundary is where a silent skip is born: a dict floor passing a list-only reader
    # leaves promised logs unclaimed with every gate green. A
    # shape the flattener cannot read is refused HERE, while the strategy is still the
    # only file the session owns.
    obs = strategy.get("observability")
    logs = (obs or {}).get("step_logs") if isinstance(obs, dict) else None
    if isinstance(logs, dict):
        for key, value in logs.items():
            if not (isinstance(value, list)
                    and all(isinstance(step, str) and step.strip() for step in value)):
                problems.append(
                    f"observability.step_logs[{key!r}] must be a list of non-empty step "
                    "strings (or step_logs itself a flat list) - two lawful spellings, "
                    "no third shape")
    elif isinstance(logs, list):
        if not all(isinstance(step, str) and step.strip() for step in logs):
            problems.append("observability.step_logs entries must be non-empty strings")
    elif logs is not None:
        problems.append(
            "observability.step_logs must be a list of step strings or a "
            "{context: [logs]} mapping - the claim law flattens exactly these two shapes")
    problems.extend(_strategy_v2_problems(strategy, path.name))
    if problems:
        return "; ".join(problems)
    # the stack-language rule runs LAST: the specific phase-1 rules (surfaces,
    # route columns, ownership, floor shape) must report their own defect first,
    # or a generic message masks them.
    language, framework = stack_terms(strategy)
    if not language:
        # The gate demands exactly what the readers can use - and nothing else. A language is
        # what `tech-stack/<language>-*` resolves from, so without it the planner brief carries
        # no skill at all and the wave parks. A FRAMEWORK is not demanded:
        # it only unlocks the architect mapping tables, and a plan without them is still a plan.
        # Naming no stack here is not a legal posture either - that is what makes the next
        # phase fail silently instead of saying so.
        return (f"{path.name} names no stack language: the planner resolves the tech-stack "
                f"skill, the record-key vocabulary and the language-keyed plan rules from it "
                f"(under {STACK_KEYS[0]!r}.language, or the pre-split top-level `language`), so "
                "a stack that exists only in prose is invisible downstream. Copy the value from "
                "the business description - do not invent one.")
    _ = framework  # informational: absent framework => no mapping tables, empty coordinates

    return None

def _security_entry_ids(spec):
    """Every id the spec declares, section entries plus the secrets inventory."""
    ids = set()
    for section in SECURITY_ID_SECTIONS:
        for entry in spec.get(section) or []:
            if isinstance(entry, dict) and str(entry.get("id", "")).strip():
                ids.add(str(entry["id"]).strip())
    for entry in _secret_inventory(spec):
        if isinstance(entry, dict) and str(entry.get("id", "")).strip():
            ids.add(str(entry["id"]).strip())
    return ids

def _secret_inventory(spec):
    """The secrets inventory list, or [] when the section is absent or malformed (a
    hostile artifact must never crash the gate that is judging it)."""
    secrets = spec.get("secrets")
    entries = secrets.get("inventory") if isinstance(secrets, dict) else None
    return entries if isinstance(entries, list) else []

def _security_leaks(spec):
    """Realization vocabulary anywhere in the DESIGN content, as (json path, matched token).

    `metadata` is exempt: it is provenance - the timestamp, the authoring agent, and the
    board files that were read. Naming `execution-strategy-<slug>.json` there is a citation,
    not a design decision; the law being enforced is that no REQUIREMENT may name a
    realization (a product, an annotation, a class suffix, a file, a package path, a task id,
    a board folder), and an over-broad scan would refuse honest artifacts while teaching the
    agent to hide its inputs.
    """
    found = []
    for key, section in spec.items():
        if key == "metadata":
            continue
        for location, text in _security_strings(section, key):
            match = SECURITY_LEAK_RE.search(text)
            if match:
                found.append((location, match.group(0)))
    return found

def _security_capability_tokens():
    """The CLOSED security capability vocabulary, parsed live from the security-strategy
    skill's family table under the 'Capability tokens' anchor (carrier, not board state -
    same resolution law as _performance_capability_tokens). A coined token has no
    architect-table row, so its duty would be planned with no mechanism. If the table
    cannot be parsed the check FAILS OPEN - the skill
    text stays the single source."""
    if _security_capability_tokens.cache is None:
        _security_capability_tokens.cache = vocab_loader.tokens("security")
    return _security_capability_tokens.cache

def _security_capability_errors(spec):
    """Every capability token must look like a capability: lowercase kebab, 1-4 words, and
    every credential the matrix relies on must be DISCHARGED: a principal whose
    `credential_capability` no duty carries is a row no unit can answer (duty coverage
    looks complete while nothing could ever authenticate it); the gate refuses it HERE,
    where the spec is law."""
    problems = []
    closed = _security_capability_tokens()
    for duty in (spec.get("duties") or []):
        if not isinstance(duty, dict):
            continue
        token = str(duty.get("capability", "")).strip()
        if not SECURITY_CAPABILITY_RE.match(token):
            problems.append(f"duty {duty.get('spec_ref', '?')}: capability {token!r} is not an "
                            f"abstract token (lowercase kebab, one to four words)")
        elif closed and token and token not in closed:
            problems.append(
                f"duty {duty.get('spec_ref', '?')}: capability {token!r} is outside the closed "
                "security token vocabulary parsed from the security-strategy skill's family "
                "table - a token the table does not name has no mapping-table row, and "
                "'closest row' is how a duty gets a foreign mechanism. Name an existing token, or file the undecided thing "
                "as a risk/open question, never coin a term")
        kind = str(duty.get("unit_kind", "")).strip()
        if kind not in SECURITY_UNIT_KINDS:
            problems.append(f"duty {duty.get('spec_ref', '?')}: unit_kind {kind!r} must be one of "
                            f"{list(SECURITY_UNIT_KINDS)}")
    for entry in (spec.get("invariants") or []):
        if isinstance(entry, dict):
            token = str(entry.get("capability", "")).strip()
            if not SECURITY_CAPABILITY_RE.match(token):
                problems.append(f"invariant {entry.get('id', '?')}: capability {token!r} is not an "
                                "abstract token (lowercase kebab, one to four words)")
    duty_caps = {str(d.get("capability", "")).strip()
                 for d in (spec.get("duties") or []) if isinstance(d, dict)}
    row_pids = {str(pid).strip()
                for row in (spec.get("authorization_matrix") or []) if isinstance(row, dict)
                for pid in (row.get("principal_ids") or [])}
    for entry in (spec.get("principals") or []):
        if not isinstance(entry, dict):
            continue
        if (str(entry.get("authentication", "")).strip().lower() == "required"
                and str(entry.get("id", "")).strip() not in row_pids):
            problems.append(
                f"principal {entry.get('id', '?')}: authentication 'required' but it addresses "
                "NO authorization_matrix row - a credential no declared surface consumes is a "
                "guard on a door nobody built. Table the entrant's inbound surface in the "
                "strategy (phase 1 decides the entry) or drop the posture; the plan must not "
                "invent a network identity with no route to prove it on")
    for entry in (spec.get("principals") or []):
        if not isinstance(entry, dict):
            continue
        cap = str(entry.get("credential_capability", "")).strip()
        if cap and str(entry.get("id", "")).strip() in row_pids and cap not in duty_caps:
            problems.append(
                f"principal {entry.get('id', '?')}: credential_capability {cap!r} is discharged by "
                "no duty - a matrix row addressed to this principal can never be answered because "
                "the unit that ESTABLISHES the credential is unclaimed. Name the capability as a "
                "duty's `capability` (a credential-handling duty for its row's surface), or drop "
                "the row that presumes it")
    return problems

def _security_strategy_errors(slug, spec, rows):
    """Spec-vs-strategy completeness: a spec gate judging its
    artifact in isolation lets a lawful table cover only a fraction of the plan.

    `validate_security_spec` refused an EMPTY matrix, which is not the same law as the
    skill's ("One matrix row each, no row omitted"): a domain with four inbound surfaces
    and one row passed, the decomposition discharged the one row's duty, and the other
    three surfaces shipped with no permission table at all. Every check below is a join
    against phase 1's `surfaces` table, and every check is skipped when the strategy is
    absent (a board that never ran phase 1 cannot be demanded to have surfaced anything).
    """
    surfaces = strategy_surfaces(slug)
    if not surfaces:
        return []
    strategy = strategy_for(slug) or {}
    problems = []
    row_texts = [norm_surface(row.get("surface")) for row in rows]
    for position, surface in enumerate(surfaces, start=1):
        if not isinstance(surface, dict):
            continue
        name = norm_surface(surface.get("name"))
        if not name:
            continue
        if not any(name in text or text in name for text in row_texts if text):
            problems.append(
                f"surfaces[{position}] {surface.get('name')!r} is an inbound surface phase 1 "
                "declared and the authorization_matrix tables NO row for it - copy the "
                "strategy's surface name into a row's `surface` and give it its own "
                "principal, ownership rule, decision point, effect and test duty: a surface "
                "with no row has no rule, and no rule means the default is whatever the "
                "framework does when nobody configured it")
    contexts = [str(name).strip() for name in (strategy.get("bounded_contexts") or [])
                if str(name).strip()] if isinstance(strategy.get("bounded_contexts"), list) else []
    if contexts:
        for entry in [e for e in (spec.get("invariants") or []) if isinstance(e, dict)]:
            owner = str(entry.get("owner_context") or "").strip()
            if owner and owner not in contexts:
                problems.append(f"{entry.get('id', 'SI-??')}: owner_context {owner!r} is not one "
                                f"of the strategy's bounded_contexts {contexts} - a rule owned "
                                "by no context is enforced by no module")
    slice_report = _read_json(domain_path(slug))
    if slice_report is not None:
        haystack = norm_surface(json.dumps(slice_report))
        for entry in [e for e in (spec.get("principals") or []) if isinstance(e, dict)]:
            source = str(entry.get("source") or "").strip()
            if not source or source.lower() in SECURITY_SOURCE_SECTIONS:
                continue
            if norm_surface(source) not in haystack:
                problems.append(
                    f"{entry.get('id', 'P-??')}: principal source {source!r} traces to no "
                    "entry of the domain slice - an entrant the inputs never declared is an "
                    "invention; name the `actors`/`external_systems` entry verbatim or move "
                    "the question to `open_questions`")
    persistence = strategy.get("persistence")
    data_model = persistence.get("data_model") if isinstance(persistence, dict) else None
    if str(data_model or "").strip() and not (spec.get("data_classification") or []):
        problems.append(
            "data_classification is empty while the strategy's `persistence.data_model` "
            "declares persisted concepts - nothing in the plan is then classified, so log "
            "redaction, error bodies and exports have no rule to follow and every field is "
            "public by default")
    return problems

def validate_security_spec(slug):
    """Gate for one domain's security spec. None when the artifact is parseable and lawful.

    Six laws live here: four the artifact must satisfy ALONE (no later per-unit gate can
    see them), one that joins it back to phase 1, and one that closes the risk register:
    (1) LANGUAGE SEPARATION - the artifact states requirements, never realizations. A
        framework or library name, an annotation, a framework-suffixed class, a file name, a
        package path, a task id or a board folder in any string means the security step
        decided the architect's job; the leak is reported at its exact JSON path;
    (2) DUTY CLOSURE - every authorization row, every invariant, and every PII data class
        whose masking posture promises work is discharged by at least one duty, and every
        duty `spec_ref` resolves. A rule with no owning unit is prose, the same failure
        class the step-log claim gate killed for observability;
    (3) the IDOR law - a row addressed by client-supplied identifiers states an ownership
        predicate or declares the resource public;
    (4) the disclosure law - `restricted` data is forbidden in logs, errors and exports.
    An absent file is a reason, never a pass: the pipeline asks this gate whether the
    security phase ran at all.
    """
    path = security_spec_path(slug)
    if not path.is_file():
        # str(path) when the board is patched outside the repository root (gauntlet
        # fixtures): relative_to would raise, and a gate that crashes is not a gate.
        try:
            shown = str(settings.display_path(path))
        except ValueError:
            shown = str(path)
        return f"security spec not found: {shown}"
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"{path.name} is not valid JSON: {exc}"
    if not isinstance(spec, dict):
        return f"{path.name} must be a JSON object"
    problems = []
    if spec.get("report_type") != "security-spec":
        problems.append(f"report_type must be 'security-spec', found {spec.get('report_type')!r}")
    if spec.get("slug") != slug:
        problems.append(f"slug must be {slug!r}, found {spec.get('slug')!r}")
    missing = [key for key in SECURITY_SPEC_KEYS if key not in spec]
    if missing:
        problems.append(f"missing keys {missing}")
    leaks = _security_leaks(spec)
    if leaks:
        for location, token in leaks[:6]:
            problems.append(f"{location}: names {token!r}, a REALIZATION - keep the requirement "
                            "and its capability token; the architect maps tokens to mechanisms "
                            "with the tech-stack skill")
        if len(leaks) > 6:
            problems.append(f"... and {len(leaks) - 6} more realization names")
    rows = [row for row in (spec.get("authorization_matrix") or []) if isinstance(row, dict)]
    if not rows:
        problems.append("authorization_matrix is empty: every inbound surface needs exactly one row")
    principals = {str(entry.get("id")).strip() for entry in (spec.get("principals") or [])
                  if isinstance(entry, dict) and str(entry.get("id", "")).strip()}
    for row in rows:
        rid = str(row.get("id", "?"))
        if row.get("default") != "deny":
            problems.append(f"{rid}: default must be 'deny' (deny-by-default is the posture, not a choice)")
        if not str(row.get("test_duty", "")).strip():
            problems.append(f"{rid}: no test_duty - an untested permission rule is a rule nobody proves")
        point = row.get("decision_point")
        if not isinstance(point, dict) or not point:
            problems.append(f"{rid}: no decision_point naming the layer and component that enforce it")
        elif str(point.get("layer", "")).strip() not in (
                strategy_layers(slug) or SECURITY_LAYER_WORDS):
            problems.append(
                f"{rid}: decision_point.layer {point.get('layer')!r} is not a layer this "
                "plan declares (strategy `layers`; the legacy default set only when the "
                "strategy declares none) - name a declared layer, never a file: the "
                "architecture belongs to the seed, the consistency check belongs to us")
        clients = row.get("client_supplied_ids") or []
        if clients and str(row.get("ownership_rule", "none")) == "none":
            problems.append(f"{rid}: addresses client-supplied ids {clients} with ownership_rule 'none' "
                            "- the IDOR hole: name the tenant/owner predicate or declare the resource public")
        for pid in row.get("principal_ids") or []:
            if str(pid).strip() not in principals:
                problems.append(f"{rid}: principal {pid!r} is declared by no principals entry")
    for entry in [e for e in (spec.get("data_classification") or []) if isinstance(e, dict)]:
        if entry.get("class") == "restricted":
            loose = [field for field in SECURITY_VISIBILITY_FIELDS
                     if entry.get(field) != "forbidden"]
            if loose:
                problems.append(f"{entry.get('id', '?')}: class 'restricted' but {loose} are not "
                                "'forbidden' - a secret in a log line or error body is a disclosure")
    problems.extend(_security_capability_errors(spec))
    declared = _security_entry_ids(spec)
    claimed = set()
    duties = [duty for duty in (spec.get("duties") or []) if isinstance(duty, dict)]
    if not duties:
        problems.append("duties is empty: nothing in the spec reaches a scheduled unit")
    problems.extend(duty_owner_errors(spec, slug))
    pair_owner = {}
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
        # one duty per unique obligation: a second duty repeating (capability, unit_kind)
        # IN THE SAME OWNER CONTEXT re-spells the same enforceable fact with a new id -
        # merge it via covers. The same pair in two DIFFERENT contexts is two duties, each
        # naming its owner_context: two semaphores in two contexts are two enforcing units.
        owner = str(duty.get("owner_context", "")).strip()
        # (owner naming is judged once, by ddd._specs.duty_owner_errors, which both rungs of
        # the join - missing and off-vocabulary - read from the strategy's contexts)
        pair = (str(duty.get("capability", "")).strip(),
                str(duty.get("unit_kind", "")).strip(), owner)
        if all(pair[:2]) and pair in pair_owner:
            problems.append(f"duty {ref}: repeats the (capability, unit_kind, owner_context) "
                            f"{pair} of duty {pair_owner[pair]} - discharge both rules from "
                            "ONE duty: keep the primary spec_ref and list the other rule ids "
                            "in its `covers`")
        else:
            pair_owner.setdefault(pair, ref)
    for rule in rows + [e for e in (spec.get("invariants") or []) if isinstance(e, dict)]:
        rid = str(rule.get("id", "")).strip()
        if rid and rid not in claimed:
            problems.append(f"{rid}: rule with no owning duty - a rule nobody schedules is prose, "
                            "and the decomposition is refused until one unit claims it")
    # DC closure: a PII data class whose masking posture
    # PROMISES work ("partial", "yes", anything but "none") and which no duty claims
    # is a redaction obligation scheduled nowhere. Retention/deletion postures carry their own
    # decision in the value ("operator-defined" rides the visible risk channel);
    # masking does not, so the claim must be a machine edge.
    for entry in [e for e in (spec.get("data_classification") or []) if isinstance(e, dict)]:
        cid = str(entry.get("id", "")).strip()
        masking = str(entry.get("masking", "")).strip().lower()
        pii = str(entry.get("pii", "")).strip().lower() == "true"
        if cid and pii and masking not in ("", "none", "n/a", "not-applicable") \
                and cid not in claimed:
            problems.append(
                f"{cid}: PII data class with masking posture {entry.get('masking')!r} is "
                "discharged by NO duty - add the duty id whose spec_ref or covers names "
                f"{cid} (the redaction or envelope duty that already guards this class), "
                "or set masking to 'none' to declare the posture as a decision (rule (2))")
    problems.extend(_security_risk_errors(spec, declared))
    problems.extend(_security_strategy_errors(slug, spec, rows))
    if problems:
        return "; ".join(problems)
    return None

def security_spec_slugs():
    """Every domain that already has a security spec, in stable order."""
    return sorted(path.name.removeprefix(SECURITY_SPEC_PREFIX).removesuffix(".json")
                  for path in settings.COMPLETE_DIR.glob(f"{SECURITY_SPEC_PREFIX}*.json"))

_security_capability_tokens.cache = None

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
