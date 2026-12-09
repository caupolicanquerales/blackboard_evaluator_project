"""Stack profiles: the VOCABULARY data of the plan laws (2026-12-09 de-hardcoding).

One principle, one mechanism: an engine law owns the SHAPE of a constraint; the
active tech-stack skill owns the WORDS. Before this module the words lived in Python
regexes - Flyway's V-name in an engine gate, WebFlux's annotation in an engine message,
a `!= "java"` guard making the whole rule silently dormant on every other stack. That
is the failure-signature class: each live incident appended a case to the judge, so
the judge could only ever re-decide the case it had already seen.

The home is the skill folder (one physical tree; SKILLS_DIR is the constant the whole
suite reads, mirroring prompts.skill_tier_map). The schema is intentionally open:
each law declares which keys it needs, and a missing key makes that law SILENT for
that stack - never Java by default. Adding a stack = writing its profile and its
skills; no engine file changes.
"""
import json
import re
from pathlib import Path

import settings

_PROFILE_FILES_CACHE = {}


def for_slug(slug):
    """The profile of the stack a BOARD PROJECT plans, resolving the language through
    the ONE existing accessor (task_rules.stack_terms via strategy_language - a second
    spelling of 'which language' is the §3.1 class this suite exists to kill). Lazy
    import: task_rules imports this module at its top; the cycle closes at call time.
    Unknown language / missing profile = {} = every profile-driven law silent."""
    from task_rules import strategy_language
    return for_language(strategy_language(str(slug or "")))


def profiles_dir():
    return settings.SKILLS_DIR / "tech-stack"


def _profiles():
    """Parse every tech-stack skill's stack-profile.json; keyed by skill dir, cached
    by (path, mtime) - state read at access time, never frozen at import."""
    out = {}
    root = profiles_dir()
    if not root.is_dir():
        return out
    for f in sorted(root.glob("*/stack-profile.json")):
        try:
            stamp = f.stat().st_mtime_ns
        except OSError:
            continue
        cached = _PROFILE_FILES_CACHE.get(str(f))
        if cached and cached[0] == stamp:
            out[f.parent.name] = cached[1]
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            _PROFILE_FILES_CACHE[str(f)] = (stamp, data)
            out[f.parent.name] = data
    return out


def for_language(language):
    """The profile whose declared languages include this word ('' / unknown => {},
    which makes every profile-driven law silent - the documented absence, not a
    default vocabulary)."""
    lang = str(language or "").strip().lower()
    if not lang:
        return {}
    for prof in _profiles().values():
        declared = [str(x).strip().lower() for x in (prof.get("languages") or [])]
        if lang in declared:
            return prof
    return {}


def section(profile, *path):
    """profile['a']['b']... with missing links as None - the engine never
    KeyError-crashes on an incomplete stack profile."""
    node = profile
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


_PATTERN_CACHE = {}


def pattern(profile, *path, flags=re.I):
    """Compile the regex string stored at path (None when the stack declares no such
    word - silentness by data). Cached by (pattern, flags)."""
    raw = section(profile, *path)
    if not isinstance(raw, str) or not raw.strip():
        return None
    key = (raw, flags)
    if key not in _PATTERN_CACHE:
        try:
            _PATTERN_CACHE[key] = re.compile(raw, flags)
        except re.error:
            _PATTERN_CACHE[key] = None
    return _PATTERN_CACHE[key]


def words(profile, *path):
    """A declared literal list (markers, tokens): [] when absent - never a
    Python-side fallback list."""
    raw = section(profile, *path)
    return [str(x) for x in raw] if isinstance(raw, list) else []


def all_words(key):
    """The UNION of one list-key across every installed profile. For facts that are
    true of the FILESYSTEM whatever the planned stack (a file ending in .env is a
    configuration document on every ecosystem) - the list still has one home per
    stack: the skill. Adding a stack = adding its profile, never editing Python."""
    out = []
    for prof in _profiles().values():
        for v in words(prof, key):
            if v not in out:
                out.append(v)
    return out


# keys EVERY installed profile must declare: their absence is not a lawful silence but
# a profile bug that would make the config laws dormant for that stack (a union-based
# reader like _path_is_config_artifact degrades silently, so the guard is registration-
# TIME, loud, and pinned in the suite - the alternative, a Python-side 'universal
# fallback list', is just the old central default wearing a different hat).
REQUIRED_KEYS = ("languages", "config_file_tails")

# EVERY key the engine reads from a profile, dotted path -> kind (list | regex | str). A
# profile must carry each key or list it in `declared_absent`: silence is then a recorded
# decision, never a forgotten field (the profile twin of the closed-vocabulary rule).
READ_KEYS = {
    "config_file_tails": "list",
    "config_trigger_pattern": "regex",
    "handler.surface_pattern": "regex",
    "handler.marker_hint": "str",
    "packaged_schema.cwd_relative_location_pattern": "regex",
    "packaged_schema.packaged_location_hint": "str",
    "packaged_schema.packaged_location_prefix": "str",
    "packaged_schema.runner_vocabulary_pattern": "regex",
    "packaged_schema.script_name_pattern": "regex",
    "publisher_forms": "list",
    "request_array_types": "list",
    "request_stream_types": "list",
    "reserved_name_segments": "list",
    "self_registration_pattern": "regex",
    "signal_forms": "list",
    "substrate_pattern": "regex",
    "type_name_pattern": "regex",
    "language_aliases": "list",
    "writable_suffixes": "list",
    "writable_hint": "str",
    "migration_dir_segments": "list",
}


