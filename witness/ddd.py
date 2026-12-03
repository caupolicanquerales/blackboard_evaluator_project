"""DDD artifact gates: validate discovery files, context maps, strategies, security specs.

The reports themselves are produced by the specialist agents; these gates decide
whether a phase may be skipped and whether one finished cleanly.
"""
import json
from pathlib import Path
import re
import subprocess
import sys

import settings
from task_rules import STACK_KEYS, stack_table, stack_terms, strategy_layers  # noqa: E402  (one representation of the
# plan-declared architecture read: task records and the security gate ask the SAME
# strategy `layers` vocabulary; the engine never keeps its own copy of a domain's shape)


SECURITY_SPEC_PREFIX = "security-spec-"
STRATEGY_PREFIX = "execution-strategy-"
# Phase 1's inbound-surface table (the security step's join key). The architect writes it,
# the spec copies `name` VERBATIM into `authorization_matrix[].surface`, and the
# decomposition wires the unit that enforces the row to the unit that IS the surface.
# A surface the plan never names cannot get a row, and a row with no surface is invention.
SURFACE_KEYS = ("name", "kind", "context", "operations")
SURFACE_OPTIONAL_KEYS = ("traced_from", "method", "path")
SURFACE_KINDS = ("http", "consumer", "job", "cli", "internal-call")

# The keys phase 1's OWN gate refuses a strategy for missing. Declared once because it has
# two users that must never drift: the refusal messages below print these names, and the
# contracts suite asserts the artifact's PRODUCER profile names every one of them.
#
# That assertion is the fix for the class, not the instance (2026-12-03): `tech_stack` was
# required by three readers, refused by nothing, and named in NO profile and NO skill. The
# strategy agent therefore produced a strategy that satisfied every gate it was shown while
# omitting a field it had never been told existed, and the planner parked with no stack to
# resolve its skills from. A model cannot violate a rule it was never given - so either the
# rule is in the profile, or the gate is a trap.
STRATEGY_CONTRACT_KEYS = ("tech_stack", "bounded_contexts", "surfaces",
                          "contexts_without_inbound", "observability")
# A `principals[].source` may cite an entry of the slice (the law) or, on boards written
# before the trace was machine-checked, the NAME of the section it came from.
SECURITY_SOURCE_SECTIONS = ("actors", "external_systems", "external system", "context-map",
                            "cross_boundary_flows", "principals", "relationships")

# The spec's own key list (the skill's references/security-spec.schema.json is the same
# contract in data form): a missing surface is an unasked question, not an empty table the
# next agent reads as "none needed".
SECURITY_SPEC_KEYS = ("schema_version", "report_type", "slug", "metadata", "assumptions",
                     "trust_boundaries", "principals", "data_classification",
                     "authorization_matrix", "invariants", "secrets", "error_policy",
                     "duties", "risks", "open_questions")
SECURITY_ID_SECTIONS = ("assumptions", "trust_boundaries", "principals", "data_classification",
                        "authorization_matrix", "invariants", "risks")
SECURITY_VISIBILITY_FIELDS = ("log_visibility", "error_visibility", "export_visibility")
SECURITY_CAPABILITY_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+){0,3}$")
# FALLBACK ONLY: decision_point.layer is checked against the PLAN's declared
# strategy `layers` first (task_rules.strategy_layers); this legacy set applies only
# to strategies that declare no vocabulary. The engine owns consistency, the seed
# owns the architecture.
SECURITY_LAYER_WORDS = ("interface", "application", "domain", "infrastructure")
SECURITY_UNIT_KINDS = ("policy-port", "policy-adapter", "ownership-predicate", "validator",
                       "redaction", "audit-event", "credential-handling", "key-custody",
                       "classification-rule")
# A risk is discharged by a control this spec declares, OR accepted on the record - never left
# hanging. `RISK_ACCEPTED_PREFIXES` is the explicit form of "we will not mitigate this here": legal,
# but it must state its residual, and the pipeline prints it. An unbacked risk is the one finding a
# green run forgets, because nothing downstream is required to claim it.
RISK_ACCEPTED_PREFIXES = ("accepted", "none", "operator", "out-of-scope", "not-applicable")
# "Stack-agnostic" is only real if something checks it. The words below name a REALIZATION -
# a product, a library, an annotation, a file, a package path, a task id, an engine folder -
# and every one of them belongs to the architect (with the tech-stack skill) or to the
# container, never to this artifact. Ordinary English stays legal, so the list holds
# unambiguous proper nouns only: no "passport" (a traveller's document is PII), no "flask"
# (lab glassware is an asset), no "queue" (a buffer is a domain concept), no "react" or
# "angular" (verbs and adjectives first).
SECURITY_LEAK_WORDS = (
    "spring", "springboot", "spring-security", "springframework", "hibernate", "shiro",
    "keycloak", "passport-jwt", "passport-http", "fastify", "django", "gorilla-mux", "jsonwebtoken",
    "nestjs", "fastapi", "flyway", "liquibase", "logback", "log4j", "slf4j", "micrometer",
    "hashicorp", "istio", "envoy proxy", "tomcat", "undertow", "netty", "okhttp", "axios",
    "jackson", "gson", "serde", "webpack",
    # the performance/AI tiers' vocabularies (2026-11-19): the same law - a spec that names
    # a realization has decided the architect's job. Ambiguous common nouns stay OUT of the
    # list by doctrine (no "celery", no "prometheus", no "transformers").
    "hikaricp", "resilience4j", "langchain", "langgraph", "litellm", "vllm", "ollama",
    "openai", "anthropic", "pgvector", "pinecone", "weaviate", "memcached", "redis",
    "kafka", "rabbitmq", "sidekiq",
)
SECURITY_LEAK_RE = re.compile(
    r"\b(?:" + "|".join(SECURITY_LEAK_WORDS) + r")\b"
    # an annotation or decorator is a realization by shape, wherever it appears
    + r"|(?:^|(?<=\s))@[A-Za-z][\w.]*"
    # a framework-suffixed class name (UserController, BearerTokenFilter)
    + r"|\b[A-Z][A-Za-z0-9]*(?:Controller|Filter|Middleware|Interceptor|Decorator|Provider|"
      r"Guard|Bean|Repository|Strategy)\b"
    # a file name, a package path, a task id, or a board folder
    + r"|\b[\w.-]+\.(?:java|kt|kts|py|ts|tsx|js|jsx|go|rs|ya?ml|properties|toml|ini|sql|xml|json)\b"
    + r"|\b(?:[a-z][a-z0-9]*\.){2,}[a-z][a-z0-9]*\b"
    + r"|\bT[0-4]-\d{3}\b"
    # a stage NUMBER is a scheduling decision; the word "stage" in prose is not
    + r"|\bstage\s*[0-4]\b"
    # an agent name is a handoff to a session, not a requirement (metadata.agent is exempt)
    + r"|\bagent-(?:container|architect|coder|tester|evaluator|assembly|database|security|"
      r"performance|ai)\b"
    + r"|\b(?:blackboard|red-phase|coder-changes|ast-context|gate-cache|weave-results|"
      r"execution-strategy)\b", re.I)

# ONE home for the board's artifact filename shapes (2026-11-26: these prefixes were
# re-spelled as raw literals at a dozen sites - same "case per problem" growth as the
# toolchain tables that stacks.py consolidated; the layout belongs here, once).
DOMAIN_PREFIX = "domain-boundary-"
DOMAIN_GLOB = DOMAIN_PREFIX + "*.json"
CONTEXT_MAP_PREFIX = "context-map-"
CONTEXT_MAP_GLOB = CONTEXT_MAP_PREFIX + "*.json"


def domain_path(slug):
    return settings.DOMAIN_DIR / f"{DOMAIN_PREFIX}{slug}.json"


def context_map_path(slug):
    return settings.CONTEXT_MAP_DIR / f"{CONTEXT_MAP_PREFIX}{slug}.json"

