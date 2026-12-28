"""launch - the ONE session launcher for both backends and both entry points.

The swarm watcher (`watchers/_lib/_agent.py`) and the drain / planner wave (`copilot_backend`,
`opencode_backend`) share one "build the argv, arm a kill ceiling, run, log an overshoot,
run the post-check" sequence, so entry points cannot drift. Everything that starts a billed
session goes through `launch()`:

  * profile        resolved ONCE, from `agent_profiles.profiles()` (both trees, derived from
                   the filesystem), refusing with the exact path it tried BEFORE any billing;
  * argv           `build_command()` - the backends' own command builders, nothing restated;
  * kill ceiling   `kill_ceiling()` - `copilot_backend.hard_kill_ceiling`, the one policy;
  * budget         `settings.call_budget(agent, units)` unless the caller states one;
  * after the run  the measured-calls overshoot line and the optional post-check.

This module imports no backend at load time (the backends import it), only at call time, so a
test that patches `copilot_backend.run_agent` or `agent_runners.run_agent` is honoured.
"""
import contextlib
import time

import agent_profiles
import settings
import telemetry

BACKENDS = ("github", "opencode")
_TREES = {"github": (".github/agents", ".agent.md"), "opencode": (".opencode/agents", ".md")}
_UNSET = object()


class CopilotArgs:
    """The two fields `copilot_backend.build_copilot_command` reads (`copilot_bin`,
    `allow_tool`); the drain passes its argparse Namespace, a watcher passes this."""
    def __init__(self, copilot_bin=None, allow_tool=None):
        import copilot_backend
        self.copilot_bin = copilot_bin or copilot_backend.DEFAULT_COPILOT_BIN
        self.allow_tool = allow_tool or copilot_backend.DEFAULT_ALLOW_TOOL


def frontmatter_name(path):
    """The copilot `--agent` label: the profile's YAML frontmatter `name:`."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return None
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    for line in text[3:end].splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "name":
            return value.strip().strip('"').strip("'") or None
    return None


def resolve_profile(agent, backend):
    """({'file': Path, 'name': label}, None) or (None, refusal reason).

    THE indication rule: an agent id is launched through ONE file and which file depends on
    the backend (`.github/agents/<id>.agent.md` -> `--agent "<frontmatter name>"`,
    `.opencode/agents/<id>.md` -> `--agent <id>`). Resolved from `agent_profiles.profiles()`,
    which reads the repository layout, not `settings.ROOT` - a hermetic test world cannot hide
    a real profile."""
    if backend not in BACKENDS:
        return None, f"unknown backend {backend!r} (have {list(BACKENDS)})"
    tree, suffix = _TREES[backend]
    found = agent_profiles.profiles().get(str(agent), {}).get(backend)
    if found is None:
        return None, f"backend {backend}: no profile at {agent_profiles.REPO / tree / (str(agent) + suffix)}"
    if backend == "github":
        name = frontmatter_name(found)
        if not name:
            return None, f"backend github: {found} has no frontmatter name"
        return {"file": found, "name": name}, None
    return {"file": found, "name": str(agent)}, None


def build_command(backend, agent, message, profile, copilot_args=None, auto_approve=True):
    """The argv that will be exec'd - the same function for every entry point."""
    if backend == "opencode":
        import opencode_backend
        return opencode_backend.build_command(agent, message, auto_approve)
    import copilot_backend
    return copilot_backend.build_copilot_command(copilot_args or CopilotArgs(), profile,
                                                 message, agent=agent)


def kill_ceiling(budget):
    """The ONE kill policy (`copilot_backend.hard_kill_ceiling`); None when unbudgeted."""
    if budget is None:
        return None
    import copilot_backend
    return copilot_backend.hard_kill_ceiling(budget)


def _announce(backend, agent, profile, command, cmd_note):
    if backend == "opencode":
        model = settings.model_for(agent)
        print(f"[cmd ] opencode run --agent {agent}" + (f" --model {model}" if model else "")
              + (f" {cmd_note}" if cmd_note else ""))
        return
    print(f"[    ] profile {profile['file']} -> --agent {profile['name']}")
    model = settings.model_for(agent)
    adds = " ".join(f"--add-dir {d}" for d in _flag_values(command, "--add-dir"))
    print(f"[cmd ] {command[0]} -p <{cmd_note or 'task'}> -s --agent {profile['name']} "
          + (f"--model {model} " if model else "")
          + f"--no-ask-user {adds} --allow-all-tools "
          f"--allow-tool {_flag_after(command, '--allow-tool')} --allow-all-paths")


def _flag_values(command, flag):
    """Every value passed for a repeated flag (the argv is the source of truth, so the
    announced command can never drift from the one exec'd)."""
    return [command[i + 1] for i, v in enumerate(command) if v == flag and i + 1 < len(command)]


def _flag_after(command, flag):
    return command[command.index(flag) + 1] if flag in command else ""


def launch(agent, message, backend, timeout, profile=None, copilot_args=None,
           auto_approve=True, units=1, budget=_UNSET, cwd=None, post_check=None,
           span_name=None, span_attributes=None, cmd_note="", announce=None):
    """Run ONE headless session for AGENT. Returns (ok, reason); reason is '' on success.

    `profile` is a resolved `{'file','name'}` (the watcher preflights its own); None resolves
    it here. `budget` defaults to the registry (`settings.call_budget(agent, units)`); the
    copilot stream is killed at `kill_ceiling(budget)`. `announce(command, ceiling, budget)`
    replaces the default `[cmd ]` line (the watcher prints its own `[watch]` banner).
    `post_check()` returns None or a refusal reason once the session itself succeeded."""
    if profile is None:
        profile, reason = resolve_profile(agent, backend)
        if profile is None:
            return False, reason
    veto = settings.model_veto(agent)
    if veto:
        # refused BEFORE argv, banner and billing: an EXPLICIT override naming a denied
        # model never starts a session; an unset one is legitimate (the agent inherits the
        # operator's chat-selected model).
        return False, veto
    if budget is _UNSET:
        budget = settings.call_budget(agent, units)
    command = build_command(backend, agent, message, profile, copilot_args, auto_approve)
    ceiling = kill_ceiling(budget) if backend == "github" else None
    if announce is not None:
        announce(command, ceiling, budget)
    else:
        _announce(backend, agent, profile, command, cmd_note)
    if ceiling is not None:
        print(f"[live] hard kill armed at {ceiling} tool calls (budget {budget})")
    cwd = settings.ROOT if cwd is None else cwd
    span = (telemetry.span(span_name, dict(span_attributes or {})) if span_name
            else contextlib.nullcontext())
    with span as current:
        if backend == "opencode":
            import agent_runners
            result = agent_runners.run_agent(command, timeout, cwd)
            ok, reason = result[0], result[1]
        else:
            import copilot_backend
            started = time.time()
            import session_policy
            ok, reason, calls = copilot_backend.run_agent(command, timeout, cwd,
                                                          hard_calls=ceiling,
                                                          policy=session_policy.for_agent(agent, units))
            calls = copilot_backend.measured_calls(started, message, calls)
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
        if not ok:
            if span_name:
                telemetry.mark_error(current, reason)
            return False, reason
        return True, ""
