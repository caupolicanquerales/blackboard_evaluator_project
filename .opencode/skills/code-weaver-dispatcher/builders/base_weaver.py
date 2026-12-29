"""Strategy interface for code-weaver builders.

Each language has one module in this folder. The module exposes a module-level
BUILDER instance of a subclass of CodeWeaver. The dispatcher discovers those
modules at runtime; it never imports a language by name.

This module is also the SINGLE authority for the coder-changes payload vocabulary, so the
coder side (which emits `kind` / supertypes) and every weaver builder/tool (which parses them)
agree on ONE closed set - the divergence that makes a valid payload be refused as PAYLOAD_INVALID.
It is deliberately stack-neutral: it names no language, framework, or file type.
"""
import os
from abc import ABC, abstractmethod
from pathlib import Path


# The shared FLOOR of a payload's unit `kind`: every implemented weaver MUST accept these. It is a
# floor, not a ceiling - a language may accept more (Java `record`/`enum`/`sealed`, Go `struct`),
# which its own weaver owns. The gauntlet fails if any implemented tool drops one of these, which
# is the drift (Python weaver rejecting `interface`/`extends`) that made valid payloads bounce.
CANONICAL_UNIT_KINDS = (
    "module", "class", "dataclass", "pydantic_model",
    "interface", "protocol", "port",
    "function", "async_function", "method", "async_method", "router_endpoint",
    "exception",
    # Neutral DDD DATA shapes (an immutable record / domain event / value object). These mirror the
    # plan's `ast_hints.record` interface table: the SAME vocabulary on both sides. Every weaver maps
    # them to its native construct (Python frozen dataclass/Pydantic, Java record, TS class, Go struct).
    "record", "event", "value_object",
)
# Field names a payload may use to spell a class's supertypes; weavers fold them into the base.
SUPERTYPE_FIELDS = ("extends", "bases")


def supertypes_of(changes: dict) -> list[str]:
    """The declared supertypes of a payload's class unit, from EITHER spelling, order-stable."""
    out: list[str] = []
    for field in SUPERTYPE_FIELDS:
        value = changes.get(field)
        if isinstance(value, str) and value.strip():
            out.append(value.strip())
        elif isinstance(value, list):
            out.extend(str(v).strip() for v in value if isinstance(v, str) and v.strip())
    return out


def payload_shape_problem(changes: dict) -> str | None:
    """The shared FLOOR of the coder payload contract: None when lawful, else a reason.

    A stack-neutral authority must NOT close the kind vocabulary - each language owns its own
    declaration grammar (Java `record`/`enum`/`sealed`, Go `struct`, an exception type, ...), and a
    validator naming those would re-introduce the very leak this phase removes. So this refuses
    only STRUCTURAL nonsense (a non-string kind, malformed supertypes) and lets a language-specific
    string kind fall through to that language's weaver, which is its authority. `CANONICAL_UNIT_KINDS`
    is the FLOOR every implemented weaver must accept (cross-checked by the gauntlet), not a ceiling."""
    kind = changes.get("kind")
    if kind is not None and (not isinstance(kind, str) or not kind.strip()):
        return f"kind must be a non-empty string (got {kind!r})"
    for field in ("extends", "bases"):
        value = changes.get(field)
        if value is not None and not (isinstance(value, (str, list))
                                      and (not isinstance(value, list)
                                           or all(isinstance(v, str) for v in value))):
            return f"{field} must be a string or an array of strings"
    return None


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


class CodeWeaver(ABC):
    """Strategy: how to detect a language project and build its code-weaver command."""

    language: str = ""
    # False: the stack has a detector but no executable weaver yet.
    implemented: bool = True
    # Exit codes that mean "weave succeeded" (a weaver may report an idempotent no-op separately).
    ok_exit_codes: tuple = (0,)

    def interpret(self, stdout: str, exit_code: int | None) -> dict | None:
        """The weaver's typed outcome {status, errorCode, category, diagnostics, warnings, changed}
        parsed from its stdout, or None when this weaver does not emit one."""
        return None

    @abstractmethod
    def detect(self, root: Path) -> str | None:
        """Return the framework name when this weaver owns the project, else None."""

    @abstractmethod
    def build(self, root: Path, changes: dict, changes_path: Path,
              tool_root: Path | None) -> list[str] | None:
        """Return the argv that runs the weaver executable, or None when it cannot run.

        changes is the validated coder-changes payload; changes_path its JSON file,
        which self-contained weavers (e.g. the Java JAR) may consume directly.
        """

    def missing_command_reason(self, root: Path, changes: dict, changes_path: Path,
                               tool_root: Path | None) -> str:
        """Why build() returned None, as one actionable line; empty when unknown."""
        return ""