def _security_strings(value, path=""):
    """Every string in a nested artifact, with its JSON path for the refusal message."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _security_strings(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for position, item in enumerate(value):
            yield from _security_strings(item, f"{path}[{position}]")
    elif isinstance(value, str):
        yield path or "$", value


def database_slugs():
    """Slugs of every execution strategy the architect wrote, in stable order."""
    return sorted(
        file.stem.removeprefix("execution-strategy-")
        for file in settings.COMPLETE_DIR.glob("execution-strategy-*.json")
    )


def security_spec_path(slug):
    """Board location of one domain's security spec (the security architect's artifact)."""
    return settings.COMPLETE_DIR / f"{SECURITY_SPEC_PREFIX}{slug}.json"


def strategy_path(slug):
    """Board location of one domain's execution strategy (phase 1's artifact)."""
    return settings.COMPLETE_DIR / f"{STRATEGY_PREFIX}{slug}.json"


def _read_json(path):
    """Parsed JSON object at `path`, or None when absent/unreadable/not an object: a
    missing input makes a cross-artifact check inapplicable, never a false refusal."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def strategy_for(slug):
    """The domain's execution strategy, or None when phase 1 never wrote a readable one."""
    return _read_json(strategy_path(slug))


def norm_surface(text):
    """Comparison form of a surface name: case, punctuation and spacing are not identity."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).split())


def strategy_surfaces(slug):
    """Phase 1's declared inbound surfaces: the list (possibly empty), or None when no
    strategy is readable. `[]` and `None` mean different things to the gates: an empty
    table is a strategy that names no surface (refused at phase 1), an absent strategy is
    a board that never went through phase 1 (judged by what it can answer)."""
    strategy = strategy_for(slug)
    if strategy is None:
        return None
    surfaces = strategy.get("surfaces")
    return surfaces if isinstance(surfaces, list) else []


def strategy_contexts(slug):
    """The strategy's declared bounded-context names (exact spellings), or None when the
    strategy is not readable. Duty `owner_context` join keys resolve against this list:
    one (capability, unit_kind) enforced in two contexts is TWO duties."""
    strategy = strategy_for(slug)
    if strategy is None:
        return []
    contexts = strategy.get("bounded_contexts")
    if not isinstance(contexts, list):
        return []
    return [str(name).strip() for name in contexts if str(name).strip()]


# ---------------------------------------------------------------------------
# PHASE 2 DUTY DIGEST (2026-11-20 context-blow-up fix)
# The architect's tasks phase used to read three raw specs (matrix rows, classifications,
# secrets, error policy, workload, risks - sections it never maps) plus three markdown
# mapping tables, and hand-join every duty's covers back to its rule row. The digest does
# that join in Python: ONE compact file with each duty carrying its own rule row, its
# expanded covers, and its mapping-table rows pre-attached. A token with no table row is
# recorded in `gaps` - visible, so the architect reads THAT table section instead of the
# whole file, and a missing row can never silently degrade into recall.
PHASE2_DIGEST_PREFIX = "phase2-digest-"
PHASE2_TABLES = {  # spec file prefix -> mapping table (the spring stack is the only one today)
    "security-spec-": ".opencode/skills/tech-stack-architect/spring-security-architect/SKILL.md",
    "performance-spec-": ".opencode/skills/tech-stack-architect/spring-performance-architect/SKILL.md",
    "ai-spec-": ".opencode/skills/tech-stack-architect/spring-ai-architect/SKILL.md",
}


def phase2_stack_tables(slug):
    """Map each spec phase to the PLANNED stack's mapping table (2026-11-24): reading
    PHASE2_TABLES unconditionally injects Spring rows and Spring build_coordinates into a
    Python/TypeScript digest - wrong-stack facts wearing plan-fact clothes, exactly what the
    planner then copies VERBATIM into intents. Resolution mirrors the brief's stack-skill
    law: an architect directory `<token>-<phase>-architect` whose token shares a prefix with
    the strategy's framework (or language) family. A stack without mapping tables resolves
    to None per phase - the digest then states the honest shape (no table, every duty
    listed under `unmapped_duties`, `build_coordinates` EMPTY, never absent: a key that
    sometimes exists is a field every session must hunt to disprove). A strategy with no
    tech_stack at all (legacy boards, pre-split fixtures) keeps today's default map."""
    default = dict(PHASE2_TABLES)
    stack = stack_table(strategy_for(slug) or {})
    fw = re.findall(r"[a-z]+", str(stack.get("framework") or "").strip().lower())
    lg = re.findall(r"[a-z]+", str(stack.get("language") or "").strip().lower())
    if not fw and not lg:
        return default
    arch = Path(__file__).resolve().parents[1] / ".opencode" / "skills" / "tech-stack-architect"
    stems = sorted(d.name for d in arch.iterdir() if d.is_dir()) if arch.is_dir() else []
    out = {}
    for prefix in PHASE2_TABLES:
        phase = prefix.replace("-spec-", "")
        hit = None
        for stem in stems:
            if not stem.endswith(f"-{phase}-architect"):
                continue
            token = stem.split("-")[0]
            fams = [t for t in (fw[0] if fw else "", lg[0] if lg else "") if t]
            if any(f == token or f.startswith(token) or token.startswith(f) for f in fams):
                hit = f".opencode/skills/tech-stack-architect/{stem}/SKILL.md"
                break
        out[prefix] = hit
    return out


def tmp_base():
    """The scratch-channel root: ONE source of truth for every planning file. Reads
    settings at call time (a module constant would freeze the path before an isolated
    world re-points it)."""
    return Path(getattr(settings, "TMP_BASE", "/tmp"))


def phase2_digest_path(slug):
    """Same scratch channel the drafts use (edit grants already cover it; the repo
    stays clean)."""
    return tmp_base() / f"{PHASE2_DIGEST_PREFIX}{slug}.json"


def _digest_rule_index(spec, sections):
    """id -> (section, entry) for every rule row a duty may reference in this spec."""
    index = {}
    for label, entries in sections:
        if label == "secrets.inventory":
            entries = ((spec.get("secrets") or {}).get("inventory") or [])
        elif label == "workload.entries":
            entries = ((spec.get("workload") or {}).get("entries") or [])
        else:
            entries = spec.get(label) or []
        for entry in entries:
            if isinstance(entry, dict) and str(entry.get("id", "")).strip():
                index[str(entry["id"]).strip()] = (label, entry)
    return index


