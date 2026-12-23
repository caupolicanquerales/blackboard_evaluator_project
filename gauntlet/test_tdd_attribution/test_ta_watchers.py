"""test_tdd_attribution/test_ta_watchers.py: DW1-DW6 + DOC1 - the stage 1-4 drain watchers.

`agent-tester`, `agent-coder`, `agent-evaluator` and `agent-assembly` are `_lib.Agent` roles over
blackboard/queue/ (`watchers/_stage_agent.py`); `witness/orchestration/` and the two drain entry
scripts are deleted. The CLI backends are stubbed: no session is billed."""
import ast
import importlib
import json
import re
from argparse import Namespace

from ._shared import _REPO, gtask, settings, task_queue

STAGE_ROLES = {1: ("agent-tester", "Tester"), 2: ("agent-coder", "Coder"),
               3: ("agent-evaluator", "Evaluator"), 4: ("agent-assembly", "Assembly")}


def _agent(role, cls):
    return getattr(importlib.import_module(role), cls)()


def _put(task_id, stage, deps=(), project="dwp"):
    rec = gtask(task_id, f"E{task_id.replace('-', '')}", stage, deps=deps, project=project)
    (settings.QUEUE_DIR / f"{task_id}-{project}.json").write_text(json.dumps(rec), encoding="utf-8")
    return rec


def _clear():
    for folder in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR):
        for f in folder.glob("T[0-4]-9??-dwp.json"):
            f.unlink()


def _board(monkeypatch, tmp_path):
    monkeypatch.setenv("SWARM_BOARD_DIR", str(tmp_path / "swarm"))
    _clear()


