"""gauntlet_lib - the shared world every engine-gauntlet module boots against.

One class, one board: the monolithic suite shared module-level ROOT, CHECKS and
task factories across 375 checks; here the SAME state lives on an EngineWorld,
built once per session under a fresh temp dir (never the working board, which is
also why run_gauntlet digests blackboard/ around every
suite). The pytest fixture `engine_world` (conftest.py) hands it to each test;
mini_pytest resolves the same fixture name when real pytest is absent.

The world carries what the sections legitimately share: settings redirected, the
law tree imported, the two task factories. Everything else a section needs, the
section builds - modules are independent of EACH OTHER (run_gauntlet.py --shuffle
randomizes the module order to prove it); sections inside one module still carry
their state chain forward, bounded by the file instead of the whole gauntlet.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WITNESS = REPO / "witness"
if str(WITNESS) not in sys.path:
    sys.path.insert(0, str(WITNESS))
import settings  # noqa: E402  (the same module object EngineWorld redirects)


class EngineWorld:
    """A hermetic orchestrator world: tmp board + redirected settings + the law tree.

    Sections keep reading the same names they read for two years (ROOT, check,
    task, demand_verdict); what changed is their HOME: a session object instead
    of module globals, so the split modules are order-independent by
    construction, not by the id-band etiquette they used to share."""

    def __init__(self, root):
        self.ROOT = Path(root)
        self.CHECKS = []
        self.WHERE = {}          # index -> (file, line) of the check() call
        for d in ("blackboard/attempts", "blackboard/red-phase", "blackboard/ast-context",
                  "blackboard/coder-changes", "blackboard/weave-results",
                  "blackboard/queue", "blackboard/error",
                  "blackboard/gate-cache", "blackboard/parked", "proj/src"):
            (self.ROOT / d).mkdir(parents=True, exist_ok=True)
        (self.ROOT / "blackboard" / "complete").mkdir(parents=True, exist_ok=True)

        if str(WITNESS) not in sys.path:
            sys.path.insert(0, str(WITNESS))
        import settings
        settings.ROOT = self.ROOT
        settings.BLACKBOARD = self.ROOT / "blackboard"
        settings.QUEUE_DIR = self.ROOT / "blackboard" / "queue"
        settings.COMPLETE_DIR = self.ROOT / "blackboard" / "complete"
        settings.ERROR_DIR = self.ROOT / "blackboard" / "error"
        settings.CODER_CHANGES_DIR = self.ROOT / "blackboard" / "coder-changes"
        settings.WEAVE_RESULTS_DIR = self.ROOT / "blackboard" / "weave-results"
        settings.EVALUATE_RESULTS_DIR = self.ROOT / "blackboard" / "evaluate-results"
        settings.RED_PHASE_DIR = self.ROOT / "blackboard" / "red-phase"
        settings.AST_CONTEXT_DIR = self.ROOT / "blackboard" / "ast-context"
        settings.ATTEMPTS_DIR = self.ROOT / "blackboard" / "attempts"
        settings.GATE_CACHE_DIR = self.ROOT / "blackboard" / "gate-cache"
        settings.DOMAIN_DIR = self.ROOT / "blackboard" / "domain"
        settings.CONTEXT_MAP_DIR = self.ROOT / "blackboard" / "context-map"
        settings.SEED_DIR = self.ROOT / "seed"
        settings.SEED_DIR.mkdir(parents=True, exist_ok=True)
        # the planning scratch channel: a SIBLING of the world root, so the law "the digest
        # lives outside the repo" still holds, and unique per boot, so two worlds (a parallel
        # worker, a rerun) can never share a slug-keyed digest or draft.
        settings.TMP_BASE = self.ROOT.parent / (self.ROOT.name + "-tmp")
        settings.TMP_BASE.mkdir(parents=True, exist_ok=True)
        self.TMP = settings.TMP_BASE

        import attempt_ledger
        import ddd
        import dispatchers
        import prompts
        import status
        import task_queue
        import tasks
        import tdd_engine
        import test_gate
        import workspace

        # A project root INSIDE this world, and restorable: a patch that
        # outlives `teardown()` would make a later module's delivery gate answer from this world's
        # fixture tree - or from its corpse. Every suite that drives a delivery gate must own
        # the same seam for its own duration; a module that only redirects `settings` still
        # inherits whoever patched last.
        self._saved_project_root_for = workspace.project_root_for
        workspace.project_root_for = lambda project, _r=self.ROOT: _r / "proj"

        self.settings, self.attempt_ledger, self.ddd, self.dispatchers = (
            settings, attempt_ledger, ddd, dispatchers)
        self.prompts, self.status = prompts, status
        self.task_queue, self.tasks, self.tdd_engine = task_queue, tasks, tdd_engine
        self.test_gate, self.workspace = test_gate, workspace

    # --- the recorder the whole suite reports through ------------------------
    def check(self, name, cond, detail=""):
        ok = bool(cond)
        # Where the call came from, recorded ONLY to make a red line actionable.
        # This is not a source-text assertion: the suite still judges behaviour,
        # data and structure - it just says which line to open.
        try:
            frame = sys._getframe(1)
            self.WHERE[len(self.CHECKS)] = (Path(frame.f_code.co_filename).name,
                                            frame.f_lineno)
        except Exception:                       # pragma: no cover - diagnostics only
            pass
        self.CHECKS.append((name, ok))
        print(f" {'PASS' if ok else 'FAIL'} {name}" + ("" if ok else f"  [{detail}]"))
        return ok

    def failures(self, start=0):
        """Failed checks, each tagged with the file:line of its check() call.

        Deliberately NOT native asserts: a chained suite records every verdict and
        keeps going, so a red DG1 cannot hide DG2..DG6 (a stop-at-first-failure assert
        in a chained section silently deletes the rest of the section's coverage). The
        line tag gives the one thing asserts were supposed to add - where to look."""
        out = []
        for i in range(start, len(self.CHECKS)):
            name, ok = self.CHECKS[i]
            if not ok:
                where = self.WHERE.get(i)
                out.append(f"{name} [{where[0]}:{where[1]}]" if where else name)
        return out

    def teardown(self):
        # RESTORE FIRST: the project-root patch must stop pointing at this tree before the tree
        # is removed, or a module that runs later in the same process resolves its paths through
        # a deleted world.
        try:
            import workspace
            saved = getattr(self, "_saved_project_root_for", None)
            if saved is not None:
                workspace.project_root_for = saved
        except ImportError:
            pass
        shutil.rmtree(self.ROOT, ignore_errors=True)
        if getattr(self, "TMP", None):
            shutil.rmtree(self.TMP, ignore_errors=True)


def boot(prefix="gauntlet-engine"):
    base = Path("/tmp/opencode")
    if base.parent.is_dir():
        base.mkdir(parents=True, exist_ok=True)
        root = Path(tempfile.mkdtemp(prefix=prefix + "-", dir=str(base)))
    else:
        root = Path(tempfile.mkdtemp(prefix=prefix + "-"))
    return EngineWorld(root)


# --- the task factories the sections share (pure data builders) --------------
def task(tid="T2-001", export="com.x.Box", deps=("T1-001",), stage=2, **extra):
    base = {"id": tid, "stage": stage, "targetAgent": "agent-coder",
            "dependsOn": list(deps), "path": f"src/main/java/x/{export.split('.')[-1]}.java",
            "kind": "code", "layer": "domain", "feature": None, "export": export,
            "intent": "pin the surface", "project": "p"}
    base.update(extra)
    return base


def demand_verdict(demands, missing=(), status="compile_error"):
    # verdict contract v2: fixtures write what the TOOL writes
    return {"verdict_version": 2, "status": status, "exit_code": 1,
            "missing_symbols": list(missing),
            "member_demands": list(demands),
            "failures": [], "counts": {}, "excerpt": []}


def gtask(tid, export, stage, deps=(), intent="pin the surface", project="p", path=None,
          hints=None):
    # a fixture that types a namespace gets the location that namespace encodes (the
    # emit-tier layout law joins the two, so the harness states ONE story, not two)
    if path is None and isinstance(hints, dict) and str(hints.get("package") or "").strip():
        # a fixture that types a namespace gets the location that namespace encodes (the
        # emit-tier layout law joins the two, so the harness states ONE story, not two)
        package = str(hints["package"]).strip().strip(".").replace(".", "/")
        stem = str(export or "").rsplit("/", 1)[-1].rsplit(".", 1)[-1]
        path = f"src/main/java/{package}/{stem}.java"
    t = {"id": tid, "targetAgent": settings.STAGE_AGENTS[stage], "stage": stage,
         "dependsOn": list(deps), "path": path or f"src/main/java/x/{export}.java",
         "kind": settings.STAGE_KINDS[stage][0], "layer": "domain", "feature": None,
         "export": export, "intent": intent, "project": project}
    if hints is not None:
        t["ast_hints"] = hints
    return t


def load_fixture(name):
    """Read a versioned fixture (the hermetic plan facts) as parsed JSON."""
    return json.loads((REPO / "gauntlet" / "fixtures" / name).read_text(encoding="utf-8"))


def install_fixtures(world, slug="ai-chat-agent"):
    """Copy the domain's lawful plan facts into the world board: the same files
    the swarm suite snapshots, so the engine modules and the watcher modules
    judge one shared contract rather than two hand-tuned copies."""
    src = REPO / "gauntlet" / "fixtures"
    (world.ROOT / "blackboard" / "domain").mkdir(parents=True, exist_ok=True)
    (world.ROOT / "blackboard" / "context-map").mkdir(parents=True, exist_ok=True)
    shutil.copy(src / f"domain-boundary-{slug}.json", world.settings.DOMAIN_DIR)
    shutil.copy(src / f"context-map-{slug}.json", world.settings.CONTEXT_MAP_DIR)
    for prefix in ("execution-strategy", "security-spec", "performance-spec", "ai-spec"):
        shutil.copy(src / f"{prefix}-{slug}.json", world.settings.COMPLETE_DIR)
    for q in sorted(src.glob(f"T0-*-{slug}.json")):
        shutil.copy(q, world.settings.QUEUE_DIR)