def _digest_table_rows(table_path, wanted_tokens, wanted_kinds):
    """The mapping table (the first pipe table whose header names a token/family column AND
    a unit column) reduced to rows a duty actually claims. Returns None when no such table
    parses - the architect must then read the file itself, and the digest says so.
    The mapping table is a CARRIER (source tree), not board state: resolve it against this
    module's repository root, so a rebased settings.ROOT (gauntlet sandbox) cannot starve
    the digest - the specs it joins remain board paths.

    Each kept row carries its own token/kind sets (2026-11-20): the digest attaches the
    MATCHED row to the duty that asked for it, so the planner copies a mechanism without
    ever opening the table - the reading is Python's, the mapping stays the architect's."""
    repo_base = Path(__file__).resolve().parents[1]
    try:
        lines = (repo_base / table_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    table, best = [], None
    for line in lines + [""]:
        if line.startswith("|"):
            cells = [c.strip().strip("`*") for c in line.strip().strip("|").split("|")]
            if set("".join(cells)) <= set("-: ") or not any(cells):
                continue
            table.append(cells)
            continue
        if table:
            head = " ".join(c.lower() for c in table[0])
            if ("token" in head or "family" in head) and "unit" in head:
                best = table
                break
            table = []
    if best is None:
        return None
    header, rows, seen_tokens, seen_kinds = best[0], [], set(), set()
    head = " ".join(c.lower() for c in header)
    by_token = "family" not in head  # security/AI tables key rows on the token cell;
    # the performance table keys on unit_kind (its first cell is a family LABEL, never a token)
    for cells in best[1:]:
        # mapping tables may merge several tokens in one cell ("a / b") or several
        # unit kinds ("x + y") - match on the split members, not the whole cell
        keys = {t.strip().strip("`*").lower() for t in re.split(r"[/,]", cells[0]) if t.strip()}
        kind_cell = cells[1] if len(cells) > 1 else ""
        kinds = {k.strip().strip("`*").lower() for k in re.split(r"[+,/]", kind_cell) if k.strip()}
        hit = bool(keys & wanted_tokens) if by_token else bool(kinds & wanted_kinds)
        if hit:
            rows.append({"cells": cells, "tokens": sorted(keys), "kinds": sorted(kinds)})
            seen_tokens |= keys
            seen_kinds |= kinds
    return {"table": table_path, "header": header, "rows": rows,
            "seen_tokens": seen_tokens, "seen_kinds": seen_kinds}


def _digest_duty_row(table_info, duty):
    """The one mapping-table row a duty claims: the FIRST kept row whose TOKEN set
    contains the duty's capability. Kind never matches: a shape (policy-adapter, validator)
    is shared by many rows, so a shape-match borrows some other duty's mechanism - the
    planner is then FAITHFULLY copying poison the digest manufactured (2026-11-24 seed-002
    v2: SI-03 `append-only-write`, unit_kind policy-adapter, was handed the `scope-check`
    row's `hasAuthority("SCOPE_...")` mechanism because the shape matched; the security
    chain task shipped claiming append-only with an authorization mechanism). None is
    honest - the duty appears in `unmapped_duties` and only THAT sends the architect to
    the raw table, where an absent token is a reported flow defect."""
    if table_info is None:
        return None
    cap = str(duty.get("capability", "")).strip().lower()
    for row in table_info["rows"]:
        if cap in row["tokens"]:
            return row
    return None


BUILD_COORDINATES_RE = re.compile(r"^#+\s*Build coordinates.*?$", re.M | re.I)


def _digest_build_coordinates(table_path):
    """The table's Build-coordinates pipe rows, extracted ONCE per spec phase (2026-11-20):
    a coordinate the scaffold lacks becomes the ONE lawful stage-0 manifest task, and the
    planner must be able to schedule it without opening the table - the coordinates are
    plan inputs, not prose. [] when the table has no such section or is unreadable."""
    repo_base = Path(__file__).resolve().parents[1]
    try:
        text = (repo_base / table_path).read_text(encoding="utf-8")
    except OSError:
        return []
    match = BUILD_COORDINATES_RE.search(text)
    if not match:
        return []
    rows, started = [], False
    for line in text[match.end():].splitlines():
        if line.startswith("|"):
            started = True
            cells = [c.strip().strip("`*") for c in line.strip().strip("|").split("|")]
            if set("".join(cells)) <= set("-: ") or not any(cells):
                continue
            if cells[0].lower().startswith("coordinate"):
                continue
            rows.append(cells)
        elif started:
            break
        # a '#' line before the first pipe is the header's comment continuation - keep scanning
    return rows


def write_phase2_digest(slug):
    """Build /phase2-digest-<slug>.json for the architect's tasks phase. Returns (path,
    problems): a digest is only lawful when EVERY claimed capability found its table row
    set or was listed as a gap, and a duty whose spec_ref/covers id resolves to nothing
    here is a spec the emit gate would refuse later - surface it now, not in the session."""
    strategy = strategy_for(slug)
    if strategy is None:
        return None, [f"no readable execution strategy for {slug}"]
    sections = {
        "security": ("authorization_matrix", "invariants", "data_classification",
                     "trust_boundaries", "secrets.inventory", "principals"),
        "performance": ("workload.entries", "budgets", "invariants", "assumptions"),
        "ai": ("capabilities", "invariants", "model_roles"),
    }
    problems, duties, mechanisms, specs, rules = [], [], {}, {}, {}
    build_coordinates = {}
    stack_tables = phase2_stack_tables(slug)
    for phase, prefix in (("security", "security-spec-"),
                          ("performance", "performance-spec-"),
                          ("ai", "ai-spec-")):
        path = settings.COMPLETE_DIR / f"{prefix}{slug}.json"
        specs[phase] = "present" if path.is_file() else \
            ("waived" if phase == "security" and _waiver_note(slug)[0] else "absent")
        if not path.is_file():
            continue
        spec = _read_json(path)
        if spec is None:
            problems.append(f"{path.name} is not readable JSON")
            continue
        table_path = stack_tables.get(prefix)
        index = _digest_rule_index(spec, [(k, None) for k in sections[phase]])
        phase_duties = [d for d in (spec.get("duties") or []) if isinstance(d, dict)]
        wanted_tokens = {str(d.get("capability", "")).strip().lower() for d in phase_duties}
        wanted_kinds = {str(d.get("unit_kind", "")).strip().lower() for d in phase_duties}
        table = _digest_table_rows(table_path, wanted_tokens, wanted_kinds) if table_path else None
        gaps = []
        if table_path is None:
            # no mapping table exists for the PLANNED stack (2026-11-24): every duty of this
            # phase is an honest unmapped gap rather than another stack's rows copied into
            # this plan; not a digest problem - the planner reports the flow defect per its
            # brief ("no tables listed => reported gap for phase 1").
            gaps = sorted(f"{d.get('spec_ref')}:{str(d.get('capability', '')).strip().lower()}/"
                          f"{str(d.get('unit_kind', '')).strip().lower()}" for d in phase_duties)
            mechanisms[phase] = {"table": None, "header": None, "rows": []}
        elif table is None:
            problems.append(f"{path.name}: mapping table {table_path} unreadable - "
                            "the architect must read it directly")
        else:
            for duty in phase_duties:
                cap = str(duty.get("capability", "")).strip().lower()
                kind = str(duty.get("unit_kind", "")).strip().lower()
                if cap not in table["seen_tokens"]:
                    gaps.append(f"{duty.get('spec_ref')}:{cap}/{kind}")
            mechanisms[phase] = {"table": table["table"], "header": table["header"],
                                 "rows": table["rows"]}
        coordinates = _digest_build_coordinates(table_path) if table_path else []
        if coordinates:
            build_coordinates[phase] = {"table": table_path, "rows": coordinates}
        if gaps:
            mechanisms.setdefault(phase, {"table": table_path, "rows": []})
            mechanisms[phase]["unmapped_duties"] = sorted(gaps)
        for duty in phase_duties:
            ref = str(duty.get("spec_ref", "")).strip()
            entry = index.get(ref)
            if entry is None:
                problems.append(f"{path.name} duty {ref}: spec_ref resolves to no rule row here")
            covered = []
            for cid in (duty.get("covers") or []):
                cid = str(cid).strip()
                centry = index.get(cid)
                if centry is None:
                    problems.append(f"{path.name} duty {ref}: covers id {cid!r} resolves to no rule row")
                    continue
                covered.append(cid)
                if cid not in rules:
                    rules[cid] = {"section": centry[0], "entry": centry[1]}
            if ref in index and ref not in rules:
                rules[ref] = {"section": entry[0], "entry": index[ref][1]}
            row = _digest_duty_row(table, duty)
            duties.append({"spec": phase, "spec_ref": ref,
                           "obligation": duty.get("obligation"),
                           "capability": duty.get("capability"),
                           "unit_kind": duty.get("unit_kind"),
                           "owner_context": duty.get("owner_context") or None,
                           "covers": covered,
                           # 2026-11-20: the mechanism travels WITH the duty - the planner
                           # copies cells[3]/cells[4] (identifier, key) from here and never
                           # opens the table unless this duty is listed under unmapped_duties.
                           "table_row": {"header": (table or {}).get("header"),
                                         "cells": (row or {}).get("cells")} if row else None})
    persistence = strategy.get("persistence") or {}
    contexts = strategy_contexts(slug)
    # COMMITMENTS channel (2026-11-26): the strategy's risk lines split by VOICE.
    # "accepted:" lines are exposures the plan chose to live with - documentation,
    # never work. Every other line is a COMMITMENT the map adjudicated and phase 1
    # accepted (an ordering, a fallback, a serialization): decomposition must land it
    # on an enforcing unit or report it as a phase-1 gap. Carried on the digest - the
    # session's own input - because DG6's audit rightly keeps the whole strategy file
    # out of the slices, while a decision no unit carries ships as prose.
    _risk_lines = [str(r).strip() for r in (strategy.get("risks") or []) if str(r).strip()]
    digest = {
        "slug": slug,
        "specs": specs,
        "commitments": [r for r in _risk_lines if not r.lower().startswith("accepted:")],
        "surfaces": strategy.get("surfaces") or [],
        "bounded_contexts": contexts,
        "draft_order": context_draft_order(slug),
        "data_model": persistence.get("data_model") or [],
        "observability": strategy.get("observability") or {},
        "duties": duties,
        "rules": rules,
        "mechanisms": mechanisms,
        "build_coordinates": build_coordinates,
    }
    path = phase2_digest_path(slug)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(digest, indent=1), encoding="utf-8")
    except OSError as exc:
        problems.append(f"digest write failed: {exc}")
    # stale slices of SUPERSEDED context names must not linger (2026-11-20 audit: /tmp
    # held slices of two contexts this board no longer has - a wrong-path read could
    # have loaded a dead generation's duties)
    keep = {context_stem(c) for c in digest["draft_order"]} | {context_stem(ROOT_CONTEXT)}
    for prefix in (PHASE2_SLICE_PREFIX, STRATEGY_SLICE_PREFIX):
        for stale_slice in tmp_base().glob(f"{prefix}{slug}-*.json"):
            stem = stale_slice.name[len(prefix) + len(slug) + 1:-len(".json")]
            if stem not in keep:
                stale_slice.unlink(missing_ok=True)
    return path, problems


