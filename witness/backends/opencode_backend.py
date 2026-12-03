"""OpenCode backend: runs agents with the ``opencode run`` CLI.

Phase runners render shared prompts, delegate execution to ``agent_runners``,
and apply the DDD gates after a successful agent run.
"""
import json

import agent_runners
import ddd
import prompts
import settings
import task_queue
import tdd_engine
import telemetry
import workspace

RUNNER_SCRIPT = "witness/drain_opencode.py"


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


def _run_phase(span_name, agent, message, timeout, auto_approve, post_check=None,
               attributes=None, cmd_note=""):
    span_attributes = dict(attributes or {})
    with telemetry.span(span_name, span_attributes) as current:
        print(f"[cmd ] opencode run --agent {agent}"
              + (f" --model {settings.model_for(agent)}" if settings.model_for(agent) else "")
              + f" {cmd_note}".rstrip(" "))
        ok, reason = agent_runners.run_agent(build_command(agent, message, auto_approve),
                                             timeout, settings.ROOT)
        if ok and post_check is not None:
            reason = post_check()
            ok = reason is None
        if not ok:
            telemetry.mark_error(current, reason)
            return False, reason
        return True, ""


def invoke_agent_batch(tasks, auto_approve, timeout, feedback=None):
    message = prompts.build_batch_message(tasks, feedback)
    _m = settings.model_for(tasks[0]["targetAgent"])
    print(f"[cmd ] opencode run --agent {tasks[0]['targetAgent']}"
          + (f" --model {_m}" if _m else "") + f" (batch x{len(tasks)})")
    return agent_runners.run_agent(
        build_command(tasks[0]["targetAgent"], message, auto_approve), timeout, settings.ROOT)


def invoke_agent(task, auto_approve, timeout, feedback=None):
    message = prompts.build_task_message(task, feedback)
    _m = settings.model_for(task["targetAgent"])
    print(f"[cmd ] opencode run --agent {task['targetAgent']}"
          + (f" --model {_m}" if _m else ""))
    return agent_runners.run_agent(build_command(task["targetAgent"], message, auto_approve),
                                   timeout, settings.ROOT)





def _draft_reason(slug, context):
    """Post-check for one planning session: the draft file is its whole deliverable."""
    draft = task_queue.draft_path(slug, context)
    if not draft.is_file():
        return f"the planning session wrote no draft file at {draft}"
    try:
        loaded = json.loads(draft.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return f"draft {draft.name} is not readable JSON: {exc}"
    if not isinstance(loaded, list) or not loaded \
            or not all(isinstance(task, dict) for task in loaded):
        return f"draft {draft.name} is not a JSON array of task objects"
    return None


def run_planner(args, slug, context, message):
    """Phase 2 of the split architect: ONE bounded context per session. The message is
    built by the pipeline (it owns the drafting state); this backend only runs the
    session and holds it to its one-file deliverable."""
    return _run_phase(
        "blackboard.planner", settings.ARCHITECT_PLANNER_AGENT, message,
        args.timeout, not args.no_auto,
        lambda: _draft_reason(slug, context),
        {"slug": slug, "context": str(context)},
        cmd_note=f"(planner {slug}/{context})",
    )


def run_planner_repair(args, slug, message):
    """The bounded remedy after an engine-side refusal (claim or batch emit). The file
    law is the claim step's post-check, so no session post_check here - the engine
    re-validates after the session by itself."""
    return _run_phase(
        "blackboard.planner_repair", settings.ARCHITECT_PLANNER_AGENT, message,
        args.timeout, not args.no_auto, None,
        {"slug": slug},
        cmd_note=f"(planner-repair {slug})",
    )






def run_pass(args):
    def invoke_for_task(task, feedback):
        return invoke_agent(task, not args.no_auto, args.timeout, feedback)

    def invoke_batch(tasks):
        return invoke_agent_batch(tasks, not args.no_auto,
                                  settings.batch_timeout(args.timeout, len(tasks)))

    invoke_for_task.batch = invoke_batch
    return tdd_engine.drain_queue(args, invoke_for_task)
