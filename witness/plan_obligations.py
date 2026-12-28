"""plan_obligations - the ONE predicate behind every plan role's `wake()` and `gate()`.

    obligation(role, key) -> None | Reason(code, text)

`None` means the role owes nothing for KEY right now (done, or its upstream is not ready yet
- silence, never a duty to bill). A `Reason` says exactly what is still owed, and it is the
SAME text a refused session prints. `_lib.Agent.wake()` is `[k for k in keys if
obligation(k)]` and `gate(k)` is `obligation(k)`, so the two can never disagree:

  * the strategy role must not wake on a spec gap its gate never looks at, or a session
    that routes nothing reports DONE and is billed again;
  * a half-emitted planner batch (some contexts' tasks on the board, others not) must not
    count as planned;
  * "tasks queued" is judged per slug, so one domain's tasks never skip another.

Pure board reads: no writes, no session, no scratch files. Spec roles delegate to the
`spec_contracts` registry, so a new spec role joins without an edit here.
"""
import json
from pathlib import Path

import settings
import ddd
import spec_contracts
import task_queue
import workspace


class Reason(str):
    """An obligation verdict. A `str` (it is printed, ledgered and parked verbatim) that also
    carries a machine `code`."""
    def __new__(cls, code, text):
        obj = super().__new__(cls, text)
        obj.code = code
        obj.text = text
        return obj


# ------------------------------------------------------------------ shared board reads

def slugs():
    return sorted(f.stem.removeprefix("domain-boundary-")
                  for f in Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))


def strategy_floor(slug):
    """The observability floor of one domain's strategy, as refusal text ('' when lawful). Both
    legs read the strategy against itself - the five surfaces, and every step log counted or
    declared uncounted - so they are phase-1 facts: a planner session may not add or rename a
    strategy key, and a batch-tier refusal it cannot answer costs a billed round per attempt and
    then parks the domain. Judged here, nobody is billed for it."""
    import tasks
    path = ddd.strategy_path(slug)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return "; ".join(tasks.strategy_floor_problems(doc, slug))


def strategy_ready(slug):
    """EXISTENCE first: validate_strategy vacuously passes a missing file."""
    return (ddd.strategy_path(slug).is_file() and ddd.validate_strategy(slug) is None
            and not strategy_floor(slug))


def _maps_ready():
    return bool(slugs()) and ddd.validate_context_maps() is None


def stage0_ready(slug):
    """May anything build under this domain's project root? Only on a plan whose whole upstream
    (slices -> context maps -> strategy) the gates accept: a queued T0 record or a strategy file
    is a drafting session's bytes, not a verdict."""
    return _maps_ready() and strategy_ready(slug)


def _app_task_ids(slug, include_error=False):
    return {tid for tid, task in task_queue.load_index(include_error=include_error).items()
            if (m := settings.ID_PATTERN.match(tid)) and int(m.group(1)) >= 1
            and str(task.get("project", "")) == slug}


