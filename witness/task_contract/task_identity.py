"""task_identity - what a task record IS: ids, file names, exports,
produced types, observability entries, stage-0 family membership, ast_hints
schema, and the type-shape grammar (publisher/signal/simple returns).
The base layer: nothing here references another task_* module."""

import json
import re
import settings


CAMEL_TYPE_RE = re.compile(r"\b[A-Z][A-Za-z0-9]{2,}\b")

# Plan validity: duties without an owning artifact, config-less runtime plans and
# request-encoding contradictions cannot pass a frozen test, so EMIT refuses them.
# Framework vocabulary lives in the skills, not in these tables.


def step_log_entries(value):
    """The step-log floor may be a flat list or a {context: [logs]} mapping; both are
    flattened so neither spelling skips the completeness gate."""
    if isinstance(value, dict):
        out = []
        for logs in value.values():
            if isinstance(logs, list):
                out.extend(logs)
        return out
    return value if isinstance(value, list) else []
UNCONSTRUCTIBLE_RE = re.compile(
    r"private\s+(?:final\s+)?constructor|utility\s+class|non[-\s]instantiable", re.I)
STATIC_CALL_RE = re.compile(r"\b([A-Z][A-Za-z0-9]{2,})\.([a-z][A-Za-z0-9]*)\(")

# --- Mechanized plan rules (k)/(m)/(n).
# (k) SOURCE CLOSURE: a tabled method returning a stream/publisher needs a consumer;
#     an unpinned source passes its own tests and boot yet never executes.
# (m) SIGNALLING RETURN: a boolean/status return must state BOTH outcomes in
#     `semantics`, or the coder discards the false branch.
# (n) REGISTRATION XOR: a factory-produced type must not also self-register, or
#     container precedence decides which definition wins.
# The stack profile declares publisher_forms / signal_forms (data, not code).
def _norm_forms(forms):
    return [str(f).strip().lower().replace(" ", "") for f in forms if str(f).strip()]


def _publisher_forms(project=""):
    """The classification vocabulary: the planned stack's declared forms (stack-profile.json);
    with no project, the union over every installed profile. No profile = no forms: the law
    is silent by declared absence, never a language default."""
    import stack_profile
    profile = stack_profile.for_slug(str(project)) if project else {}
    if profile:
        return _norm_forms(stack_profile.words(profile, "publisher_forms"))
    return _norm_forms(stack_profile.all_words("publisher_forms"))


def _returns_publisher(returns, project=""):
    text = str(returns or "").strip().lower().replace(" ", "")
    # SUBSTRING, not startswith: a stream wrapped in a response envelope is still a
    # publisher and needs a consumer or a tabled out-of-process boundary.
    return any(form in text for form in _publisher_forms(project))


def _signal_forms(project=""):
    import stack_profile
    profile = stack_profile.for_slug(str(project)) if project else {}
    if profile:
        return set(_norm_forms(stack_profile.words(profile, "signal_forms")))
    return set(_norm_forms(stack_profile.all_words("signal_forms")))


def _returns_signal(returns, project=""):
    return str(returns or "").strip().lower().replace(" ", "") in _signal_forms(project)


def _simple_return_type(returns):
    """The bare type name of a return spelling (generics/arrays/package stripped):
    `Box<Item>`, `Item[]`, `pkg.Item` -> Box/Item/Item."""
    text = str(returns or "").strip()
    text = re.sub(r"<.*>", "", text).replace("[]", "").strip()
    return text.rsplit(".", 1)[-1]


def _table_signatures(hints):
    for method in (hints or {}).get("methods") or []:
        yield str(method.get("signature", "")) if isinstance(method, dict) else str(method)


def _member_name(signature):
    """The called name of a table signature: 'String headerName()' -> 'headerName';
    'Foo(Bar b)' -> 'Foo' (constructor shape). Grammar-free: split before '(', last token."""
    head = signature.split("(")[0].strip()
    return head.rsplit(" ", 1)[-1] if head else ""


