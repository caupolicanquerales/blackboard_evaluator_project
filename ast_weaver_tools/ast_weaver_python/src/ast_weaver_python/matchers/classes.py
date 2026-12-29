from __future__ import annotations

from collections.abc import Sequence
from typing import cast

import libcst as cst

Statement = cst.SimpleStatementLine | cst.BaseCompoundStatement

from .decorators import merge_decorators


def class_bases(values: list[str]) -> tuple[cst.Arg, ...]:
    return tuple(cst.Arg(value=cst.parse_expression(value)) for value in values)


def merge_class(old: cst.ClassDef, new: cst.ClassDef, bases: list[str]) -> cst.ClassDef:
    merged_bases = list(old.bases)
    seen = {_code(item.value) for item in merged_bases}
    for item in [*new.bases, *class_bases(bases)]:
        code = _code(item.value)
        if code not in seen:
            merged_bases.append(item)
            seen.add(code)
    body = old.body
    if isinstance(old.body, cst.IndentedBlock) and isinstance(new.body, cst.IndentedBlock):
        body, _ = weave_body(
            old.body, list(cast(Sequence[Statement], new.body.body))
        )
    return old.with_changes(bases=tuple(merged_bases),
                            decorators=merge_decorators(old.decorators, new.decorators),
                            body=body)


def weave_body(old: cst.IndentedBlock, incoming: Sequence[Statement]
               ) -> tuple[cst.IndentedBlock, list[str]]:
    body = list(old.body)
    changes: list[str] = []
    for node in incoming:
        key = identity(node)
        index = next((i for i, current in enumerate(body) if identity(current) == key), -1) if key else -1
        if index < 0:
            body.append(node)
            changes.append(f"added {key or _code(node)}")
        else:
            merged = merge_statement(body[index], node)
            if _code(merged) == _code(body[index]):
                changes.append(f"unchanged {key}")
            else:
                body[index] = merged
                changes.append(f"replaced {key}")
    return old.with_changes(body=body), changes


def merge_statement(old: cst.BaseStatement, new: Statement) -> Statement:
    if isinstance(old, cst.ClassDef) and isinstance(new, cst.ClassDef):
        return merge_class(old, new, [])
    from .functions import merge_function
    if isinstance(old, cst.FunctionDef) and isinstance(new, cst.FunctionDef):
        return merge_function(old, new)
    return new


def identity(node: cst.CSTNode) -> str | None:
    if isinstance(node, cst.ClassDef):
        return f"class:{node.name.value}"
    if isinstance(node, cst.FunctionDef):
        return f"{'async_' if node.asynchronous else ''}function:{node.name.value}"
    if isinstance(node, cst.SimpleStatementLine):
        for part in node.body:
            if isinstance(part, cst.AnnAssign) and isinstance(part.target, cst.Name):
                return f"field:{part.target.value}"
            if isinstance(part, (cst.Assign, cst.AugAssign)):
                targets = part.targets if isinstance(part, cst.Assign) else [part.target]
                first = targets[0] if targets else None
                target = first.target if isinstance(first, cst.AssignTarget) else first
                if isinstance(target, cst.Name):
                    return f"field:{target.value}"
    return None


def _code(node: cst.CSTNode) -> str:
    return cst.Module(body=[]).code_for_node(node)

