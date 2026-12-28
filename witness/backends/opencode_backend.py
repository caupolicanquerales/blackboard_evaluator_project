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
    # CLI exit 1 ("Unrecognized flag") BEFORE any agent session starts.
    #
    # The board is reached WITHOUT a flag: every brief hands the agent the board's ABSOLUTE path
    # (settings.board_path()/the named dirs), and `--auto` approves reads/writes outside the cwd,
    # so an external SWARM_BOARD_DIR is already reachable. The cwd must stay settings.ROOT: the
    # writer CLI is the repo-relative `watchers/board.py` the prompts invoke by name, so moving it
    # would break every --emit/--lint. (The github backend has the opposite constraint - it scopes
    # its workspace tools to --add-dir roots - so it names the board there instead. copilot_backend.)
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


def invoke_for(args):
    """The one-task session seam: `invoke(task, feedback) -> (ok, reason)`. One unit per session."""
    def invoke_for_task(task, feedback):
        return invoke_agent(task, not args.no_auto, args.timeout, feedback)
    return invoke_for_task


def run_pass(args):
    return tdd_engine.drain_queue(args, invoke_for(args))
