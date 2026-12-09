#!/usr/bin/env python3
"""render_carriers: derive every prose/schema carrier of a closed vocabulary from the
skill's references/vocab.json (the single source). Stdlib only.

  --write   rewrite the carriers in place
  --check   exit 1 if any carrier differs from what vocab.json renders (no writes)

Carrier kinds:
  * Markdown marker blocks  <!-- vocab:begin <skill>.<key>:<style> --> ... <!-- vocab:end -->
    (styles: inline | pipe | list | table) in the *-strategy SKILL.md files and the
    agent-ai-architect profiles;
  * JSON schema enums: the pipe-joined string of one named field is replaced (JSON cannot
    hold comment markers);
  * mapping-table skills (spring-*-architect): CHECK-ONLY, every token must still own a
    word-bounded occurrence - their rows carry prose that is not derivable.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".opencode" / "skills"
PRACTICES = SKILLS / "architect-practices"
SKILL_NAMES = ("security", "performance", "ai")

MARKDOWN_FILES = [
    *(PRACTICES / f"{n}-strategy" / "SKILL.md" for n in SKILL_NAMES),
    ROOT / ".opencode" / "agents" / "agent-ai-architect.md",
    ROOT / ".github" / "agents" / "agent-ai-architect.agent.md",
]

# (skill, schema field name, vocab key)
SCHEMA_ENUMS = [
    ("security", "unit_kind", "unit_kinds"),
    ("performance", "unit_kind", "unit_kinds"),
    ("performance", "kind", "measurement_kinds"),
    ("ai", "unit_kind", "unit_kinds"),
    ("ai", "kind", "measurement_kinds"),
    ("ai", "capability", "capability_tokens"),
    ("ai", "memory_technique", "memory_techniques"),
]

MARK_RE = re.compile(
    r"(<!-- vocab:begin (\w+)\.(\w+):(\w+) -->)(.*?)(<!-- vocab:end -->)", re.S)


def load_vocab(skill):
    path = PRACTICES / f"{skill}-strategy" / "references" / "vocab.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: not an object")
    return data


def values(skill, key):
    vocab = load_vocab(skill)
    if not isinstance(vocab.get(key), list) or not vocab[key]:
        raise KeyError(f"{skill}-strategy vocab.json has no non-empty list {key!r}")
    return vocab[key]


def render(style, key, items):
    if style == "inline":
        return ", ".join(items)
    if style == "pipe":
        return "`" + " | ".join(items) + "`"
    if style == "list":
        return "\n" + "\n".join(f"- `{v}`" for v in items) + "\n"
    if style == "table":
        head = key[:-1] if key.endswith("s") else key
        rows = "\n".join(f"| `{v}` |" for v in items)
        return f"\n| {head} |\n| --- |\n{rows}\n"
    raise ValueError(f"unknown render style {style!r}")


def render_markdown(text):
    def sub(match):
        skill, key, style = match.group(2), match.group(3), match.group(4)
        return f"{match.group(1)}{render(style, key, values(skill, key))}{match.group(6)}"
    return MARK_RE.sub(sub, text)


def render_schema(skill, text):
    for sk, field, key in SCHEMA_ENUMS:
        if sk != skill:
            continue
        pattern = re.compile(
            r'("%s"\s*:\s*")([a-z0-9-]+(?:\|[a-z0-9-]+)+)(?=["\s])' % re.escape(field))
        found = pattern.findall(text)
        if len(found) != 1:
            raise ValueError(f"{skill} schema: expected exactly one {field!r} enum, "
                             f"found {len(found)}")
        joined = "|".join(values(skill, key))
        text = pattern.sub(lambda m: m.group(1) + joined, text, count=1)
    return text


def schema_path(skill):
    return next((PRACTICES / f"{skill}-strategy" / "references").glob("*.schema.json"))


def check_only_problems():
    problems = []
    for skill in SKILL_NAMES:
        rel = load_vocab(skill)["mapping_table"]
        text = (SKILLS / rel).read_text(encoding="utf-8")
        for token in values(skill, "capability_tokens"):
            if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(token), text):
                problems.append(f"{rel}: token {token!r} has no mapping-table occurrence")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    problems = []
    targets = [(p, render_markdown, True) for p in MARKDOWN_FILES]
    targets += [(schema_path(s), (lambda t, s=s: render_schema(s, t)), False)
                for s in SKILL_NAMES]
    for path, fn, needs_marker in targets:
        current = path.read_text(encoding="utf-8")
        if needs_marker and not MARK_RE.search(current):
            problems.append(f"{path.relative_to(ROOT)}: no vocab marker block")
            continue
        wanted = fn(current)
        if wanted == current:
            continue
        if args.write:
            path.write_text(wanted, encoding="utf-8")
            print(f"rendered {path.relative_to(ROOT)}")
        else:
            problems.append(f"{path.relative_to(ROOT)}: differs from vocab.json")

    problems += check_only_problems()
    for line in problems:
        print(f"[drift] {line}")
    if problems:
        return 1
    print("render_carriers: OK" if args.check else "render_carriers: written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