# ---------------------------------------------------------------------------
# PER-CONTEXT PLANNING (2026-11-20 architect split): the planner agent runs ONE
# session per bounded context, so the digest is sliced per context and the draft
# order is decided HERE, deterministically, from the context map: providers draft
# before consumers, because a session may only pin ids that already exist on disk
# (the symbol table) - a forward pin into an undrafted context is unlawful by
# construction, and the final batch emit is the only full-plan gate.
PHASE2_SLICE_PREFIX = "phase2-slice-"
STRATEGY_SLICE_PREFIX = "strategy-slice-"

# PHASE 1.5 (2026-11-25 root restructure): the domain-wide singletons - the ONE
# configuration-artifact unit and the ONE root admission gate - belong to a dedicated
# micro-planning pass, not to "whichever bounded context drafted first". The manifest
# itself is pure data and is ENGINE-queued by plan_build_manifest(). ROOT_CONTEXT is a
# reserved pseudo-context name; strategy validation refuses a real context that claims it.
ROOT_CONTEXT = "Root & Infrastructure"
# the flattened duty - everything a claim needs travels ON the duty (2026-11-20 context
# audit round 2: the slice's rules map repeated 5.2KB of spec rows the duties already
# joined; the planner session never needs authorization_matrix, principals, assumptions,
# trust_boundaries, secrets, error_policy or risks - the FULL digest keeps all of that
# for the repair pass, which is the only session that reads forensics)
SLICE_DUTY_JOIN_KEYS = ("surface", "test_duty", "measurement", "effect_on_deny",
                        "statement", "operation", "class", "threat")
# the y5 entry-shape keys ride the duty (2026-11-24 v4): the session gets the declared
# KIND and, for route-taking surfaces, the tabled method+path ON the record it discharges
# - the entry shape is decided in Python from the strategy table, never guessed per session
SLICE_DUTY_KEYS = ("spec", "spec_ref", "capability", "unit_kind", "obligation",
                   "owner_context", "covers", "table_row",
                   "surface_kind", "surface_method", "surface_path") + SLICE_DUTY_JOIN_KEYS


def strategy_slice_path(slug, context):
    return tmp_base() / f"{STRATEGY_SLICE_PREFIX}{slug}-{context_stem(context)}.json"


def write_strategy_slice(slug, context):
    """Write strategy-slice-<slug>-<context>.json in the scratch channel - the
    planner's ONLY view of phase 1.

    Context-scoped by field: surfaces and step logs carry a context key, so they filter
    exactly; packages filter to shared + this context's own; risks and build_order are
    phase-1 output for the OPERATOR, never a planning input, and drop. persistence stays
    in full: one domain ships one schema, and a context that reads what another wrote is
    the normal shape - null-ing it out would delete the store law the repository units
    need, so the honest slice keeps it and drops only the prose. (2026-11-20 audit: the
    full strategy rode every per-context session; this file is ~half of it.)
    Two fields stay WHOLE on purpose (2026-11-24 seed-002): `composition_root_surfaces` -
    a unit that installs the entry-wide gate (chain, filter list, router) decides which
    routes of the WHOLE root live, and a per-context surface list hid the sibling's stream
    route behind a "rest denied" clause; and `rules` - the description's numeric bounds,
    windows and status names ride phase 1's table, because every later phase reads the
    strategy and the digest, never the seed."""
    strategy = strategy_for(slug)
    if strategy is None:
        return None, [f"no readable execution strategy for {slug}"]
    if str(context or "") == ROOT_CONTEXT:
        # the ROOT pass sees the WHOLE domain: every surface (the gate must account for
        # all of them), every rule (the config unit seeds their defaults), the full
        # floor, the persistence drivers - nothing is filtered away, because ROOT owns
        # exactly the responsibilities no bounded context may own
        root_payload = {
            "slug": slug, "context": ROOT_CONTEXT,
            "project_root": strategy.get("project_root"),
            "tech_stack": stack_table(strategy),
            "layers": strategy.get("layers"),
            "module_layout": strategy.get("module_layout") or {},
            "bounded_contexts": strategy_contexts(slug),
            "surfaces": [s for s in (strategy.get("surfaces") or []) if isinstance(s, dict)],
            "composition_root_surfaces": [
                {k: v for k, v in s.items() if k in ("name", "context", "kind", "method", "path")}
                for s in (strategy.get("surfaces") or []) if isinstance(s, dict)
                and str(s.get("name", "")).strip()],
            "rules": [r for r in (strategy.get("rules") or []) if isinstance(r, dict)],
            "persistence": strategy.get("persistence") or {},
            "observability": dict(strategy.get("observability") or {}),
        }
        root_path = strategy_slice_path(slug, ROOT_CONTEXT)
        try:
            root_path.write_text(json.dumps(root_payload, indent=1), encoding="utf-8")
        except OSError as exc:
            return None, [f"strategy root-slice write failed: {exc}"]
        return root_path, []
    persistence = strategy.get("persistence") or {}
    data_model = persistence.get("data_model") or []
    owned = bool(data_model) or bool(persistence.get("drivers"))
    observability = dict(strategy.get("observability") or {})
    if isinstance(observability.get("step_logs"), dict):
        observability["step_logs"] = {context: (observability["step_logs"].get(context) or [])}
    if isinstance(observability.get("contexts"), list):
        observability["contexts"] = [context]
    module_layout = strategy.get("module_layout") or {}
    surfaces = [s for s in (strategy.get("surfaces") or [])
                if isinstance(s, dict) and str(s.get("context", "")).strip() == context]
    payload = {
        "slug": slug,
        "context": context,
        "project_root": strategy.get("project_root"),
        "tech_stack": stack_table(strategy),
        "layers": strategy.get("layers"),
        "module_layout": module_layout,
        "surfaces": surfaces,
        # WHOLE composition root, not just this context (2026-11-24 seed-002): a root-wide
        # admission unit (chain/filter/router) must see every route it governs, including a
        # sibling context's, or its terminal deny closes a surface this session never sees.
        "composition_root_surfaces": [
            {k: v for k, v in s.items() if k in ("name", "context", "kind", "method", "path")}
            for s in (strategy.get("surfaces") or []) if isinstance(s, dict)
            and str(s.get("name", "")).strip()],
        "rules": [r for r in (strategy.get("rules") or []) if isinstance(r, dict)],
        "contexts_without_inbound": [c for c in (strategy.get("contexts_without_inbound") or [])
                                     if isinstance(c, dict)
                                     and str(c.get("context", "")).strip() == context],
        "persistence": {k: v for k, v in persistence.items()
                        if k in ("drivers", "storage_paradigm", "data_model", "queries",
                                 "migration_plan")} if owned else None,
        "observability": observability,
    }
    path = strategy_slice_path(slug, context)
    try:
        path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    except OSError as exc:
        return None, [f"strategy slice write failed: {exc}"]
    return path, []


def context_stem(context):
    """File-safe form of a bounded-context name (the strategy spells them in English)."""
    return "-".join(re.sub(r"[^a-z0-9]+", " ", str(context or "").lower()).split()) or "shared"


def phase2_slice_path(slug, context):
    return tmp_base() / f"{PHASE2_SLICE_PREFIX}{slug}-{context_stem(context)}.json"


def context_draft_order(slug):
    """Bounded contexts in DRAFT order: context-map relationship edges point provider ->
    consumer, so a Kahn pass over them (ties broken by the strategy's own order) drafts
    every provider before its consumers. A cycle (or a map without relationships) keeps
    the strategy order for the remainder: the repair pass after the batch emit owns any
    pin a cycle made unavoidable."""
    contexts = strategy_contexts(slug)
    if not contexts:
        return []
    known = set(contexts)
    edges = {name: set() for name in contexts}
    indegree = {name: 0 for name in contexts}
    report = _read_json(context_map_path(slug)) or {}
    for entry in (report.get("context_map") or []):
        if not isinstance(entry, dict):
            continue
        up = str(entry.get("upstream", "")).strip()
        down = str(entry.get("downstream", "")).strip()
        if up in known and down in known and up != down and down not in edges[up]:
            edges[up].add(down)
            indegree[down] += 1
    order, remaining = [], dict(indegree)
    pool = [name for name in contexts if remaining[name] == 0]
    while pool:
        pick = min(pool, key=lambda name: contexts.index(name))
        pool.remove(pick)
        order.append(pick)
        for nxt in sorted(edges[pick], key=lambda name: contexts.index(name)):
            remaining[nxt] -= 1
            if remaining[nxt] == 0:
                pool.append(nxt)
    order.extend(name for name in contexts if name not in order)
    return order


