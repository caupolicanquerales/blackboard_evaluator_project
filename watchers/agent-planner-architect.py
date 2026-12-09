#!/usr/bin/env python3
"""agent-planner-architect - obligation: every domain whose PLAN IS READY has its
application tasks on the board.

Ready means exactly what the pipeline's own stops mean, read from the same code: a lawful
strategy, the scaffold minted (T0 is not the placeholder id), the stage-0 storage delivered
when the strategy declares persistence drivers, and every REGISTERED spec contract passing
with no open questions - or lawfully waived / not triggered for this domain. A new spec role
joins through `spec_contracts` and this file never changes: that is the whole point of the
registry (no gate may need an engine edit for a new seed or architecture).

This is the one role whose work is a WAVE rather than a turn: phase 2 runs ONE session per
bounded context, then the engine claims each draft, runs the bounded repair rounds, and emits
the batch once. That sequence is law and it lives in `plan_flow._plan_domain_tasks` - the same
function `run_phases` calls. So this watcher does NOT restate it: it adds the stigmergy every
other watcher has (wake, claim, fact-hashed park, loud refusal, per-role attempt ceiling) and
delegates the wave. Copying the draft/claim/emit order here would create a second
representation of one rule, which is precisely what this suite was redesigned to remove.

A domain whose tasks are ALREADY queued is not re-planned, even when `planning_claim_gaps`
says those tasks predate the specs: that is an operator decision (`--replan <slug>` archives
the plan), and a watcher that archived human work on a timer would be the loudest silent data
loss in the system.
"""
import importlib
import json
import sys
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import ddd  # noqa: E402  (the law tree is on sys.path from _lib's import)
import settings  # noqa: E402
import spec_contracts  # noqa: E402
import task_queue  # noqa: E402


# ---------- the run header: DATA ONLY ----------
# The wave's per-context messages are built by `prompts.build_planner_prompt` inside the
# flow (it owns the drafting state: slices, symbol tables, id arithmetic). This header is
# what the ledger/status surface shows and what a repair pass would need: facts, never a
# sentence about law.
def build_brief(slug):
    r = settings.COMPLETE_DIR.relative_to(settings.ROOT)
    d = settings.DOMAIN_DIR.relative_to(settings.ROOT)
    m = settings.CONTEXT_MAP_DIR.relative_to(settings.ROOT)
    specs = ", ".join(f"{c.name}:{'waived' if _waived(c, slug) else str(c.path(slug).name)}"
                      for c in spec_contracts.iter_contracts()
                      if not (c.trigger and not c.trigger(slug)))
    return ("DOMAIN: {s}\n"
            "STRATEGY: {r}/execution-strategy-{s}.json\n"
            "SLICE: {d}/domain-boundary-{s}.json\n"
            "MAP: {m}/context-map-{s}.json\n"
            "SPECS: {sp}\n"
            "SCAFFOLD TASK: {sc}\n"
            "DRAFT CHANNEL: {dd}\n"
            "CONTEXTS: {cx}\n").format(
        s=slug, r=r, d=d, m=m, sp=specs, sc=task_queue.scaffold_task_id(slug),
        dd=str(ddd.tmp_base() / "tasks"),
        cx=", ".join([ddd.ROOT_CONTEXT] + ddd.context_draft_order(slug)))


def _waived(contract, slug):
    """Waiver is the contract's own property, resolved by the naming law the registry uses
    for every other ddd function (only security can be waived by the description today)."""
    fn = getattr(ddd, f"{contract.name}_waived", None)
    return bool(fn and fn(slug))


