"""task_rules - the mechanized plan rules (o)/(p)/(q)/(s)/(t)/(u) and
the batch consistency join: integration marks, real substrate, dedup
defences, migration schemes, correction/value-axis, publisher and
self-registration shapes, strategy-language reads. Verdicts are
ERR-pointer texts for the emit tier."""

import json
import workspace
import re
import settings
import stack_profile
import typed_fields
from law_policy import text_signal
from task_identity import STATIC_CALL_RE, _instance_members, _returns_publisher, _simple_return_type, exported_product, step_log_entries
from task_signals import CONFIG_TRIGGER_RE, FAIL_ANSWER_RE, FAIL_OUTCOME_RE, METER_CLAIM_RE, _mechanism_claimed, _meter_pairs, _path_is_config_artifact, _signature_parameters, _surface_norm, per_record_signal_problems


# (c) request-encoding alignment lives on the profile now: STREAM/ARRAY type NAMES
# are stack vocabulary; the body words below are contract English ("mandates an array
# body" is what the test SAYS, in any ecosystem).
ARRAY_BODY_RE = re.compile(r"JSON array|array of\b|single array|array body|array document", re.I)
STREAM_BODY_RE = re.compile(r"streamed (?:JSON )?documents|line[- ]delimited|ndjson|"
                            r"newline[- ]delimited|sequence of (?:JSON )?documents|stream body", re.I)

# --- Mechanized plan rules (o)/(p)/(q): mocked substrates hide schema faults, a
# boot-only smoke proves no request path, and retries mint spurious revisions.
# Generic vocabulary only (intent phrases, layer field); no source reading.
DML_CLAIM_RE = re.compile(r"\b(?:INSERT INTO|UPDATE\s+\w+\s+SET|DELETE FROM|"
                          r"SELECT\b[^\n]*\bFROM\b)", re.I)
# the demand for a REAL substrate is contract English; the stack's concrete substitute
# NAMES (an embedded engine, a container runner) come from the profile's substrate_pattern
REAL_SUBSTRATE_RE = re.compile(
    r"real (?:embedded )?(?:database|substitute|store|ddl|schema)|"
    r"embedded substitute|against the (?:real |live )?(?:database|substitute|schema|ddl)|"
    r"actual (?:migration|ddl|schema)|(?:executes?|run(?:s|ning)?) (?:the )?(?:real|actual) "
    r"(?:ddl|migration)|migration ddl|real ddl", re.I)
INTEGRATION_MARK_RE = re.compile(r"end[- ]to[- ]end|integration slice|request[- ]path", re.I)
APPEND_CHAIN_RE = re.compile(r"revision|append[- ]only|supersedes", re.I)
INBOUND_RE = re.compile(r"@(?:Post|Get|Put|Request)Mapping|/api/|\broutes?\b.*(?:POST|GET)|"
                        r"POST\b[^\n]*(?:body|endpoint|payload)|inbound (?:http|request)", re.I)
# (r) PACKAGED-SCHEMA TRAVEL: a stack whose runner ships INSIDE the artifact must be
# pointed at that packaged location - a CWD-relative one boots green over an empty
# schema. Enforced at EMIT (the config unit's frozen test pins the location string, so
# a delivered-time second opinion is an unsatisfiable pair). The law owns the shape;
# the runner words, the script naming and the packaged prefix come from the ACTIVE
# STACK'S PROFILE (witness/stack_profile.py) - no stack vocabulary lives here, and a
# stack without the key is silent by declaration, never a language default.

# --- Plan rules (s)/(t)/(u).
# (s) CORRECTION VS RETRY: a dedup identity that excludes the mutable payload turns a
#     corrected resend into a silent no-op, so the plan must state whether the value is
#     in the identity (or excluded, with a discriminator).
# (t) A PROMISED MECHANISM IS A SCHEDULED DUTY: some unit must install the mechanism the
#     strategy names, or it stays manual discipline. Its vocabulary lives in the skills.
# (u) NO AUDITED OUTCOME UNMETERED: every step log pairs with a metric (or an
#     uncounted_steps exemption) and every failure/drop outcome in `semantics` pairs
#     with a counting meter (or a declared uncounted posture), else losses are invisible.
CORRECTION_RE = settings.CORRECTION_VOCAB_RE   # single source (settings) - the strategy
                                                # schema gate reads the same pattern
BOUNDARY_MARKER_RE = re.compile(r"out-of-process|external subscribers|"
                                r"downstream subscribers", re.I)
# the per-STACK stereotype vocabulary lives in the profiles (self_registration_pattern);
# this generic clause catches the plan's own words ("registers itself") for ANY language,
# so an unprofiled stack keeps the honesty half of the law without a language default.
GENERIC_SELF_REGISTRATION_RE = re.compile(r"self[- ]?registers?|registers? itself", re.I)


STACK_KEYS = ("tech_stack", "tech stack", "stack")


def stack_table(strategy):
    """The strategy's stack table, under any spelling the plan used to write it.

    One reader for one fact, tolerant of SPELLING, not of ABSENCE: {} means the plan
    named no stack, and language-keyed rules skip."""
    if not isinstance(strategy, dict):
        return {}
    for key in STACK_KEYS:
        value = strategy.get(key)
        if isinstance(value, dict) and value:
            return value
    return {}


def stack_terms(strategy):
    """(language, framework) exactly as the readers resolve them - so the GATE can never be
    stricter or looser than the code it protects.

    `tech_stack` is the current spelling; a top-level `language` is still accepted by every
    reader. A gate demanding the table alone would refuse a legal plan."""
    table = stack_table(strategy)
    if not isinstance(strategy, dict):
        return "", ""
    language = (str(table.get("language") or "").strip()
                or str(strategy.get("language") or "").strip())
    framework = (str(table.get("framework") or "").strip()
                 or str(strategy.get("framework") or "").strip())
    return language, framework