def _kept_draft_ids(slug):
    """Task ids of every KEPT draft of this domain (fresh or unjudged: the bytes a resume would
    emit). Stale, broken, rejected or exhausted drafts are not part of any plan to finish."""
    ids = set()
    for context in [ddd.ROOT_CONTEXT] + ddd.context_draft_order(slug):
        if task_queue.draft_state(slug, context) not in ("fresh", "unjudged"):
            continue
        try:
            loaded = json.loads(task_queue.draft_path(slug, context).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for task in (loaded if isinstance(loaded, list) else [loaded]):
            if isinstance(task, dict) and task.get("id"):
                ids.add(str(task["id"]))
    return ids


def _unemitted(slug):
    """Ids a kept draft promises that the board does not hold (empty = batch complete)."""
    return sorted(_kept_draft_ids(slug) - set(task_queue.load_index(include_error=True)))


def planned(slug):
    """True once THIS domain's batch is on the board: some stage 1..3 record exists and every
    task a kept draft carries was emitted. A half-emitted batch is NOT planned - the planner
    wakes once and finishes the emit from the kept drafts (free: claimed without a session)."""
    return bool(_app_task_ids(slug, include_error=True)) and not _unemitted(slug)


def waived(contract, slug):
    """Waiver is the contract's own property, resolved by the naming law the registry uses for
    every other ddd function (only security can be waived by the description today)."""
    fn = getattr(ddd, f"{contract.name}_waived", None)
    return bool(fn and fn(slug))


# ------------------------------------------------------------------------------ planner


def migration_files(slug):
    """True when the database architect delivered what its OWN records promise.

    The check is stack-neutral: the DB task records carry the paths
    their skill declared, so the gate checks those declared files exist. Location,
    naming and layout belong to the active stack skill; the engine judges only the
    promise-vs-delivery join.
    """
    root = workspace.project_root_for(slug)
    if not root.is_dir():
        return False
    index = task_queue.load_index(include_error=True)
    declared = [index.get(tid) for tid in task_queue.database_task_ids(slug)]
    return any(rec and rec.get("path")
               and workspace.task_path(rec.get("project") or slug, rec["path"]).is_file()
               for rec in declared)


def planner_blockers(slug):
    """WHY this domain is not ready, each gap naming the watcher that closes it - the law
    every refusal here follows (every stop names the WATCHER to run, never a scheduler)."""
    out = []
    path = ddd.strategy_path(slug)
    if not path.is_file():
        out.append("no execution strategy on the board "
                   "(run watchers/agent-strategy-architect.py)")
    elif ddd.validate_strategy(slug) is not None:
        out.append("execution strategy present but UNLAWFUL "
                   "(run watchers/agent-strategy-architect.py)")
    elif strategy_floor(slug):
        # the floor is a strategy fact: naming it here stops the wave BEFORE a draft or a
        # repair round is billed for a refusal no planner session is allowed to answer
        out.append(f"execution strategy observability floor incomplete: "
                   f"{strategy_floor(slug)[:220]} (run watchers/agent-strategy-architect.py)")
    if task_queue.scaffold_task_id(slug) == settings.SCAFFOLD_NONE:
        out.append("stage-0 scaffold task never minted "
                   "(run watchers/agent-strategy-architect.py; it mints T0 and "
                   "watchers/agent-container.py builds the root)")
    try:
        persistence = (json.loads(path.read_text(encoding="utf-8")).get("persistence") or {})
    except (OSError, ValueError, AttributeError):
        persistence = {}
    # the same driver read as the database watcher and the same delivery join as
    # plan_gates._migration_files: storage files live under the project root, so this one
    # call also proves the container agent delivered
    if persistence.get("drivers") or persistence.get("stores"):
        if not task_queue.database_task_ids(slug):
            out.append("no stage-0 storage task queued (run watchers/agent-database-architect.py)")
        elif not migration_files(slug):
            out.append("declared migration scripts not on disk (run watchers/agent-container.py "
                       "then watchers/agent-database-architect.py)")
    for contract in spec_contracts.iter_contracts():
        if contract.trigger and not contract.trigger(slug):
            continue                      # not directed for this domain (e.g. no AI directive)
        if contract.waivable and waived(contract, slug):
            continue                      # the business description's own sentence waived it
        remedy = f"watchers/{contract.watcher}.py"
        reason = contract.validate(slug)
        if reason is not None:
            out.append(f"{contract.name} spec refused: {str(reason)[:200]} (run {remedy})")
        elif contract.open_questions(slug):
            out.append(f"{contract.name} spec leaves {len(contract.open_questions(slug))} "
                       f"open question(s) (run {remedy})")
    return out


def _planner(slug):
    if planner_blockers(slug) or planned(slug):
        return None
    if not ddd.context_draft_order(slug):
        return Reason("no-contexts", f"{slug}: the strategy declares no bounded contexts to plan")
    missing = _unemitted(slug)
    if missing and _app_task_ids(slug, include_error=True):
        return Reason("partial-batch",
                      f"{slug}: the batch is half emitted - {len(missing)} drafted task(s) "
                      f"({', '.join(missing[:6])}) are not on the board; the wave finishes the "
                      "emit from the kept drafts")
    return Reason("unplanned",
                  f"{slug}: the planner wave left no stage 1..3 task on the board - inspect the "
                  f"drafts under {task_queue.planner_draft_dir()} and the claim-gate refusals above")


# ----------------------------------------------------------------------- other roles

def _strategy(_key):
    if not _maps_ready():
        return None                      # upstream not ready: silence, nothing to bill
    reason = ddd.validate_strategy_coverage()
    if reason:
        return Reason("no-strategy", reason)
    index = task_queue.load_index()
    for slug in slugs():
        reason = ddd.validate_strategy(slug)
        if reason:
            return Reason("unlawful-strategy", str(reason))
        floor = strategy_floor(slug)
        if floor:
            return Reason("unlawful-floor", floor)
        if not any(str(t.get("project", "")) == slug
                   and str(t.get("export", "")) == settings.SCAFFOLD_EXPORT
                   for t in index.values()):
            return Reason("no-scaffold",
                          f"no queued scaffold task for {slug} (the strategy must mint it)")
        # A lawful spec asked a question its own inputs never stated. The spec author may not
        # edit the strategy (its grants name only its own artifact), so the gap is phase 1's to
        # route. Part of the GATE as well as the wake: a session that routes nothing is a
        # refusal that parks, not a DONE that the next tick bills again.
        gaps = spec_contracts.unrouted_gaps(slug)
        if gaps:
            name, question = gaps[0]
            return Reason("unrouted-gap",
                          f"{slug}: the {name} spec's open question is not routed in "
                          f"assumptions_resolved ({len(gaps)} gap(s); first: {question[:160]})")
    return None


def _mapping(_key):
    if not slugs():
        return None
    verdict = ddd.validate_context_maps()
    return Reason("maps", str(verdict)) if verdict is not None else None


def _database(slug):
    if not stage0_ready(slug):
        return None
    path = ddd.strategy_path(slug)
    try:
        strategy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    persistence = strategy.get("persistence") or {} if isinstance(strategy, dict) else {}
    if not (persistence.get("drivers") or persistence.get("stores")):
        return None
    has = any(str(t.get("project", "")) == slug and int(t.get("stage") or 0) == 0
              and str(t.get("export", "")) not in (settings.SCAFFOLD_EXPORT,
                                                   settings.BUILD_MANIFEST_EXPORT)
              for t in task_queue.load_index().values())
    return None if has else Reason("no-storage-tasks",
                                   f"stage-0 storage tasks for {slug} still missing")


def _spec(contract, slug):
    if not strategy_ready(slug):
        return None                      # upstream not ready: silence, never a duty to bill
    if contract.trigger and not contract.trigger(slug):
        return None
    if contract.waivable and waived(contract, slug):
        return None                      # waived by the description's own sentence
    # the open-question stop is PART of the law, not only of the wake: a schema-valid spec that
    # still asks questions is unfinished work - if the gate passed it, the run would reset its
    # attempts and the wake would fire again forever, bypassing the park ceiling
    reason = contract.validate(slug)
    if reason is not None:
        return Reason("spec-refused", str(reason))
    if contract.open_questions(slug):
        return Reason("open-questions", "open questions unanswered")
    return None


# ------------------------------------------------------------------------------ surface

def keys(role):
    """The work keys a role fans out over: one for the global roles, a domain slug otherwise."""
    if role == settings.ARCHITECT_STRATEGY_AGENT:
        return ["strategies"]
    if role == settings.MAPPING_AGENT:
        return ["maps"]
    contract = spec_contracts.contract_for_role(role)
    if contract is not None and contract.trigger:
        return [s for s in slugs() if contract.trigger(s)]
    return slugs()


def obligation(role, key):
    """None, or the Reason `key` is still owed to `role`. Unknown roles owe nothing."""
    if role == settings.ARCHITECT_STRATEGY_AGENT:
        return _strategy(key)
    if role == settings.MAPPING_AGENT:
        return _mapping(key)
    if role == settings.DATABASE_AGENT:
        return _database(key)
    if role == settings.ARCHITECT_PLANNER_AGENT:
        return _planner(key)
    contract = spec_contracts.contract_for_role(role)
    return _spec(contract, key) if contract is not None else None


def blocked(role, key):
    """Why a SILENT key is silent because of its upstream, as text (None: nothing blocks it).
    The doctor prints this for roles with an empty wake list, so silence names its cause."""
    if role == settings.ARCHITECT_PLANNER_AGENT:
        found = planner_blockers(key)
        return "; ".join(found) if found else None
    if role == settings.ARCHITECT_STRATEGY_AGENT:
        if not slugs():
            return "no domain slice on the board (run watchers/domain-boundary-discovery-specialist.py)"
        verdict = ddd.validate_context_maps()
        return (f"context maps not lawful yet: {str(verdict)[:200]} "
                "(run watchers/domain-context-mapping-specialist.py)") if verdict else None
    if role in (settings.STAGE_AGENTS[0], settings.DATABASE_AGENT):
        verdict = ddd.validate_context_maps()
        if verdict:
            return (f"context maps not lawful yet: {str(verdict)[:200]} "
                    "(run watchers/domain-context-mapping-specialist.py)")
    if role in (settings.STAGE_AGENTS[0], settings.DATABASE_AGENT, settings.SECURITY_AGENT,
                settings.PERFORMANCE_AGENT, settings.AI_AGENT):
        if not ddd.strategy_path(key).is_file():
            return "no execution strategy (run watchers/agent-strategy-architect.py)"
        verdict = ddd.validate_strategy(key) or strategy_floor(key)
        return (f"execution strategy unlawful: {str(verdict)[:200]} "
                "(run watchers/agent-strategy-architect.py)") if verdict else None
    return None
