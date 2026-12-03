"""GitHub Copilot backend: runs agents headlessly through the Copilot CLI.

Custom agent profiles in ``.github/agents`` are resolved by name, the CLI is
launched with JSON event output, and only a ``result`` event with exit code 0
counts as a successful run.
"""
import agent_runners
import json
import re
import subprocess
import threading

import contextlib
import os
import shutil
import time

import agent_profiles
import ddd
import prompts
import session_audit
import settings
import task_queue
import tdd_engine
import telemetry
import workspace

RUNNER_SCRIPT = "witness/drain_github.py"
GITHUB_AGENTS_DIR = settings.ROOT / ".github" / "agents"
DEFAULT_COPILOT_BIN = os.environ.get("COPILOT_BIN", "copilot")
DEFAULT_ALLOW_TOOL = os.environ.get("COPILOT_ALLOW_TOOL", "read,write,shell")


def preflight(args):
    """Copilot needs its CLI on PATH; OpenCode does not preflight-check anything."""
    if shutil.which(args.copilot_bin) is None:
        print(f"[fatal] {args.copilot_bin!r} not found on PATH (install GitHub Copilot CLI or set COPILOT_BIN)")
        return 2
    return 0


def read_profile_name(file):
    try:
        text = file.read_text(encoding="utf-8")
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    for line in text[3:end].splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip() == "name":
            name = value.strip().strip('"').strip("'")
            return name or None
    return None


def list_profiles():
    profiles = []
    if not GITHUB_AGENTS_DIR.is_dir():
        return profiles
    files = sorted(set(GITHUB_AGENTS_DIR.rglob("*.agent.md")) | set(GITHUB_AGENTS_DIR.rglob("*.md")))
    for file in files:
        relative = file.relative_to(GITHUB_AGENTS_DIR)
        stem = file.name.removesuffix(".agent.md").removesuffix(".md")
        parent = relative.parts[0] if len(relative.parts) > 1 else ""
        agent_id = stem if not parent else f"{parent}--{stem}"
        profiles.append(
            {
                "file": file,
                "stem": stem,
                "parent": parent,
                "id": agent_id,
                "name": read_profile_name(file),
            }
        )
    return profiles


def resolve_profile(target_agent, profiles):
    for rule in ("parent", "stem", "id"):
        matches = [profile for profile in profiles if profile[rule] == target_agent]
        if len(matches) == 1:
            profile = matches[0]
            if not profile["name"]:
                return None, (
                    f"profile {profile['file'].relative_to(settings.ROOT)} is empty or missing "
                    "a frontmatter 'name'"
                )
            return profile, None
        if len(matches) > 1:
            return None, f"ambiguous .github/agents profiles for {target_agent!r} (matched by {rule})"
    return None, f"no profile in .github/agents matches {target_agent!r}"


def hard_kill_ceiling(budget):
    """ONE kill policy for both launch paths.

    The pipeline armed `max(budget + SLACK, budget * FACTOR)`; the swarm path
    (`watchers/_lib.Agent._session`) armed the raw `max_calls` instead - so the same role
    was allowed 24 calls through `drain_*.py` and 12 through its watcher. Every watcher
    session on 2026-12-03 died 'one call past the cap' (database 13/12, container 11/10,
    security 9/8) with the work unfinished: the agent was killed while writing, not while
    looping. A guard that differs per entry point is not a guard."""
    if budget is None:
        return None
    return max(budget + settings.BUDGET_HARD_KILL_SLACK,
               int(budget * settings.BUDGET_HARD_KILL_FACTOR))


def _agent_id_of(profile):
    """The agent id a resolved profile belongs to: `.github/agents/<id>.agent.md` or
    `.opencode/agents/<id>.md`. It is NOT the profile's display name (which is what
    `--agent` selects) and it is the only key the model split can be read by."""
    base = os.path.basename(str(profile.get("file") or ""))
    stem = base.rsplit(".", 1)[0] if base.endswith(".md") else base
    return stem[:-len(".agent")] if stem.endswith(".agent") else stem


def _grant_source(agent_id, profile_file):
    """The file carrying the machine-readable grants for this agent.

    Derived from the profile path itself, NOT from `settings.ROOT`: a test world redirects
    settings.ROOT away from the repo (that is what hermetic means), and a first version of
    this helper silently produced no rules there - a permission guard that disappears when
    the board is isolated is worse than no guard at all."""
    if not profile_file:
        return None
    p = os.path.abspath(str(profile_file))
    if os.sep + ".opencode" + os.sep in p:
        return p if os.path.isfile(p) else None
    root = os.path.dirname(os.path.dirname(os.path.dirname(p)))
    cand = os.path.join(root, ".opencode", "agents", f"{agent_id}.md")
    return cand if os.path.isfile(cand) else None


