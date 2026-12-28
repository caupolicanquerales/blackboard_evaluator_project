"""Strategy interface for AST builders.

Each language has one module in this folder. The module exposes a module-level
BUILDER instance of a subclass of AstBuilder. The dispatcher discovers those
modules at runtime; it never imports a language by name.
"""
import os
from abc import ABC, abstractmethod
from pathlib import Path


def load_project_env(start: Path | None = None) -> Path | None:
    """Load the nearest .env (walking up from start) into os.environ without overriding.

    Relative values of keys ending in _ROOT or _DIR resolve against the .env folder.
    """
    current = (start or Path(__file__)).resolve()
    for folder in [current, *current.parents]:
        env_file = folder / ".env"
        if env_file.is_file():
            base_dir = env_file.parent
            for raw in env_file.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = (part.strip() for part in line.split("=", 1))
                if key.endswith(("_ROOT", "_DIR")) and value and not Path(value).is_absolute():
                    value = str((base_dir / value).resolve())
                os.environ.setdefault(key, value)
            return env_file
    return None


class AstBuilder(ABC):
    """Strategy: how to detect a language project and build its AST command."""

    language: str = ""

    @abstractmethod
    def detect(self, root: Path) -> str | None:
        """Return the framework name when this builder owns the project, else None."""

    @abstractmethod
    def build(self, project_root: Path, ctx: dict, tool_root: Path | None) -> list[str] | None:
        """Return the argv that runs the AST executable, or None when it cannot run."""

    def missing_command_reason(self, project_root: Path, ctx: dict,
                               tool_root: Path | None) -> str:
        """Why build() returned None, as one actionable line; empty when unknown."""
        return ""

    def is_method_symbol(self, name: str) -> bool:
        """Whether a missing symbol of this language names a method rather than a type."""
        return False

    def method_from_test_name(self, test: str) -> str | None:
        """The method under test a case name encodes (None: no naming convention)."""
        return None

    def method_from_failure_text(self, text: str) -> str | None:
        """A method called in raw failure text (None: no call grammar)."""
        return None

    def method_from_test_source(self, text: str) -> str | None:
        """The method under test the unit's test file declares (None: cannot read it)."""
        return None

    def test_contract(self, project_root: Path, ctx: dict) -> dict | None:
        """The API a brand-new unit must implement, read from its own test file.

        Language-neutral default: the raw usage lines of the target type. It never
        fabricates signatures; it pins what the test literally shows. Builders that know
        their syntax (java) override with structured extraction (constructors, calls,
        stubbed returns). The dispatcher itself must never parse source: syntax is here.
        """
        relative, target = ctx.get("test_path"), ctx.get("target_class")
        if not isinstance(relative, str) or not relative.strip() or not target:
            return None
        test_file = project_root / relative
        if not test_file.is_file():
            return None
        try:
            text = test_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return None
        simple = str(target).split(".")[-1]
        usage = []
        for raw in text.splitlines():
            line = raw.strip()
            if simple in line and not line.startswith(("import ", "package ", "//", "from ")):
                usage.append(line[:160])
        if not usage:
            return None
        return {"type": simple, "constructors": [], "static_calls": [], "calls": [],
                "verified": [], "usage_lines": usage[:40]}
