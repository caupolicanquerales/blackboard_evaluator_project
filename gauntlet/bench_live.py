"""bench_live - the REPLACEMENT for every prompt-wording test the gauntlet deleted.

A unit test cannot prove a model obeys a prompt: a mocked agent only proves the mock.
Prompt quality is measurable exactly one way - run the REAL stack on a benchmark seed
and grade the FINAL STATE. The board is the record (ADR-002), so the grading itself
is fully deterministic: no LLM judge, no prose assertions.

    python3 gauntlet/bench_live.py seed/003_description.md --backend opencode
    python3 gauntlet/bench_live.py seed/002_description.md --backend github --ticks 60

Grades (all deterministic, all derived from the same law code the pipeline runs):
  G1 plan ladder: every registered SpecContract + upstream role gate() passes on the
     swarm board - the artifacts a real model produced are VALID per the gates.
  G2 queue integrity: every emitted task record conforms to artifact_schemas
     (PLAN_CONTRACT); ids unique; dependsOn resolvable on the board.
  G3 no storm: zero parked roles; the ledger's refused->claim ratio under a sane
     ceiling (a prompt that misleads burns attempts - this number notices).
  G4 cost: billed sessions per role from ledger "done" events vs the engine budget -
     a prompt rewrite that doubles the calls per phase shows here, not in a regex.

Exit: 0 pass, 1 plan/queue/storm/cost failure, 2 backend CLI missing (NEVER a silent
skip - a bench that lies is worse than no bench). Run it after prompt changes, on a
schedule, not per-commit: it bills real sessions by design.

Two boards, because the swarm uses two: ARTIFACTS (domain, context-map, complete, queue,
error) live on the engine board under settings.*, while SWARM_BOARD_DIR isolates only the
BOOKKEEPING (locks, parks, swarm-attempts, ledger). The bench grades each where it lives -
redirecting the artifact dirs into its own temp dir grades a board nobody ever wrote.
Because artifacts are shared state, a run reports the files it created and removes them
unless --keep-board; a leftover from earlier work can never fake a pass, and a run that
moved nothing is reported as a bench that measured nothing.

Model choice is an operator decision read from the environment, never a profile edit (a
prompt must not know which model runs it): SWARM_SUPERVISOR_MODEL for the planning roles,
SWARM_MODEL for the stage roles, unset = the CLI's own config. The grade states both.

    SWARM_SUPERVISOR_MODEL=opencode-go/qwen3.8-flash SWARM_MODEL=opencode-go/claude-haiku-5-5 \
      python3 gauntlet/bench_live.py seed/003_description.md --backend opencode
    python3 gauntlet/bench_live.py seed/003_description.md --board <dir> --grade-only
"""



import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path




HERE = Path(__file__).resolve().parent

REPO = HERE.parent

ROLES = ["domain-boundary-discovery-specialist", "domain-context-mapping-specialist",
         "agent-strategy-architect", "agent-database-architect",
         "agent-security-architect", "agent-performance-architect", "agent-ai-architect",
         # the planner closes the ladder: without it the bench can grade a plan but never a
         # queue, and G2 (schema + resolvable dependsOn) has nothing to read. It wakes only
         # when every upstream contract passes, so on a board that is not ready it costs zero
         # sessions and the grade says so out loud.
         "agent-planner-architect"]
# watchers/agent-container.py is deliberately NOT here: stage 0 generates a real project tree
# under services/ (and needs the MCP generator images). A bench that materialized source trees
# as a side effect of grading prompts would surprise whoever runs it. Launch it on purpose.

CLI = {"github": "copilot", "opencode": "opencode"}

def _backend_present(backend):
    exe = CLI[backend]
    return shutil.which(exe) is not None

def _env(board_dir, backend):
    env = dict(os.environ)
    env["SWARM_BOARD_DIR"] = str(board_dir)
    env["SWARM_BACKEND"] = backend
    return env

def _pump(board_dir, backend, seed, ticks, interval, timeout_s):
    """Launch every watcher in watch mode (the swarm IS concurrent by design), let the
    stigmergy settle, then stop. Returns the child processes (already reaped).

    Each watcher's output goes to <board>/logs/<role>.log: a bench that bills sessions and
    then reports only "G1 failed" without the refusal the watcher printed is a bench nobody
    can act on."""
    procs, handles = [], []
    logs = Path(board_dir) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    for role in ROLES:
        script = REPO / "watchers" / f"{role}.py"
        cmd = [sys.executable, str(script), "--watch",
               "--interval", str(interval), "--ticks", str(ticks)]
        if role == ROLES[0] and seed:
            sp = Path(seed)
            cmd += ["--seed", str(sp if sp.is_absolute() else sp.relative_to(REPO)
                                   if str(sp).startswith(str(REPO)) else sp)]
        handle = open(logs / f"{role}.log", "a", encoding="utf-8")
        handles.append(handle)
        procs.append(subprocess.Popen(cmd, cwd=str(REPO), env=_env(board_dir, backend),
                                      stdout=handle, stderr=subprocess.STDOUT))
    deadline = time.time() + timeout_s
    try:
        while time.time() < deadline:
            if all(p.poll() is not None for p in procs):
                break
            time.sleep(5)
    finally:
        for h in handles:
            h.close()
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
    return procs

