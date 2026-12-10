"""ddd._board: validate_domain_files, validate_context_maps, validate_report, validate_strategy_coverage"""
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
    'context_map_path': '_paths',
    'strategy_path': '_paths',
    'validate_security_directives': '_waiver',
}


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

def _wrong_seed(path, payload):
    """A slice that cites a description other than the run's recorded seed is a wrong-seed
    board: lawful in every other gate, wrong for the run."""
    import workspace
    seed = workspace.run_seed()
    cited = str(((payload.get("metadata") or {}) if isinstance(payload.get("metadata"), dict)
                 else {}).get("source_description", "")).strip()
    if seed is None or not cited.endswith(".md"):
        return None
    cited_path = Path(cited)
    cited_path = cited_path if cited_path.is_absolute() else settings.ROOT / cited_path
    if cited_path.resolve() == seed.resolve() or cited_path.name == seed.name:
        return None
    return (f"{path.name} cites {cited} but this run's seed is {seed}: re-run discovery "
            "with the right --seed (or SWARM_SEED), or archive the board")


def validate_domain_files():
    """Gate for the per-domain discovery files in blackboard/domain/.

    Returns None when at least one file exists and every file parses as a JSON object.
    Otherwise returns the reason string.
    """
    if not settings.DOMAIN_DIR.is_dir():
        return f"discovery did not create {settings.display_path(settings.DOMAIN_DIR)}/"
    files = sorted(settings.DOMAIN_DIR.glob(DOMAIN_GLOB))
    if not files:
        return f"no domain-boundary-*.json files in {settings.display_path(settings.DOMAIN_DIR)}/"
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return f"{path.name} is not valid JSON: {exc}"
        if not isinstance(payload, dict):
            return f"{path.name} must be a JSON object"
        reason = _wrong_seed(path, payload)
        if reason:
            return reason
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
            shown = str(settings.display_path(map_file))
            return reason if shown in reason or str(map_file) in reason else f"{shown}: {reason}"
    return None

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
