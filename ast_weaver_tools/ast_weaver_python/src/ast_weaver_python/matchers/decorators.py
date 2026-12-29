from __future__ import annotations

from collections.abc import Sequence

import libcst as cst


def callable_name(decorator: cst.Decorator) -> str:
    expression = decorator.decorator
    if isinstance(expression, cst.Call):
        expression = expression.func
    return cst.Module(body=[cst.SimpleStatementLine(body=[cst.Expr(expression)])]).code.strip()


def merge_decorators(existing: Sequence[cst.Decorator],
                     incoming: Sequence[cst.Decorator]) -> tuple[cst.Decorator, ...]:
    by_name = {callable_name(item): item for item in existing}
    changed = list(existing)
    for item in incoming:
        name = callable_name(item)
        if name not in by_name:
            changed.append(item)
            by_name[name] = item
    return tuple(changed)