def strategy_language(slug):
    """The planned language, canonicalized through stack_profile.resolve (a runtime or
    versioned spelling maps to its profile name); a language no profile names keeps the
    lowercase first token ("" with no strategy file or unknown shape - language-keyed
    rules then skip, legacy-safe)."""
    file = settings.COMPLETE_DIR / f"execution-strategy-{slug}.json"
    try:
        strategy = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    language, _fw = stack_terms(strategy)
    import stack_profile
    canonical = stack_profile.resolve(language)[1]
    return canonical or (language.lower().split() or [""])[0]


def layout_problem(task):
    """A TYPED NAMESPACE AND A FILE LOCATION ARE ONE FACT, WRITTEN TWICE.

    A record states where its artifact lives (`path`) and, in its table, the namespace the
    artifact declares (`ast_hints.package`). The writer takes the location and the session
    takes the table - the profiles teach exactly that split - so when the two disagree the
    artifact lands in one place and identifies as another. No other judge sees it: every
    join reads ONE of the fields, the shape validators check only that each is well-formed,
    and the contradiction surfaces as a toolchain complaint in a later stage, against a
    frozen pair no session may restate.

    The law is a JOIN, and the only vocabulary it consults is the planned stack's own: a
    profile declares which source roots encode a namespace in their directories
    (`source_roots`). A stack without that convention declares no roots and the law is
    silent for it - by declaration, never by a Python default, and never by assuming the
    tree looks like somebody else's project."""
    project = str(task.get("project") or "")
    roots = stack_profile.words(stack_profile.for_slug(project), "source_roots")
    if not roots:
        return ""
    hints = task.get("ast_hints") if isinstance(task.get("ast_hints"), dict) else {}
    declared = str(hints.get("package") or "").strip().rstrip(".")
    if not declared:
        return ""
    path = str(task.get("path") or "").replace("\\", "/")
    if not path:
        return ""
    segments = [seg for seg in path.split("/") if seg]
    for root in roots:
        prefix = [seg for seg in str(root).replace("\\", "/").split("/") if seg]
        if not prefix:
            continue
        for start in range(len(segments) - len(prefix)):
            if segments[start:start + len(prefix)] != prefix:
                continue
            directories = segments[start + len(prefix):-1]
            if not directories:
                continue          # a source directly at the root: no namespace to compare
            actual = ".".join(directories)
            if actual != declared:
                return (
                    f"ast_hints.package '{declared}' is not the namespace its own `path` "
                    f"encodes: '{path}' sits at '{actual}' in this stack's source tree "
                    f"(profile: source_roots). The writer takes the location, the session "
                    "takes the table, and no later gate can tell which one the delivered "
                    "artifact declared - state ONE: correct the package or move the path, "
                    "and keep every sibling record of that directory on the same namespace")
            return ""
    return ""


def floor_presence_problems(obs, name):
    """THE OBSERVABILITY FLOOR IS FIVE NAMED SURFACES, spelled exactly.

    A floor surface written under a near-miss name is an ABSENT surface. The batch-tier claim law
    refuses it, a planner session may not add or rename a strategy key (the schema is phase 1's),
    so the refusal is one nobody in the ladder can answer: it burns a repair round per attempt and
    parks the domain. Presence of the floor is a PHASE-1 fact and belongs where the key is
    authored - the same doctrine the delivery-posture and carrier obligations follow."""
    obs = obs if isinstance(obs, dict) else {}
    missing = [surface for surface in settings.OBSERVABILITY_SURFACES if not obs.get(surface)]
    if not missing:
        return []
    return [f"{name}: the strategy's observability object is missing the mandatory floor "
            f"surfaces {missing} - all five ({', '.join(settings.OBSERVABILITY_SURFACES)}) are "
            "required under those exact spellings: an incomplete promise becomes incomplete "
            "code, and a surface written under another name is a surface no later gate finds"]


def floor_step_meter_problems(obs, name):
    """EVERY STEP LOG THE FLOOR PROMISES IS COUNTED OR DECLARED UNCOUNTED. The pairing reads one
    strategy document against itself and needs no task record, so it belongs to the same phase-1
    gate: a planner session cannot invent a floor meter, only name one the floor already carries."""
    obs = obs if isinstance(obs, dict) else {}
    steps = step_log_entries(obs.get("step_logs"))
    metrics = obs.get("metrics")
    if not steps or not isinstance(metrics, list) or not metrics:
        return []
    exempt = set()
    for entry in (obs.get("uncounted_steps") or []):
        exempt.add(_surface_norm(entry if isinstance(entry, str)
                                 else (entry or {}).get("step")))
    out = []
    for step in steps:
        if (isinstance(step, str) and step.strip()
                and _surface_norm(step) not in exempt
                and not _meter_pairs(step, metrics)):
            out.append(
                f"{name}: strategy step log '{step}' marks a boundary nobody counts - no metric "
                "name or tag pairs with it. Add a meter for that step (or group it under one "
                "that counts it) or record an explicit `uncounted_steps` entry with its reason: "
                "an uncounted outcome is visible only to whoever queries the store by hand")
    return out


def strategy_floor_problems(strategy, name):
    """Both floor legs in one call, for the phases that gate a strategy before anything bills."""
    obs = (strategy or {}).get("observability") if isinstance(strategy, dict) else None
    if not isinstance(obs, dict) or not obs:
        return [f"{name}: the execution strategy carries no `observability` object - the audit "
                "+ step-log floor is UNCONDITIONAL for every executable context"]
    return floor_presence_problems(obs, name) + floor_step_meter_problems(obs, name)


