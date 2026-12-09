"""run_phases - the ORDER of phases: entry (CLI subcommands, preflights, seed,
docker, retry), the DDD discovery/mapping + replan, strategy with its gate
ladder, then the spec phases (database, security, performance, AI) and the
planner pass. Each function returns an exit code, or None to continue; the
sequence itself is the module - incidents in ordering land here.

(Extracted from pipeline.py's run() in 2026-11-26; prints and returns are the
same statements the monolith executed, per phase.)"""
import settings
import ddd
import telemetry
import locks
import verification
import workspace

import task_queue
from plan_flow import PLANNER_REPAIR_ROUNDS, _next_free_for, _plan_domain_tasks, _repair_fingerprint
from plan_gates import (_application_tasks_queued, _database_reason, _migration_files,
                        _security_reason, _surface_security_risks, _surface_spec_risks,
                        _strategy_phase_gaps)


def docker_gate(args):
    """Stop before spending agent runs when a scaffold cannot reach Docker.

    (Was a closure inside run(); the second call site lives in drain_flow.)"""
    if args.skip_docker_check or not verification.stage_zero_queued():
        return 0
    ok, reason = verification.docker_access()
    if ok:
        return 0
    print(f"[fatal] docker gate: {reason}")
    return 2


def entry(args, backend):
    telemetry.init_telemetry()
    for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    # Carrier preflight (2026-11-20 live-line stop): a profile whose YAML header does not
    # parse is SILENTLY skipped by the Copilot CLI, and the failure then surfaces mid-run
    # as "No such agent" - only when that carrier is first spawned, after every earlier
    # planning session was already billed. Headers must be parseable BEFORE phase 0.
    header_problems = settings.agent_profiles_problems()
    if header_problems:
        for line in header_problems:
            print(f"[fatal] profile header: {line}")
        return 1

    description = workspace.resolve_seed(args.seed)
    if args.retry is not None:
        restored = task_queue.retry_error_tasks(args.retry)
        print(f"[retry] {len(restored)} quarantined task(s) back in the queue")
    if description is None or not description.is_file():
        print(f"[fatal] no seed description found in {settings.SEED_DIR} (use --seed FILE)")
        return 2
    print(f"[seed ] {description}")
    project_root = workspace.set_project_root(workspace.resolve_output_path(args.output, description))
    print(f"[root] generated project: {project_root}")

    preflight = getattr(backend, "preflight", None)
    if preflight is not None:
        code = preflight(args)
        if code:
            return code


    blocked_by_docker = docker_gate(args)
    if blocked_by_docker:
        return blocked_by_docker
    return None



