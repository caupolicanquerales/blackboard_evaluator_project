"""OpenCode backend: runs agents with the ``opencode run`` CLI.

Phase runners render shared prompts, delegate execution to ``agent_runners``,
and apply the DDD gates after a successful agent run.
"""
import launch
import prompts
import settings
import task_queue
import tdd_engine

def build_command(agent, message, auto_approve):
    # v2 CLI (>=2.x): `opencode run` has no --dir flag - the working directory comes from the
    # subprocess cwd, which run_agent() already sets to settings.ROOT. Passing --dir makes the
    # CLI exit 1 ("Unrecognized flag") BEFORE any agent session starts (observed live 2026-11-18).
    command = ["opencode", "run", "--agent", agent]
    model = settings.model_for(agent)
    if model:
        # provider/model or provider/model#variant; empty means "the CLI config decides",
        # so an unset environment reproduces the pre-flag command byte for byte.
        command += ["--model", model]
    if auto_approve:
        command.append("--auto")
    command.append(message)
    return command


def invoke_agent_batch(tasks, auto_approve, timeout, feedback=None):
    message = prompts.build_batch_message(tasks, feedback)
    return launch.launch(tasks[0]["targetAgent"], message, "opencode", timeout,
                         auto_approve=auto_approve, budget=None,
                         cmd_note=f"(batch x{len(tasks)})")


def invoke_agent(task, auto_approve, timeout, feedback=None):
    message = prompts.build_task_message(task, feedback)
    return launch.launch(task["targetAgent"], message, "opencode", timeout,
                         auto_approve=auto_approve, budget=None)


def run_planner(args, slug, context, message):
    """Phase 2 of the split architect: ONE bounded context per session. The message is
    built by the pipeline (it owns the drafting state); this backend only runs the
    session and holds it to its one-file deliverable."""
    return launch.launch(
        settings.ARCHITECT_PLANNER_AGENT, message, "opencode", args.timeout,
        auto_approve=not args.no_auto, budget=None,
        post_check=lambda: task_queue.draft_reason(slug, context),
        span_name="blackboard.planner",
        span_attributes={"slug": slug, "context": str(context)},
        cmd_note=f"(planner {slug}/{context})",
    )


def run_planner_repair(args, slug, message):
    """The bounded remedy after an engine-side refusal (claim or batch emit). The file
    law is the claim step's post-check, so no session post_check here - the engine
    re-validates after the session by itself."""
    return launch.launch(
        settings.ARCHITECT_PLANNER_AGENT, message, "opencode", args.timeout,
        auto_approve=not args.no_auto, budget=None,
        span_name="blackboard.planner_repair",
        span_attributes={"slug": slug}, cmd_note=f"(planner-repair {slug})",
    )


def run_pass(args):
    def invoke_for_task(task, feedback):
        return invoke_agent(task, not args.no_auto, args.timeout, feedback)

    def invoke_batch(tasks):
        return invoke_agent_batch(tasks, not args.no_auto,
                                  settings.batch_timeout(args.timeout, len(tasks)))

    invoke_for_task.batch = invoke_batch
    return tdd_engine.drain_queue(args, invoke_for_task)