def strategy_layers(slug):
    """The layer names the PLAN declares (strategy `layers`). The engine is strict on
    process and permissive on structure: a task's layer must be a name THE PLAN ITSELF
    uses - the vocabulary belongs to the plan, never to a Python tuple. Empty set = the strategy declares no vocabulary
    (legacy board), and the caller falls back to settings.LAYERS."""
    file = settings.COMPLETE_DIR / f"execution-strategy-{slug}.json"
    try:
        strategy = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    declared = set()
    for entry in (strategy.get("layers") or []):
        if isinstance(entry, str) and entry.strip():
            name = entry.strip()
            # a sentence entry is how an architect naturally annotates a vocabulary;
            # every consumer resolves BARE names (tasks.py layer join, the
            # security decision_point join, planner mapping). The accessor normalizes; the
            # producer law states bare names. Rule: a single-token head before ':' IS the
            # name; anything else stays whole. One spelling, decided here, never re-derived.
            head, sep, rest = name.partition(":")
            head = head.strip()
            if sep and head and " " not in head:
                declared.add(head)
            else:
                declared.add(name)
        elif isinstance(entry, dict):
            for key in ("name", "layer"):
                if str(entry.get(key, "")).strip():
                    declared.add(str(entry[key]).strip())
    return declared


def _strategy_text(slug):
    file = settings.COMPLETE_DIR / f"execution-strategy-{slug}.json"
    try:
        return file.read_text(encoding="utf-8")
    except OSError:
        return ""


def _strategy_doc(slug):
    try:
        doc = json.loads(_strategy_text(slug) or "{}")
    except json.JSONDecodeError:
        return {}
    return doc if isinstance(doc, dict) else {}


def correlation_declaration(obs):
    """`(correlation_key_name, carrier_object)` of a strategy observability floor, read from
    EITHER lawful spelling of the same fact.

    The carrier may be the sibling `observability.correlation{mechanism|posture}` (the shape the
    floor teaching shows) or, the shape a session reaches for when it writes the key as an object,
    nested inside `correlation_key`: `{name, correlation{...}}` or `{name, mechanism|posture}`.
    This is ONE resolver so the strategy gate, the install-duty law (rule (t)) and the typed-field
    binding all answer the same carrier. It tolerates WHERE the architect wrote the mechanism; it
    never invents WHETHER one exists - a strategy that states no carrier anywhere resolves to a
    `None` carrier and is still refused, and a key named without a carrier is still the
    fiction-class the rule was written for. Returns ("", None) for absent/non-object input."""
    if not isinstance(obs, dict):
        return "", None
    raw_key = obs.get("correlation_key")
    carrier = obs.get("correlation") if isinstance(obs.get("correlation"), dict) else None
    if isinstance(raw_key, dict):
        key_name = str(raw_key.get("name") or "").strip()
        if carrier is None:
            nested = raw_key.get("correlation")
            if isinstance(nested, dict):
                carrier = nested
            elif "mechanism" in raw_key or "posture" in raw_key:
                carrier = {k: raw_key[k] for k in ("mechanism", "posture") if k in raw_key}
        return key_name, carrier
    return str(raw_key or "").strip(), carrier


def correlation_mechanism(slug_or_doc):
    """The declared carrier mechanism string of a strategy (``''`` when none). Canonical reader
    for every consumer of `observability.correlation.mechanism`, so all of them resolve the
    carrier through `correlation_declaration` and none of them re-reads the sibling path alone."""
    doc = _strategy_doc(slug_or_doc) if isinstance(slug_or_doc, str) else slug_or_doc
    obs = doc.get("observability") if isinstance(doc, dict) else None
    _, carrier = correlation_declaration(obs)
    return str((carrier or {}).get("mechanism") or "").strip()


def _strategy_ingress(slug):
    """The strategy's typed `ingress` object, or {}."""
    ingress = _strategy_doc(slug).get("ingress")
    return ingress if isinstance(ingress, dict) else {}


def _value_axis_decided(slug, _corpus=""):
    """Rule (s)'s question - is the correction-vs-retry axis decided? - is answered by the
    strategy's typed `ingress.correction_policy` (the VALUE_AXIS prose scraper is gone)."""
    return bool(str(_strategy_ingress(slug).get("correction_policy") or "").strip())


