"""witness law_fingerprint: the deterministic identity of the LAW a gate enforces.

`law_fp` is SHA-256 over the RAW normalized bytes (UTF-8, trailing whitespace stripped per
line and at end of file) of the gate modules, the stack profiles and the closed vocabularies.
No AST stripping: a docstring that states law and a vocabulary word are both law. SKILL.md /
carrier prose is deliberately NOT part of it - those edits never move `law_fp`, so they can
never release a park."""
import hashlib
from pathlib import Path

WITNESS = Path(__file__).resolve().parent
ROOT = WITNESS.parent

_GATE_DIRS = ("task_contract", "task_creation", "ddd", "stacks")
_GATE_FILES = ("stack_profile.py", "spec_contracts.py", "law_policy.py")


def law_files(role=None):
    """Every file the fingerprint covers (the same set for every role: the gates are shared)."""
    files = []
    for d in _GATE_DIRS:
        files += [p for p in (WITNESS / d).rglob("*.py") if "__pycache__" not in p.parts]
    files += [WITNESS / f for f in _GATE_FILES]
    skills = ROOT / ".opencode" / "skills"
    files += (skills / "tech-stack").glob("*/stack-profile.json")
    files += (skills / "architect-practices").glob("*/references/vocab.json")
    return sorted({p for p in files if p.is_file()}, key=lambda p: p.relative_to(ROOT).as_posix())


def _normalized(path):
    text = path.read_bytes().decode("utf-8", errors="replace")
    return "\n".join(line.rstrip() for line in text.split("\n")).rstrip().encode("utf-8")


def law_fp(role=None):
    h = hashlib.sha256()
    for p in law_files(role):
        h.update(p.relative_to(ROOT).as_posix().encode("utf-8") + b"\0")
        h.update(_normalized(p) + b"\0")
    return h.hexdigest()


def current_law(role=None):
    return law_fp(role)
