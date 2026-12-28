"""Generic subprocess plumbing for agent runs and log tails.

The OpenCode backend streams a merged stdout/stderr; the Copilot backend has its
own event reader and lives in ``copilot_backend``.
"""
import subprocess
import threading
from pathlib import Path

import telemetry


def verify_tail(text, limit=1200):
    """Last ``limit`` characters of a subprocess log, for compact retry feedback."""
    return text.strip()[-limit:]


def agent_name(command):
    try:
        return command[command.index("--agent") + 1]
    except (ValueError, IndexError):
        return None


# ---- child-adoption shim ------------------------------------------------------------
# A killed engine must not leave an agent CLI running as a billing orphan. Every
# Popen'd child is adopted here, and SIGTERM/SIGINT kills the live children before
# re-raising the default disposition, so the engine's exit status is unchanged.
import signal as _signal

_LIVE_CHILDREN = set()
_SHUTTING_DOWN = {"flag": False}
_shim_installed = {"done": False}


def adopt_child(process):
    """Register a live child. If the death shim has already fired, this child was
    spawned inside the Popen->adopt window: kill it instead of orphaning it.
    """
    if _SHUTTING_DOWN["flag"]:
        kill_child(process)
        return
    _LIVE_CHILDREN.add(process)
    _install_death_shim()


def release_child(process):
    _LIVE_CHILDREN.discard(process)


def _descendants(pid):
    """Every process below `pid`, read from /proc (empty where there is none)."""
    children = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            # "pid (comm) state ppid ...": comm may hold spaces, so split after it
            parent = int(stat.read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(parent, []).append(int(stat.parent.name))
    found, stack = [], [pid]
    while stack:
        for child in children.get(stack.pop(), []):
            found.append(child)
            stack.append(child)
    return found


def kill_child(process):
    """Kill a spawned CLI AND everything below it: a CLI wrapper forks the native binary,
    and killing only the wrapper orphans the billed child."""
    import os as _os
    import signal as _sig
    # listed BEFORE the kill: a dead parent's children are re-parented out of the tree
    below = _descendants(process.pid) if process.poll() is None else []
    try:
        _os.killpg(_os.getpgid(process.pid), _sig.SIGKILL)
    except (OSError, ProcessLookupError):
        try:
            process.kill()
        except OSError:
            pass
    for pid in below:  # those that left the group (own session) are out of killpg's reach
        try:
            _os.kill(pid, _sig.SIGKILL)
        except OSError:
            pass


def kill_live_children():
    for proc in list(_LIVE_CHILDREN):
        _LIVE_CHILDREN.discard(proc)
        kill_child(proc)  # group kill: the CLI wrapper AND its native child


_DEATH_HOOKS = []    # run with the signal number before this process dies of it


def on_death(hook):
    """Register `hook(signum)`; returns the function that unregisters it."""
    _DEATH_HOOKS.append(hook)
    return lambda: _DEATH_HOOKS.remove(hook)


def _install_death_shim():
    # The flag flips only on a successful registration (a worker thread cannot install
    # handlers); the module-level call below installs at import time (main thread).
    if _shim_installed["done"]:
        return
    for sig in (_signal.SIGTERM, _signal.SIGINT, _signal.SIGHUP):
        try:
            if sig == _signal.SIGHUP and _signal.getsignal(sig) == _signal.SIG_IGN:
                continue  # nohup: the operator asked to survive the terminal
            _signal.signal(sig, _dying)
            _shim_installed["done"] = True
        except (ValueError, OSError):
            return  # not the main thread: a later main-thread adopt retries


def _dying(signum, frame):
    _SHUTTING_DOWN["flag"] = True
    kill_live_children()
    for hook in list(_DEATH_HOOKS):
        try:
            hook(signum)
        except Exception as exc:
            print(f"[signal] death hook failed: {exc}")
    _signal.signal(signum, _signal.SIG_DFL)
    import os as _os
    _os.kill(_os.getpid(), signum)


# import time = main thread: the handlers exist before the first Popen, so neither
# the --parallel worker-thread path nor a spawn racing a signal can miss them.
_install_death_shim()


def run_agent(command, timeout, cwd):
    """Run an agent CLI to completion with a watchdog; every line is echoed."""
    with telemetry.span("blackboard.agent", {"agent": agent_name(command), "timeout": timeout}) as current:
        ok, reason = _run_agent(command, timeout, cwd)
        if not ok:
            telemetry.mark_error(current, reason)
        return ok, reason


def _run_agent(command, timeout, cwd):
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=str(cwd),
            start_new_session=True,
        )
    except OSError as exc:
        return False, f"cannot launch {command[0]}: {exc}"
    adopt_child(process)
    timed_out = {"flag": False}

    def kill_on_timeout():
        timed_out["flag"] = True
        kill_child(process)

    watchdog = threading.Timer(timeout, kill_on_timeout)
    watchdog.start()
    lines = []
    try:
        for line in process.stdout:
            print(f"    | {line.rstrip()}")
            lines.append(line)
        process.wait()
    finally:
        watchdog.cancel()
        release_child(process)
    if timed_out["flag"]:
        return False, f"agent timed out after {timeout}s"
    if process.returncode != 0:
        tail = "".join(lines).strip()[-1000:]
        return False, f"agent exited {process.returncode}: {tail}"
    return True, ""