def _duty_context(duty, rules, surfaces):
    """The bounded context a digest duty belongs to: the duty's own owner_context, else
    the surface of its rule row mapped through the strategy's surfaces table. None means
    UNATTRIBUTED - the first context's slice carries it (a duty nobody may claim is a
    duty nobody defends)."""
    owner = str(duty.get("owner_context") or "").strip()
    if owner:
        return owner
    entry = (rules.get(str(duty.get("spec_ref", ""))) or {}).get("entry") or {}
    surface = str(entry.get("surface") or "").strip()
    if surface:
        norm = norm_surface(surface)
        for s in surfaces:
            if isinstance(s, dict) and norm_surface(s.get("name")) == norm:
                ctx = str(s.get("context") or "").strip()
                if ctx:
                    return ctx
    return None


# ---------------------------------------------------------------------------
# PHASE 1.5 - the build manifest is ENGINE data (2026-11-25 root restructure).
# The stack tables' `# Build coordinates` rows are machine-readable pipe rows; the
# digest carries them per spec phase. The union of the rows whose capability
# condition is satisfied by the PLANNED duty set becomes the ONE stage-0 manifest
# task, queued deterministically before any planning session - which deletes the
# first-drafter bootstrap, the `missing_coordinates` gap channel and the asymmetric
# cognitive load from the plan, and makes every bounded-context session symmetric.
CAPABILITY_TOKEN_RE = re.compile(r"`([a-z][a-z0-9-]*)`")


def _manifest_rows(slug):
    """(coordinate, scope) pairs from the digest's build_coordinates, filtered by the
    planned capability set. A scope cell that names capability-shaped tokens is a
    CONDITION; it schedules when any named token is planned. Over-inclusion costs one
    inert dependency the container merges blindly; under-inclusion kills the first red
    compile - so the safe direction is to include, and the scope text rides the intent
    for the operator's eye."""
    path, problems = write_phase2_digest(slug)
    if problems:
        return None, problems
    try:
        digest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"digest {path.name} unreadable: {exc}"]
    planned = {str(d.get("capability", "")).strip().lower() for d in digest.get("duties") or []}
    rows = []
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
            rows.append((coordinate, scope))
    return rows, []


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
    existing = build_manifest_state(slug)
    if existing:
        return existing["id"], [f"build manifest already on the board: {existing['id']}"], []
    if not rows:
        return None, ["build_coordinates empty across every planned duty - the scaffold "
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
    # (2026-11-26 collision fix) the set previously stored RAW numbers ("001") while the
    # loop compared against FULL ids ("T0-001"): it never advanced, and the manifest was
    # written OVER the strategy's scaffold task at T0-001 - the board lost its only
    # project-root bootstrap. One format on both sides, and a last-line guard: the
    # engine's stage-0 prepass may queue, never overwrite.
    used = {f"T0-{f.name.split('-')[1]}" for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR,
                                                        settings.ERROR_DIR)
            for f in folder.glob(f"T0-*-{slug}.json")}
    number = 1
    while f"T0-{number:03d}" in used:
        number += 1
    tid = f"T0-{number:03d}"
    spelled = "; ".join(f"{c} ({s})" if s else c for c, s in rows)
    if not scaffold.get("path"):
        return None, [], [f"{slug}: the scaffold task carries no build-marker path - the "
                          "manifest patches that file, so its name must be on the record "
                          "(the tech-stack skill's build marker; the engine never assumes one)"]
    task = {"id": tid, "targetAgent": settings.STAGE_AGENTS[0], "stage": 0, "dependsOn": [],
            "path": scaffold.get("path"), "kind": settings.STAGE_KINDS[0][0],
            "layer": "root", "feature": None, "export": settings.BUILD_MANIFEST_EXPORT,
            "project": slug,
            "intent": ("Add the planned stack's generator-native dependency coordinates to "
                       "the scaffold build file, versions and spelling owned by the build "
                       f"definition: {spelled}. Engine-queued from the stack table's Build "
                       "coordinates (PHASE 1.5) - never a second manifest.")}
    destination = settings.QUEUE_DIR / f"{tid}-{slug}.json"
    if destination.is_file():
        return None, [], [f"{slug}: {destination.name} already exists - the manifest "
                          "prepass queues, it never overwrites a stage-0 record"]
    destination.write_text(json.dumps(task, indent=2) + "\n", encoding="utf-8")
    return tid, [f"{tid}: build manifest queued by the ENGINE from the stack table "
                 f"({len(rows)} coordinate row(s)) - zero sessions"], []


