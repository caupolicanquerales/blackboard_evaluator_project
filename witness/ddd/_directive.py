"""ddd._directive: ai_directive, ai_required, validate_ai_directives, _norm_text"""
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
    DOMAIN_GLOB,
    DOMAIN_PREFIX,
)
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
    '_read_json': '_paths',
    'domain_path': '_paths',
}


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

def _norm_text(text):
    """Whitespace/case-normalized form of a passage, for verbatim-quote checks."""
    return " ".join(str(text or "").replace("\u2019", "'").strip().lower().split())

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
