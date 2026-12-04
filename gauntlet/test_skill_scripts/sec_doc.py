# --- DOC: the structural floor of the carriers (contract-only redesign). NOTHING
#     here reads prompt prose: .md bodies are fluid, and asserting words inside them
#     was the brittleness this pass removes. What must hold across ANY prompt
#     refactor is STRUCTURE: the skill folder ships a parseable SKILL.md frontmatter
#     (name+description), and every reference schema in it is valid JSON. Agent
#     profile structure is policed by settings.agent_profiles_problems() itself - the
#     same preflight the launch runs. The artifact LAWS (what a spec must contain,
#     what the board accepts) are enforced by the gates (ddd/tasks/spec_contracts)
#     and tested by the pytest layer - never by greping English.
import yaml as _doc_yaml

_doc_problems = []
for _skill in sorted((REPO / ".opencode" / "skills").glob("*/*/SKILL.md")):
    _txt = _skill.read_text(encoding="utf-8")
    if not _txt.startswith("---"):
        _doc_problems.append(f"{_skill.parent.name}: SKILL.md has no frontmatter block")
        continue
    _parts = _txt.split("---\n", 2)
    try:
        _head = _doc_yaml.safe_load(_parts[1]) if len(_parts) > 2 else None
    except Exception as _exc:  # noqa: BLE001
        _doc_problems.append(f"{_skill.parent.name}: frontmatter is not parseable YAML: {_exc}")
        continue
    if not isinstance(_head, dict) or not {"name", "description"} <= set(_head):
        _doc_problems.append(f"{_skill.parent.name}: frontmatter must be a mapping "
                             "with name and description")
    for _ref in sorted((_skill.parent / "references").glob("*.json")):
        try:
            json.loads(_ref.read_text(encoding="utf-8"))
        except (OSError, ValueError) as _exc:
            _doc_problems.append(f"{_skill.parent.name}/{_ref.name}: reference schema is "
                                 "not valid JSON")
check("DOC1 every skill ships a parseable SKILL.md frontmatter (name+description) and "
      "valid JSON reference schemas - structure only: rewrite any prompt you like, "
      "this stays green; corrupt one header, it stops the launch",
      not _doc_problems, "; ".join(_doc_problems)[:300])

if _own_base:
    import shutil as _sh
    _sh.rmtree(base, ignore_errors=True)
bad_names = [n for n, c in CHECKS if not c]
print(f"\nSKILL-SCRIPTS SUITE: {len(CHECKS) - len(bad_names)}/{len(CHECKS)}")
print("FAILED:", bad_names if bad_names else "none")
_rc = 1 if bad_names else 0