def write_phase2_digest_slice(slug, context):
    """Build /phase2-slice-<slug>-<stem>.json for ONE context's planning session: the
    duties attributable to it (plus the deterministic unattributed share), only the rule
    rows those duties cite, only the mechanism rows those duties claim, and the context's
    own surfaces. Every byte of it is joinable from the full digest, and the full digest
    stays the repair pass's input. Returns (path, problems)."""
    full_path, problems = write_phase2_digest(slug)
    if problems:
        return None, problems
    try:
        full = json.loads(full_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"{full_path.name}: unreadable after write: {exc}"]
    order = full.get("draft_order") or []
    first = order[0] if order else None
    surfaces = full.get("surfaces") or []
    if str(context or "") == ROOT_CONTEXT:
        root_duties = [d for d in (full.get("duties") or []) if isinstance(d, dict)
                       and _duty_context(d, full.get("rules") or {}, surfaces) is None]
        mechanisms = {}
        for phase, mech in (full.get("mechanisms") or {}).items():
            if not any(d.get("spec") == phase for d in root_duties):
                continue
            mechanisms[phase] = {"table": mech.get("table"), "header": mech.get("header"),
                                 "rows": mech.get("rows")}
        root_slice = {
            "slug": slug, "context": ROOT_CONTEXT,
            "engine_build_manifest": build_manifest_state(slug),
            "commitments": full.get("commitments") or [],
            "duties": root_duties,
            "rules": {k: v for k, v in (full.get("rules") or {}).items()},
            "mechanisms": mechanisms,
            "surfaces": surfaces,
            "specs": full.get("specs") or {},
            "bounded_contexts": order,
            "observability": full.get("observability") or {},
        }
        # the two slices are generated together for ROOT too: no session may see one
        # generation's digest with the other generation's strategy bytes
        write_strategy_slice(slug, ROOT_CONTEXT)
        root_slice_path = phase2_slice_path(slug, ROOT_CONTEXT)
        try:
            root_slice_path.write_text(json.dumps(root_slice, indent=1), encoding="utf-8")
        except OSError as exc:
            return None, [f"root slice write failed: {exc}"]
        return root_slice_path, []
    duties = []
    for duty in full.get("duties") or []:
        owner = _duty_context(duty, full.get("rules") or {}, surfaces)
        if owner is not None and owner != context:
            continue
        if owner is None:
            # unattributed duties ride the ROOT slice ONLY (2026-11-25): "whichever
            # context drafts first" inherited them before, which made the first session
            # carry the whole domain's singleton load and made sibling order load-bearing
            continue
        # the duty arrives COMPLETE (2026-11-20 audit round 2): the fields the planner
        # cites - surface, test_duty, measurement, effect_on_deny, statement, class,
        # operation, threat - are JOINED OFF the rule row INTO the duty, so the slice
        # needs no rules map at all and never sees authorization_matrix, principals,
        # assumptions or trust_boundaries whole; the prose keys (rationale, notes,
        # description) stay in the full digest, which is the repair pass's input
        rule = ((full.get("rules") or {}).get(str(duty.get("spec_ref", ""))) or {}).get("entry") or {}
        flat = {k: duty[k] for k in ("spec", "spec_ref", "capability", "unit_kind",
                                     "obligation", "owner_context")
                if k in duty and duty[k] not in (None, "", [], {})}
        flat["covers"] = duty.get("covers") or []
        for jk in SLICE_DUTY_JOIN_KEYS:
            if jk in rule and rule[jk] not in (None, "", [], {}):
                flat[jk] = rule[jk]
        # (2026-11-26 row-case inheritance) a duty that COVERS rule rows carries their
        # test cases and surface even when its OWN row states none: control rows guard
        # the authorization rows they discharge, and the cross-owner case lives ON the
        # row. Losing it at the join is how a covered IDOR rule reached the planner as
        # an empty field - the machine then enforced "what is written", and what was
        # written was nothing: the hole itself.
        if not str(flat.get("test_duty") or "").strip() or not str(flat.get("surface") or "").strip():
            for cid in (flat.get("covers") or []):
                centry = ((full.get("rules") or {}).get(str(cid)) or {}).get("entry") or {}
                if not str(flat.get("test_duty") or "").strip() \
                        and str(centry.get("test_duty") or "").strip():
                    flat["test_duty"] = centry["test_duty"]
                    flat["test_duty_of"] = str(cid)
                if not str(flat.get("surface") or "").strip() \
                        and str(centry.get("surface") or "").strip():
                    flat["surface"] = centry["surface"]
                    flat["surface_of"] = str(cid)
        # y5 pre-joined (2026-11-24 v4): the surface's declared KIND rides the duty, so
        # the session learns the entry SHAPE (route-taking controller vs events-arrive-at
        # adapter vs runner) without re-deriving it - and with no room to guess it.
        _duty_surface = norm_surface(flat.get("surface"))
        if _duty_surface:
            for _s in surfaces:
                if isinstance(_s, dict) and norm_surface(_s.get("name")) == _duty_surface:
                    if str(_s.get("kind") or "").strip():
                        flat["surface_kind"] = str(_s.get("kind")).strip()
                    if str(_s.get("method") or "").strip():
                        flat["surface_method"] = str(_s.get("method")).strip()
                    if str(_s.get("path") or "").strip():
                        flat["surface_path"] = str(_s.get("path")).strip()
                    break
        if isinstance(duty.get("table_row"), dict):
            flat["table_row"] = {"cells": (duty["table_row"] or {}).get("cells")}
        else:
            flat["table_row"] = None
        duties.append(flat)
    mechanisms = {}
    for phase, mech in (full.get("mechanisms") or {}).items():
        phase_duties = [d for d in duties if d.get("spec") == phase]
        if not phase_duties:
            continue  # a phase with no duty in this slice carries no table bytes here
        entry = {"table": mech.get("table"), "header": mech.get("header")}
        gaps = mech.get("unmapped_duties") or []
        refs = {str(d.get("spec_ref", "")) for d in phase_duties}
        keep = [gap for gap in gaps if str(gap).split(":", 1)[0] in refs]
        if keep:
            entry["unmapped_duties"] = keep
        mechanisms[phase] = entry
    coordinates = {phase: value for phase, value in
                   (full.get("build_coordinates") or {}).items()
                   if any(d.get("spec") == phase for d in duties)}
    slice_digest = {
        "slug": slug,
        "context": context,
        "commitments": full.get("commitments") or [],
        "draft_order": order,
        "drafted_before": [name for name in order if order.index(name) < order.index(context)]
        if context in order else [],
        "specs": full.get("specs") or {},
        "duties": duties,
        "mechanisms": mechanisms,
        "build_coordinates": coordinates,
    }
    # the two slices are the planner's complete world - generate them together so no
    # session can see one generation of the plan with the other generation's bytes
    strategy_slice, str_problems = write_strategy_slice(slug, context)
    path = phase2_slice_path(slug, context)
    try:
        path.write_text(json.dumps(slice_digest, indent=1), encoding="utf-8")
    except OSError as exc:
        return None, [f"slice write failed: {exc}"]
    if str_problems:
        return path, str_problems
    return path, []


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

    `mitigation` is the field that ties a finding back to a rule, and until now nothing resolved it:
    only `duties[].spec_ref` was required to point at a declared entry, so a risk could dangle off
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
    # (0) THE STACK IS NAMED IN A FIELD THE ENGINE READS, not only in prose. Three consumers
    # resolve from it: the planner brief's tech-stack skill paths, the phase-2 mapping-table
    # map, and the language-keyed plan rules. A strategy that describes its stack in
    # sentences leaves all three blind - observed live 2026-12-03: the phase-1 session wrote a
    # strategy that passed every gate it was shown, omitted the table (no gate asked, and the
    # profile never named the key), the planner then resolved no tech-stack skill, and the wave
    # parked after two sessions of two calls each. This asks that A stack be NAMED, never WHICH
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
        # ROUTE JOIN AUTHORITY (2026-11-24 v4 live): per-context sessions must cite the
        # SAME route spelling or the batch literal-join dies on the difference - so the
        # table, not each session's guess, is the authority. An `http` surface without a
        # tabled method+path cannot be planned honestly by two sessions.
        if str(surface["kind"]).strip() == "http":
            if not str(surface.get("method") or "").strip():
                problems.append(f"{label}: kind 'http' tables no `method` - the verb is a "
                                "plan fact, not a per-session guess (2026-11-24 v4: one "
                                "session guessed GET /telemetry/stream, the owning session "
                                "served GET /telemetry/stream/windows, the batch died)")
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
    # STEP-LOG FLOOR SHAPE LAW (2026-11-20 root fix): the floor may be spelled as a flat
    # list of step strings OR as the per-context mapping {context: [logs]} - and NOTHING
    # ELSE. Every consumer flattens both shapes, but an ambiguous contract at the WRITE
    # boundary is where a silent skip is born: the live board's dict floor passed a
    # list-only reader and four promised logs went unclaimed with every gate green. A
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
    if problems:
        return "; ".join(problems)
    # the stack-language rule runs LAST: the specific phase-1 rules (surfaces,
    # route columns, ownership, floor shape) must report their own defect first,
    # or a generic message masks them.
    language, framework = stack_terms(strategy)
    if not language:
        # The gate demands exactly what the readers can use - and nothing else. A language is
        # what `tech-stack/<language>-*` resolves from, so without it the planner brief carries
        # no skill at all and the wave parks (live 2026-12-03). A FRAMEWORK is not demanded:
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
    same resolution law as _performance_capability_tokens). 2026-12-02 v4 symmetry: the
    performance layer refuses a coined token since v4, but the security gate only judged
    the SHAPE, so a live spec coined `session-access-check`, the architect table missed it,
    the digest carried table_row null, and the seed's core 403 rule was planned as a plain
    port with no mechanism. If the table cannot be parsed the check FAILS OPEN - the skill
    text stays the single source."""
    if _security_capability_tokens.cache is not None:
        return _security_capability_tokens.cache
    repo_base = Path(__file__).resolve().parents[1]
    try:
        text = (repo_base / ".opencode" / "skills" / "architect-practices"
                / "security-strategy" / "SKILL.md").read_text(encoding="utf-8")
    except OSError:
        _security_capability_tokens.cache = frozenset()
        return _security_capability_tokens.cache
    anchor = text.find("Capability tokens: lowercase kebab")
    tokens = set()
    if anchor != -1:
        span = text[anchor:]
        stop = span.find("\n#")
        if stop != -1:
            span = span[:stop]
        for line in span.splitlines():
            if line.startswith("|"):
                for group in re.findall(r"`([^`]+)`", line):
                    if SECURITY_CAPABILITY_RE.match(group):
                        tokens.add(group)
    _security_capability_tokens.cache = frozenset(tokens)
    return _security_capability_tokens.cache
_security_capability_tokens.cache = None


def _security_capability_errors(spec):
    """Every capability token must look like a capability: lowercase kebab, 1-4 words, and
    every credential the matrix relies on must be DISCHARGED (2026-11-24 seed-002: the
    stream surface's row addressed a principal whose `credential_capability` no duty
    carried - duty coverage stayed complete, every claim gate stayed green, and the
    decomposition scheduled a scope-check over a principal nothing could ever authenticate:
    no consumer chain was ever planned and the sibling context's deny-by-default wall
    closed the surface for good. An authenticated principal whose credential proves nobody
    is a row no unit can answer; the gate refuses it HERE, where the spec is law, instead
    of billing a drain against a guard on an unbuilt road)."""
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
                "'closest row' is how a duty gets a foreign mechanism (2026-12-02 live: "
                "session-access-check). Name an existing token, or file the undecided thing "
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
    """Spec-vs-strategy completeness (Gap A, 2026-11-18): the spec gate used to judge its
    artifact in isolation, so a lawful table could cover a fraction of the plan.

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
            shown = str(path.relative_to(settings.ROOT))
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
        if owner and owner not in strategy_contexts(slug):
            problems.append(f"duty {ref}: owner_context {owner!r} is not one of the strategy's "
                            "bounded_contexts - spell the name exactly, or omit the field for "
                            "a duty that spans contexts")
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
    # (2026-11-25 cold6 audit, DC closure) A PII data class whose masking posture
    # PROMISES work ("partial", "yes", anything but "none") and which no duty claims
    # is a redaction obligation scheduled nowhere: the board can be lawful today only
    # because a prose duty text happens to mention the class - the same implicit
    # binding the (y)-discharge hole was. Retention/deletion postures carry their own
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