def _is_static(signature):
    return "static" in signature.split("(")[0].split()


def _instance_members(hints, product):
    """Non-constructor, non-static members the table binds as instance."""
    names = []
    for signature in _table_signatures(hints):
        if "(" not in signature:
            continue
        name = _member_name(signature)
        if name and name != product and not _is_static(signature):
            names.append(name)
    return names


def is_type_shape(name, project=""):
    """Type-shape test. With a PLANNED stack whose profile declares type_name_pattern,
    that declared pattern decides (shape policy is stack vocabulary); otherwise the
    legacy heuristic: an ALL-CAPS token is a constant or a unit of measure, anything
    else may name a type."""
    if not name:
        return False
    if project:
        import stack_profile
        _tp = stack_profile.pattern(stack_profile.for_slug(str(project)), "type_name_pattern")
        if _tp is not None:
            return bool(_tp.match(name))
    return not name.isupper()


def exported_product(task):
    """The single type a stage-2 task actually writes: its export, simple name.

    Scheduling truth: a task writes ONE file (its `path`). The names its `intent`
    mentions are NOT producers — treating them as such hid real decomposition gaps
    and livelocked the whole domain behind symbols nobody ever writes.
    """
    export = task.get("export")
    if isinstance(export, str) and export.strip():
        name = export.strip()
        open_generic = name.find("<")  # an export may declare its type parameters; the product is the bare head name
        if open_generic > 0:
            name = name[:open_generic]
        return name.split(".")[-1]
    return None


def produced_types(task):
    """Types a task's text NAMES (export + CamelCase words of the intent).

    Advisory only (unit briefs). Never use this to decide that a type has a producer:
    use exported_product — a task creates exactly one file.
    """
    names = set()
    export = task.get("export")
    if isinstance(export, str) and export.strip():
        names.add(export.strip().split(".")[-1])
    names.update(name for name in CAMEL_TYPE_RE.findall(str(task.get("intent", "")))
                 if is_type_shape(name, str(task.get("project", ""))))
    return names


def task_sort_key(task):
    return (task["stage"], task["project"], task["path"])


def task_file_name(task):
    """File name for a queued task: <id>-<domain>.json."""
    return f"{task['id']}-{task['project']}.json"


def depends_transitively(start, target, index, seen=None):
    """True if `start` (directly or indirectly) depends on `target`."""
    seen = set() if seen is None else seen
    if start == target:
        return True
    if start in seen:
        return False
    seen.add(start)
    node = index.get(start)
    if not node or not isinstance(node.get("dependsOn"), list):
        return False
    return any(depends_transitively(dep, target, index, seen) for dep in node["dependsOn"])


def _typed_hint_problem(hints):
    """Shape of the typed keys (test_rows, files, security, installs); None when lawful."""
    def _rows(key, fields):
        value = hints[key]
        if not isinstance(value, list) or not all(
                isinstance(e, dict) and set(e) == set(fields)
                and all(isinstance(e[f], str) and e[f].strip() for f in fields) for e in value):
            return (f"ast_hints.{key} must be a list of objects with exactly the keys "
                    f"{list(fields)} and non-empty string values")
        return None
    if "test_rows" in hints:
        bad = _rows("test_rows", ("ref", "case"))
        if bad:
            return bad
        for e in hints["test_rows"]:
            if e["case"] not in settings.TEST_ROW_CASES:
                return (f"ast_hints.test_rows case {e['case']!r} must be one of "
                        f"{list(settings.TEST_ROW_CASES)}")
    if "security" in hints:
        bad = _rows("security", ("ref", "capability"))
        if bad:
            return bad
    for key in ("files", "installs"):
        if key in hints and not (isinstance(hints[key], list) and hints[key]
                                 and all(isinstance(s, str) and s.strip() for s in hints[key])):
            return f"ast_hints.{key} must be a non-empty list of non-empty strings"
    return None


