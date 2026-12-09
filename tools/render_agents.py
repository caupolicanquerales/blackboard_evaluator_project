#!/usr/bin/env python3
"""render_agents: `.opencode/agents/*.md` is the ONE authored source of every agent profile;
`.github/agents/*.agent.md` is GENERATED from it. Stdlib only.

  --write   rewrite the generated mirrors (and the rendered spans inside the sources)
  --check   exit 1 if anything differs from what the sources render (no writes)

What is rendered:
  * github profile  = `name:` (source `display_name:`, else the file stem), `description:`
    copied verbatim, `tools:` (source `x-github-tools:` override, else derived from the
    `permission` block), then the body copied verbatim;
  * `Budget <=N<!-- budget -->` lines in the bodies: N is `settings.AGENT_CALL_BUDGETS[id]`;
  * the stack skills between `# stack-skills:begin` / `# stack-skills:end` in a source's
    `permission.skill` list: one `<skill>: allow` per installed
    `tech-stack/*/stack-profile.json` (its `skill` field), sorted.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "witness"))
SRC = ROOT / ".opencode" / "agents"
OUT = ROOT / ".github" / "agents"
STACKS = ROOT / ".opencode" / "skills" / "tech-stack"

BUDGET_RE = re.compile(r"Budget <=\d+(<!-- budget -->)")
STACK_BLOCK_RE = re.compile(r"(?P<head>^[ ]*# stack-skills:begin\n)(?P<body>.*?)(?P<tail>^[ ]*# stack-skills:end\n)",
                            re.S | re.M)
FRONT_RE = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def installed_stack_skills():
    names = []
    for prof in sorted(STACKS.glob("*/stack-profile.json")):
        try:
            names.append(str(json.loads(prof.read_text(encoding="utf-8")).get("skill") or prof.parent.name))
        except (OSError, ValueError):
            names.append(prof.parent.name)
    return sorted(set(names))


def render_source(agent_id, text, budgets, skills):
    """The authored source with its rendered spans (budget numbers, stack skills) refreshed."""
    if agent_id in budgets and budgets[agent_id] is not None:
        text = BUDGET_RE.sub(lambda m: f"Budget <={budgets[agent_id]}{m.group(1)}", text)

    def _stack(m):
        indent = re.match(r"[ ]*", m.group("head")).group(0)
        return m.group("head") + "".join(f"{indent}{s}: allow\n" for s in skills) + m.group("tail")
    return STACK_BLOCK_RE.sub(_stack, text)


def _field(header, key):
    m = re.search(rf"^{re.escape(key)}:[ ]*(.*)$", header, re.M)
    return m.group(1).rstrip() if m else None


def derive_tools(header):
    """Copilot tool ids from the opencode `permission` block (used when no override)."""
    perm = header.split("permission:", 1)[-1]
    allowed = lambda k: re.search(rf"^  {k}:[ ]*allow", perm, re.M) or re.search(rf"^  {k}:[ ]*$", perm, re.M)
    out = []
    if allowed("read"):
        out.append("read")
    if allowed("glob") or allowed("grep") or allowed("list"):
        out.append("search")
    if allowed("shell"):
        out.append("execute")
    if allowed("edit"):
        out.append("edit")
    return "[" + ", ".join(f'"{t}"' for t in out) + "]"


def render_github(agent_id, source_text):
    m = FRONT_RE.match(source_text)
    if not m:
        raise ValueError(f"{agent_id}: source has no frontmatter")
    header, body = m.group(1), source_text[m.end():]
    name = _field(header, "display_name") or agent_id
    desc = _field(header, "description")
    tools = _field(header, "x-github-tools") or derive_tools(header)
    return f"---\nname: {name}\ndescription: {desc}\ntools: {tools}\n---\n{body}"


def _show(path):
    try:
        return path.relative_to(ROOT)
    except ValueError:
        return path


def plan():
    """{path: wanted text} for every file this tool owns."""
    from settings import AGENT_CALL_BUDGETS
    skills = installed_stack_skills()
    wanted = {}
    for src in sorted(SRC.glob("*.md")):
        agent_id = src.stem
        text = render_source(agent_id, src.read_text(encoding="utf-8"), AGENT_CALL_BUDGETS, skills)
        wanted[src] = text
        wanted[OUT / f"{agent_id}.agent.md"] = render_github(agent_id, text)
    return wanted


def main(argv=None):
    pr = argparse.ArgumentParser(prog="render_agents")
    mode = pr.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = pr.parse_args(argv)
    wanted = plan()
    stale = [p for p, text in wanted.items() if not p.is_file() or p.read_text(encoding="utf-8") != text]
    orphans = [p for p in OUT.glob("*.agent.md") if p not in wanted]
    if args.check:
        for p in stale:
            print(f"[render_agents] STALE {_show(p)}")
        for p in orphans:
            print(f"[render_agents] ORPHAN {_show(p)} (no .opencode source)")
        return 1 if stale or orphans else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for p in stale:
        p.write_text(wanted[p], encoding="utf-8")
        print(f"[render_agents] wrote {_show(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
