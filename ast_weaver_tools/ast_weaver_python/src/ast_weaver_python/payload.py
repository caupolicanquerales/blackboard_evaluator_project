from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .errors import payload_error

OPS = {"ADD", "PATCH", "REPLACE", "REMOVE", "RENAME"}
# Kinds that name a CLASS container (its members/methods live inside it); a brand-new unit of
# these kinds materializes an export class. `interface`/`port`/`protocol` are Protocol-shaped
# classes the FastAPI stack emits for ports (base `Protocol`, methods often without `self`).
_CLASS_KINDS = {
    "class", "dataclass", "pydantic_model", "method", "async_method", "router_endpoint",
    "interface", "port", "protocol", "abstract", "exception",
    # neutral DDD data shapes (mirror the plan's ast_hints.record + the shared payload floor)
    "record", "event", "value_object",
}
KINDS = _CLASS_KINDS | {"module", "function", "async_function"}


@dataclass(frozen=True)
class Operation:
    op: str
    text: str = ""
    target: str = ""
    to: str = ""


@dataclass(frozen=True)
class Payload:
    target_file: str
    export: str
    kind: str = "module"
    imports: list[str] = field(default_factory=list)
    decorators: list[str] = field(default_factory=list)
    bases: list[str] = field(default_factory=list)
    operations: list[Operation] = field(default_factory=list)
    members: list[str] = field(default_factory=list)
    declarations: list[str] = field(default_factory=list)
    # Legacy single-method fields the coder emits for one unit (mirrors the Java
    # LegacyPayloadAdapter): the method the unit implements, its signature, its body and the
    # decorators/annotations that decorate the export container when it is first created.
    method: str = ""
    signature: str = ""
    returns: str = ""
    body: str = ""
    annotations: list[str] = field(default_factory=list)

    def channels(self) -> list[Operation]:
        return [
            *self.operations,
            *(Operation("PATCH", text=text) for text in self.members),
            *(Operation("PATCH", text=text) for text in self.declarations),
        ]

    def is_class_container(self) -> bool:
        """True when the export names a class the unit's members/method live inside."""
        return self.kind in _CLASS_KINDS

    def is_protocol_like(self) -> bool:
        """A Protocol/interface/port: its methods are declared WITHOUT `self` yet belong to the
        class, unlike a plain class's module-level factory."""
        return self.kind in {"interface", "port", "protocol"} or any(
            "Protocol" in base for base in self.bases)

    def class_annotations(self) -> list[str]:
        """Decorators for the export container: `annotations` first (the coder's spelling),
        then any explicit `decorators`."""
        return [*self.annotations, *self.decorators]

    def unit_method(self) -> str:
        """The composed declaration the unit implements, or '' when there is none.

        Only a CLASS container whose `method` names the export itself declares a constructor
        (or a dataclass field set delivered through `members`): there no separate declaration is
        synthesized. A NON-class unit (a module-level function) whose export IS the method name
        still carries that one declaration and must be emitted."""
        method = self.method.strip()
        signature = self.signature.strip()
        if not method or not signature or not self.body.strip():
            return ""
        if self.is_class_container() and method == self.export.split(".")[-1].strip():
            return ""
        return _compose_declaration(signature, self.body)


