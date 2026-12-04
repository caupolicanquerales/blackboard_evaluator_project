"""test_agent_contracts - the REGISTRY layer: profiles, permissions, budgets and specs.

The old suite validated agents by scraping: exact prose phrases in .agent.md files,
deleted variable names in witness sources, per-spec copy-paste check blocks. Those
coupled tests to HOW things are written; a rename or a prompt reflow broke the
gauntlet without changing any behavior. This module validates DATA and PUBLIC
BOUNDARIES instead, and it is DYNAMIC by construction - adding, renaming or
misconfiguring any agent FAILS here without touching a line of test logic:

  1. header truth      - settings.agent_profiles_problems(), the launch preflight
  2. (budget prose parity was HERE; deleted 2026-12-03 by the rule of thumb:
         a stale number in a profile cannot corrupt the queue - enforcement is
         settings.call_budget, tested where it is used; prompt quality is the
         live benchmark's job: gauntlet/bench_live.py)
  3. permission truth  - each .opencode profile's write grants == the ROLE_WRITES
                         registry (deny-default, artifact-scoped; an unregistered
                         agent is RED, that is the point)
  4. mirror truth      - both trees carry every agent, bodies byte-identical
  5. rendered prompts  - build_brief / build_planner_prompt leave ZERO unresolved
                         {placeholder} tokens and no identity prose (judged on the
                         RENDERED slip, never on builder source)
  6. SpecContract suite- ONE parameterized pass over witness/spec_contracts.py:
                         absent/shell/closed-vocabulary/realization-leak/duty-closure
                         refusals, the open-question stop with wake/gate agreement,
                         facts coverage and --replan archival. A fourth spec agent
                         registers a contract + one fixture and is covered whole.
  7. driver stdout     - the one surviving planning verb (specs_and_tasks) refuses
                         by WATCHER, stops on open questions, and bills only the
                         planner wave - verified on rendered output (the behavioral
                         successors of the retired _phases_src greps).
"""

import importlib
import json
import re
import shutil
import subprocess
import sys

from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

_HERE = Path(__file__).resolve().parents[1]
_REPO = _HERE.parent
sys.path.insert(0, str(_REPO / "witness"))
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_REPO / "watchers"))

import settings
import pytest
import spec_contracts
import agent_profiles
import ddd