def profile_deny_rules(agent_id, profile_file=None):
    """The `--deny-tool` rules this agent's own contract already declares.

    WHY: `.opencode/agents/<id>.md` carries a machine-readable permission map (scalar `deny`
    entries, plus a shell allow-list) that the opencode harness ENFORCES - which is why `git`
    is ungrantable there. The copilot path passes `--allow-all-tools`, so on that backend the
    same contract was advice rather than enforcement: a live 2026-12-03 session ran
    `git diff --stat` and self-reported the break. Deny rules beat every allow in copilot, so
    mirroring them is strictly subtractive - it can never remove a capability the grants give.

    Returns [] when no grant file can be found: a missing file must not invent restrictions,
    and must never block a run that used to work."""
    path = _grant_source(agent_id, profile_file)
    if not path:
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return []
    # ONE profile parser for the whole repo (witness/agent_profiles): the same file also
    # answers "who owns this artifact", and two readers of one front matter is how they
    # start disagreeing. Only the WHOLE-TOOL denials count - a nested `"*": deny` under
    # `shell:` is a default inside that tool's path list, not a denial of the tool, and
    # denying it here would strip the reader/queue commands the grants give.
    tools = [t for t, decision in agent_profiles.scalars(text).items()
             if decision == "deny" and t not in ("edit", "skill")]
    # bare name = the whole tool (the CLI rejects `name()` - probed 2026-12-03)
    rules = list(tools)
    # The shared scope law's single command ban - declared in prose today, never run `git`:
    # promoted to data so the backend that ignores profile grants still enforces it.
    rules += [f"shell({c}:*)" for c in getattr(settings, "CLI_DENY_SHELL_COMMANDS", ())]
    # NOT included: path-scoped rules like `glob(.opencode/skills)`. The CLI
    # ACCEPTS that syntax (rc=0) and then does not enforce it - probed live 2026-12-03
    # (`GLOB=allowed`). A rule that only looks enforced is worse than none: the argv
    # and the operator's confidence both lie. Skill hunting is instead removed at the
    # source - the brief now prints the engine-resolved tier map, so there is nothing
    # to search for.
    return rules


def build_copilot_command(args, profile, message, add_project_root=True, agent=None):
    command = [
        args.copilot_bin,
        "-p", message,
        "-s",
        "--agent", profile["name"],
        "--no-ask-user",
        "--add-dir", str(settings.ROOT),
    ]
    # The model is an operator decision (SWARM_SUPERVISOR_MODEL / SWARM_MODEL), keyed on the
    # AGENT ID, and it must reach BOTH backends: on 2026-12-03 a live github run billed
    # 1,707,649 input tokens because copilot_backend never passed --model and the CLI
    # silently chose its own default. Empty env => no flag => the pre-flag argv exactly.
    model = settings.model_for(agent or _agent_id_of(profile))
    if model:
        command += ["--model", model]
    # The project folder is created by agent-container (stage 0), never here.
    # copilot rejects --add-dir for a missing path, so pass it only once it exists.
    if add_project_root and workspace.get_project_root().is_dir():
        command += ["--add-dir", str(workspace.get_project_root())]
    command += [
        "--allow-all-tools",
        "--allow-tool", args.allow_tool,
        "--allow-all-paths",
        "--output-format", "json",
    ]
    # Appended AFTER the allows on purpose: copilot states that deny rules beat every allow,
    # including --allow-all-tools, so the order cannot silently weaken them.
    for rule in profile_deny_rules(agent or _agent_id_of(profile), profile.get("file")):
        command += ["--deny-tool", rule]
    return command


def run_agent(command, timeout, cwd, hard_calls=None):
    """Run one headless session; returns (ok, reason, tool_calls)."""
    with telemetry.span("blackboard.agent", {"agent": _agent_name(command), "timeout": timeout,
                                             "hard_budget_calls": hard_calls}) as current:
        ok, reason, calls = _run_agent(command, timeout, cwd, hard_calls)
        if current is not None:
            try:
                current.set_attribute("agent.tool_calls", calls)
            except Exception:  # noqa: BLE001
                pass
        if not ok:
            telemetry.mark_error(current, reason)
        return ok, reason, calls


