"""plan_laws._closure_laws: _perf_budget_closure_errors, _slice_isolation_problems, _slice_coverage_errors"""
import sys
from importlib import import_module as _im
import json
import re
from pathlib import Path
import settings
import ddd
import tasks
import telemetry
import test_gate
from plan_board import BUILD_MANIFEST_EXPORT, SCAFFOLD_EXPORT, load_index
from plan_wiring import OBSERVABILITY_SURFACES, _claim_norm, _closest_spelling, _config_canon, _config_entry_shape, _route_key, _route_prose, _signature_param_text, _unit_family, _z_has_table, _z_tables, enforcers_text
PKG = sys.modules[__package__]  # patched names resolve through the package attribute (gauntlet patch identity)
_SIB = {
}


def _perf_budget_closure_errors(slug, staged, index=None):
    """(z7 2026-11-25 cold6 audit) The performance spec tables each budget with a
    machine-readable `measurement` - kind and assertion text. Enforcement was wired
    (every PB id sits in some stage-2 intent) but NOTHING demanded the bound reach a
    FROZEN TEST: cold6 shipped PB-05 and PB-06 with zero stage-1 citations - a limit
    that exists in code and in the spec, proved nowhere, is a limit that regresses
    silently. The law mirrors the security test_duty rule: a promised measurement
    must be asserted, and the pair-test is the only place a bound survives refactors.
    LINT tier (one context): fires only when THIS context enforces the budget; EMIT
    tier (whole board): every declared budget must be cited by some stage-1 record."""
    path = settings.COMPLETE_DIR / f"performance-spec-{slug}.json"
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = [b for b in (spec.get("budgets") or []) if isinstance(b, dict)
            and str(b.get("id", "")).startswith("PB-")]
    if not rows:
        return []
    records = list(staged) + list((index or {}).values())
    t1_blobs = [json.dumps(r) for r in records
                if isinstance(r, dict) and int(r.get("stage") or 0) == 1]
    own_t1 = [json.dumps(r) for r in staged
              if isinstance(r, dict) and int(r.get("stage") or 0) == 1]
    errors = []
    for b in rows:
        pid = str(b.get("id"))
        enforcers = sorted(str(r.get("id")) for r in records
                           if isinstance(r, dict) and int(r.get("stage") or 0) == 2
                           and pid in json.dumps(r))
        if not enforcers:
            # The law's own premise is "enforcement was wired" - with no stage-2 unit naming
            # this budget there is no pair-test to demand. The LINT tier above already skips
            # this case; the EMIT tier did not, so a stage-0-only batch was refused for a
            # test only the planner can schedule: the strategy architect could never mint T0,
            # the planner could never run, and the board deadlocked at stage 0 (2026-12-03
            # live run: strategy and database both parked on 'ERR [PB-01] … NO stage-1 test').
            # Nothing is lost at the terminal state - the duty-claim law still refuses a
            # budget no stage-2 unit ever claims, and this rule fires the moment one does.
            continue
        if index is None:
            if pid not in enforcers_text(staged) or not enforcers:
                continue  # this context enforces nothing of it: the batch decides
            pool = own_t1
        else:
            pool = t1_blobs
        if any(pid in blob for blob in pool):
            continue
        meas = b.get("measurement") or {}
        label = enforcers[0] if enforcers else pid
        errors.append(
            f"ERR [{label}]: performance budget {pid} ({b.get('target')}) is enforced "
            "but asserted by NO stage-1 test - the spec tables its measurement "
            f"(kind {meas.get('kind')!r}: {str(meas.get('assertion') or '')[:90]}). "
            f"Table the bound into the enforcing unit's twin test - one intent "
            f"sentence naming {pid} and its limit; a limit proved nowhere is a limit "
            "that regresses silently (rule (z7))")
    return errors