def validate_ast_hints(hints):
    """Structural shape of the API contract table. No language grammar: the entries are
    names and the language's own declaration text, treated as opaque strings.

    EVERY problem of the table rides ONE message (the record validator's law): one
    entry per class per round is what starves a bounded repair ladder, so the shape
    gate reports the whole table at once. Checks whose INPUTS an earlier check refutes
    stay behind that one gate (a missing key makes the later reads impossible)."""
    if not isinstance(hints, dict):
        return "ast_hints must be an object"
    problems = []
    if set(settings.AST_HINT_KEYS) - set(hints):
        return f"ast_hints keys must contain {list(settings.AST_HINT_KEYS)}"
    extra = sorted(set(hints) - set(settings.AST_HINT_KEYS) - set(settings.AST_HINT_OPTIONAL_KEYS))
    if extra:
        problems.append(f"ast_hints keys must be from {list(settings.AST_HINT_KEYS) + list(settings.AST_HINT_OPTIONAL_KEYS)}, got {extra}")
    if not (isinstance(hints["package"], str) and hints["package"].strip()):
        problems.append("ast_hints.package must be a non-empty string")
    if not isinstance(hints["implements"], list) \
            or not all(isinstance(s, str) and s.strip() for s in hints["implements"]):
        problems.append("ast_hints.implements must be a list of non-empty strings")
    if not isinstance(hints["dependencies"], list):
        problems.append("ast_hints.dependencies must be a list of {type, task_id} or {type, context} objects")
    else:
        for dep in hints["dependencies"]:
            # {type, task_id} pins a KNOWN id; {type, context} pins a parallel sibling whose
            # id is unknown until claim (plan_wiring.resolve_sibling_anchors binds it and
            # refuses an anchor no context exports).
            if not isinstance(dep, dict) or not isinstance(dep.get("type"), str) \
                    or not dep["type"].strip():
                problems.append("each ast_hints.dependencies entry must be {type, task_id} or "
                        "{type, context}, the type non-empty")
                continue
            if set(dep) not in ({"type", "task_id"}, {"type", "context"}):
                problems.append("each ast_hints.dependencies entry must carry EXACTLY task_id or "
                        "context beside its type - never both, never neither")
            for key in ("task_id", "context"):
                if key in dep and (not isinstance(dep[key], str) or not dep[key].strip()):
                    problems.append(f"ast_hints.dependencies {key} must be a non-empty string")
    if not isinstance(hints["methods"], list):
        problems.append("ast_hints.methods must be a list of {signature, returns[, semantics]} objects")
    else:
        for method in hints["methods"]:
            if not (isinstance(method, dict)
                    and {"signature", "returns"} <= set(method) <= {"signature", "returns", "semantics"}
                    and isinstance(method["signature"], str) and method["signature"].strip()
                    and isinstance(method["returns"], str)
                    and all(isinstance(v, str) and v.strip()
                            for k, v in method.items() if k == "semantics")):
                problems.append("each ast_hints.methods entry must be {signature, returns} plus optional "
                        "non-empty `semantics` (returns '' for none)")
    problem = _typed_hint_problem(hints)
    if problem:
        problems.append(problem)
    if "meters" in hints:
        if not isinstance(hints["meters"], list):
            problems.append("ast_hints.meters must be a list of {name, duty} objects (rule (z))")
        else:
            for entry in hints["meters"]:
                if not (isinstance(entry, dict) and set(entry) == {"name", "duty"}
                        and isinstance(entry["name"], str) and entry["name"].strip()
                        and entry["duty"] in settings.METER_DUTIES):
                    problems.append("each ast_hints.meters entry must be {name, duty} with a non-empty "
                            f"name and duty in {list(settings.METER_DUTIES)} - the owning unit "
                            "spells `owns`, every unit whose contract records the meter spells `uses`")
    if "routes" in hints:
        if not isinstance(hints["routes"], list):
            problems.append("ast_hints.routes must be a list of {method, path, duty} objects (rule (z))")
        else:
            for entry in hints["routes"]:
                if not (isinstance(entry, dict) and set(entry) == {"method", "path", "duty"}
                        and isinstance(entry["method"], str) and entry["method"].strip()
                        and isinstance(entry["path"], str) and entry["path"].strip().startswith("/")
                        and entry["duty"] in settings.ROUTE_DUTIES):
                    problems.append("each ast_hints.routes entry must be {method, path, duty} with a non-empty "
                            "method, a path starting with '/', and duty in "
                            f"{list(settings.ROUTE_DUTIES)} - the inbound unit that answers the route "
                            "spells `serves`; guards, callers and slices spell `uses`")
    if "config" in hints:
        if not isinstance(hints["config"], list):
            problems.append("ast_hints.config must be a list of {path, kind[, fields]} objects (rule (z5))")
        else:
            for entry in hints["config"]:
                if not (isinstance(entry, dict)
                        and {"path", "kind"} <= set(entry) <= {"path", "kind", "fields", "value"}
                        and isinstance(entry["path"], str) and entry["path"].strip()
                        and "/" not in entry["path"]
                        and entry["kind"] in settings.CONFIG_KINDS
                        and ("fields" not in entry
                             or (isinstance(entry["fields"], list) and entry["fields"]
                                 and all(isinstance(f, str) and f.strip()
                                         for f in entry["fields"])))):
                    problems.append("each ast_hints.config entry must be {path, kind} (a dotted property "
                            f"path, kind in {list(settings.CONFIG_KINDS)}) plus optional non-empty "
                            "`fields` (the element keys of a structured path) plus optional `value` "
                            "(the DEFAULT the document seeds, spelled from the strategy rules - "
                            "the coverage wire copies the binder's entry to the ONE config unit) "
                            "- the binding unit tables the shape its record declares and the "
                            "config unit cites it VERBATIM (rule (z5))")
    return "\n".join(problems) or None