def _agent_name(command):
    try:
        index = command.index("--agent")
    except ValueError:
        return "copilot"
    try:
        return command[index + 1]
    except IndexError:
        return "copilot"


def _heartbeat(result, what):
    """Liveness line for a session mid-run (2026-11-25 supervision fix: a planner's
    DRAFTING turn generates a 60KB write inside ONE turn for minutes - between the
    session-start line and the [tokens] line the log was silent, and a healthy long
    turn was indistinguishable from a stall. The engine already watched every call
    to arm the hard kill; showing what it watches costs zero and ends the guesswork."""
    elapsed = time.time() - (result.get("_t0") or time.time())
    label = result.get("_label") or "session"
    print(f"[live  ] {label}: {what} at {int(elapsed // 60)}m{int(elapsed % 60):02d}s")


def _handle_copilot_event(line, result):
    stripped = line.strip()
    if not stripped:
        return
    try:
        event = json.loads(stripped)
    except json.JSONDecodeError:
        print(f"    | {stripped}")
        return
    if not isinstance(event, dict):
        return
    event_type = event.get("type")
    data = event.get("data")
    if event_type == "assistant.message" and isinstance(data, dict):
        content = data.get("content")
        if content:
            print(f"    | {content}")
    elif event_type == "assistant.turn_start":
        result["turns"] = result.get("turns", 0) + 1
        _heartbeat(result, f"turn {result['turns']} open")
    elif event_type == "assistant.turn_end":
        _heartbeat(result, f"turn {result.get('turns', 0)} closed, "
                           f"{result.get('calls', 0)} call(s) so far")
    elif event_type and str(event_type).startswith("tool.execution_start"):
        result["calls"] = result.get("calls", 0) + 1
        tool = ""
        if isinstance(data, dict):
            tool = str(data.get("toolName") or "")
        _heartbeat(result, f"call {result['calls']}" + (f" ({tool})" if tool else ""))
    elif event_type == "result":
        result["seen"] = True
        try:
            result["exitCode"] = int(event.get("exitCode", 0))
        except (TypeError, ValueError):
            result["exitCode"] = event.get("exitCode")
        usage = {}
        for source in (data if isinstance(data, dict) else {}, event):
            for key in ("usage", "tokens", "inputTokens", "outputTokens", "costUsds"):
                if key in source:
                    usage[key] = source[key]
        if usage:
            print(f"    [tokens] {usage}")


def _run_agent(command, timeout, cwd, hard_calls=None):
    """Run one headless session. Returns (ok, reason, tool_calls).

    When `hard_calls` is set and the session streams that many tool-call events, the process
    is killed there and then: every further turn re-sends the whole transcript, so a runaway
    agent must be stopped mid-run, not audited after the fact.
    """
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=str(cwd),
            start_new_session=True,
        )
    except OSError as exc:
        return False, f"cannot launch {command[0]}: {exc}", 0
    agent_runners.adopt_child(process)
    timed_out = {"flag": False}
    budget_killed = {"flag": False}

    def kill_on_timeout():
        timed_out["flag"] = True
        agent_runners.kill_child(process)

    watchdog = threading.Timer(timeout, kill_on_timeout)
    watchdog.start()
    stderr_lines = []
    result = {"seen": False, "exitCode": None, "calls": 0,
              # liveness bookkeeping (see _heartbeat)
              "_t0": time.time(), "_label": _agent_name(command)[:48]}

    def read_stderr():
        for line in process.stderr:
            stderr_lines.append(line)
            print(f"    ! {line.rstrip()}")

    stderr_thread = threading.Thread(target=read_stderr, daemon=True)
    stderr_thread.start()
    try:
        for line in process.stdout:
            _handle_copilot_event(line, result)
            if (hard_calls and not budget_killed["flag"] and not result.get("seen")
                    and result.get("calls", 0) > hard_calls):
                budget_killed["flag"] = True
                agent_runners.kill_child(process)
                break
        process.wait()
    finally:
        watchdog.cancel()
        agent_runners.release_child(process)
        stderr_thread.join(timeout=5)
    if result.get("calls"):
        print(f"    [calls] {result['calls']} tool call(s) in this session")
    if timed_out["flag"]:
        return False, f"agent timed out after {timeout}s", result.get("calls", 0)
    if budget_killed["flag"]:
        return False, (f"agent killed at the hard tool budget: {result.get('calls', 0)} calls, "
                       f"cap {hard_calls} (each further turn re-sends the whole transcript)"), result.get("calls", 0)
    stderr_tail = "".join(stderr_lines).strip()[-1000:]
    if process.returncode != 0:
        return False, f"agent exited {process.returncode}: {stderr_tail}", result.get("calls", 0)
    if not result["seen"]:
        return False, f"copilot produced no result event: {stderr_tail or 'no output'}", result.get("calls", 0)
    if result["exitCode"] != 0:
        return False, f"copilot result exitCode={result['exitCode']}: {stderr_tail}", result.get("calls", 0)
    return True, "", result.get("calls", 0)




