from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from .errors import ErrorCode, ExtractionException
from .source_parser import parse

MAX_FACTS = 20
MAX_ARGS = 8
MAX_USAGE_LINES = 40
TEXT_LIMIT = 80
VERIFY_SUFFIXES = (
    "assert_called_with",
    "assert_called_once",
    "assert_called_once_with",
    "assert_any_call",
    "assert_has_calls",
    "assert_not_called",
)


def extract(test_file: Path, target_type: str) -> dict[str, Any]:
    parsed = parse(test_file, "test file")
    simple = target_type.rsplit(".", 1)[-1]
    variables, _assigned_calls = _known_variables(parsed.tree, simple)
    parents = {
        child: parent
        for parent in ast.walk(parsed.tree)
        for child in ast.iter_child_nodes(parent)
    }
    constructors: list[list[str]] = []
    static_calls: list[dict[str, Any]] = []
    calls: list[dict[str, Any]] = []
    verified: list[str] = []
    stubs = _stubbed_values(parsed.tree, parsed.source)

    for node in ast.walk(parsed.tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id == simple:
            _add_once(constructors, _args(node, parsed.source))
        if isinstance(node.func, ast.Attribute):
            owner = node.func.value
            method = node.func.attr
            if isinstance(owner, ast.Name) and owner.id == simple:
                _add_once(static_calls, _fact(None, method, node, parsed.source))
            elif isinstance(owner, ast.Name) and owner.id in variables:
                fact = _fact(owner.id, method, node, parsed.source)
                returns = _return_annotation(node, parents)
                if returns:
                    fact["returns"] = returns
                key = f"{owner.id}.{method}"
                if key in stubs:
                    fact["stubbed_to"] = stubs[key]
                _add_once(calls, fact)
            if method in VERIFY_SUFFIXES and (
                isinstance(owner, ast.Attribute)
                and isinstance(owner.value, ast.Name)
                and owner.value.id in variables
            ):
                _add_once(verified, owner.attr)
    usage = _usage_lines(parsed.tree, parsed.source, simple, variables)
    if not any((constructors, static_calls, calls, verified)):
        raise ExtractionException(
            ErrorCode.TARGET_NOT_FOUND,
            f"the test does not construct, call or stub {simple}",
        )
    return {
        "status": "ok",
        "type": simple,
        "constructors": constructors[:MAX_FACTS],
        "static_calls": static_calls[:MAX_FACTS],
        "calls": calls[:MAX_FACTS],
        "verified": verified[:MAX_FACTS],
        "usage_lines": usage[:MAX_USAGE_LINES],
    }


def _known_variables(tree: ast.AST, simple: str) -> tuple[set[str], dict[str, ast.Call]]:
    variables: set[str] = set()
    assigned: dict[str, ast.Call] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and _name(node.annotation) == simple:
            variables.add(node.arg)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if _name(node.annotation) == simple:
                variables.add(node.target.id)
            if isinstance(node.value, ast.Call):
                assigned[node.target.id] = node.value
        elif isinstance(node, (ast.Assign, ast.NamedExpr)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if isinstance(node.value, ast.Call) and _call_is_type(node.value, simple):
                for target in targets:
                    if isinstance(target, ast.Name):
                        variables.add(target.id)
                        assigned[target.id] = node.value
        elif isinstance(node, ast.Call) and _call_is_type(node, simple):
            for parent in ast.walk(tree):
                if isinstance(parent, ast.Assign) and parent.value is node:
                    for target in parent.targets:
                        if isinstance(target, ast.Name):
                            variables.add(target.id)
    return variables, assigned


def _stubbed_values(tree: ast.AST, source: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.expr):
            targets = [node.targets[0]] if node.targets else []
            for target in targets:
                if (
                    isinstance(target, ast.Attribute)
                    and target.attr == "return_value"
                    and isinstance(target.value, ast.Attribute)
                    and isinstance(target.value.value, ast.Name)
                ):
                    result[f"{target.value.value.id}.{target.value.attr}"] = _clip(
                        _render(node.value, source)
                    )
    return result


def _fact(
    receiver: str | None, method: str, call: ast.Call, source: str
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    if receiver:
        result["receiver"] = receiver
    result["method"] = method
    result["args"] = _args(call, source)
    return result


def _return_annotation(call: ast.Call, parents: dict[ast.AST, ast.AST]) -> str | None:
    parent = parents.get(call)
    if isinstance(parent, ast.AnnAssign):
        return ast.unparse(parent.annotation)
    return None


def _name(annotation: ast.expr | None) -> str | None:
    if annotation is None:
        return None
    if isinstance(annotation, ast.Name):
        return annotation.id
    if isinstance(annotation, ast.Attribute):
        return annotation.attr
    if isinstance(annotation, ast.Subscript):
        return _name(annotation.value)
    return None


def _call_is_type(call: ast.Call, simple: str) -> bool:
    return isinstance(call.func, ast.Name) and call.func.id == simple


def _args(call: ast.Call, source: str) -> list[str]:
    values = [_render(item, source) for item in call.args[:MAX_ARGS]]
    values.extend(
        f"{item.arg}={_render(item.value, source)}"
        for item in call.keywords[: MAX_ARGS - len(values)]
        if item.arg is not None
    )
    return [_clip(value) for value in values]


def _usage_lines(
    tree: ast.AST, source: str, simple: str, variables: set[str]
) -> list[str]:
    tokens = variables | {simple}
    result: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt) or isinstance(
            node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        names = {
            child.id
            for child in ast.walk(node)
            if isinstance(child, ast.Name)
        }
        if not tokens.intersection(names):
            continue
        line = " ".join(_render(node, source).split())[:160]
        if line not in result:
            result.append(line)
    return result


def _render(node: ast.AST, source: str) -> str:
    return (ast.get_source_segment(source, node) or ast.unparse(node)).strip()


def _clip(text: str) -> str:
    flat = " ".join(text.split())
    return flat[:TEXT_LIMIT]


def _add_once(items: list[Any], value: Any) -> None:
    if value not in items:
        items.append(value)