def _slice_isolation_problems(staged):
    """(P2 root fix, 2026-11-25 audit) the (p) slice shares ONE embedded substitute
    across every case of its class - R5 froze test-runner order into a contract by
    asserting a bare global count. The law (STATE IS A CONTRACT TOO) lived only in
    SKILL.md, the carrier sessions open ONLY on an unsummarized pointer - and the
    v7 batch shipped four slices, none naming its isolation choice, one asserting
    global counters. The law moves to the map; its machine leg lives here, where
    one file can decide it: a stage-1 whose intent spells a slice marker must also
    name the choice - a UNIQUE identity per case, a RELATIVE delta against its own
    baseline, or a CLEANUP between cases."""
    errors = []
    marker = re.compile(r"end[- ]to[- ]end|integration slice|request[- ]path", re.I)
    choice = re.compile(r"unique|baseline|delta|cleanup|isolat|its own (?:device|id|key)", re.I)
    for record in staged:
        if not isinstance(record, dict) or int(record.get("stage") or 0) != 1:
            continue
        intent = str(record.get("intent") or "")
        if marker.search(intent) and not choice.search(intent):
            errors.append(
                f"ERR [{record.get('id')}]: the request-path slice drives a shared "
                "substitute but names no isolation choice - STATE IS A CONTRACT TOO: "
                "each case seeds a UNIQUE identity, asserts a RELATIVE delta against "
                "its own baseline, or the support unit provides a CLEANUP between "
                "cases; say which (a bare global count freezes test order into the "
                "contract - rule (p), R5)")
    return errors

def _slice_coverage_errors(slug, stem, staged):
    """PER-CONTEXT COVERAGE AT LINT (2026-11-25): the laws ONE file can be judged by,
    against its own strategy and digest slice - duty claims (`spec_ref` AND
    `capability` VERBATIM in some stage-2 intent), this context's floor step logs, and
    this context's tabled rule literals - run BEFORE LINT-CLEAN prints. A clean lint
    now means the context is COMPLETE, not merely well-formed; only the genuinely
    cross-context laws (the literal join across files, provider closure over the whole
    board, the security reach into a sibling's surface) stay batch laws. Silent when
    the slice files are absent: a draft with no planning session behind it is not
    judged against a slice that was never written."""
    errors = []
    slice_file = ddd.phase2_slice_path(slug, stem)   # the factory, not a re-derivation
    strat_file = ddd.strategy_slice_path(slug, stem)
    try:
        digest = json.loads(slice_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return errors
    stage2 = [t for t in staged if isinstance(t, dict)
              and int(t.get("stage") or 0) == settings.TDD_STAGE]
    intents = [str(t.get("intent") or "") for t in stage2]
    for duty in digest.get("duties") or []:
        if not isinstance(duty, dict):
            continue
        ref = str(duty.get("spec_ref") or "").strip()
        cap = str(duty.get("capability") or "").strip()
        if not ref or not cap:
            continue
        if not any(ref in text and cap in text for text in intents):
            errors.append(
                f"ERR [{ref}]: duty '{cap}' is not claimed inside any stage-2 unit of "
                "this file - spell `spec_ref` AND `capability` VERBATIM beside the "
                "mechanism copied from the duty's table_row (rule (y)); the batch would "
                "refuse the same absence, and a billed repair is not the place to "
                "discover it")
    ctx = str(digest.get("context") or "")
    try:
        strat = json.loads(strat_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        strat = {}
    floor = (strat.get("observability") or {}).get("step_logs")
    owned = set()
    for t in stage2:
        for entry in ((t.get("observability") or {}).get("step_logs") or []):
            owned.add(_claim_norm(entry))
    if isinstance(floor, dict) and ctx in floor:
        for entry in floor.get(ctx) or []:
            if _claim_norm(entry) not in owned:
                errors.append(
                    f"ERR [{ctx}]: floor step '{entry}' is claimed by no stage-2 unit "
                    "of this file - reference it in `claims_steps` VERBATIM (rule (j)); "
                    "the engine hydrates the string, you only name it")
    # (2026-11-25 speed pass) the rule-LITERAL numeric check was DELETED: an exact
    # substring demand ("30-240" must appear verbatim) refused honest spellings ("min 30
    # BPM, max 240") and every false refusal cost an edit round - the same year the plan
    # was slow that the budget was spent on. Rule values stay enforced where the law is
    # robust: the emit-side claim and RULE VALUES prose laws, and the `value` field the
    # config coverage copies. The two checks that survived name VERBATIM tokens
    # (spec_ref+capability pair, floor step strings) - a draft either carries the exact
    # token or it does not, so they cannot false-refuse.
    return errors

# _SIB is wired by the package __init__ AFTER every submodule exists: module
# __getattr__ (PEP 562) does NOT intercept LOAD_GLOBAL inside a function, so the
# names are bound into this module's globals at import completion - the exact
# late-resolution semantics the flat file's single namespace had, without the
# eager import cycle the two modules genuinely form.