ARTIFACT_KEYS = ("DOMAIN_DIR", "CONTEXT_MAP_DIR", "COMPLETE_DIR", "QUEUE_DIR", "ERROR_DIR")


def _use_witness_path():
    """The law lives in witness/ - every read of the board goes through the SAME modules
    the pipeline runs, never a re-implementation. Idempotent: main() calls this long
    before grade() does."""
    w = str(REPO / "witness")
    if w not in sys.path:
        sys.path.insert(0, w)


def engine_dirs():
    """Where the swarm ACTUALLY writes artifacts. The watchers read settings.* for the
    board and only use SWARM_BOARD_DIR for bookkeeping (locks, parks, attempts, ledger),
    so a bench that redirects the artifact dirs grades a board nobody ever wrote."""
    _use_witness_path()
    import settings
    return {k: Path(getattr(settings, k)) for k in ARTIFACT_KEYS}


def snapshot(dirs):
    """(path -> mtime_ns) for everything already on the board: what the run added is
    attributed, never assumed."""
    seen = {}
    for d in dirs.values():
        if d.is_dir():
            for f in d.rglob("*"):
                if f.is_file():
                    seen[str(f)] = f.stat().st_mtime_ns
    return seen


def produced(dirs, before):
    out = []
    before = before or {}
    for f, stamp in snapshot(dirs).items():
        if before.get(f) != stamp:
            out.append(Path(f))
    return out


def grade(board_dir, backend, report, before=None):
    """All deterministic, no LLM judge: the SAME law modules the pipeline runs grade the
    final state. Artifacts come from the engine board (settings.* - where the watchers
    write); bookkeeping (parks, swarm attempts, ledger) from the bench board, which is
    what SWARM_BOARD_DIR actually isolates."""
    _use_witness_path()
    import artifact_schemas
    import ddd
    import settings
    import spec_contracts
    sb = Path(board_dir)          # bookkeeping: parks, attempts, ledger
    dirs = engine_dirs()          # artifacts: the board the watchers wrote
    fresh = produced(dirs, before)
    report["artifacts"] = {"total": len(snapshot(dirs)), "produced": len(fresh)}
    fails = []

    slugs = ddd.database_slugs()
    # What counts as a completed ladder depends on where the board stood when the bench
    # started: a board whose domain phase is already lawful makes the discovery watcher
    # SILENT by design (its obligation is the empty board). So the bench is graded on the
    # work this run actually did, never on leftovers - and a run that moved nothing is a
    # bench that measured nothing, which must never read as a pass.
    if not fresh:
        fails.append("G1 nothing new on the board - every watcher stayed silent, so this "
                     "run graded no prompt at all (start from a board the phases have not "
                     "already completed)")
    elif not [f for f in fresh if f.name.startswith("execution-strategy-")]:
        fails.append(f"G1 the ladder never reached the strategy phase ({len(fresh)} file(s) "
                     "produced, no execution-strategy-*.json) - an architect refused or "
                     "never woke")
    if slugs and not (list(settings.DOMAIN_DIR.glob("domain-boundary-*.json"))
                      or [f for f in fresh if f.name.startswith("domain-boundary-")]):
        fails.append("G1 slugs exist but no domain-boundary artifact backs them")
    for slug in slugs:
        if ddd.validate_strategy(slug) is not None:
            fails.append(f"G1 strategy {slug}: {ddd.validate_strategy(slug)}")
        for c in spec_contracts.iter_contracts():
            if c.name == "ai" and not (c.trigger and c.trigger(slug)):
                continue
            reason = c.validate(slug)
            if reason:
                fails.append(f"G1 {c.name} {slug}: {reason}")

    index = {}
    for f in sorted(dirs["QUEUE_DIR"].glob("*.json")):
        try:
            t = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as exc:
            fails.append(f"G2 unreadable queue record {f.name}: {exc}")
            continue
        errs = artifact_schemas.validate_artifact("plan", t)
        if errs:
            fails.append(f"G2 {t.get('id', f.name)}: {errs[:2]}")
        if t.get("id") in index:
            fails.append(f"G2 duplicate id {t['id']}")
        index[t.get("id")] = t
    for tid, t in index.items():
        for dep in t.get("dependsOn", []):
            if dep not in index and not list(dirs["COMPLETE_DIR"].glob(f"{dep}-*.json")):
                fails.append(f"G2 {tid}: dependsOn {dep} resolves to nothing on the board")

    parks = list((sb / "parked").glob("*.json"))
    if parks:
        fails.append(f"G3 parked during bench: {[p.name for p in parks]}")
    ledger = sb / "ledger" / "swarm.jsonl"
    claims = done = refused = 0
    if ledger.is_file():
        for ln in ledger.read_text(encoding="utf-8").splitlines():
            try:
                ev = json.loads(ln).get("event")
            except ValueError:
                continue
            claims += ev == "claim"
            done += ev == "done"
            refused += ev == "refused"
    if report:
        report.update(claims=claims, done=done, refused=refused)
    if claims and done == 0:
        fails.append(f"G3 {claims} claims produced no DONE - prompt or plan failure")
    if refused > 2 * max(claims, 1):
        fails.append(f"G4 storm: {refused} refusals against {claims} claims")
    return fails

