from __future__ import annotations

import ast

from ..errors import gate_error


def verify(before: str, after: str, filename: str) -> list[str]:
    before_errors = _errors(before, filename)
    after_errors = _errors(after, filename)
    introduced = [item for item in after_errors if item not in before_errors]
    if introduced:
        raise gate_error("syntax", introduced)
    return after_errors


def _errors(source: str, filename: str) -> list[str]:
    try:
        ast.parse(source, filename=filename, type_comments=True)
        return []
    except SyntaxError as error:
        return [f"{filename}:{error.lineno}:{error.offset}: {error.msg}"]