# The duties handoff is read where it is acted on: `task_queue.security_claim_gaps` reports the
# spec duties no live unit claims (the emit gate's own reading), so the pipeline can stop on a
# plan that predates its spec instead of hinting over it. No second duty reader exists.

def security_spec_slugs():
    """Every domain that already has a security spec, in stable order."""
    return sorted(path.name.removeprefix(SECURITY_SPEC_PREFIX).removesuffix(".json")
                  for path in settings.COMPLETE_DIR.glob(f"{SECURITY_SPEC_PREFIX}*.json"))


# =====================================================================================
# THE PERFORMANCE AND AI SPECS (2026-11-19). Two more stack-agnostic planning phases
# between the strategy and the decomposition, cloned from the security step's contract
# because that contract is what keeps a specialist honest: abstract capability tokens
# keyed VERBATIM to phase 1's tables; every rule discharged by a duty; realization
# vocabulary refused at the gate; open questions stop the run; the author never grades
# itself - the engine does. Where they differ from security is decided BY THE DOMAIN:
#   * performance is the unconditional floor (every executable context has a load side,
#     like the observability floor: silence is not a decision, an exemption is);
#   * the AI phase runs only on a VERBATIM directive in the business description (an
#     AI capability is a product decision the discovery step transcribes and the engine
#     re-reads against the description file - never an agent's inference);
#   * BOTH carry a measurement law (the R5 lesson): a duty that can only be proven by a
#     wall clock or a live external call is not a stage-1 contract. The closed
#     measurement-kind enums are the machine form of "deterministic or unclaimed".
PERFORMANCE_SPEC_PREFIX = "performance-spec-"
AI_SPEC_PREFIX = "ai-spec-"
PERFORMANCE_SPEC_KEYS = ("schema_version", "report_type", "slug", "metadata", "assumptions",
                         "workload", "budgets", "invariants", "duties", "risks",
                         "open_questions")
AI_SPEC_KEYS = ("schema_version", "report_type", "slug", "metadata", "assumptions",
                "model_roles", "capabilities", "invariants", "duties", "risks",
                "open_questions")
# Deterministic proof surfaces only: every kind names something a stage-1 test can count
# or read without a clock. A limit that survives only as "must be fast" is the wall-clock
# flake waiting to happen in CI - the enum has NO timing member, and the refusal says so.
PERFORMANCE_MEASUREMENT_KINDS = ("query-count", "config-key", "status-code", "payload-size",
                                 "queue-depth", "deterministic-count")
AI_MEASUREMENT_KINDS = ("stub-call-count", "schema-validation", "config-key", "status-code",
                        "payload-size", "deterministic-count")
PERFORMANCE_UNIT_KINDS = ("admission-control", "rate-limit-policy", "concurrency-guard",
                          "cache-policy", "retry-policy", "pagination-rule",
                          "resource-ceiling", "batch-policy", "timeout-policy",
                          "budget-observer")


def _performance_capability_tokens():
    """The CLOSED performance capability vocabulary, parsed live from the
    performance-strategy skill's Budgets paragraph (carrier, not board state - resolve
    against the module repo root like _digest_table_rows does). 2026-11-24 v4: the skill
    named the families but left page/payload/streaming tokens unnamed, the spec agent
    coined `payload-limit`/`bounded-window`/`page-size-limit`, the table missed them, and
    the planner "mapped each PB duty to the closest row" - nearest-row borrowing is how
    SI-03 got poisoned with a foreign mechanism once already. The skill now NAMES every
    token; the engine refuses any token that paragraph does not name. If the paragraph
    cannot be parsed the check FAILS OPEN - the skill text stays the single source."""
    if _performance_capability_tokens.cache is not None:
        return _performance_capability_tokens.cache
    repo_base = Path(__file__).resolve().parents[1]
    try:
        text = (repo_base / ".opencode" / "skills" / "architect-practices"
                / "performance-strategy" / "SKILL.md").read_text(encoding="utf-8")
    except OSError:
        _performance_capability_tokens.cache = frozenset()
        return _performance_capability_tokens.cache
    match = re.search(r"A budget bounds one thing:(.*?)Each names its token", text, re.S)
    tokens = set()
    if match:
        for group in re.findall(r"\(([^)]*)\)", match.group(1)):
            tokens.update(part.strip() for part in group.split(",") if part.strip())
    _performance_capability_tokens.cache = frozenset(tokens)
    return _performance_capability_tokens.cache
_performance_capability_tokens.cache = None
AI_UNIT_KINDS = ("model-port-adapter", "prompt-contract", "output-validator",
                 "context-budget", "fallback-policy", "retrieval-adapter", "tool-guard",
                 "eval-harness", "memory-adapter", "offline-stub",
                 # homes for the multi-agent trio and the delivery shape:
                 "orchestration-router", "loop-governor", "approval-gate", "stream-delivery")
# The AI capability vocabulary is CLOSED on purpose (the user's base set): an invented
# token is a capability no stack table can map, and the mapping tables carry rows for
# exactly these - a token outside the set means the spec decided something the architect
# has no lawful channel to realize.
AI_CAPABILITY_TOKENS = ("prompt-contract", "structured-output-guard", "context-budget-cap",
                        "fallback-model-route", "retrieval-scope-guard", "tool-call-guard",
                        "eval-golden-set", "memory-boundary", "offline-model-port",
                        "token-cost-cap",
                        # the multi-agent trio (2026-11-19 operator review): a single-agent
                        # vocabulary silently permits an unbounded autonomous loop - each
                        # call valid and small, the cycle infinite. Delegation, termination
                        # and human custody are separate closed duties, not folklore:
                        "agent-handoff", "loop-budget-cap", "human-approval-gate",
                        # the DELIVERY-SHAPE token (2026-11-19 operator review): whether a flow
                        # holds a request-response connection or pushes incremental events is an
                        # architecture decision the spec must make visible to phase 2 - named
                        # transport-free (SSE/WebSockets/queues are the stack table's choice):
                        "incremental-progress-stream")
AI_STATEFULNESS = ("none", "session", "durable")
# Memory TECHNIQUE (2026-11-19 operator review): statefulness names the tier, the technique
# names how history is kept under the tier - window, compaction, or semantic recall. A
# memory decision without a technique leaves context-budget-cap unpairable (what gets
# truncated?) and phase 2 recalling a class name. Kept as a field on model_roles, NOT a
# 15th capability token: the token vocabulary is what duties claim and tables map; the
# technique refines one existing token's (memory-boundary) obligation, and keeping it out
# of the closed set holds PF12 parity stable.
AI_MEMORY_TECHNIQUES = ("sliding-window", "rolling-summary", "semantic-episodic")
# The AI law no spec may omit: model access is a PORT with an offline stand-in, and no
# gate may reach a live endpoint. An AI plan without this invariant can always be built
# to call the world from a unit test - which is how a drain bills real tokens on CI.
AI_REQUIRED_INVARIANT = "offline-model-port"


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
        shown = str(path.relative_to(settings.ROOT))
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
                "gets a foreign mechanism (2026-11-24 v4). Name an existing token, or file the "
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
                            "bounded_contexts - spell the name exactly, or omit the field for "
                            "a duty that spans contexts")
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
    # transport-free law (2026-11-19 operator review): the DELIVERY SHAPE belongs to the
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
    # TOPOLOGY TERMINATION (2026-11-19 operator review): delegation without a cycle budget
    # is the AI class of the unbounded queue - every hop valid, the loop infinite, no
    # deterministic test that could ever catch it. A handoff edge ARMS the duty; the proof
    # channel already exists (stub-call-count).
    if any(str(e.get("capability", "")).strip() == "agent-handoff" for e in capabilities):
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
    # MEMORY TIER & TECHNIQUE laws (2026-11-19 operator review). Three of the four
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
            "that can call the world from a test will (2026-11-19 design law)")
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


