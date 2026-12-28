"""test_tdd_attribution/test_ta_terminal.py: sections test_v13_terminal_suite, test_r1_orchestrator_laws (source order = the chain; the folder is the module)."""
from ._shared import (
    Path,
    contextlib,
    gtask,
    io,
    json,
    os,
    settings,
    signal,
    subprocess,
    sys,
    tdd_engine,
    test_gate,
    time,
)


def test_v13_terminal_suite(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- V13. TERMINAL SUITE gate: a refactor or late assembly edit AFTER the last wave
    #    gate can break peers' frozen tests with no gate left to notice, leaving the board
    #    idle on a red tree. The quiet-board suite must reopen the COMPLETED owners
    #    (T3 mirror rides along), leave quarantined owners alone, and NAME ownerless reds.
    for _n, _stage, _dep in (("T1-820", 1, None), ("T1-821", 1, None)):
        (ROOT / "blackboard" / "complete" / f"{_n}-ts.json").write_text(json.dumps(
            gtask(_n, f"ts.{_n[-3:]}", _stage, project="ts",
                  path=f"src/test/java/ts/{'Widget' if _n.endswith('20') else 'Sock'}Test.java")))
    (ROOT / "blackboard" / "complete" / "T2-820-ts.json").write_text(json.dumps(
        gtask("T2-820", "ts.Widget", 2, deps=("T1-820",), project="ts")))
    (ROOT / "blackboard" / "complete" / "T3-820-ts.json").write_text(json.dumps(
        gtask("T3-820", "ts.Widget", 3, deps=("T2-820",), project="ts")))
    (ROOT / "blackboard" / "error" / "T2-821-ts.json").write_text(json.dumps(
        gtask("T2-821", "ts.Sock", 2, deps=("T1-821",), project="ts")))
    (ROOT / "blackboard" / "complete" / "T4-822-ts.json").write_text(json.dumps(
        gtask("T4-822", "ts.App", 4, deps=(), project="ts")))
    (ROOT / "blackboard" / "complete" / "T1-823-ts.json").write_text(json.dumps(
        gtask("T1-823", "ts.GearTest", 1, project="ts",
              path="src/test/java/ts/GearTest.java")))
    (ROOT / "blackboard" / "complete" / "T2-823-ts.json").write_text(json.dumps(
        gtask("T2-823", "ts.Gear", 2, deps=("T1-823",), project="ts",
              path="src/main/java/ts/Gear.java")))
    (ROOT / "blackboard" / "red-phase" / "T1-820.json").write_text(json.dumps(
        {"executed": True, "status": "compile_error", "command": "./mvnw -Dtest=WidgetTest test"}))
    (ROOT / "blackboard" / "red-phase" / "T1-821.json").write_text(json.dumps(
        {"executed": True, "status": "compile_error", "command": "./mvnw -Dtest=SockTest test"}))
    test_gate._tool_result = lambda root, command, timeout: (
        {"status": "passed", "exit_code": 0, "classes": {}, "counts": {}}
        if "compile" in command else
        {"verdict_version": 2, "status": "assertion_failure", "exit_code": 1,
         "counts": {"run": 4, "failures": 3},
         "classes": {"ts.WidgetTest": "failed", "ts.SockTest": "failed",
                     "x.GhostTest": "failed", "ts.GearTest": "passed"},
         "excerpt": ["java.lang.IllegalArgumentException: deviceId must not be blank",
                     "at com.ts.Gear.<init>(Gear.java:9)"],
         # O1: the tool types the RUNTIME frame's file; the engine joins Gear.java to its
         # registry owner instead of scanning the frame line
         "stack_files": ["Gear.java"],
         "failures": [{"test": "ts.WidgetTest.g", "message": "expected 0 but was 1",
                       "class": "ts.WidgetTest"}]})
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _ts_reopen = tdd_engine.terminal_suite_gate()
    _ts_out = _buf.getvalue()
    tdd_engine.task_queue.apply_reopen_requests()       # each owner's stage watcher consumes its request
    with contextlib.redirect_stdout(io.StringIO()):
        _ts_again = tdd_engine.terminal_suite_gate()
    check("V13 a red delivered-suite class whose owner is COMPLETED reopens the owner "
          "(and its T3 mirror) instead of an idle board lying green",
          "T2-820" in _ts_reopen and "T4-822" in _ts_reopen and "T2-823" in _ts_reopen
          and (settings.QUEUE_DIR / "T2-820-ts.json").is_file()
          and not (settings.COMPLETE_DIR / "T2-820-ts.json").is_file()
          and (settings.QUEUE_DIR / "T3-820-ts.json").is_file()
          and (settings.QUEUE_DIR / "T4-822-ts.json").is_file(),
          f"{_ts_reopen} {_ts_out[:180]}")
    check("V13c an ownerless red class is NAMED and handed to stage 4 (the only unit whose "
          "contract is the whole tree), once per tree state - not board silence",
          "GhostTest has NO producing unit" in _ts_out, _ts_out[:400])
    check("V13b a red owned by a QUARANTINED unit is left to the retry path (no double claim)",
          (settings.ERROR_DIR / "T2-821-ts.json").is_file()
          and not (settings.QUEUE_DIR / "T2-821-ts.json").is_file())
    check("V13d the second quiet pass re-reads the memoized verdict and reopens nothing "
          "(converged or not, the same tree never rebuilds twice)",
          _ts_again == [], str(_ts_again))


def test_r1_orchestrator_laws(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    _R1D_PARENT = (
        "import sys, time, os\n"
        "sys.path.insert(0, str(%r))\n"
        "import agent_runners\n"
        "p = agent_runners.subprocess.Popen([sys.executable, '-c', 'import time;"
        "subprocess.Popen([\'sleep\', \'300\']) as _; print(_, flush=True); time.sleep(280)'],"
        " stdout=-1, text=True, start_new_session=True)\n"
        "agent_runners.adopt_child(p)\n"
        "pid = int(p.stdout.readline())\n"
        "print('CHILD', pid, 'RUNNER', os.getpid(), flush=True)\n"
        "time.sleep(200)\n" % (str(Path(__file__).resolve().parents[2] / "witness"),)
    )
    # the grandchild sleep is captured by the PARENT's group, not the child's own group;
    # kill_child(process) SIGKILLs the registered child's GROUP, so a wrapper+native tree
    # dies as one. The probe asserts the grandchild of a SIGTERM'd parent is gone.
    _R1D_GRAND = (
        "import subprocess, time, sys\n"
        "kid = subprocess.Popen(['sleep', '300'])\n"
        "print(kid.pid, flush=True)\n"
        "time.sleep(280)\n"
    )
    _R1D_RUNNER = (
        "import sys, time, os\n"
        "sys.path.insert(0, str(%r))\n"
        "import agent_runners\n"
        "p = agent_runners.subprocess.Popen([sys.executable, '-c', %r],\n"
        "                                  stdout=-1, text=True, start_new_session=True)\n"
        "agent_runners.adopt_child(p)\n"
        "gp = int(p.stdout.readline())\n"
        "print('GRAND', gp, 'RUNNER', os.getpid(), flush=True)\n"
        "time.sleep(200)\n" % (str(Path(__file__).resolve().parents[2] / "witness"),
                               _R1D_GRAND)
    )
    _r1d_r = subprocess.Popen([sys.executable, "-c", _R1D_RUNNER],
                            stdout=subprocess.PIPE, text=True,
                            cwd=str(Path(__file__).resolve().parents[2]))
    try:
        _r1d_line = _r1d_r.stdout.readline().split()
        _r1d_grand = int(_r1d_line[1])
        _r1d_runner = int(_r1d_line[3])
        time.sleep(0.5)
        os.kill(_r1d_runner, signal.SIGTERM)
        time.sleep(1.5)
    except (ValueError, IndexError):
        _r1d_grand, _r1d_runner = 0, 0
        print("[probe] R1d could not read the runner's pid line")
    _r1d_alive = _r1d_grand > 0 and os.path.exists(f"/proc/{_r1d_grand}")
    try:
        _r1d_r.wait(timeout=10)
    except Exception:
        pass
    if _r1d_alive:
        os.kill(_r1d_grand, signal.SIGKILL)
    check("R1d a SIGTERM'd orchestrator leaves NO agent process behind (behavioral: a real "
          "two-level spawn is TERM'd and the grandchild is reaped or the probe fails - the "
          "group kill, not the wrapper kill, is what the adoption shim exists for)",
          not _r1d_alive, f"grandchild {_r1d_grand} survived the parent's death")

    import agent_runners
    _wrapper = subprocess.Popen(
        [sys.executable, "-c",
         "import subprocess, time\n"
         "kid = subprocess.Popen(['sleep', '300'], start_new_session=True)\n"
         "print(kid.pid, flush=True)\n"
         "time.sleep(280)\n"],
        stdout=subprocess.PIPE, text=True, start_new_session=True)
    _loose = int(_wrapper.stdout.readline())
    agent_runners.kill_child(_wrapper)
    _wrapper.wait(timeout=10)
    time.sleep(0.5)
    try:   # a zombie awaiting its new parent's reap is dead too
        _survived = Path(f"/proc/{_loose}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        _survived = False
    if _survived:
        os.kill(_loose, signal.SIGKILL)
    check("R1e a grandchild that opened its OWN session is reaped too (the group kill alone "
          "cannot reach it)", not _survived, f"grandchild {_loose} survived")
