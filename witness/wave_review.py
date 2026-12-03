"""wave_review - ONE bounded outcome gate at the end of a converged wave.

The boundary law this file exists to enforce: the engine is STRICT on process and
PERMISSIVE on structure. Task/record validation (tasks.py, ddd.py) now only demands
SELF-CONSISTENCY - a layer must be a name the plan declares, not a name a Python tuple
invents. What remains un-declarable is OUTCOME: did the board deliver what the plan
promised? That is what this gate checks, once per converged wave:

  1. the strategy still validates against itself (ddd.validate_strategy),
  2. every spec duty is discharged by a claimed, live-board unit
     (task_queue.planning_claim_gaps over queue+complete - the same reading the emit
     gate applies, re-run as an OUTCOME claim, never a re-parse of the drafts),
  3. the seed's `## Acceptance` lines, when the seed carries them: each backticked
     name must appear in the plan's own declarations or delivered unit texts. No
     acceptance section = the seed opted out; the gate is vacuously green.
     Architecture style is NEVER a finding - only unmet promises.

ROUTING is the anti-treadmill half, and it is deliberately finite. Every finding
this gate can produce already names its own lawful remedy in its own text (claim gaps
and strategy drift end with the `--replan` doctrine - Z15/PG12 made replan the ONE
operator remedy; a missing acceptance name is closed by re-planning against the seed).
So a routed finding does exactly two things, once each:
  * FIRST sighting: trigger the remedy the finding names - `task_queue.replan_domain`
    moves the plan artifacts to archive, and the watchers' own wake predicates fire:
    the correction rides the board, not a bespoke queue record that would have to
    fake its way through the emit law.
  * SECOND sighting (after the replanned wave delivered): QUARANTINE - one review
    record in error/ with the finding and the counts, and silence forever after.
No permanent inspector, no loop: either the swarm closed the gap or a human reads one
file.

This module reads files and calls law functions. It spawns no session; the sessions
it provokes are the normal watcher re-plans, once per distinct finding signature.
"""
import hashlib
import json
import re
import time
from pathlib import Path

import settings
import task_queue
import ddd


def _norm(text):
    return " ".join(str(text).lower().split())


def signature(text):
    return "review-" + hashlib.sha256(_norm(text).encode("utf-8")).hexdigest()[:12]


def _state_path(slug):
    folder = settings.BLACKBOARD / "review"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{slug}.json"


def _load_state(slug):
    try:
        state = json.loads(_state_path(slug).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(slug, state):
    path = _state_path(slug)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    tmp.replace(path)


def _seed_path(slug):
    """The description file the plan cites as its source (same witness law the
    directive checks use), or None."""
    strategy = ddd.strategy_for(slug) or {}
    source = str((strategy.get("metadata") or {}).get("source_description", "")).strip()
    if not source:
        return None
    path = Path(source)
    if not path.is_absolute():
        path = settings.ROOT / source
    return path if path.is_file() else None


def acceptance_lines(slug):
    """The seed's `## Acceptance` bullet lines, or [] when the seed has no section
    (opt-out is lawful: the gate vacates). Project-scoped by construction - each run
    carries its own criteria; nothing global is invented here."""
    path = _seed_path(slug)
    if path is None:
        return []
    lines, inside = [], False
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().lower().startswith("## acceptance"):
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if inside and re.match(r"^\s*[-*] ", line):
            item = re.sub(r"^\s*[-*] ", "", line).strip()
            if item:
                lines.append(item)
    return lines


def _board_haystack(slug):
    """Everything the board actually promises or delivered for one domain, as one
    lowercase blob: the strategy, and every live/complete/error record's full text."""
    parts = [json.dumps(ddd.strategy_for(slug) or {})]
    for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR):
        for file in sorted(Path(folder).glob(f"*-{slug}.json")) if folder.is_dir() else []:
            parts.append(file.read_text(encoding="utf-8", errors="replace"))
    return _norm(" ".join(parts))


def review_domain(slug):
    """The outcome findings for one converged domain, as human-runnable lines.
    [] means: the board delivered everything the plan and the seed promised."""
    problems = []
    strategy = ddd.strategy_for(slug)
    if strategy is None:
        return [f"{slug}: wave review found no readable execution strategy to grade against"]
    reason = ddd.validate_strategy(slug)
    if reason:
        problems.append(f"{slug}: strategy drifted unlawful after planning: {reason}")
    try:
        gaps = task_queue.planning_claim_gaps(slug)
    except Exception as exc:  # noqa: BLE001 - a law crash is itself a finding
        gaps = [f"{slug}: claim law failed to run: {type(exc).__name__}: {exc}"]
    problems.extend(gaps)
    haystack = _board_haystack(slug)
    for line in acceptance_lines(slug):
        names = re.findall(r"`([^`]+)`", line) or [line]
        for name in names:
            if _norm(name) and _norm(name) not in haystack:
                problems.append(
                    f"{slug}: acceptance line {line[:120]!r} names {name!r} - nothing on "
                    "the plan or the delivered board carries it (outcome, not style)")
    return problems


def route_findings(slug, problems=None):
    """Replan once per unseen finding signature; quarantine a signature that
    survives its own replan. Returns (replanned, quarantined) - a domain can appear
    in neither list (green), in replanned (first finding, correction in flight via
    the watchers) or in quarantined (bounded, human). Never both for one signature."""
    problems = review_domain(slug) if problems is None else problems
    state = _load_state(slug)
    replanned, quarantined = [], []
    did_replan = False
    for text in problems:
        sig = signature(text)
        prior = state.get(sig)
        count = int(prior.get("count", 0)) if isinstance(prior, dict) else 0
        entry = {"count": count + 1, "at": time.time(), "finding": str(text)[:600]}
        if count == 0:
            # the remedy the finding's own law text prescribes - run it once. Repeated
            # findings in one sweep share a single replan (the archive is idempotent).
            if not did_replan:
                moved = task_queue.replan_domain(slug)
                entry["replan"] = {"strategy": bool(moved.get("strategy")),
                                   "spec": bool(moved.get("spec")),
                                   "tasks": len(moved.get("tasks") or [])}
                did_replan = True
            replanned.append(sig)
        elif count == 1:
            _quarantine_record(slug, sig, text,
                               "re-offered after a full replan - the plan cannot close "
                               "this outcome gap alone; operator review")
            quarantined.append(sig)
        # count >= 2: silence. Quarantined once, never re-routed, never re-replanned.
        state[sig] = entry
    _save_state(slug, state)
    return replanned, quarantined


def _quarantine_record(slug, sig, finding, why):
    err_dir = settings.ERROR_DIR
    err_dir.mkdir(parents=True, exist_ok=True)
    (err_dir / f"{sig}-{slug}.json").write_text(json.dumps({
        "id": sig, "project": slug, "kind": "review",
        "finding": str(finding)[:800], "why": str(why)[:400],
        "at": time.time()}, indent=1) + "\n", encoding="utf-8")


def sweep(slug=None):
    """The drain's convergence hook: review every planned domain, route each unseen
    finding's remedy ONCE, quarantine its repeat. Cheap (file reads + law calls, zero
    sessions of its own). Returns a report dict ({} when every board delivered)."""
    slugs = [slug] if slug else ddd.database_slugs()
    report = {}
    for one in slugs:
        if not ddd.strategy_for(one):
            continue
        replanned, quarantined = route_findings(one)
        if replanned or quarantined:
            report[one] = {"replanned": replanned, "quarantined": quarantined}
    return report
