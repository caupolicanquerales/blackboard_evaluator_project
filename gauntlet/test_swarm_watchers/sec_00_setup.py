for d in _lib.BOARD_DIRS:
    d.mkdir(parents=True, exist_ok=True)

import settings  # noqa: E402
settings.ROOT = TMP
settings.BLACKBOARD = BOARD
settings.QUEUE_DIR = BOARD / "queue"
settings.COMPLETE_DIR = BOARD / "complete"
settings.ERROR_DIR = BOARD / "error"
settings.DOMAIN_DIR = BOARD / "domain"
settings.CONTEXT_MAP_DIR = BOARD / "context-map"
settings.RED_PHASE_DIR = BOARD / "red-phase"
settings.ATTEMPTS_DIR = BOARD / "attempts"
settings.PROJECTS_DIR = TMP / "projects"
settings.SEED_DIR = TMP / "seed"
# the planning scratch channel too, or a draft this suite writes lands on the
# machine's /tmp/tasks where the next run (or the next project) will find it
settings.TMP_BASE = TMP / "scratch"
# The generated-project root is the ONE working-set member this suite did not isolate, so a
# delivery gate here answered from whichever world had patched workspace.project_root_for
# last (2026-12-03, combined runs only): W0's planner asked whether the declared migrations
# were on disk, found ANOTHER module's delivered fixture SQL, its "storage not delivered"
# blocker vanished and the planner woke early. Isolated runs cannot see this at all - which
# is exactly why it survived until a shuffle caught it. Same law as the settings above: a
# suite that reads a path owns that path.
import workspace as _ws_isolate
_saved_project_root_for = _ws_isolate.project_root_for
_ws_isolate.project_root_for = lambda project: TMP / "proj" / project
for d in (settings.QUEUE_DIR, settings.COMPLETE_DIR, settings.ERROR_DIR,
          settings.DOMAIN_DIR, settings.CONTEXT_MAP_DIR, settings.PROJECTS_DIR,
          settings.SEED_DIR):
    d.mkdir(parents=True, exist_ok=True)

# HERMETIC fixtures (2026-12-02, after a live-board wipe incident proved that a
# test suite must never read - let alone depend on - the working board): the
# lawful plan facts are SNAPSHOTED in gauntlet/fixtures/, versioned with the
# tests. The live blackboard is untouchable from here.
SRC = REPO / "gauntlet" / "fixtures"
(BOARD / "domain").mkdir(parents=True, exist_ok=True)
(BOARD / "context-map").mkdir(parents=True, exist_ok=True)
shutil.copy(SRC / "domain-boundary-ai-chat-agent.json", BOARD / "domain")
shutil.copy(SRC / "context-map-ai-chat-agent.json", BOARD / "context-map")
for _name in ("execution-strategy", "security-spec", "performance-spec", "ai-spec"):
    shutil.copy(SRC / f"{_name}-ai-chat-agent.json", BOARD / "complete")
for _q in SRC.glob("T0-*-ai-chat-agent.json"):
    shutil.copy(_q, BOARD / "queue")
shutil.copytree(REPO / "seed", TMP / "seed", dirs_exist_ok=True)

import importlib  # noqa: E402
MODULES = {"domain-boundary-discovery-specialist": "Discovery",
           "domain-context-mapping-specialist": "Mapping",
           "agent-strategy-architect": "Strategy",
           "agent-database-architect": "Database",
           "agent-security-architect": "Security",
           "agent-performance-architect": "Performance",
           "agent-ai-architect": "Ai",
           "agent-container": "Container",
           "agent-planner-architect": "Planner"}
_SHORT = {"domain-boundary-discovery-specialist": "discovery",
          "domain-context-mapping-specialist": "mapping",
          "agent-strategy-architect": "strategy", "agent-database-architect": "database",
          "agent-security-architect": "security", "agent-performance-architect": "performance",
          "agent-ai-architect": "ai", "agent-container": "container",
          "agent-planner-architect": "planner"}
agents = {_SHORT[name]: getattr(importlib.import_module(name), cls)()
          for name, cls in MODULES.items()}

global _n, _f
_n = _f = 0


def check(name, cond, detail=""):
    global _n, _f
    _n += 1
    if cond:
        print(" PASS " + name)
        return
    _f += 1
    _fr = sys._getframe(1)   # the call site: a red line says where to look
    print(f" FAIL {name} [{Path(_fr.f_code.co_filename).name}:{_fr.f_lineno}]"
          f"  [{detail}]")


def sweep_parks():
    for p in (BOARD / "parked").glob("*.json"):
        p.unlink()
    for p in (BOARD / "swarm-attempts").glob("*.json"):
        p.unlink()