def is_database_task(task, index=None):
    """STAGE-0 DATABASE FAMILY membership: a migration path segment anywhere in the tree,
    a versioned runner script name (per stack profile), or a stage-0 bootstrap task that
    depends on this domain's scaffold/manifest (keyed by export marker, never by path
    shape). Never a fixed folder location: the database phase's concerns may live outside
    the runner folder and still need an owning task."""
    path = str((task or {}).get("path", "")).replace("\\", "/")
    parts = tuple(p.lower() for p in path.split("/") if p)
    import stack_profile
    profile = stack_profile.for_slug(str((task or {}).get("project", "")))
    segments = {s.lower() for s in stack_profile.words(profile, "migration_dir_segments")} \
        or {"migration", "migrations"}
    if segments.intersection(parts):
        return True
    # the versioned-script NAME trigger is stack vocabulary: the profile of the task's
    # planned language declares it (absent profile/key = this trigger does not fire;
    # the word and structural triggers above carry any stack that names migrations at all)
    if bool(parts):
        _name_re = stack_profile.pattern(profile, "packaged_schema", "script_name_pattern")
        if _name_re is not None and _name_re.match(parts[-1]):
            return True
    if int((task or {}).get("stage") or 0) == 0 and str(task.get("kind") or "") == "bootstrap":
        export = str(task.get("export") or "").strip()
        if export not in (settings.SCAFFOLD_EXPORT, settings.BUILD_MANIFEST_EXPORT):
            for dep in (task.get("dependsOn") or []):
                ref = (index or {}).get(str(dep))
                if isinstance(ref, dict) and str(ref.get("export") or "").strip() in (
                        settings.SCAFFOLD_EXPORT, settings.BUILD_MANIFEST_EXPORT):
                    return True
    return False