# --- the AI directive: the ONE lawful trigger for the AI phase ------------------------
# Mirror of the security waiver with the polarity flipped (opt-in, not exemption) and the
# SAME witness law: the description file is the only evidence. Discovery transcribes; the
# engine re-reads; no later phase may infer "the user obviously wanted AI".

def ai_directive(slug):
    """The slice's recorded AI directive, or None (= no AI capability; the phase skips)."""
    slice_report = _read_json(domain_path(slug))
    if slice_report is None:
        return None
    directive = slice_report.get("ai_directive")
    return directive if isinstance(directive, dict) else None


def ai_required(slug):
    """(required, note): true only when the business description itself states the AI
    capability and the quote is found VERBATIM in the cited description file."""
    slice_report = _read_json(domain_path(slug))
    directive = (slice_report or {}).get("ai_directive")
    if not isinstance(directive, dict) or directive.get("required") is not True:
        return False, ""
    quote = str(directive.get("quote", "")).strip()
    source = str(((slice_report or {}).get("metadata") or {}).get("source_description", "")).strip()
    if not source:
        return False, (f"{slug}: ai_directive claims the description but metadata."
                       "source_description was not recorded - an unverifiable claim is no trigger")
    path = Path(source)
    if not path.is_absolute():
        path = settings.ROOT / path
    if not path.is_file():
        return False, f"{slug}: ai_directive cites a description that cannot be read: {source}"
    try:
        text = _norm_text(path.read_text(encoding="utf-8", errors="replace"))
    except OSError as exc:
        return False, f"{slug}: ai_directive description unreadable: {exc}"
    if _norm_text(quote) not in text:
        return False, (f"{slug}: ai_directive.quote is not a sentence of {source} - the AI "
                       "trigger must be copied VERBATIM from the business description, never "
                       "paraphrased or inferred")
    return True, f'"{quote}" ({source})'


def validate_ai_directives():
    """Every recorded AI directive must survive the verbatim check (a claim about the
    user's words that cannot be verified is a discovery defect: fatal, with the fix -
    the AI phase must not silently run on an invented trigger, and must not silently
    skip because a real one was mis-copied)."""
    problems = []
    for path in sorted(settings.DOMAIN_DIR.glob(DOMAIN_GLOB)):
        slug = path.stem.removeprefix(DOMAIN_PREFIX)
        directive = ai_directive(slug)
        if not directive:
            continue
        if directive.get("required") is True:
            verified, note = ai_required(slug)
            if not verified:
                problems.append(note)
    return "; ".join(problems) if problems else None



def validate_report(path, expect):
    """Validate a DDD report with the shared reader script."""
    path = Path(path)
    if not path.is_file():
        return f"report not found: {path}"
    command = [
        sys.executable,
        str(settings.READER_SCRIPT),
        "--report",
        str(path),
        "--expect",
        expect,
        "--validate-only",
    ]
    try:
        result = subprocess.run(
            command,
            cwd=str(settings.ROOT),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except OSError as exc:
        return f"cannot run report validator: {exc}"
    if result.returncode != 0:
        return (result.stdout or "").strip() or f"report validator exited {result.returncode}"
    return None


def _norm_text(text):
    """Whitespace/case-normalized form of a passage, for verbatim-quote checks."""
    return " ".join(str(text or "").replace("\u2019", "'").strip().lower().split())


def security_directive(slug):
    """The slice's recorded security directive, or None when the domain declares none (= required)."""
    slice_report = _read_json(domain_path(slug))
    if slice_report is None:
        return None
    directive = slice_report.get("security_directive")
    return directive if isinstance(directive, dict) else None


def _waiver_note(slug):
    """The engine-checked waiver: (waived, note). A directive waives ONLY when its quote is found,
    word for word, in the description file the slice itself names - discovery is the single agent that
    reads the seed, and this is what stops any later phase from inferring, paraphrasing or inventing
    "the user did not ask for security"."""
    slice_report = _read_json(domain_path(slug))
    directive = (slice_report or {}).get("security_directive")
    if not isinstance(directive, dict) or directive.get("required") is not False:
        return False, ""
    quote = str(directive.get("quote", "")).strip()
    source = str(((slice_report or {}).get("metadata") or {}).get("source_description", "")).strip()
    if not source:
        return False, (f"{slug}: security_directive waives the phase but metadata.source_description "
                       "was not recorded - an unverifiable waiver is no waiver")
    path = Path(source)
    if not path.is_absolute():
        path = settings.ROOT / path
    if not path.is_file():
        return False, f"{slug}: security_directive cites a description that cannot be read: {source}"
    try:
        text = _norm_text(path.read_text(encoding="utf-8", errors="replace"))
    except OSError as exc:
        return False, f"{slug}: security_directive description unreadable: {exc}"
    if _norm_text(quote) not in text:
        return False, (f"{slug}: security_directive.quote is not a sentence of {source} - the waiver "
                       "must be copied VERBATIM from the business description, never paraphrased or "
                       "inferred")
    return True, f'"{quote}" ({source})'


def security_waived(slug):
    """True only when the business description itself waived this domain's security phase."""
    waived, _note = _waiver_note(slug)
    return waived


def validate_security_directives():
    """Every recorded waiver must survive the verbatim check; nothing else is refused.

    An absent directive is the default and means SECURITY REQUIRED. A present one is a claim about the
    user's own words, so the only witness is the description file - the same no-self-witness rule the
    rest of the board runs on."""
    problems = []
    for path in sorted(settings.DOMAIN_DIR.glob(DOMAIN_GLOB)):
        slug = path.stem.removeprefix(DOMAIN_PREFIX)
        directive = security_directive(slug)
        if not directive:
            continue
        if directive.get("required") is False:
            waived, note = _waiver_note(slug)
            if not waived:
                problems.append(note)
    return "; ".join(problems) if problems else None


def validate_strategy_coverage():
    """Every discovered domain must reach the plan: the phases that follow iterate STRATEGY slugs, so
    a missing strategy silently cancels that domain's database, SECURITY and decomposition phases.

    `validate_context_maps` already demands a map per slice; `database_slugs()` is derived from
    `execution-strategy-*.json`, so until now a board with 4 slices and 3 strategies drained green with
    one domain unplanned and its surfaces undefended - the escape hatch was never the waiver, it was a
    phase that quietly wrote nothing."""
    missing = []
    for path in sorted(settings.DOMAIN_DIR.glob(DOMAIN_GLOB)):
        slug = path.stem.removeprefix(DOMAIN_PREFIX)
        if not strategy_path(slug).is_file():
            missing.append(slug)
    if missing:
        return ("no execution strategy for " + ", ".join(missing)
                + " - every discovered domain is planned, secured and decomposed; a domain without a "
                "strategy receives no security spec and no tasks at all (re-run the architect's "
                "strategy phase for: " + ", ".join(missing) + ")")
    return None


def validate_domain_files():
    """Gate for the per-domain discovery files in blackboard/domain/.

    Returns None when at least one file exists and every file parses as a JSON object.
    Otherwise returns the reason string.
    """
    if not settings.DOMAIN_DIR.is_dir():
        return f"discovery did not create {settings.DOMAIN_DIR.relative_to(settings.ROOT)}/"
    files = sorted(settings.DOMAIN_DIR.glob(DOMAIN_GLOB))
    if not files:
        return f"no domain-boundary-*.json files in {settings.DOMAIN_DIR.relative_to(settings.ROOT)}/"
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return f"{path.name} is not valid JSON: {exc}"
        if not isinstance(payload, dict):
            return f"{path.name} must be a JSON object"
    return validate_security_directives()


def validate_context_maps():
    """Gate for the per-domain context maps in blackboard/context-map/.

    Every slice in blackboard/domain/ needs a valid context-map-<slug>.json.
    Returns None when all are valid, otherwise the reason string.
    """
    reason = validate_domain_files()
    if reason:
        return reason
    for domain_file in sorted(settings.DOMAIN_DIR.glob(DOMAIN_GLOB)):
        slug = domain_file.stem.removeprefix(DOMAIN_PREFIX)
        map_file = context_map_path(slug)
        reason = validate_report(map_file, "any")
        if reason:
            return f"{map_file.relative_to(settings.ROOT)}: {reason}"
    return None