def _key_problem(kind, value):
    """Why `value` is not a valid `kind` ('' when valid)."""
    if kind == "list":
        if not (isinstance(value, list) and value
                and all(isinstance(x, str) and x.strip() for x in value)):
            return "must be a non-empty list of non-empty strings"
    elif not (isinstance(value, str) and value.strip()):
        return "must be a non-empty string"
    elif kind == "regex":
        try:
            re.compile(value)
        except re.error as exc:
            return f"does not compile ({exc})"
    return ""


def profiles_problems():
    """Declared-profile validation: required keys, duplicate language claims, and every
    READ_KEYS entry present-and-valid or listed in `declared_absent`. The suite pins
    this empty for the installed tree; a new stack skill that forgets a key fails the
    day it lands, before any live board can pay for a silent rule."""
    problems = []
    seen = {}
    for name, prof in sorted(_profiles().items()):
        for key in REQUIRED_KEYS:
            if not words(prof, key):
                problems.append(f"{name}: profile declares no {key!r}")
        declared_absent = words(prof, "declared_absent")
        for key in declared_absent:
            if key not in READ_KEYS:
                problems.append(f"{name}: declared_absent names unknown key {key!r}")
        for key, kind in READ_KEYS.items():
            value = section(prof, *key.split("."))
            if value in (None, "", []):
                if key not in declared_absent:
                    problems.append(f"{name}: profile declares no {key!r} "
                                    f"(add it or list it in declared_absent)")
                continue
            if key in declared_absent:
                problems.append(f"{name}: {key!r} is declared absent but present")
            why = _key_problem(kind, value)
            if why:
                problems.append(f"{name}: {key!r} {why}")
        for lang in [x.strip().lower() for x in words(prof, "languages")]:
            if lang in seen:
                problems.append(f"{name}: language {lang!r} already claimed by {seen[lang]}")
            seen[lang] = name
    return problems


def resolve(language_text):
    """(profile, canonical language) for a free-text language ('Node.js 22', 'python3',
    'Java/Kotlin'): case, version suffixes and '/' lists are normalized, '.js' -> 'js',
    and the first token matching a profile's `languages` or `language_aliases` wins.
    ({}, '') when nothing matches - the caller decides whether that is a warning."""
    flat = str(language_text or "").lower().replace(".js", "js")
    for token in re.split(r"[\s/,;+()]+", flat):
        base = re.sub(r"[\d.]+$", "", token) or token
        if not base or base.isdigit():
            continue
        for prof in _profiles().values():
            languages = [str(x).strip().lower() for x in words(prof, "languages")]
            aliases = [str(x).strip().lower().replace(".js", "js")
                       for x in words(prof, "language_aliases")]
            if base in languages:
                return prof, base
            if base in aliases or token in aliases:
                return prof, (languages[0] if languages else "")
    return {}, ""


def for_text(language_text):
    """The profile a free-text language resolves to ({} when none)."""
    return resolve(language_text)[0]


def text(profile, *path):
    """A declared human string (error-shape hints); None when absent."""
    raw = section(profile, *path)
    return raw if isinstance(raw, str) and raw.strip() else None


ASSEMBLY_GROUPS = ("entry", "schema", "locations", "request", "slice", "base_config",
                   "config_doc", "package")


def assembly_rows():
    """{framework: flat assembly row} from every profile's `assembly` block.

    A group is a dict of flat row keys or an explicit `null` (the stack has no such rule: its
    name lands in the row's `not_applicable` list, so the gate reports it instead of treating
    absence as a silent empty list). A profile without `assembly` contributes no row; a group
    missing altogether is a profile defect (`assembly_problems`)."""
    rows = {}
    for prof in _profiles().values():
        block = prof.get("assembly") if isinstance(prof, dict) else None
        if not isinstance(block, dict) or not block.get("framework"):
            continue
        row = {"skill": block.get("skill"), "not_applicable": []}
        for group in ASSEMBLY_GROUPS:
            value = block.get(group)
            if value is None:
                row["not_applicable"].append(group)
            elif isinstance(value, dict):
                row.update({k: (tuple(v) if isinstance(v, list) else v) for k, v in value.items()})
        rows[str(block["framework"])] = row
    return rows


def assembly_problems():
    """Profiles whose `assembly` block omits a group instead of declaring it `null`."""
    out = []
    for name, prof in _profiles().items():
        block = prof.get("assembly")
        if isinstance(block, dict):
            out += [f"{name}.assembly.{g}" for g in ASSEMBLY_GROUPS if g not in block]
    return out