def _strings(value: Any, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise payload_error(f"{name} must be an array of strings")
    cleaned = [item.strip() for item in value]
    if any(not item or all(ch.isspace() for ch in item) for item in cleaned):
        raise payload_error(f"{name} contains an empty entry")
    if any(_placeholder(item) for item in cleaned):
        raise payload_error(f"{name} contains a placeholder-only entry")
    return cleaned


def _optional_text(value: Any, name: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise payload_error(f"{name} must be a string")
    return value.strip()


def _as_list(value: Any, name: str) -> list[str]:
    """Accept a bare string or a list of strings as a list of trimmed entries ('' entries dropped)."""
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    out = []
    for item in items:
        if not isinstance(item, str):
            raise payload_error(f"{name} must be a string or an array of strings")
        if item.strip():
            out.append(item.strip())
    return out


def _compose_declaration(signature: str, body: str) -> str:
    """Render a single-method payload as one complete `def`/`async def` declaration.

    The signature is the header (it may or may not carry the trailing colon); the body is the
    coder's flush-left implementation block, re-indented one level under it."""
    header = signature.rstrip().rstrip(":").rstrip()
    lines = [header + ":"]
    body_lines = body.strip("\n").splitlines()
    code = [line for line in body_lines if line.strip()]
    if not code:
        lines.append("    ...")
    else:
        least = min(len(line) - len(line.lstrip()) for line in code)
        for line in body_lines:
            lines.append(("    " + line[least:]) if line.strip() else "")
    return "\n".join(lines) + "\n"


def _placeholder(text: str) -> bool:
    compact = text.strip().lower()
    return compact in {"pass", "...", "# todo", "# implementation", "todo", "notimplemented"}


def parse_payload(raw: Any) -> Payload:
    if not isinstance(raw, dict):
        raise payload_error("payload must be a JSON object")
    unknown_language = raw.get("language")
    if unknown_language is not None and unknown_language != "python":
        raise payload_error("language must be 'python'")
    target = raw.get("targetFile")
    export = raw.get("export")
    if not isinstance(target, str) or not target.strip():
        raise payload_error("targetFile is required")
    if not isinstance(export, str):
        raise payload_error("export is required")
    kind = raw.get("kind", "module")
    if kind not in KINDS:
        raise payload_error(f"kind is unsupported: {kind!r}")

    imports = _strings(raw.get("imports"), "imports")
    decorators = _strings(raw.get("decorators"), "decorators")
    bases = _strings(raw.get("bases"), "bases")
    # The FastAPI coder spells a class's supertypes in `extends` (string OR list); fold them into
    # `bases` so a Protocol port materializes as `class X(Protocol):` and its import stays used.
    bases = [*bases, *_as_list(raw.get("extends"), "extends")]
    members = _strings(raw.get("members"), "members")
    declarations = _strings(raw.get("declarations"), "declarations")
    annotations = _strings(raw.get("annotations"), "annotations")
    method = _optional_text(raw.get("method"), "method")
    signature = _optional_text(raw.get("signature"), "signature")
    returns = _optional_text(raw.get("returns"), "returns")
    body = _optional_text(raw.get("body"), "body")
    operations_raw = raw.get("operations", [])
    if not isinstance(operations_raw, list):
        raise payload_error("operations must be an array")
    operations: list[Operation] = []
    for index, item in enumerate(operations_raw):
        if not isinstance(item, dict):
            raise payload_error(f"operations[{index}] must be an object")
        op = str(item.get("op", "")).upper()
        if op not in OPS:
            raise payload_error(f"operations[{index}].op is unsupported: {op!r}")
        values = {key: item.get(key, "") for key in ("text", "target", "to")}
        if any(not isinstance(value, str) for value in values.values()):
            raise payload_error(f"operations[{index}] fields must be strings")
        text, target_name, rename_to = (values[key].strip() for key in ("text", "target", "to"))
        if op in {"ADD", "PATCH", "REPLACE"} and (not text or _placeholder(text)):
            raise payload_error(f"operations[{index}].text is required")
        if op in {"REMOVE", "RENAME"} and (not target_name or _placeholder(target_name)):
            raise payload_error(f"operations[{index}].target is required")
        if op == "RENAME" and not rename_to:
            raise payload_error(f"operations[{index}].to is required")
        operations.append(Operation(op, text, target_name, rename_to))

    parsed = Payload(target.strip(), export.strip(), kind, imports, decorators, bases,
                     operations, members, declarations, method, signature, returns, body, annotations)
    if (not parsed.channels() and not imports and not decorators and not bases
            and not annotations and not parsed.unit_method()):
        raise payload_error("at least one content channel is required")
    return parsed