TREES = {".github": ".agent.md", ".opencode": ".md"}
FIXTURE_SLUG = "ai-chat-agent"
ROLE_WRITES = {
    "domain-boundary-discovery-specialist": {
        "edit_must_allow": ["blackboard/domain/domain-boundary-"],
        "edit_must_deny": ["blackboard/complete/", f"{settings.PROJECTS_SUBDIR}/", "witness/", "watchers/"],
    },
    "domain-context-mapping-specialist": {
        "edit_must_allow": None,   # maps ship through the writer carrier, not raw edit
        "edit_must_deny": ["blackboard/complete/", f"{settings.PROJECTS_SUBDIR}/", "witness/", "watchers/"],
    },
    "agent-strategy-architect": {
        "edit_must_allow": ["blackboard/complete/execution-strategy-", "/tmp/"],
        "edit_must_deny": [f"{settings.PROJECTS_SUBDIR}/", "witness/", "blackboard/complete/security-spec-",
                           "blackboard/complete/ai-spec-", "blackboard/complete/performance-spec-"],
    },
    "agent-database-architect": {
        "edit_must_allow": ["/tmp/", f"{settings.PROJECTS_SUBDIR}/"],   # drafts + the DDL migration scripts
        "edit_must_deny": ["witness/", "blackboard/complete/security-spec-",
                           "blackboard/complete/ai-spec-"],
    },
    "agent-security-architect": {
        "edit_must_allow": ["blackboard/complete/security-spec-"],
        "edit_must_deny": ["/tmp/tasks", f"{settings.PROJECTS_SUBDIR}/", "blackboard/queue", "witness/"],
    },
    "agent-performance-architect": {
        "edit_must_allow": ["blackboard/complete/performance-spec-"],
        "edit_must_deny": ["/tmp/tasks", f"{settings.PROJECTS_SUBDIR}/", "blackboard/queue", "witness/"],
    },
    "agent-ai-architect": {
        "edit_must_allow": ["blackboard/complete/ai-spec-"],
        "edit_must_deny": ["/tmp/tasks", f"{settings.PROJECTS_SUBDIR}/", "blackboard/queue", "witness/"],
    },
    "agent-planner-architect": {
        "edit_must_allow": ["/tmp/", "blackboard/complete/execution-strategy-"],
        "edit_must_deny": [f"{settings.PROJECTS_SUBDIR}/", "witness/", "blackboard/complete/security-spec-",
                           "blackboard/complete/ai-spec-", "blackboard/complete/performance-spec-"],
    },
    "agent-tester": {
        "edit_must_allow": None,
        "edit_must_deny": ["witness/", "watchers/", "blackboard/queue"],
    },
    "agent-coder": {
        "edit_must_allow": None,
        "edit_must_deny": ["witness/", "watchers/", "blackboard/queue"],
    },
    "agent-evaluator": {
        "edit_must_allow": None,
        "edit_must_deny": ["witness/", "watchers/", "blackboard/queue"],
    },
    "agent-assembly": {
        "edit_must_allow": None,
        "edit_must_deny": ["witness/", "watchers/", "blackboard/queue"],
    },
    "agent-container": {
        "edit_must_allow": None,   # the scaffold lands through the MCP generator, not edit
        "edit_must_deny": ["witness/", "watchers/", "blackboard/complete/"],
    },
}
def _profiles():
    out = []
    for tree, suffix in TREES.items():
        for path in sorted((_REPO / tree / "agents").glob("*" + suffix)):
            out.append((tree, path.name[:-len(suffix)], path))
    return out
def _frontmatter(path):
    text = path.read_text(encoding="utf-8")
    parts = text.split("---\n", 2)
    return (parts[1], parts[2] if len(parts) > 2 else "")
def _fields(path):
    import yaml
    header, body = _frontmatter(path)
    return (yaml.safe_load(header) or {}), body
def _board_for_prompts(w):
    board = w.ROOT / "contract-prompts"
    for name in ("complete", "domain", "context-map", "queue", "error"):
        (board / name).mkdir(parents=True, exist_ok=True)
    src = _REPO / "gauntlet" / "fixtures"
    for f in src.glob("*-ai-chat-agent.json"):
        dst = (board / "complete" if f.stem.startswith(
            ("execution-strategy", "security-spec", "performance-spec", "ai-spec"))
            else board / "domain" if f.stem.startswith("domain-boundary")
            else board / "context-map")
        shutil.copy(f, dst / f.name)
    for q in sorted(src.glob("T0-*-ai-chat-agent.json")):
        shutil.copy(q, board / "queue")
    return board
CONTRACTS = spec_contracts.iter_contracts()
COINED = "gauntlet-token-x"
def _driver_out(board, monkeypatch):
    import run_phases
    for key, val in (("ROOT", board), ("BLACKBOARD", board),
                     ("COMPLETE_DIR", board / "complete"),
                     ("DOMAIN_DIR", board / "domain"),
                     ("CONTEXT_MAP_DIR", board / "context-map"),
                     ("QUEUE_DIR", board / "queue"), ("ERROR_DIR", board / "error")):
        monkeypatch.setattr(settings, key, val)
    billed = []
    monkeypatch.setattr(run_phases, "_plan_domain_tasks",
                        lambda *a, **k: (billed.append(a[2] if len(a) > 2 else "?") or (True, "")))
    buf = StringIO()
    with redirect_stdout(buf):
        rc = run_phases.specs_and_tasks(Namespace(seed=None), None)
    return rc, buf.getvalue(), billed