def specs_and_tasks(args, backend):
    """TRANSITIONAL driver for the planner wave + batch emit only.

    The plan-role phases this function used to drive - discovery, mapping, strategy,
    database, security, performance, AI - are DEAD CODE BY DESIGN (ADR-002): each
    moved to watchers/<role>.py, a self-contained watcher whose wake() reads the same
    gates below. What remains must find the board planned, and says so otherwise:
    an entry point that silently billed sessions for roles the swarm owns would be
    the orchestrator growing its head back. The disclosures it still prints are the
    operator contract the old ladder owned: risks surfaced on every launch, waivers
    stated out loud, refusals naming the watcher that can fix the board."""
    slugs = ddd.database_slugs()
    directive_reason = ddd.validate_security_directives()
    if directive_reason:
        print(f"[fatal] security directive: {directive_reason}")
        return 1
    ai_directive_reason = ddd.validate_ai_directives()
    if ai_directive_reason:
        print(f"[fatal] AI directive: {ai_directive_reason}")
        return 1
    if slugs and not all(_application_tasks_queued(s) for s in slugs):
        coverage = ddd.validate_strategy_coverage()
        if coverage:
            print(f"[fatal] strategy coverage: {coverage}")
            return 1
    for slug in slugs:
        reason = ddd.validate_strategy(slug)
        if reason:
            print(f"[fatal] strategy {slug}: {reason}")
            print(f"[hint ] the plan roles are swarm watchers now: run watchers/agent-strategy-architect.py "
                  f"(and its upstreams) - this entry point only drains")
            return 1
        if not task_queue.database_task_ids(slug) or not _migration_files(slug):
            print(f"[fatal] database {slug}: no stage-0 storage tasks or migration scripts "
                  f"queued - run watchers/agent-database-architect.py (its wake fires on exactly this gap)")
            continue
        print(f"[skip] database {slug}: tasks queued and migration scripts written under "
              f"{workspace.project_root_for(slug)}")
        if not ddd.security_waived(slug):
            reason = _security_reason(slug)
            if reason:
                print(f"[fatal] security {slug}: {reason} - run watchers/agent-security-architect.py")
                return 1
            print(f"[skip] security {slug}: spec valid, duties in force")
            _surface_security_risks(slug)
            continue
        _w, _note = ddd._waiver_note(slug)
        print(f"[sec   ] {slug}: WAIVED by the business description - {_note}")
        if ddd.security_spec_path(slug).is_file():
            print(f"[sec   ] {slug}: a spec is on disk from an earlier run - it now "
                  "contradicts the directive; the emit gate still demands its duties "
                  "be claimed (the conservative reading)")
    for slug in slugs:
        if ddd.validate_performance_spec(slug) is not None:
            print(f"[fatal] performance {slug}: no lawful spec - run watchers/agent-performance-architect.py")
            return 1
        _surface_spec_risks(slug, "performance", ddd.performance_risks(slug))
        if ddd.performance_open_questions(slug):
            print(f"[fatal] performance {slug}: the spec leaves "
                  f"{len(ddd.performance_open_questions(slug))} open question(s) - an "
                  "undecided load model is a surface the plan sized by default")
            return 1
        directive = ddd.ai_directive(slug)
        if directive and directive.get("required") is True:
            verified, note = ddd.ai_required(slug)
            if not verified:
                print(f"[fatal] ai {slug}: {note}")
                return 1
            if ddd.validate_ai_spec(slug) is not None:
                print(f"[fatal] ai {slug}: directed by the description but no lawful spec - "
                      f"run watchers/agent-ai-architect.py")
                return 1
            _surface_spec_risks(slug, "AI", ddd.ai_risks(slug))
            if ddd.ai_open_questions(slug):
                print(f"[fatal] ai {slug}: the spec leaves open question(s) - the directed "
                      "capability is undecided, and inventing one is refused")
                return 1
    planned_slugs = [s for s in slugs if _application_tasks_queued(s)]
    pending = [s for s in slugs if s not in planned_slugs]
    for slug in planned_slugs:
        gaps = task_queue.planning_claim_gaps(slug)
        if gaps:
            print(f"[fatal] planning duties {slug}: {len(gaps)} security/performance/AI "
                  "claim gap(s) on a board whose application tasks predate the specs - a "
                  "spec no unit claims is advisory, and a green drain would read as "
                  "sized/planned")
            for line in gaps[:5]:
                print(f"[fatal]   {line[:300]}")
            print(f"[hint ] re-plan with watchers/agent-planner-architect.py so the units "
                  "are re-issued against the specs")
            return 1
    no_domains = not slugs               # nothing per-slug to judge: the legacy global answer
    queued_any = bool(planned_slugs) or (no_domains and _application_tasks_queued())
    if queued_any:
        print("[skip] application tasks already queued")
    if pending or (no_domains and not queued_any):
        print("[plan] application tasks not queued: driving the planner wave "
              "(watchers/agent-planner-architect.py runs this same wave off the board)")
        for slug in pending:
            with locks.claimed([("agent-planner-architect", slug)], 3600) as busy:
                if busy:
                    print(f"[busy ] {busy}: a watcher holds this planner claim - nothing billed; "
                          "retry when it finishes")
                    return 1
                ok, reason = _plan_domain_tasks(args, backend, slug)
            if not ok:
                print(f"[fatal] architect tasks: {reason}")
                return 1
    print("[plan] the board is planned; processing queue")
    return None
