"""Read-only board status: the cumulative view that survives process restarts.

    python3 witness/status.py

Shows queue/complete/quarantine counters, the most recent completions, and for each
quarantined unit its attempt-ledger state (budget left, grants used, whether its last
failure has been shown to a coder yet) - the exact questions the drain answers when
relaunched, so the operator sees WHY the board is where it is without reading a log.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attempt_ledger
import board_paths
import board_view
import workspace
import settings


def _records(folder):
    out = []
    try:
        for file in sorted(folder.glob("*.json"), key=lambda f: f.stat().st_mtime):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict) and data.get("id"):
                out.append((file, data))
    except OSError:
        pass
    return out


def _age(path):
    try:
        return int(time.time() - path.stat().st_mtime)
    except OSError:
        return -1


def _ledger_note(task_id):
    ledger = attempt_ledger.read(task_id)
    if not isinstance(ledger, dict) or not ledger:
        return "no ledger (never charged)"
    consumed = int(ledger.get("consumed") or 0)
    grants = int(ledger.get("grants") or 0)
    shown = ledger.get("fed") == ledger.get("signature") and ledger.get("signature")
    budget = max(settings.MAX_TDD_RETRIES - consumed, 0)
    if budget or (grants < settings.MAX_INFORMED_GRANTS and not shown):
        state = "advance-ready (restore will attempt)"
    elif grants >= settings.MAX_INFORMED_GRANTS:
        state = "LOCKED (grants exhausted; needs fresh contract or operator reset)"
    else:
        state = "repeat-shown (replay closes it at zero sessions)"
    return f"consumed {consumed}/3 grants {grants}/{settings.MAX_INFORMED_GRANTS} " \
           f"last-failure-shown={'yes' if shown else 'no'} -> {state}"


def _held_by_siblings(queue):
    """P1: queued stage-2 units the one-wave green gate is holding, and which sibling holds
    each - the diagnostic that used to be invisible (the unit just looked stuck)."""
    try:
        import tdd_engine
    except Exception:
        return []
    out = []
    stage2 = str(getattr(settings, "TDD_STAGE", 2))
    for _file, task in queue:
        if not isinstance(task, dict) or str(task.get("stage")) != stage2:
            continue
        try:
            holds = tdd_engine._sibling_holds(task)
        except Exception:
            continue
        if holds:
            names = ", ".join(f"{pid} ({state})" for pid, state in holds)
            out.append(f"{task.get('id')} held: awaiting {names}")
    return out


def show():
    queue, complete, error = (_records(settings.QUEUE_DIR),
                              _records(settings.COMPLETE_DIR),
                              _records(settings.ERROR_DIR))
    print(f"board at {time.strftime('%Y-%m-%d %H:%M:%S')}  root={settings.ROOT}  "
          f"board={board_paths.board_root()}  project-root={workspace.get_project_root()}")
    print(f"  queue {len(queue)}   complete {len(complete)}   quarantined {len(error)}")
    by_stage = {}
    for _, task in queue:
        by_stage[str(task.get("stage"))] = by_stage.get(str(task.get("stage")), 0) + 1
    if by_stage:
        print("  queue by stage: " + "  ".join(f"T{k}:{v}" for k, v in sorted(by_stage.items())))
    for line in _held_by_siblings(queue):
        print("    " + line)
    if complete:
        print("  most recent completions:")
        for file, task in complete[-5:]:
            print(f"    {task['id']:<10} {_age(file):>7}s ago  {str(task.get('path', ''))[-60:]}")
    if error:
        print("  quarantined units (ledger state = what a restore/resume will do):")
        for file, task in error[-12:]:
            print(f"    {task['id']:<10} {_age(file):>7}s ago  {_ledger_note(task['id'])}")
            reason = str(task.get("error") or "")[:110]
            if reason:
                print(f"             reason: {reason}")
    for line in board_view.render():      # parks / locks / ledger: the doctor prints these rows too
        print("  " + line if not line.startswith(" ") else line)
    try:
        pids = subprocess.run(["pgrep", "-f", "agent-(tester|coder|evaluator|assembly)"], capture_output=True,
                              text=True, timeout=5).stdout.split()
        print("  stage-watcher processes: " + (", ".join(pids) if pids else "none running"))
        watched = subprocess.run(["pgrep", "-f", "watchers/"], capture_output=True,
                                 text=True, timeout=5).stdout.split()
        print("  watcher processes: " + (", ".join(watched) if watched else "none running"))
    except Exception:
        pass
    _token_rollup()


def _token_rollup():
    """Session token totals since the current process (or the last hour): the burn
    question answered continuously instead of by post-mortem. Reads the backend's own
    session-state event files; every field is optional - absence is reported, never guessed."""
    import datetime
    import glob
    import time as _time
    def gint(u, *keys):
        for k in keys:
            try:
                v = int(u.get(k) or 0)
            except (TypeError, ValueError):
                v = 0
            if v:
                return v
        return 0
    cutoff = None
    try:
        out = subprocess.run(["ps", "-eo", "pid,lstart,cmd"], capture_output=True,
                             text=True, timeout=5).stdout
        for line in out.splitlines():
            if re.search(r"agent-(tester|coder|evaluator|assembly)", line):
                stamp = " ".join(line.split()[1:6])
                cutoff = datetime.datetime.strptime(stamp, "%a %b %d %H:%M:%S %Y").timestamp()
                break
    except Exception:
        pass
    if cutoff is None:
        cutoff = _time.time() - 3600
    tin = tout = n = 0
    worst = (0, 0.0)
    for f in glob.glob(os.path.expanduser("~/.copilot/session-state/*/events.jsonl")):
        try:
            m = os.path.getmtime(f)
        except OSError:
            continue
        if m < cutoff:
            continue
        s_in = s_out = 0
        try:
            for line in open(f, errors="ignore"):
                if "usage" not in line:
                    continue
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                srcs = [s for s in ((e.get("data") if isinstance(e.get("data"), dict) else {}), e)
                        if isinstance(s, dict)]
                for src in srcs:
                    u = src.get("usage") or src.get("tokens")
                    if isinstance(u, dict):
                        s_in += gint(u, "input_tokens", "inputTokens", "prompt_tokens")
                        s_out += gint(u, "output_tokens", "outputTokens", "completion_tokens")
        except OSError:
            continue
        if s_in or s_out:
            n += 1
            tin += s_in
            tout += s_out
            if s_in > worst[0]:
                worst = (s_in, m)
    done = (sum(1 for _ in settings.COMPLETE_DIR.glob("T?-*.json"))
            if settings.COMPLETE_DIR.is_dir() else 0)
    print(f"  tokens since launch: sessions={n} input={tin:,} output={tout:,}"
          + (f" | per completed unit={tin // done:,}" if done else ""))
    if worst[0]:
        print("  largest session input: " + f"{worst[0]:,}"
              " at " + datetime.datetime.fromtimestamp(worst[1]).strftime("%H:%M"))


def main():
    show()
    return 0


if __name__ == "__main__":
    sys.exit(main())