def plan_consistency(staged, index):
    """Cross-unit emit checks.

    Returns [error line]s; every rule is grounded in task records only - file
    artifacts, config duties, and the pinned request-parameter shape versus the
    body encoding the paired test intent mandates. Stack-neutral by construction.
    """
    errors = []
    by_project = {}
    for record in index.values():
        if isinstance(record, dict):
            by_project.setdefault(str(record.get("project", "")), []).append(record)
    touched = {str(t.get("project", "")) for t in staged}
    for project in sorted(touched):
        units = by_project.get(project, [])
        owned_paths = [str(u.get("path", "")).replace("\\", "/").lower()
                       for u in units if isinstance(u.get("path"), str)]
        for task in staged:
            if str(task.get("project", "")) != project:
                continue
            own = str(task.get("path", "")).replace("\\", "/").lower()
            # (a) every duty an intent assigns must be executable through an OWNED
            #     artifact: a named file that no task's path carries is unschedulable
            #     prose - a duty with no owner is decoration, not a plan.
            # TYPED FIRST: `ast_hints.files` names the artifacts this unit's duties
            # assign, and ownership is NORMALIZED PATH EQUALITY. Only a unit that carries no
            # typed list falls back to scanning its intent prose (`[legacy-prose]`).
            typed_files = typed_fields.typed_list(task, "files")
            if True:
                for raw in typed_files:
                    token = typed_fields.norm_path(raw)
                    if typed_fields.norm_path(own) == token or any(
                            typed_fields.norm_path(p) == token or p.endswith("/" + token)
                            for p in owned_paths):
                        continue
                    errors.append(typed_fields.Refusal(
                        f"{task['id']}.ast_hints.files",
                        f"the file artifact '{raw}' is assigned but no task path owns it - "
                        "move the duty to the unit that writes that file or schedule a unit "
                        "for it (duty without an owner is prose, not a plan)"))
            # STRICT_TYPED_FIELDS: a file duty is stated as `ast_hints.files`; a file named only in
            # intent prose is no longer scraped (`watchers/board.py migrate-typed` upgrades drafts)
        # (b) a plan that speaks of externalized configuration must SCHEDULE the
        #     config unit (the trigger is contract English + the stack's own spellings).
        _cfg_trig = stack_profile.pattern(stack_profile.for_slug(project),
                                          "config_trigger_pattern")
        if any(CONFIG_TRIGGER_RE.search(str(u.get("intent", "")))
               or (_cfg_trig and _cfg_trig.search(str(u.get("intent", ""))))
               for u in units):
            if not any(_path_is_config_artifact(u.get("path")) for u in units):
                text_signal(errors,
                    f"project {project or '?'}: an intent assigns operational configuration "
                    "(the stack's configuration-properties holder / runtime config file / "
                    "externalized-config) but no unit targets the stack's runtime "
                    "configuration document (profile: config_file_tails): schedule the "
                    "config unit carrying the seed's literal values")
        # (b2) BOOT-PATH CONNECTION KEYS (rule (h)'s machine leg): a config unit that
        #      tables a READER-LOCATION key (a path whose last segment is
        #      "locations"/"location" - the shape is universal, the gate names no vendor)
        #      enables a runtime reader, but readers migrate what they CONNECT to - if the
        #      same table carries no connection-URL path (last segment "url"), the enabled
        #      reader migrates an auto-detected throwaway store while the app writes
        #      elsewhere: the production schema is fiction and every per-unit gate stays
        #      green. Stack-neutral: property-path segments only.
        for u in units:
            if not isinstance(u, dict) or u.get("stage") != 2 or not _path_is_config_artifact(u.get("path")):
                continue
            cfg_paths = [str(c.get("path", "")) for c in (u.get("ast_hints") or {}).get("config", [])
                         if isinstance(c, dict)]
            segs = [p.split(".")[-1].strip().lower() for p in cfg_paths]
            if any(s in ("locations", "location") or s.endswith("_locations") for s in segs) \
                    and not any(s == "url" or s.endswith("_url") for s in segs):
                text_signal(errors,
                    f"{u.get('id')}: the config table enables a reader with a LOCATIONS key "
                    "but tables NO connection-URL path in the same document (rule (h)): an "
                    "enabled reader without a configured datasource migrates the "
                    "auto-detected embedded store while the runtime writes elsewhere. Table "
                    "each reader form's url key (distinct environment placeholders - never "
                    "one variable feeding two URL schemes), or drop the locations key and "
                    "state the disabled posture")
    # (c) request-encoding alignment on each test+impl pair: a pinned streamed-request
    #     type can never receive the "JSON array" its test mandates (type NAMES come from
    #     the stack profile; the body words are what the test SAYS).
    by_id = {str(u.get("id")): u for u in index.values() if isinstance(u, dict)}
    _enc_cache = {}
    for task in staged:
        if task.get("stage") != settings.TDD_STAGE:
            continue
        tester = next((by_id.get(str(dep)) for dep in task.get("dependsOn", [])
                       if str(dep).startswith("T1-")), None)
        if not isinstance(tester, dict):
            continue
        _proj_t = str(task.get("project", ""))
        if _proj_t not in _enc_cache:
            _pp_e = stack_profile.for_slug(_proj_t)
            _enc_cache[_proj_t] = (stack_profile.words(_pp_e, "request_stream_types"),
                                   stack_profile.words(_pp_e, "request_array_types"))
        _stream_types, _array_types = _enc_cache[_proj_t]
        if not _stream_types and not _array_types:
            continue  # the planned stack declares no request-shape vocabulary
        params = " ".join(_signature_parameters(task.get("ast_hints")))
        test_intent = str(tester.get("intent", ""))
        if any(t in params for t in _stream_types) and ARRAY_BODY_RE.search(test_intent):
            text_signal(errors,
                f"{task['id']}/{tester['id']}: pinned request parameter is a streamed "
                "collection while the test intent mandates an array body - pair the stack's "
                "stream types with streamed-document wording, or pin its array/collection "
                "type (a decoder can never satisfy both)")
        elif any(t in params for t in _array_types) and STREAM_BODY_RE.search(test_intent):
            text_signal(errors,
                f"{task['id']}/{tester['id']}: pinned request parameter is an array/collection "
                "while the test intent mandates streamed documents - swap the parameter type or "
                "the body encoding; they contradict at the decoder")
    # (d) CALL-SHAPE contradiction: an intent calls `Provider.member(` statically while the
    #     producer's table binds it as an instance member; no payload satisfies both.
    by_product = {}
    for record in list(index.values()) + list(staged):
        if isinstance(record, dict) and (product := exported_product(record)):
            by_product.setdefault((str(record.get("project", "")), product), record)
    for task in staged:
        if task.get("stage") not in (1, 2):
            continue
        project = str(task.get("project", ""))
        for receiver, member in STATIC_CALL_RE.findall(str(task.get("intent", ""))):
            producer = by_product.get((project, receiver))
            if producer is None or str(producer.get("id", "")) == str(task.get("id", "")):
                continue
            if member in _instance_members(producer.get("ast_hints"), receiver):
                text_signal(errors,
                    f"{task['id']}: intent calls '{receiver}.{member}()' in STATIC form while "
                    f"{producer.get('id')}'s own table binds it as an INSTANCE member - one "
                    "shape must win at plan time: rewrite the prose against the injected "
                    f"collaborator, or bind `static` in {producer.get('id')}'s table; two "
                    "frozen tests written from the two shapes can never both pass")
    # (w) a stage-1 TEST task owns a TEST artifact, never the file under test: the tester
    #     writes AT `path`, so sharing it puts tests among production sources, outside the
    #     test classpath. Stage 3 may share stage 2's path (it refactors that file).
    code_paths = {}
    for record in list(index.values()) + list(staged):
        if (isinstance(record, dict) and record.get("stage") in (2, 3)
                and isinstance(record.get("path"), str)):
            code_paths.setdefault(str(record.get("project", "")), set()).add(
                str(record["path"]).replace("\\", "/").lower())
    for task in staged:
        if task.get("stage") != settings.TESTER_STAGE:
            continue
        own = str(task.get("path", "")).replace("\\", "/").lower()
        if own and own in code_paths.get(str(task.get("project", "")), set()):
            errors.append(
                f"{task['id']}: stage-1 test path equals an implementation task's path "
                f"({task['path']}) - the tester writes the frozen test AT `path` and the "
                "coder weaves the unit into that same file: point the test task at its own "
                "test artifact (every stack keeps tests in a separate file from the unit, "
                "visible only to the test classpath)")
    # (x) a handler unit that forbids its stack's handler marker can never serve a
    #     request (green boot, every route unanswered). The law owns the shape
    #     (inbound + forbids-marker = unservable);
    #     which units ARE handlers and which marker the stack routes through come from
    #     the ACTIVE STACK'S PROFILE - a stack without a handler section is silent by
    #     declaration. The forbid-phrases below are contract English, not stack vocabulary.
    no_marker_re = re.compile(
        r"no\s+(?:class\s+)?(?:stereotype|scanning[- ]registration|registration "
        r"annotation)|never\s+(?:annotated|self-?regist)|not\s+annotated\s+with|"
        r"registered\s+only\s+by\s+the\s+wiring", re.I)
    _handler_cache = {}
    for task in staged:
        if task.get("stage") != settings.TDD_STAGE:
            continue
        _proj = str(task.get("project", ""))
        if _proj not in _handler_cache:
            _hp = stack_profile.for_slug(_proj)
            _handler_cache[_proj] = (
                stack_profile.pattern(_hp, "handler", "surface_pattern"),
                stack_profile.text(_hp, "handler", "marker_hint"))
        _surface_re, _hint = _handler_cache[_proj]
        if _surface_re is None:
            continue  # the planned stack declares no handler-marker concept
        intent = str(task.get("intent", ""))
        surface = intent + " " + str(task.get("export", "")) + " " + str(task.get("path", ""))
        if not _surface_re.search(surface):
            continue  # mapped handlers only: factory-built components are legal
        if INBOUND_RE.search(intent) and no_marker_re.search(intent):
            text_signal(errors,
                f"{task['id']}: an inbound handler unit whose intent FORBIDS the stack's "
                "handler marker can never serve - " + (_hint or "this stack routes handlers "
                "only through its declared marker") + ". Name ONE mechanism at plan time: "
                "the handler carries the stack skill's handler marker (wiring still supplies "
                "its collaborators), or the route is a functional endpoint owned by the "
                "wiring unit")
    # (k)/(m)/(n): cross-unit classes per-unit gates cannot see (see task_identity).
    universe = {}
    for record in list(index.values()) + list(staged):
        if isinstance(record, dict) and record.get("id"):
            universe.setdefault(str(record.get("project", "")), []).append(record)
    errors.extend(per_record_signal_problems(staged))
    for project, units in sorted(universe.items()):
        live = [u for u in units if isinstance(u, dict)]
        by_product = {}
        for u in live:
            name = exported_product(u)
            if name:
                by_product.setdefault(name.lower(), u)
        pinned_ids, pinned_types = set(), set()
        by_id = {str(u.get("id", "")): u for u in live}
        for u in live:
            if u.get("stage") not in (1, 2):
                continue
            # a pin from a unit whose OWN table returns that type is a PRODUCTION edge
            # (wiring/factory), not a consumer: counting it would let a source that is
            # registered but never called pass this gate.
            own_returns = {(_simple_return_type(m.get("returns")) or "").lower()
                           for m in ((u.get("ast_hints") or {}).get("methods") or [])
                           if isinstance(m, dict)}
            for dep in (u.get("ast_hints") or {}).get("dependencies") or []:
                if not isinstance(dep, dict):
                    continue
                dep_type = str(dep.get("type") or "").lower()
                dep_id = str(dep.get("task_id") or "")
                dep_owner = by_id.get(dep_id) or by_product.get(dep_type)
                dep_product = str(exported_product(dep_owner) or "").lower() if dep_owner else ""
                if dep_type in own_returns or (dep_product and dep_product in own_returns):
                    continue  # this unit FACTORIES the type - not its consumer
                pinned_ids.add(dep_id)
                pinned_types.add(dep_type)
                if dep_product:
                    pinned_types.add(dep_product)

        def boundary_named(*names):
            """out-of-process exemption is PER SOURCE: a strategy segment must name
            THIS unit's product next to the marker (coarse whole-strategy markers
            would exempt every island in the plan)."""
            text = _strategy_text(project)
            candidates = [n for n in names if n]
            for segment in re.split(r"[;\n]|\|\", \"", text):
                if BOUNDARY_MARKER_RE.search(segment) and any(
                        c.lower() in segment.lower() for c in candidates):
                    return True
            return False
        self_reg = (stack_profile.pattern(stack_profile.for_slug(project),
                                          "self_registration_pattern")
                    or GENERIC_SELF_REGISTRATION_RE)
        factory_claims, source_claims = {}, {}
        for u in live:
            if u.get("stage") != 2:
                continue  # the SOURCE/factory duty lives in the implementation unit;
                          # the stage-1 twin mirrors the table to assert it
            hints = u.get("ast_hints") or {}
            for member in hints.get("methods") or []:
                if not isinstance(member, dict):
                    continue
                if _returns_publisher(member.get("returns"), project):
                    source_claims.setdefault(str(u.get("id")), (u, member))
                ret = _simple_return_type(member.get("returns"))
                owner = by_product.get(ret.lower()) if ret else None
                if owner is not None and str(owner.get("id")) != str(u.get("id")):
                    factory_claims.setdefault(ret.lower(), []).append(u)
        for uid, (unit, member) in sorted(source_claims.items()):
            faces = {str(exported_product(unit) or "").lower()}
            faces |= {str(s).lower() for s in (unit.get("ast_hints") or {}).get("implements") or []}
            faces.discard("")
            if (uid in pinned_ids or (pinned_types & faces)
                    or BOUNDARY_MARKER_RE.search(str(unit.get("intent", "")))
                    or boundary_named(*faces)):
                continue
            text_signal(errors,
                f"{uid}: tabled method '{member.get('signature')}' PUBLISHES a stream "
                f"({member.get('returns')}) but no unit pins this type as a collaborator - "
                "the rule behind an unconsumed source executes zero times while its unit "
                "tests and the boot gate stay green. Wrapping the "
                "stream in a response envelope is the same publisher "
                "- the honest answers, in order of cheapness: name its "
                "consumer unit in the DAG; route it in the wiring unit's duty list; "
                "spell `out-of-process` / `external subscribers` / `downstream "
                "subscribers` in THIS unit's OWN intent (the gate reads it per source); "
                "or write a boundary sentence naming this source into an EXISTING "
                "strategy text field (operations, traced_from, an assumption - the "
                "gate reads TEXT, never a new key; the strategy schema is phase 1's)")
        for ret, producers in sorted(factory_claims.items()):
            owner = by_product.get(ret)
            if owner is None or owner.get("stage") not in (1, 2):
                continue
            if not self_reg.search(str(owner.get("intent", ""))):
                continue
            for producer in producers:
                text_signal(errors,
                    f"{producer.get('id')}/{owner.get('id')}: type '{ret}' is claimed by "
                    "TWO registration duties - a factory method in the wiring unit AND a "
                    "self-registration stereotype in its own intent. One mechanism per "
                    "product (factory XOR self-register): the container's precedence, not "
                    "the plan, currently decides which definition survives")
        # (o) PERSISTENCE ADAPTERS ARE TESTED AGAINST THE REAL SUBSTRATE, never a mock
        #     of the database client: the mock proves call SHAPE, never schema FIT -
        #     NOT NULL floors, CHECK bounds and PK population stay unproven until the
        #     first production request.
        by_id_live = {str(u.get("id", "")): u for u in live}
        by_num = {}
        for u in live:
            ident = str(u.get("id", ""))
            mark = ident.rsplit("-", 1)
            if len(mark) == 2 and mark[1].isdigit():
                by_num.setdefault(mark[1], {})[mark[0]] = u
        for u in live:
            if u.get("stage") != 2 or not DML_CLAIM_RE.search(str(u.get("intent", ""))):
                continue
            pair = typed_fields.pair_of(u, by_id_live, by_num)
            if pair is None:
                continue
            pair_intent = str(pair.get("intent", ""))
            _sub_re = stack_profile.pattern(stack_profile.for_slug(project), "substrate_pattern")
            if pair.get("kind") == "integration":
                continue                    # typed: the paired test IS the real-substrate slice
            if not (REAL_SUBSTRATE_RE.search(pair_intent)
                    or (_sub_re and _sub_re.search(pair_intent))):
                text_signal(errors,
                    f"{u['id']}/{pair['id']}: the unit executes SQL/DML against a schema, "
                    "but its paired test intent never demands a REAL-SUBSTRATE run "
                    "(the embedded substitute executing the actual migration DDL) - a "
                    "client-mocked slice verifies call SHAPE, never schema fit: NOT NULL "
                    "floors, CHECK bounds and PK population stay unproven until the "
                    "first production request. Rewrite the test intent to run the real "
                    "DDL against the substitute and assert the durable row; a mocked "
                    "client case may be EXTRA, never the only substrate test")
        # (p) INBOUND SURFACES SHIP A REQUEST-PATH SLICE: an entry adapter's unit tests
        #     construct the use case with `new`; the boot smoke loads a context without
        #     sending a request. Only an end-to-end slice - drive the entry, assert the
        #     durable rows - makes the components agree with the real schema.
        inbound = [u for u in live if u.get("stage") == 2
                   and (str(u.get("layer", "")) in ("interface", "api", "entry")
                        or INBOUND_RE.search(str(u.get("intent", ""))))]
        _project_units = [u for u in list(index.values()) + list(staged)
                          if str(u.get("project", "")) == project]
        _typed_slice = any(u.get("stage") == 1 and u.get("kind") == "integration"
                           for u in _project_units)
        _prose_slice = any(u.get("stage") == 1
                           and INTEGRATION_MARK_RE.search(str(u.get("intent", "")))
                           for u in _project_units)
        if inbound and _prose_slice and not _typed_slice:
            typed_fields.legacy_prose("request-path-slice", f"{project}: the slice is named "
                                      "in a stage-1 intent, not marked kind=integration")
        if inbound and not (_typed_slice or _prose_slice):
            text_signal(errors,
                f"{project}: {len(inbound)} inbound adapter unit(s) but NO end-to-end "
                "request-path slice scheduled: unit tests build the use case with new, "
                "the smoke test loads a context without a request - neither proves the "
                "entry, the store and the schema agree. Ride the slice where it belongs: "
                "the inbound unit's OWN stage-1 intent names the end-to-end drive against "
                "the embedded substitute with the durable effect asserted (valid AND "
                "invalid payloads), or schedule the FULL triple with its support unit - "
                "never a lone stage-1 task: the triple is atomic (an unpaired test's "
                "failure has no owner)")
        # (q) RETRYABLE INBOUND + APPEND-ONLY CHAIN = IDEMPOTENCY DUTY or an explicit
        #     at-most-once declaration: with a server-minted identity, a network retry
        #     is indistinguishable from a correction and becomes a domain revision.
        #     The duty must live ON THE INGRESS CHAIN - the same units that receive and
        #     append - not merely somewhere in the plan (an unrelated resubscribe
        #     idempotency note must not excuse a non-idempotent POST).
        chain_ids = {str(u.get("id")) for u in inbound}
        frontier = list(chain_ids)
        by_id_all = {str(u.get("id")): u for u in live}
        while frontier:
            fid = frontier.pop()
            for dep in by_id_all.get(fid, {}).get("dependsOn") or []:
                dep = str(dep)
                if dep not in chain_ids and dep in by_id_all:
                    chain_ids.add(dep)
                    frontier.append(dep)
        chain_text = " ".join(str(by_id_all[i].get("intent", "")) for i in chain_ids)
        strategy_exempt = False
        ingress = _strategy_ingress(project)
        if ingress and (ingress.get("delivery") == "at-most-once"
                        or str(ingress.get("dedup_key") or "").strip()):
            strategy_exempt = True          # typed: the posture / dedup identity is declared
        if (APPEND_CHAIN_RE.search(chain_text) and INBOUND_RE.search(chain_text)
                and not strategy_exempt):
            text_signal(errors,
                f"{project}: the ingress chain ({', '.join(sorted(chain_ids)[:5])}) is "
                "at-least-once inbound over an append-only revision chain with NO "
                "declared idempotency identity: the strategy must carry `ingress` with "
                "`dedup_key` (the client-supplied key / natural identity) or "
                "`delivery: at-most-once` - otherwise every network retry mints a revision "
                "the client never intended")
        # (r) profile-driven (see the vocabulary note at the top of the module): the
        #     trigger is the stack's OWN script naming, the demand its OWN packaged form.
        _pp = stack_profile.for_slug(project)
        _script_re = stack_profile.pattern(_pp, "packaged_schema", "script_name_pattern")
        _runner_re = stack_profile.pattern(_pp, "packaged_schema", "runner_vocabulary_pattern")
        _cwdrel_re = stack_profile.pattern(_pp, "packaged_schema", "cwd_relative_location_pattern")
        _packaged = stack_profile.text(_pp, "packaged_schema", "packaged_location_prefix")
        if _script_re is not None and _runner_re is not None and _cwdrel_re is not None and _packaged:
            _proj_root = workspace.project_root_for(project)
            if _proj_root.is_dir() and any(_script_re.match(p.name)
                                           for p in _proj_root.rglob("*") if p.is_file()):
                for u in live:
                    if u.get("stage") != 2 or not _path_is_config_artifact(u.get("path")):
                        continue
                    cfg_intent = str(u.get("intent", ""))
                    if (_runner_re.search(cfg_intent)
                            and _cwdrel_re.search(cfg_intent)
                            and _packaged not in cfg_intent):
                        text_signal(errors,
                            f"{u['id']}: the runtime configuration pins migration locations "
                            f"CWD-relative while this stack packages its schema ({_packaged} is "
                            "the demanded form): " + str(stack_profile.text(
                                _pp, "packaged_schema", "packaged_location_hint")
                                or "spell the runner location in the stack's packaged form - "
                                   "the DB handoff names that directory"))
        # (s) CORRECTION VS RETRY ON A DEDUPED, APPEND-ONLY CHAIN: rule (q) is satisfied two
        #     ways and only ONE of them creates this question. A typed `dedup_key` means the
        #     chain HAS an identity - if the identity excludes the mutable payload and no
        #     discriminator separates a retry from a correction, corrections silently
        #     resolve as no-op duplicates.
        #     `delivery: at-most-once` is the OTHER (q) exemption and it is itself the
        #     value-axis decision: a resent payload never arrives, so there is no correction
        #     to swallow - firing here would demand an answer to a question the declared
        #     posture already closed, assert a dedup identity the posture denies, and no
        #     lawful draft edit could ever silence the refusal.
        stext = _strategy_text(project)
        axis_corpus = " ".join([chain_text, stext])
        if (inbound and str(_strategy_ingress(project).get("dedup_key") or "").strip()
                and APPEND_CHAIN_RE.search(axis_corpus)
                and CORRECTION_RE.search(axis_corpus)
                and not _value_axis_decided(project, axis_corpus)):
            text_signal(errors,
                f"{project}: the chain dedups an at-least-once inbound over an append-only "
                "history that SPEAKS of corrections/backfills, but no contract states the "
                "VALUE-AXIS decision: is the mutable payload part of the dedup identity, or "
                "excluded - and if excluded, what separates a retry (no-op) from a correction "
                "(revision appended)? A dedup identity that never names what it dedups drops "
                "every value-correction as a 'duplicate' while rule (q) stays satisfied. "
                "Spell the axis decision beside the identity in the receiving contracts and "
                "table BOTH resend classes as test duties (same-payload -> no-op; "
                "changed-value -> revision)")
        # (t) PROMISED MECHANISM -> SCHEDULED INSTALL DUTY: carry the strategy's own
        #     vocabulary into the plan; prose and code are never otherwise compared.
        duty_texts = [str(u.get("intent", "")) for u in live if u.get("stage") == 2]
        # A batch with no stage-2 unit anywhere carries no prose to compare the promise
        # against. The strategy architect mints the scaffold task BEFORE the planner
        # writes the units that install the mechanism, so judging the promise there would
        # refuse the only record that phase may emit. The plan is graded as soon as any
        # stage-2 unit joins, so nothing is lost.
        installs = set()
        for u in live:
            if u.get("stage") != 2:
                continue
            for tok in typed_fields.typed_list(u, "installs"):
                raw = str(tok or "")
                # the join reads the TOKEN, not the prose: an entry may annotate the
                # token after its first delimiter (the row shape the remedy itself
                # suggests - "token: what it wires"); both the whole entry and its
                # leading fragment are candidates, an entry that names nothing the
                # statement says still fails both, so the teeth are unchanged.
                for frag in (raw, raw.split(":", 1)[0].split(";", 1)[0]):
                    n = _surface_norm(frag).replace("_", "-")
                    if n:
                        installs.add(n)
        typed_mech = correlation_mechanism(project)   # canonical: sibling OR nested-in-key carrier
        # The join is CONTAINMENT, not identity: the strategy's carrier statement may name
        # the mechanism inside a longer sentence, and a unit tables the mechanism as the
        # short token the mapping row spells. Requiring the whole statement to equal one
        # token asks a session to type a sentence into a vocabulary field - a demand it
        # cannot lawfully meet, so the line would burn round after round. A unit that
        # installs nothing the strategy named is still refused: the teeth are unchanged.
        _mech = _surface_norm(typed_mech).replace("_", "-")
        installed = any(tok and re.search(rf"(?<![\w\-]){re.escape(tok)}(?![\w\-])", _mech)
                        for tok in installs)
        if _mech and duty_texts and not installed:
            text_signal(errors, typed_fields.Refusal(
                f"{project}.observability.correlation.mechanism",
                f"the strategy declares the mechanism '{typed_mech}' but NO stage-2 unit "
                "INSTALLS the mechanism (list the token this statement names in that unit's "
                "`ast_hints.installs` - dependency + "
                "boot/wiring; the join reads the leading token, so anything after a ':' "
                "or ';' explains it and cannot break the match). Manual discipline "
                "is not the declared mechanism; if the plan will not install it, amend the "
                "strategy instead of emitting the mismatch"))
        # (u) THE FLOOR MUST COVER EVERY ACKNOWLEDGED OUTCOME: step logs pair with a
        #     metric (or an explicit uncounted_steps exemption), and failure/drop
        #     vocabulary tabled in `semantics` pairs with a counting meter (or a
        #     declared uncounted-failures posture): checking only that promised meters
        #     are claimed leaves acknowledged failures invisible in the counters.
        try:
            strat = json.loads(stext) if stext else {}
        except json.JSONDecodeError:
            strat = {}
        obs = strat.get("observability") if isinstance(strat, dict) else None
        steps = step_log_entries((obs or {}).get("step_logs")) if isinstance(obs, dict) else []
        metrics = (obs or {}).get("metrics") if isinstance(obs, dict) else None
        errors.extend(floor_step_meter_problems(obs, project))
        # Layer 2: failure vocabulary TABLED IN `semantics` (the (m) contract surface)
        # must be answered by the floor: a metric entry whose name/tags spell the
        # failure class, an owning unit intent claiming the paired meter, or a declared
        # `uncounted_failures` posture. Intents alone never TRIGGER (their operational
        # prose mentions errors constantly); the trigger is the contracted outcome.
        if isinstance(metrics, list) and metrics:
            sem_texts = []
            for u in live:
                if u.get("stage") not in (1, 2):
                    continue
                for member in (u.get("ast_hints") or {}).get("methods") or []:
                    if isinstance(member, dict) and member.get("semantics"):
                        sem_texts.append(str(member["semantics"]))
            if (any(FAIL_OUTCOME_RE.search(s) for s in sem_texts)
                    and not FAIL_ANSWER_RE.search(
                        json.dumps(metrics) + str(obs.get("uncounted_failures", "")))
                    and not any(METER_CLAIM_RE.search(str(u.get("intent", "")))
                                for u in live if u.get("stage") == 2)):
                text_signal(errors,
                    f"{project}: the plan contracts failure/drop outcomes in tabled "
                    "`semantics` (dropped, failed, rejected, swallowed, overflowed paths) "
                    "but NO meter in the strategy floor counts them, no unit claims the "
                    "paired counter, and no posture declares failures intentionally "
                    "uncounted: an audited failure without a paired counter shows in the "
                    "store yet stays invisible on every operational surface. Add a "
                    "drop/rejection "
                    "counter to the floor and claim it in the owning unit, or record "
                    "`uncounted_failures` with its reason")
    # The derived graph must be a DAG: wiring turns pins into `dependsOn` (the only edges
    # the drain schedules), so a mutual pin deadlocks even when each draft is acyclic.
    # Only the batch sees the derived graph.
    dag = {}
    for record in list(index.values()) + list(staged):
        if isinstance(record, dict) and record.get("id"):
            dag[str(record["id"])] = [str(d) for d in (record.get("dependsOn") or [])
                                      if str(d)]
    colour, reported = {}, set()

    def _walk(node, path):
        colour[node] = 1
        for nxt in dag.get(node, ()):
            if colour.get(nxt) == 1:
                chain = path[path.index(nxt):] + [nxt] if nxt in path else []
                key = frozenset(chain)
                if key and key not in reported:
                    reported.add(key)
                    errors.append(
                        f"dependency cycle {' -> '.join(chain)}: the drain orders units ONLY "
                        "by `dependsOn` and pins become `dependsOn` mechanically, so no unit "
                        "in the cycle can ever be scheduled first - break ONE direction of the "
                        "mutual pin (a shared record/port both sides already name, or drop "
                        "the reverse dependency); never emit hoping the order resolves")
            elif colour.get(nxt, 0) == 0 and nxt in dag:
                _walk(nxt, path + [nxt])
        colour[node] = 2
    import sys as _sys
    _old_limit = _sys.getrecursionlimit()
    _sys.setrecursionlimit(max(_old_limit, 4 * len(dag) + 1000))
    try:
        for _n in sorted(dag):
            if colour.get(_n, 0) == 0:
                _walk(_n, [_n])
    finally:
        _sys.setrecursionlimit(_old_limit)
    # structured `(pointer, message)` refusals (a Refusal is still the legacy line as a str)
    return [e if isinstance(e, typed_fields.Refusal) else typed_fields.Refusal.from_line(e)
            for e in errors]
