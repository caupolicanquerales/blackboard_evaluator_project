"""ddd._paths: domain_path, context_map_path, _security_strings, database_slugs, security_spec_path ..."""
import sys
from importlib import import_module as _im
import json
from pathlib import Path
import re
import subprocess
import sys
import settings
from task_rules import STACK_KEYS, stack_table, stack_terms, strategy_layers
from ._vocab import (
    CONTEXT_MAP_PREFIX,
    DOMAIN_PREFIX,
    SECURITY_SPEC_PREFIX,
    STRATEGY_PREFIX,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
}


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

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
