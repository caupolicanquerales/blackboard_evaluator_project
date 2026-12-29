from __future__ import annotations

from collections.abc import Sequence
from typing import cast

from libcst import (
    BaseCompoundStatement,
    Comma,
    Expr,
    Import,
    ImportFrom,
    ImportStar,
    Module,
    Name,
    SimpleStatementLine,
    SimpleString,
    SimpleWhitespace,
    parse_statement,
)

Statement = SimpleStatementLine | BaseCompoundStatement


def _import_code(node: SimpleStatementLine) -> str:
    return Module(body=[node]).code.strip()


def merge_imports(module: Module, additions: list[str]) -> tuple[Module, list[str]]:
    if not additions:
        return module, []
    body: list[Statement] = list(module.body)
    parsed: list[SimpleStatementLine] = []
    merged_names: list[str] = []
    for text in additions:
        statement = parse_statement(_normalize_import(_clean_fence(text)))
        if not isinstance(statement, SimpleStatementLine) or not statement.body:
            raise TypeError(f"not an import: {text}")
        node = statement.body[0]
        if not isinstance(node, (Import, ImportFrom)):
            raise TypeError(f"not an import: {text}")
        match = _matching_from(body, node) if isinstance(node, ImportFrom) else None
        if match is not None:
            index, line, existing = match
            combined, added = _merge_from(existing, cast(ImportFrom, node))
            if added:
                body[index] = line.with_changes(body=(combined, *line.body[1:]))
                merged_names.extend(added)
        else:
            parsed.append(statement)

    existing_codes = {
        _import_code(stmt)
        for stmt in body
        if isinstance(stmt, SimpleStatementLine)
        and any(isinstance(item, (Import, ImportFrom)) for item in stmt.body)
    }
    new_nodes = [node for node in parsed if _import_code(node) not in existing_codes]
    if not new_nodes and not merged_names:
        return module, []
    future = [
        node for node in new_nodes
        if isinstance(node.body[0], ImportFrom)
        and isinstance(node.body[0].module, Name)
        and node.body[0].module.value == "__future__"
    ]
    normal = [node for node in new_nodes if node not in future]
    insertion = _import_insertion(body)
    body[insertion:insertion] = future
    after_future = insertion + len(future)
    body[after_future:after_future] = normal
    return module.with_changes(body=body), [
        *merged_names,
        *(_import_code(node) for node in new_nodes),
    ]


def _matching_from(
    body: Sequence[Statement], candidate: ImportFrom
) -> tuple[int, SimpleStatementLine, ImportFrom] | None:
    for index, line in enumerate(body):
        if not isinstance(line, SimpleStatementLine):
            continue
        for part in line.body:
            if isinstance(part, ImportFrom) and _from_key(part) == _from_key(candidate):
                return index, line, part
    return None


def _from_key(node: ImportFrom) -> str:
    module = Module(body=[])
    relative = "".join(module.code_for_node(part) for part in node.relative)
    imported = module.code_for_node(node.module) if node.module is not None else ""
    return f"{relative}{imported}"


def _merge_from(old: ImportFrom, new: ImportFrom) -> tuple[ImportFrom, list[str]]:
    if isinstance(old.names, ImportStar) or isinstance(new.names, ImportStar):
        return old, []
    module = Module(body=[])
    existing = {module.code_for_node(item.name) for item in old.names}
    additions = [
        item for item in new.names if module.code_for_node(item.name) not in existing
    ]
    if not additions:
        return old, []
    names = list(old.names)
    if names:
        names[-1] = names[-1].with_changes(
            comma=Comma(whitespace_after=SimpleWhitespace(" "))
        )
    names.extend(additions)
    return old.with_changes(names=tuple(names)), [
        module.code_for_node(item) for item in additions
    ]


def _import_insertion(body: Sequence[Statement]) -> int:
    insertion = 0
    if body and isinstance(body[0], SimpleStatementLine):
        first = body[0].body[0]
        if isinstance(first, Expr) and isinstance(first.value, SimpleString):
            insertion = 1
    while insertion < len(body):
        candidate = body[insertion]
        if not isinstance(candidate, SimpleStatementLine):
            break
        node = candidate.body[0] if candidate.body else None
        if (
            isinstance(node, ImportFrom)
            and isinstance(node.module, Name)
            and node.module.value == "__future__"
        ):
            insertion += 1
            continue
        break
    return insertion


def _clean_fence(text: str) -> str:
    lines = text.strip().splitlines()
    if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return text.strip()


def _normalize_import(text: str) -> str:
    """Accept the coder's dotted import shorthand as well as a full statement.

    A coder payload may name an import as a module path instead of an import statement:
    ``"asyncio"`` means ``import asyncio`` and ``"dataclasses.field"`` means
    ``from dataclasses import field``. A value that already spells a statement is left intact."""
    value = text.strip()
    lowered = value.lower()
    if lowered.startswith(("import ", "from ")):
        return value
    if "." in value:
        package, _, leaf = value.rpartition(".")
        return f"from {package} import {leaf}"
    return f"import {value}"