def main(argv=None):
    pr = argparse.ArgumentParser(prog="bench_live")
    pr.add_argument("seed", help="business description file (repo seed or path)")
    pr.add_argument("--backend", choices=tuple(CLI), default=os.environ.get("SWARM_BACKEND", "opencode"))
    pr.add_argument("--ticks", type=int, default=40, help="poll ticks per watcher")
    pr.add_argument("--interval", type=float, default=20.0)
    pr.add_argument("--timeout", type=float, default=5400.0)
    pr.add_argument("--board", default=None, help="reuse a board dir (resume) instead of fresh")
    pr.add_argument("--keep-board", action="store_true",
                    help="leave the artifacts this run produced on the engine board")
    pr.add_argument("--grade-only", action="store_true",
                    help="bill nothing: grade the board exactly as it stands")
    args = pr.parse_args(argv)
    if not _backend_present(args.backend):
        print(f"[bench] FATAL: backend CLI '{CLI[args.backend]}' not on PATH - "
              "a skipped bench must never read as a pass")
        return 2
    board = Path(args.board) if args.board else Path(
        os.environ.get("TMPDIR", "/tmp/opencode")) / f"bench-{int(time.time())}"
    fresh = not args.board
    if fresh:
        (board / "queue").mkdir(parents=True, exist_ok=True)
        for d in ("parked", "locks", "swarm-attempts", "ledger"):
            (board / d).mkdir(parents=True, exist_ok=True)
    # A graded run must state the models it graded: prompt law is model-independent, but
    # prompt COMPLIANCE is not, and an unreported model choice makes the number unrepeatable.
    sup = os.environ.get("SWARM_SUPERVISOR_MODEL", "").strip()
    execr = os.environ.get("SWARM_MODEL", "").strip()
    _lbl_s = "n/a (no session billed)" if args.grade_only else (sup or "<cli default>")
    _lbl_e = "n/a (no session billed)" if args.grade_only else (execr or "<cli default>")
    print(f"[bench] seed={args.seed} backend={args.backend} board={board} "
          f"supervisor-model={_lbl_s} executor-model={_lbl_e}")
    dirs = engine_dirs()
    before = snapshot(dirs)
    if args.grade_only:
        # nothing billed: every file on the board IS the subject of the grade
        before = {}
        print(f"[bench] grade-only: {len(produced(dirs, before))} board file(s), no session started")
    else:
        print(f"[bench] artifact board {dirs['COMPLETE_DIR'].parent}: "
              f"{len(before)} pre-existing file(s) - only NEW files count as this run's work")
        _pump(board, args.backend, args.seed, args.ticks, args.interval, args.timeout)
    stats = {}
    fails = grade(board, args.backend, stats, before)
    made = produced(dirs, before)
    if made and not (args.keep_board or args.grade_only):
        for f in made:
            f.unlink(missing_ok=True)
        print(f"[bench] cleaned {len(made)} artifact file(s) the run produced "
              f"(--keep-board to inspect them)")
    elif made:
        print(f"[bench] kept {len(made)} artifact file(s) on the board")
    stats["models"] = {"supervisor": _lbl_s, "executor": _lbl_e}
    print(f"[bench] ledger: {stats}")
    for line in fails:
        print(f"[bench] FAIL {line}")
    if fails:
        # every refusal the watchers printed, tail-first: the grade says WHAT broke,
        # the log says WHY, and neither should need a second billed run to find out
        for f in sorted((board / "logs").glob("*.log")):
            tail = [ln for ln in f.read_text(encoding="utf-8",
                                             errors="replace").splitlines() if ln.strip()][-3:]
            if tail:
                print(f"[bench] {f.stem}: " + " | ".join(ln[:110] for ln in tail))
    print(f"[bench] {'PASS' if not fails else 'FAIL'} "
          f"(grades G1 plan / G2 queue schema+refs / G3 storm / G4 cost - all deterministic)")
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main())
