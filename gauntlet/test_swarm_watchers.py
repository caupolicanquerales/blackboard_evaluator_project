"""test_swarm_agents - the distributed-watcher gauntlet (ADR-002).

Three families:
  W  wake predicates of the real agents, judged against a TEMP copy of the live
     plan artifacts with the settings paths redirected: silence when the board
     satisfies an obligation, firing when it does not, and dependency
     PROPAGATION (break the map, and strategy must stay silent - upstream
     unmet means downstream never wakes, with no scheduler told so);
  M  _lib mechanics under stubbed sessions: one claim per work key across two
     live instances, attempts ceiling -> park, fact move -> unpark + fresh run;
  G design guards: agents import the law and _lib, never each other; _lib
     carries no phase identifiers; watchers/board.py hosts only the two writer
     verbs - if any of these fails, the centralization is back.

No model session runs here: _session is stubbed everywhere it could fire.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

TMP = Path(tempfile.mkdtemp(prefix="swarmagents-"))
BOARD = TMP / "blackboard"
BOARD.mkdir(parents=True)
os.environ["SWARM_BOARD_DIR"] = str(BOARD)
sys.path.insert(0, str(REPO / "watchers"))
import _lib  # noqa: E402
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
           "agent-ai-architect": "Ai"}
_SHORT = {"domain-boundary-discovery-specialist": "discovery",
          "domain-context-mapping-specialist": "mapping",
          "agent-strategy-architect": "strategy", "agent-database-architect": "database",
          "agent-security-architect": "security", "agent-performance-architect": "performance",
          "agent-ai-architect": "ai"}
agents = {_SHORT[name]: getattr(importlib.import_module(name), cls)()
          for name, cls in MODULES.items()}

_n = _f = 0


def check(name, cond, detail=""):
    global _n, _f
    _n += 1
    if not cond:
        _f += 1
    print(f" {'PASS' if cond else 'FAIL'} {name}" + ("" if cond else f"  [{detail}]"))


def sweep_parks():
    for p in (BOARD / "parked").glob("*.json"):
        p.unlink()
    for p in (BOARD / "swarm-attempts").glob("*.json"):
        p.unlink()


# --- W: wake predicates on the lawful board -----------------------------------
sweep_parks()
wakes = {name: ag.wake() for name, ag in agents.items()}
check("W1 a complete lawful plan board wakes NOTHING: the artifacts ARE the "
      "records, no dispatcher exists to hand out done-status, and seven idle "
      "watchers cost zero sessions",
      all(w == [] for w in wakes.values()), str(wakes))

maps = sorted((BOARD / "context-map").glob("*.json"))
saved = {p: p.read_bytes() for p in maps}
for p in maps:
    p.unlink()
w_wake = {"mapping": agents["mapping"].wake(), "strategy": agents["strategy"].wake(),
          "security": agents["security"].wake()}
check("W2 deleting the context maps wakes mapping, and the removal PROPAGATES by "
      "predicate alone: strategy and security, whose obligations begin at a "
      "lawful map, stay silent with nobody telling them the upstream moved",
      w_wake["mapping"] == ["maps"] and w_wake["strategy"] == []
      and w_wake["security"] == [], str(w_wake))
for p, b in saved.items():
    p.write_bytes(b)

spec = BOARD / "complete" / "security-spec-ai-chat-agent.json"
backup_sec = spec.read_bytes()
spec.unlink()
check("W3 a missing security spec wakes security with the DOMAIN SLUG as its "
      "work key: per-domain fan-out lives in the agent's own predicate",
      agents["security"].wake() == ["ai-chat-agent"])
spec.write_bytes(backup_sec)

slice_file = BOARD / "domain" / "domain-boundary-ai-chat-agent.json"
data = json.loads(slice_file.read_text(encoding="utf-8"))
undirected = json.loads(json.dumps(data))
undirected["ai_directive"] = {"required": False,
                              "quote": data["ai_directive"]["quote"],
                              "source": "description"}
spec_ai = BOARD / "complete" / "ai-spec-ai-chat-agent.json"
backup_ai = spec_ai.read_bytes()
slice_file.write_text(json.dumps(undirected), encoding="utf-8")
spec_ai.unlink()
check("W4 with the directive no longer required, the ai watcher stays silent "
      "even with its spec deleted: the phase skips by the agent's OWN "
      "obligation - the directive is the waiver, not a scheduler branch",
      agents["ai"].wake() == [])
slice_file.write_text(json.dumps(data), encoding="utf-8")
check("W4b the same watcher WAKES the moment the directed slice lacks its spec: "
      "the predicate reads the board live, and the flip needs no event bus",
      agents["ai"].wake() == ["ai-chat-agent"],
      "ai wake failed")
spec_ai.write_bytes(backup_ai)
check("W4-selftest the W-suite is discriminating, not decorative: the same "
      "agent objects that fired real wakeups return to silence now the board "
      "is lawful again (a permanently-silent wake() would pass W1 by accident)",
      agents["mapping"].wake() == [] and agents["security"].wake() == []
      and agents["ai"].wake() == [])

# --- W5: the backend INDICATION. A watcher must state which profile tree starts
#         its agent; nothing resolves by silent default. github ->
#         .github/agents/<id>.agent.md (launch label = frontmatter name), opencode
#         -> .opencode/agents/<id>.md (launch label = the agent id). A missing
#         profile refuses BEFORE the first billed call with the exact path tried.
for _name in MODULES:
    _src = (REPO / "watchers" / f"{_name}.py").read_text()
    check(f"W5.{_name} declares its backend in the file (no implicit default)",
          'backend = "github"' in _src or 'backend = "opencode"' in _src)
_d = agents["discovery"]
_label, _path = _d.profile_source()
check("W5b github backend resolves the agent id to its .github profile file and the "
      "frontmatter launch name",
      _label == "Domain Boundary Discovery Specialist"
      and str(_path).endswith(".github/agents/domain-boundary-discovery-specialist.agent.md"),
      f"{_label} {_path}")
_d.__dict__["backend"] = "opencode"  # simulates --backend / SWARM_BACKEND precedence
_label2, _path2 = _d.profile_source()
check("W5c the SAME watcher on the opencode backend points at the .opencode tree "
      "(agent id as label) - one indication, two possible homes, never ambiguous",
      _label2 == "domain-boundary-discovery-specialist"
      and str(_path2).endswith(".opencode/agents/domain-boundary-discovery-specialist.md"),
      f"{_label2} {_path2}")
_d.__dict__["backend"] = "github"
_d.target_agent = "no-such-agent-xyz"
_bad, _why = _d.profile_source()
check("W5-selftest a missing profile REFUSES with the exact path it looked for - "
      "the indication is checked, not decorative (a resolver that always passed "
      "would make W5b/c meaningless)",
      _bad is None and "no-such-agent-xyz" in str(_why) and ".agent.md" in str(_why),
      str(_why)[:140])
_d.target_agent = "domain-boundary-discovery-specialist"

# --- W6: upstream-readiness is an EXISTENCE test, not a vacuous pass
#         (2026-12-02 live: a new-slug slice without strategy made security,
#         performance and AI wake - ddd.validate_strategy returns None for a
#         MISSING file, so "not refused" is not "ready"; the old pipeline was
#         saved only because its slugs came from strategy files themselves).
strat = BOARD / "complete" / "execution-strategy-ai-chat-agent.json"
backup_strat = strat.read_bytes()
sec_f = BOARD / "complete" / "security-spec-ai-chat-agent.json"
perf_f = BOARD / "complete" / "performance-spec-ai-chat-agent.json"
ai_f = BOARD / "complete" / "ai-spec-ai-chat-agent.json"
saved = {f: f.read_bytes() for f in (sec_f, perf_f, ai_f)}
strat.unlink()
for f in (sec_f, perf_f, ai_f):
    f.unlink()
wakes = {"strategy": agents["strategy"].wake(), "database": agents["database"].wake(),
         "security": agents["security"].wake(), "performance": agents["performance"].wake(),
         "ai": agents["ai"].wake()}
check("W6 with no strategy file on disk: the STRATEGY watcher wakes (its own artifact "
      "is the obligation) while every downstream watcher stays SILENT even with specs "
      "absent - readiness is upstream EXISTENCE + validity, never the absence of a "
      "refusal (the ordering the board must enforce agent-by-agent)",
      wakes == {"strategy": ["strategies"], "database": [], "security": [],
                "performance": [], "ai": []},
      str(wakes))
strat.write_bytes(backup_strat)
check("W6b the same watchers WAKE the moment the strategy exists and is lawful, with "
      "specs still missing (discriminating: W6 passed on absence, not on breakage)",
      agents["strategy"].wake() == []
      and agents["security"].wake() == ["ai-chat-agent"]
      and agents["performance"].wake() == ["ai-chat-agent"]
      and agents["ai"].wake() == ["ai-chat-agent"])
for f, b in saved.items():
    f.write_bytes(b)

# --- M: _lib mechanics under stubbed sessions ----------------------------------
(TMP / "watchme.md").write_text("v1")


class _Twin(_lib.Agent):
    role = "twin"
    max_attempts = 3

    def __init__(self):
        self.ran = []
        self.fail = True

    def wake(self):
        return ["job"]

    def facts(self, key):
        return {"seed": _lib.sha256(TMP / "watchme.md")}

    def brief(self, key):
        return "stub-message"

    def gate(self, key):
        return None if (TMP / "done.flag").is_file() else "flag not written"

    def _session(self, message, key=None):
        self.ran.append(message)
        if not self.fail:
            (TMP / "done.flag").write_text("ok")
        return (True, "stub")


a, b = _Twin(), _Twin()
threads = [threading.Thread(target=x.run_once, kwargs={"verbose": False}) for x in (a, b)]
[o.start() for o in threads]
[o.join() for o in threads]
check("M1 two live instances of the SAME agent, one work key: exactly one "
      "session ran - the O_EXCL lock IS the claim, the loser skips the tick "
      "without error, retry or coordination traffic",
      len(a.ran) + len(b.ran) == 1, f"a={len(a.ran)} b={len(b.ran)}")

sweep_parks()
a.ran.clear()
ticks = [a.run_once(verbose=False) for _ in range(4)]
attempts = json.loads((BOARD / "swarm-attempts" / "twin.job.json").read_text())
check("M2 a failing obligation burns exactly max_attempts sessions and parks: "
      "the ceiling is a file, so it also holds across process restarts - and "
      "the tick after the park runs NO session at all",
      attempts["attempts"] == a.max_attempts
      and (BOARD / "parked" / "twin.job.json").is_file()
      and len(a.ran) == a.max_attempts
      and ticks[-1] == [("job", "parked")],
      f"attempts={attempts} ran={len(a.ran)} last={ticks[-1]}")

(TMP / "watchme.md").write_text("v2 - the re-plan moved the bytes")
a.fail = False
before = len(a.ran)
out = a.run_once(verbose=False)
check("M3 a fact change OPENS the park by itself: the next tick runs again with "
      "a fresh attempt budget, and the satisfied gate lands DONE (§1.4's "
      "anti-storm rule, now expressed entirely as file state)",
      out == [("job", "done")] and not (BOARD / "parked" / "twin.job.json").is_file()
      and len(a.ran) == before + 1, str(out))

# --- G: design guards (the coupling this redesign exists to kill) --------------
agent_src = {p.name: p.read_text(encoding="utf-8") for p in (REPO / "watchers").glob("*.py")}
_import_re = re.compile(r"^\s*(?:import|from)\s+(?:agents\.)?(\w+)", re.M)
cross = []
for name, src in agent_src.items():
    if name == "_lib.py":
        continue
    own = name.removesuffix(".py")
    imported = _import_re.findall(src)
    for mod in imported:
        if mod in MODULES and mod != own:
            cross.append(f"{name} imports {mod}")
check("G1 no agent imports another agent: order cannot hide in an import graph "
      "because there is no graph - each process states only its own obligation",
      not cross, str(cross))
check("G1b every agent uses the shared mechanics (_lib) and only the law "
      "library beyond it: the single seam agents may lean on",
      all("import _lib" in src for name, src in agent_src.items() if name != "_lib.py"))

lib_src = agent_src["_lib.py"]
check("G2 _lib is pure mechanics: it references no role identifier from "
      "settings and no pipeline vocabulary - adding an agent must never touch "
      "this file, or the center grew back",
      not any(token in lib_src for token in
              ("DISCOVERY_AGENT", "MAPPING_AGENT", "ARCHITECT_STRATEGY_AGENT",
               "DATABASE_AGENT", "SECURITY_AGENT", "PERFORMANCE_AGENT", "AI_AGENT",
               "pipeline", "phase", "stage")),
      "phase knowledge leaked into _lib")

board_src = agent_src["board.py"]
check("G3 watchers/board.py hosts the writer verbs ONLY: no --watch, --parallel, "
      "--limit, --replan, --plan-only - the driving flags lost their home "
      "because nothing central drives anymore",
      "--lint" in board_src and "--emit" in board_src
      and not any(flag in board_src for flag in
                  ("--watch", "--parallel", "--limit", "--replan", "--plan-only")))
r_bad = subprocess.run([sys.executable, str(REPO / "watchers" / "board.py"),
                        "--lint", str(TMP / "definitely-missing.json")],
                       capture_output=True, text=True)
check("G3b the writer CLI is real, not a stub: --lint on a missing file exits "
      "nonzero with an ERR line (the lint contract the carriers quote)",
      r_bad.returncode != 0 and "ERR" in r_bad.stdout, f"{r_bad.returncode} {r_bad.stdout[:120]}")

# --- G4: the header is a DATA SLIP. The profile carries identity, law, scope and
#         budget; the session store carries attribution (agent_of_session). If a
#         future edit re-prose's the header, it is rebuilding the second system
#         prompt - the exact saturation this pass removed.
import inspect  # noqa: E402
import importlib  # noqa: E402
import session_audit  # noqa: E402  (the law tree is on sys.path via _lib)


def _classify_by_store():
    role, _unit = session_audit.classify("DOMAIN: demo\nWRITE: x.json",
                                         agent_name="Blackboard Security Architect")
    legacy, _ = session_audit.classify("You are the blackboard security architect for "
                                       "this repository. Run your workflow...")
    return role == "security" and legacy == "security"


PROSE = ("You are the ", "Finish by reporting", "The witness", "profile is your",
         "SCOPE:", "TOOL BUDGET", "Budget <=")
for _name in MODULES:
    _mod = importlib.import_module(_name)
    _srcf = inspect.getsource(_mod.build_brief)
    check(f"G4.{_name} build_brief returns a data slip: identity/law/scope/budget "
          "prose is ALL in the profile (system prompt), attribution is the store's "
          "job - the header only names the working set",
          not any(p in _srcf for p in PROSE)
          and any(k in _srcf for k in ("DOMAIN", "SEED:", "READ FOLDER", "DOMAINS")))
check("G4b the profiles carry the law the headers dropped: the security profile states "
      "the risk-register vocabulary, and the strategy profile states the route JOIN "
      "AUTHORITY and the scaffold intent law (moved from the old task messages)",
      "accepted:" in (REPO / ".github/agents/agent-security-architect.agent.md").read_text()
      and "route JOIN AUTHORITY" in (REPO / ".github/agents/agent-strategy-architect.agent.md").read_text()
      and "Scaffold facts" in (REPO / ".github/agents/agent-strategy-architect.agent.md").read_text()
      and all("route JOIN AUTHORITY" in (REPO / d / ("agent-strategy-architect" + s)).read_text()
              for d, s in ((".github/agents", ".agent.md"), (".opencode/agents", ".md"))))
check("G4c the shared session-scope clause sits in EVERY plan-role profile, BOTH "
      "mirrors, byte-identical bodies: skills by name once; no reads of the engine "
      "tree or other agents' records; no git; writer scripts run, never read (this "
      "was the message's discipline tail; a profile without it means the next edit "
      "puts the tail back into the header)",
      all("## Session scope" in (REPO / d / f).read_text()
          for d, s in ((".github/agents", ".agent.md"), (".opencode/agents", ".md"))
          for f in [n + s for n in ("domain-boundary-discovery-specialist",
                                    "domain-context-mapping-specialist",
                                    "agent-strategy-architect", "agent-database-architect",
                                    "agent-security-architect", "agent-performance-architect",
                                    "agent-ai-architect")])
      and all((REPO / ".github/agents" / (n + ".agent.md")).read_text().split("---", 2)[2].strip()
              == (REPO / ".opencode/agents" / (n + ".md")).read_text().split("---", 2)[2].strip()
              for n in ("domain-boundary-discovery-specialist", "domain-context-mapping-specialist",
                        "agent-strategy-architect", "agent-database-architect",
                        "agent-security-architect", "agent-performance-architect",
                        "agent-ai-architect")))
check("G4d attribution comes from the store, not the prose: session_audit.classify "
      "maps the recorded agentDisplayName to a role, so a header that never says who "
      "the agent is still costs-audit-tracks (historic message markers keep working)",
      _classify_by_store())

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nSWARM-WATCHERS SUITE: {_n - _f}/{_n}")
print(f"   FAILED: {'none' if _f == 0 else str(_f) + ' case(s)'}")
sys.exit(1 if _f else 0)