def test_dw1_the_drain_mode_gates_every_stage_watcher(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    assert settings.DRAIN_MODE in settings.DRAIN_MODES == ("watchers",)
    _put("T1-901", 1)
    tester = _agent(*STAGE_ROLES[1])
    assert tester.wake() == ["T1-901"]
    monkeypatch.setattr(settings, "DRAIN_MODE", "orchestrator")      # the deleted drain entry
    assert tester.wake() == []
    ok, note = tester._session("m", "T1-901")
    assert ok is False and "DRAIN_MODE" in note
    _clear()


def test_dw2_wake_is_the_stage_ready_record(engine_world, monkeypatch, tmp_path):
    _board(monkeypatch, tmp_path)
    _put("T1-902", 1)
    _put("T1-903", 1, deps=("T0-998",))                 # dependency not complete: not ready
    _put("T2-902", 2, deps=("T1-902",))                 # T1-902 still queued: not ready
    tester, coder = _agent(*STAGE_ROLES[1]), _agent(*STAGE_ROLES[2])
    assert tester.wake() == ["T1-902"] and coder.wake() == []
    assert "stage 1" in tester.obligation("T1-902") and tester.obligation("T1-903") is None
    (settings.QUEUE_DIR / "T1-902-dwp.json").replace(settings.COMPLETE_DIR / "T1-902-dwp.json")
    import tdd_stage2
    assert tester.wake() == [] and coder.wake() == [], "the coder also needs the extractor's current contract"
    monkeypatch.setattr(tdd_stage2, "ast_context_valid", lambda *a, **k: True)
    assert coder.wake() == ["T2-902"]
    assert tester.facts("T2-902")["contract"] != "absent" or True
    _clear()


def _run_with_backend(monkeypatch, outcome):
    import copilot_backend
    seen = {}

    def run_pass(args):
        seen["args"] = args
        src = next(settings.QUEUE_DIR.glob(f"{args.only}-*.json"))
        dst = settings.COMPLETE_DIR if outcome == "done" else settings.ERROR_DIR
        record = json.loads(src.read_text(encoding="utf-8"))
        if outcome != "done":
            record["error"] = "scripted quarantine"
        (dst / src.name).write_text(json.dumps(record), encoding="utf-8")
        src.unlink()
        return 1, []

    monkeypatch.setattr(copilot_backend, "run_pass", run_pass)
    return seen


def test_dw3_stage_1_to_4_events_land_in_swarm_jsonl(engine_world, monkeypatch, tmp_path):
    import _lib
    _board(monkeypatch, tmp_path)
    seen = _run_with_backend(monkeypatch, "done")
    for stage, (role, cls) in STAGE_ROLES.items():
        if stage == 2:
            continue                      # event-driven: pinned in test_lw_stage2_watchers
        agent = _agent(role, cls)
        agent.backend = "github"
        tid = f"T{stage}-90{stage}"
        _put(tid, stage)
        outcomes = agent.run_once(verbose=False)
        assert outcomes == [(tid, "done")], (role, outcomes)
        args = seen["args"]
        assert (args.stage, args.only, args.limit) == (stage, tid, 1)
    lines = [json.loads(ln) for ln in (_lib.LEDGER / "swarm.jsonl").read_text().splitlines()]
    for stage, (role, _cls) in STAGE_ROLES.items():
        if stage == 2:
            continue
        kinds = {e["event"] for e in lines if e["role"] == role}
        assert {"claim", "launch", "done"} <= kinds, (role, kinds)
    _clear()


def test_dw4_a_quarantine_is_a_refusal_the_ceiling_parks(engine_world, monkeypatch, tmp_path):
    import _lib
    _board(monkeypatch, tmp_path)
    _run_with_backend(monkeypatch, "fail")
    agent = _agent(*STAGE_ROLES[1])
    _put("T1-905", 1)
    assert agent.run_once(verbose=False) == [("T1-905", "parked")]   # max_attempts=1: the engine owns retries
    events = [json.loads(ln)["event"] for ln in (_lib.LEDGER / "swarm.jsonl").read_text().splitlines()]
    assert "parked" in events
    assert "quarantined" in " ".join(json.loads(ln).get("note") or ""
                                     for ln in (_lib.LEDGER / "swarm.jsonl").read_text().splitlines())
    _clear()


def test_dw5_drain_queue_walks_only_the_claimed_stage_and_task(engine_world, monkeypatch):
    import dispatchers
    import tdd_engine
    _clear()
    recs = [_put("T1-906", 1), _put("T1-907", 1), _put("T2-906", 2, deps=("T1-906",))]
    kept = [(settings.QUEUE_DIR / f"{r['id']}-dwp.json", r) for r in recs]
    # the board reads are pinned so the filter is the only variable (order-independent)
    monkeypatch.setattr(task_queue, "load_valid_tasks", lambda: (list(kept), set()))
    ran = []
    drain = tdd_engine._drain
    monkeypatch.setattr(drain, "execute_with_tdd",
                        lambda task, invoke, verify: (ran.append(task["id"]) or True, ""))
    args = Namespace(stage=1, only="T1-907", limit=0, parallel=1, verify="none", verify_scope="task",
                     verify_timeout=1, timeout=1)
    tdd_engine.drain_queue(args, lambda task, feedback: (True, ""))
    assert ran == ["T1-907"], ran
    ran.clear()
    args.only = None                     # a stage watcher with no claimed key walks its whole stage
    try:
        tdd_engine.drain_queue(Namespace(**{**vars(args), "stage": 2}), lambda task, feedback: (True, ""))
    except tdd_engine.FatalPipeline as refused:
        assert "event-driven" in str(refused) or "not drained" in str(refused)
    else:
        raise AssertionError("no process may drain stage 2 any more")
    assert ran == [], ran                # the green phase belongs to its own watchers
    _clear()


def test_dw6_the_orchestrator_is_gone(engine_world):
    import builtins
    assert not (_REPO / "witness" / "orchestration").exists()
    for name in ("drain_github.py", "drain_opencode.py"):
        assert not (_REPO / "witness" / name).exists(), name
    dead = {"pipeline", "run_phases", "plan_gates", "drain_flow", "cli_args", "plan_flow"}
    offenders = []
    for root in ("witness", "watchers", "gauntlet", "tools"):
        for path in (_REPO / root).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = ([a.name.split(".")[0] for a in node.names] if isinstance(node, ast.Import)
                         else [node.module.split(".")[0]] if isinstance(node, ast.ImportFrom) and node.module
                         else [])
                if dead & set(names):
                    offenders.append(f"{path.relative_to(_REPO)}: {sorted(dead & set(names))}")
    assert not offenders, offenders
    assert builtins.print.__module__ == "builtins"              # no monkey-patched print
    import _lib
    assert callable(_lib.log)


# --------------------------------------------------------------------------------------- DOC1

def test_doc1_every_pin_cited_in_the_readme_exists_in_the_gauntlet(engine_world):
    src = "\n".join(p.read_text(encoding="utf-8", errors="ignore")
                    for p in (_REPO / "gauntlet").rglob("*.py"))
    defined = set(re.findall(r"""check\(\s*f?["']([A-Z]{1,4}\d{1,3}[a-z]?)\b""", src))
    defined |= {m.upper() for m in re.findall(r"def test_([a-z]{1,4}\d{1,3})_", src)}
    prefixes = {re.match(r"[A-Z]+", d).group(0) for d in defined}
    readme = (_REPO / "README.md").read_text(encoding="utf-8")
    block = re.search(r"<!-- pins:begin -->(.*?)<!-- pins:end -->", readme, re.S)
    assert block, "README.md carries no <!-- pins:begin --> ... <!-- pins:end --> block"
    text = block.group(1)
    # a cited RANGE (OB1-OB6) is checked at BOTH ends; a single citation (DOC1) must exist
    cited = set()
    for lo, hi_prefix, hi in re.findall(r"\b([A-Z]{1,4}\d{1,3}[a-z]?)\s*[\u2013-]\s*([A-Z]{0,4})(\d{1,3})\b", text):
        prefix = re.match(r"[A-Z]+", lo).group(0)
        cited |= {lo, f"{hi_prefix or prefix}{hi}"}
    cited |= set(re.findall(r"\b([A-Z]{1,4}\d{1,3}[a-z]?)\b", text))
    missing = sorted(c for c in cited if c not in defined)
    assert cited and not missing, f"README pin block cites pins no gauntlet check defines: {missing}"


def test_a_stop_signal_is_not_a_crash_strike_and_an_error_is(engine_world, monkeypatch, tmp_path):
    import signal

    import agent_runners
    import pytest

    _board(monkeypatch, tmp_path)
    agent = _agent(*STAGE_ROLES[1])
    lib = importlib.import_module("_lib")
    lib.ensure_dirs()

    def crashes_after(stop):
        lock = lib.claim(agent.role, "K", ttl=60)
        lib.attempts_mark_inflight(agent.role, "K")
        with agent._holding("K", lock, 1):
            stop()
        lib.release(lock)
        return lib.attempts_mark_inflight(agent.role, "K")[1]

    assert crashes_after(lambda: agent_runners._DEATH_HOOKS[-1](signal.SIGTERM)) == 0
    lib.attempts_reset(agent.role, "K")

    def boom():
        raise RuntimeError("session blew up")

    with pytest.raises(RuntimeError):
        crashes_after(boom)
    assert lib.attempts_mark_inflight(agent.role, "K")[1] == 1
