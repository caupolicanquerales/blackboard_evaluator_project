#!/usr/bin/env python3
"""doctor - the read-only X-ray of the swarm. Bills no session, writes no byte.
One question, answered where each law actually breaks: what is blocking the
chain RIGHT NOW, and which watcher owns the fix?

Precision rule this tool exists for (2026-12-04): every incident of the day was
findable at its seam, but the first visible signal lived far away - a missing
report forty minutes later, an empty log, a forever-false join. The doctor never
re-derives a law: it drives each watcher's OWN wake()/gate()/status_line() - the
same objects the live processes call - so it cannot disagree with a watcher, and
carries no role vocabulary of its own (G2 law, same as _lib): a new role appears
here the day its file exists.
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _lib  # noqa: E402  (bootstraps the witness law tree on import)
import board_paths  # noqa: E402
import board_view  # noqa: E402
import ddd  # noqa: E402
import plan_obligations  # noqa: E402
import settings  # noqa: E402
import task_queue  # noqa: E402
import workspace  # noqa: E402


def _watcher_scripts():
    """Watcher == file named after the agent id (carrier law W5); mechanics
    (_lib, board) and this tool are not roles."""
    return [p for p in sorted(HERE.glob("*.py"))
            if p.name not in ("board.py", "doctor.py") and not p.name.startswith("_")]


def _agent_of(path):
    """Import the role script by path (dashes are not identifiers) and return
    its Agent subclass instance - the process the operator would launch, minus
    the loop: wake, gate and status are all pure board reads."""
    name = path.stem.replace("-", "_")
    spec = importlib.util.spec_from_file_location(f"doctor_{name}", path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as exc:
        print(f"  [{path.stem}] module failed to import: {exc}")
        return None
    for v in vars(mod).values():
        if (isinstance(v, type) and issubclass(v, _lib.Agent)
                and v is not _lib.Agent and getattr(v, "__module__", "") == mod.__name__):
            return v()
    return None


def _slugs():
    if not settings.DOMAIN_DIR.is_dir():
        return []
    return sorted(p.name[len("domain-boundary-"):-len(".json")]
                  for p in settings.DOMAIN_DIR.glob("domain-boundary-*.json"))


def _pid_alive(pid):
    if not pid:
        return True                      # unreadable generation: age rules apply
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def _processes():
    print("== processes")
    out = subprocess.run(["ps", "-eo", "pid=,comm=,args="], capture_output=True, text=True)
    watchers = [l for l in out.stdout.splitlines()
                if "watchers/" in l and "doctor" not in l and "python3" in l]
    sessions = [l for l in out.stdout.splitlines()
                if ("copilot" in l or "opencode" in l) and "--agent" in l]
    print(f"  watchers running: {len(watchers)}   billed sessions running: {len(sessions)}")


def _locks_and_parks():
    print("== locks / parks (who is busy, who waits on what, what is stealable)")
    print(f"  {board_view.summary_line()}")
    for line in board_view.render(tail=0)[1:]:
        print(line)
    if not (board_view.parks() or board_view.locks_held()):
        print("  none")


def _laws():
    """Every role's own wake list, and for every slug the gate's OWN refusal
    text: the same calls a live tick makes, at zero credits."""
    print("== laws (each watcher's wake() and gate() verdicts, verbatim)")
    slugs = _slugs()
    if not slugs:
        print("  no domain slices: the chain starts at "
              "watchers/domain-boundary-discovery-specialist.py --seed <file>")
    for path in _watcher_scripts():
        agent = _agent_of(path)
        if agent is None:
            continue
        try:
            waking = agent.wake() or []
        except Exception as exc:
            waking = [f"wake-error: {exc}"]
        status = ""
        try:
            status = agent.status_line()
        except Exception as exc:
            status = f"[{agent.role}] status-error: {exc}"
        print(f"  {status}")
        for key in waking:
            if key in ("SILENCE",) or str(key).startswith("wake-error"):
                continue
            # the SAME predicate wake() just used: what is owed, not a guess about the
            # post-session gate (the old "refuses until" text read the gate AFTER the fact)
            try:
                verdict = agent.obligation(key)
            except NotImplementedError:
                try:
                    verdict = agent.gate(key)
                except Exception:
                    continue                 # key shape is not a slug this gate reads
            except Exception:
                continue
            if verdict is not None:
                print(f"      wake because: [{key}] {str(verdict)[:240]}")
            try:
                for b in (agent.blockers(key) or ()):
                    print(f"      blockers[{key}]: {str(b)[:200]}")
            except Exception:
                pass
        # P1: a HELD key (not waking - its obligation is None) still owes the operator a WHY.
        # The role's own blockers() name the upstream defect holding it (green-gate's sibling).
        waking_names = {k for k in waking if k != "SILENCE" and not str(k).startswith("wake-error")}
        try:
            all_keys = list(agent.keys())
        except Exception:
            all_keys = []
        for key in all_keys:
            if key in waking_names:
                continue
            try:
                for b in (agent.blockers(key) or ()):
                    print(f"      held because: [{key}] {str(b)[:240]}")
            except Exception:
                pass
        if not waking_names:
            # a silent role names WHY when its upstream is what holds it back
            try:
                held = [(k, plan_obligations.blocked(agent.role, k)) for k in agent.keys()]
            except Exception:
                held = []
            for key, why in held:
                if why:
                    print(f"      silent because: [{key}] blocked - {why[:240]}")


def _risks():
    """The disclosures the old drain printed on every launch: waivers and recorded risks."""
    import drain_report
    print("== disclosures (waivers and recorded risks, per domain)")
    shown = False
    for slug in _slugs():
        for line in drain_report.waiver_disclosure(slug):
            print(f"  {line}")
            shown = True
        if ddd.security_spec_path(slug).is_file():
            drain_report.surface_security_risks(slug)
            shown = True
    print("" if shown else "  none")


def _tasks():
    print("== queue (the drain's own joins, asked now)")
    index = task_queue.load_index()
    if not index:
        print("  empty")
        return
    for tid in sorted(index):
        rec = index[tid]
        project = str(rec.get("project", ""))
        path = str(rec.get("path", ""))
        flags = []
        if project and path:
            resolved = workspace.task_path(project, path)
            if not resolved.is_file():
                flags.append(f"artifact not on disk: {resolved.name}")
        live = set(index) | set(task_queue.complete_task_ids())
        pending = [d for d in (rec.get("dependsOn") or []) if str(d) not in live]
        if pending:
            flags.append(f"dependsOn unsatisfied: {pending}")
        print(f"  {tid} stage {rec.get('stage')} -> {rec.get('targetAgent')}: "
              + ("; ".join(flags) if flags else "ready"))


def _ledger_tail(n=10):
    print(f"== ledger tail (the supervisor's ghost, {n} lines)")
    tail = board_view.ledger_tail(n)
    for e in tail:
        if "raw" in e:
            print(f"  (unparseable: {e['raw'][:80]})")
        else:
            print(f"  {e.get('ts')} {str(e.get('event')):8s} {e.get('role')} {e.get('key') or ''}"
                  f" {(e.get('note') or '')[:80]}")
    if not tail:
        print("  empty")


def _trees():
    """The generated-project side, read-only: the pinned root and whether THIS board may
    lawfully inherit it. The strategy phase refuses adoption itself; this line covers the
    state where the strategy is already DONE and would never re-check - an operator (or a
    relaunched swarm) sees the foreign/orphan tree here before anything writes into it."""
    print("== project trees")
    root = workspace.board_project_root()
    if root is None:
        print("  no project root recorded (the strategy phase pins it)")
        return
    print(f"  board root: {root}")
    conflict = workspace.root_adoption_conflict(root, _slugs())
    print(f"  adoption: {conflict or 'lawful (stamped for this run, no orphans)'}")


def main():
    print(f"board: {board_paths.board_root()}   backend default: "
          f"{os.environ.get('SWARM_BACKEND') or 'per-file declaration'}")
    _processes()
    _locks_and_parks()
    _trees()
    _laws()
    _risks()
    _tasks()
    _ledger_tail()
    return 0


if __name__ == "__main__":
    sys.exit(main())
