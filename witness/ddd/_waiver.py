"""ddd._waiver: security_directive, _waiver_note, security_waived, validate_security_directives"""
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
    '_norm_text': '_directive',
    '_read_json': '_paths',
    'domain_path': '_paths',
}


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

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