def prompt_marker(message):
    """Something early and unique in the prompt, to find the session record afterwards."""
    match = re.search(r"T[0-3]-\d{3}", message)
    return match.group(0) if match else " ".join(message.split())[:48]


def measured_calls(start_ts, message, streamed_calls):
    """Tool calls of the session that just ran: from the stream when visible, else from records."""
    if streamed_calls:
        return streamed_calls
    return session_audit.latest_calls_since(start_ts, prompt_marker(message)) or 0


def _run_phase(agent, message, args, post_check=None, span_name=None,
               span_attributes=None, cmd_note="", timeout=None, units=1):
    profile, reason = resolve_profile(agent, list_profiles())
    if profile is None:
        return False, reason
    print(f"[    ] profile {profile['file'].relative_to(settings.ROOT)} -> --agent {profile['name']}")
    span = telemetry.span(span_name, dict(span_attributes or {})) if span_name else contextlib.nullcontext()
    with span as current:
        command = build_copilot_command(args, profile, message, agent=agent)
        print(f"[cmd ] {args.copilot_bin} -p <{cmd_note or 'task'}> -s --agent {profile['name']} "
              + (f"--model {settings.model_for(agent)} " if settings.model_for(agent) else "")
              + f"--no-ask-user --add-dir {settings.ROOT} --allow-all-tools "
              f"--allow-tool {args.allow_tool} --allow-all-paths")
        budget = settings.call_budget(agent, units)
        hard = None
        if budget is not None:
            hard = hard_kill_ceiling(budget)
            print(f"[live] hard kill armed at {hard} tool calls (budget {budget})")
        started = time.time()
        ok, reason, calls = run_agent(command, timeout or args.timeout, settings.ROOT, hard_calls=hard)
        calls = measured_calls(started, message, calls)
        if budget is not None and calls > budget:
            print(f"[budget] {agent}: {calls} tool calls against a budget of {budget} "
                  f"(each extra call re-sends the whole transcript)")
            if current is not None:
                try:
                    current.set_attribute("agent.over_budget_by", calls - budget)
                except Exception:  # noqa: BLE001
                    pass
        if ok and post_check is not None:
            reason = post_check()
            ok = reason is None
        if not ok and span_name:
            telemetry.mark_error(current, reason)
            return False, reason
        return ok, reason


def invoke_agent(task, args, feedback=None):
    message = prompts.build_task_message(task, feedback)
    return _run_phase(task["targetAgent"], message, args)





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
    """Phase 2 of the split architect: ONE bounded context per session; the pipeline
    owns the brief because it owns the drafting state (slices, symbols, ids)."""
    return _run_phase(
        settings.ARCHITECT_PLANNER_AGENT, message, args,
        post_check=lambda: _draft_reason(slug, context),
        span_name="blackboard.planner",
        span_attributes={"slug": slug, "context": str(context)},
        cmd_note=f"planner {slug}/{ddd.context_stem(context)}",
    )


def run_planner_repair(args, slug, message):
    """Bounded remedy after an engine-side refusal; re-validation is the engine's."""
    return _run_phase(
        settings.ARCHITECT_PLANNER_AGENT, message, args,
        post_check=None, span_name="blackboard.planner_repair",
        span_attributes={"slug": slug}, cmd_note=f"planner-repair {slug}",
    )






def invoke_agent_batch(tasks, args, feedback=None):
    message = prompts.build_batch_message(tasks, feedback)
    return _run_phase(tasks[0]["targetAgent"], message, args, cmd_note=f"batch x{len(tasks)}",
                      timeout=settings.batch_timeout(args.timeout, len(tasks)), units=len(tasks))


def run_pass(args):
    def invoke_for_task(task, feedback):
        return invoke_agent(task, args, feedback)

    def invoke_batch(tasks):
        return invoke_agent_batch(tasks, args)

    invoke_for_task.batch = invoke_batch
    return tdd_engine.drain_queue(args, invoke_for_task)