class Planner(_lib.Agent):
    role = 'agent-planner-architect'
    target_agent = settings.ARCHITECT_PLANNER_AGENT
    session_timeout = 900        # ONE context session (what the flow passes to the backend)
    timeout = 3600               # ONE wake = the whole wave; also the claim's lock TTL
    max_calls = settings.call_budget(settings.ARCHITECT_PLANNER_AGENT)  # was a stale 12 vs registry 22:
                               # the watcher path would arm 24 against a session the registry
                               # measured at 22 - the exact 2026-12-03 one-past-cap shape
    max_attempts = 2             # a wave is many sessions; a third try is an operator call

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)

    def _slugs(self):
        return sorted(f.stem.removeprefix("domain-boundary-")
                      for f in Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))


    def _planned(self, slug):
        """True once the domain has any stage 1..3 record on the board.

        `plan_gates._application_tasks_queued` is the global restart guard; a swarm wakes per
        domain, so the same id rule is applied to this project only."""
        return any((match := settings.ID_PATTERN.match(tid)) and int(match.group(1)) >= 1
                   and str(task.get("project", "")) == slug
                   for tid, task in task_queue.load_index().items())

    def blockers(self, slug):
        """WHY this domain is not ready, each gap naming the watcher that closes it - the
        same law every refusal in this project follows (`every stop names the WATCHER to run,
        never a scheduler`). A single process must answer the operator who launched it alone,
        or its silence is indistinguishable from a process that secretly needs the others."""
        out = []
        path = ddd.strategy_path(slug)
        if not path.is_file():
            out.append("no execution strategy on the board "
                       "(run watchers/agent-strategy-architect.py)")
        elif ddd.validate_strategy(slug) is not None:
            out.append("execution strategy present but UNLAWFUL "
                       "(run watchers/agent-strategy-architect.py)")
        if task_queue.scaffold_task_id(slug) == settings.SCAFFOLD_NONE:
            out.append("stage-0 scaffold task never minted "
                       "(run watchers/agent-strategy-architect.py; it mints T0 and "
                       "watchers/agent-container.py builds the root)")
        try:
            persistence = (json.loads(path.read_text(encoding="utf-8"))
                           .get("persistence") or {})
        except (OSError, json.JSONDecodeError):
            persistence = {}
        # the same driver read as watchers/agent-database-architect.py and the same delivery
        # join as plan_gates._migration_files: storage files live under the project root, so
        # this one call also proves the container agent delivered
        if persistence.get("drivers") or persistence.get("stores"):
            from plan_gates import _migration_files
            if not task_queue.database_task_ids(slug):
                out.append("no stage-0 storage task queued (run watchers/agent-database-architect.py)")
            elif not _migration_files(slug):
                out.append("declared migration scripts not on disk (run "
                           "watchers/agent-container.py then watchers/agent-database-architect.py)")
        for contract in spec_contracts.iter_contracts():
            if contract.trigger and not contract.trigger(slug):
                continue                      # not directed for this domain (e.g. no AI directive)
            if contract.waivable and _waived(contract, slug):
                continue                      # the business description's own sentence waived it
            remedy = f"watchers/{contract.watcher}.py"
            reason = contract.validate(slug)
            if reason is not None:
                # the gate already knows WHY; a blocker line that says only "unlawful" makes
                # the operator re-derive what the refusal printed
                out.append(f"{contract.name} spec refused: {str(reason)[:200]} (run {remedy})")
            elif contract.open_questions(slug):
                out.append(f"{contract.name} spec leaves "
                           f"{len(contract.open_questions(slug))} open question(s) "
                           f"(run {remedy})")
        return out

    def route(self, reason):
        """The producer of any board artifact a refusal names.

        The draft-channel paths a planner refusal usually quotes (/tmp/tasks/...) have no
        profile owner, so this returns '' for them and the wake-time blocker lines above stay
        the authority; it exists for the cases where a refusal does name an upstream artifact,
        which is exactly when a symptom-only note sent an operator to the wrong watcher
        (2026-12-03: four planner refusals, zero routed, cause was one strategy key)."""
        return spec_contracts.waiting_on(reason)

    def wake(self):
        slugs = self._slugs()
        ready = [s for s in slugs if not self.blockers(s) and not self._planned(s)]
        if not ready:
            why = ("; ".join(f"{s}: " + ", ".join(self.blockers(s) or ["already planned"])
                             for s in slugs) or "no domain slice on the board")
            # printed once per CHANGED state: --watch polls, and a wall of identical
            # "waiting" lines is noise that hides the moment the board actually moves
            if why != getattr(self, "_last_wait", None):
                self._last_wait = why
                print(f"[{self.role}] waiting (nothing billed) - {why[:300]}")
        return ready

    def facts(self, key):
        # every input the wave joins, plus the queue state this obligation changes: a park
        # from a claim-gate refusal heals when a spec or the strategy moves, or when a human
        # plans the domain by hand (the queue digest moves with it)
        cur = _lib.facts_of((ddd.strategy_path(key), ddd.domain_path(key),
                             ddd.context_map_path(key)))
        for contract in spec_contracts.iter_contracts():
            cur[f"spec:{contract.name}"] = _lib.sha256(contract.path(key)) \
                if contract.path(key).is_file() else "absent"
        cur[f"queue:{key}"] = _lib.sha256_text(json.dumps(
            sorted(tid for tid in task_queue.load_index()
                   if (match := settings.ID_PATTERN.match(tid)) and int(match.group(1)) >= 1),
            sort_keys=True))
        return cur

    def brief(self, key):
        return build_brief(key)

    def gate(self, key):
        if self._planned(key):
            return None
        return (f"{key}: the planner wave left no stage 1..3 task on the board - inspect the "
                f"drafts under {ddd.tmp_base() / 'tasks'} and the claim-gate refusals above")

    def _session(self, message, key=None):
        """The wave, delegated - with the two guarantees the base class makes for every role.

        `_lib.Agent._session` bills ONE session for one message; this role bills one per
        bounded context plus the engine's own claim gate, and those messages belong to the
        flow that owns the drafting state. What must not be lost in the delegation is the
        profile preflight (the resolved backend's file, checked BEFORE any billing, refusing
        with the exact path it tried) and the launch line on the ledger."""
        _lib._law_paths()
        label, path = self.profile_source()
        if label is None:
            return (False, path)          # path slot carries the refusal reason
        backend_name = self.resolved_backend()
        _lib.ledger("launch", role=self.role, key=key, backend=backend_name,
                    agent=self.target_agent,
                    profile=str(Path(path).relative_to(_lib.ROOT)))
        print(f"[{self.role}] {key}: planning wave on backend {backend_name} "
              f"({Path(path).relative_to(_lib.ROOT)})")
        impl = importlib.import_module("opencode_backend" if backend_name == "opencode"
                                       else "copilot_backend")
        from plan_flow import _plan_domain_tasks
        ok, reason = _plan_domain_tasks(self._cli_args(backend_name), impl, key)
        return (bool(ok), str(reason or ""))

    def _cli_args(self, backend_name):
        """Only the fields the planning path reads - and they come from THIS watcher's
        declaration, so --backend/--timeout on the script are the operator's knobs.

        `copilot_bin`/`allow_tool` exist because copilot_backend.build_copilot_command reads
        them; the opencode tree needs neither (its command is argv-only)."""
        args = Namespace(timeout=self.session_timeout, no_auto=not self.auto_approve,
                         seed=None, output=None, replan=False, parallel=settings.PLAN_PARALLEL)
        if backend_name == "github":
            import copilot_backend
            args.copilot_bin = copilot_backend.DEFAULT_COPILOT_BIN
            args.allow_tool = copilot_backend.DEFAULT_ALLOW_TOOL
        return args


    def main(self, argv=None):
        """The planner adds the two OPERATOR rungs above the base loop, then defers.

        --replan (archive the whole plan: strategy, specs, tasks, drafts) is the verb the
        repair refusals already name; --retask (archive ONLY the emitted stage 1-3
        records, keep strategy/specs/drafts) is the narrow rung for the state the wide one
        over-bills: the plan's artifacts are lawful but the EMITTED TASKS are defective
        under a gate fixed after they landed - the wave then resumes the drafts through
        the current claim law instead of re-billing upstream. Both move board bytes to the
        archive (never delete, never hand-write); the watchers do the rest."""
        from argparse import ArgumentParser
        pre = ArgumentParser(add_help=False)
        pre.add_argument("--replan", metavar="SLUG", default=None,
                         help="operator: archive the domain's whole plan so its phases re-run")
        pre.add_argument("--retask", metavar="SLUG", default=None,
                         help="operator: archive the domain's emitted stage 1-3 records only; "
                              "strategy, specs and drafts stay for re-adjudication")
        ns, rest = pre.parse_known_args(list(argv) if argv is not None else None)
        if ns.replan and ns.retask:
            print("[operator] --replan and --retask are exclusive")
            return 2
        slug = ns.replan or ns.retask
        if slug:
            moved = (task_queue.replan_domain(slug) if ns.replan
                     else task_queue.retask_domain(slug))
            _lib.ledger("replanned" if ns.replan else "retasked", role=self.role, key=slug,
                        note=f"strategy={moved['strategy']} security={moved['spec']} "
                             f"performance={moved['performance']} ai={moved['ai']} "
                             f"tasks={len(moved['tasks'])}")
            print(f"[operator] {slug}: archived strategy={moved['strategy']} "
                  f"specs={moved['spec']}/{moved['performance']}/{moved['ai']} "
                  f"tasks={len(moved['tasks'])} - "
                  + ("drafts kept: the wave re-adjudicates them under the current law"
                     if ns.retask else "drafts cleared with the plan"))
            return 0
        return super().main(rest)


if __name__ == "__main__":
    sys.exit(Planner().main())
