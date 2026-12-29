from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, cast

from .errors import ErrorCode, ExtractionException
from .source_parser import parse

Function = ast.FunctionDef | ast.AsyncFunctionDef


def resolve_target(src_dir: Path, target: str) -> tuple[Path, str | None]:
    parts = target.split(".")
    for split in range(len(parts), 0, -1):
        module_parts = parts[:split]
        module_file = src_dir.joinpath(*module_parts).with_suffix(".py")
        package_file = src_dir.joinpath(*module_parts, "__init__.py")
        if module_file.is_file():
            return module_file, None if split == len(parts) else ".".join(parts[split:])
        if package_file.is_file():
            return package_file, None if split == len(parts) else ".".join(parts[split:])
    # The path is still reported as the most natural module path for a typed failure.
    return src_dir.joinpath(*parts).with_suffix(".py"), None


def extract(src_dir: Path, target: str, method: str) -> dict[str, Any]:
    path, nested = resolve_target(src_dir, target)
    parsed = parse(path, f"target {target}")
    owner: ast.Module | ast.ClassDef = parsed.tree
    if nested:
        names = nested.split(".")
        owner = _find_class(parsed.tree.body, names, target)
    functions = [
        node for node in owner.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == method
    ]
    if not functions:
        raise ExtractionException(
            ErrorCode.METHOD_NOT_FOUND,
            f"method {method} is not declared in {target}",
        )
    overloads = [
        _function_fact(node, parsed.source, isinstance(owner, ast.ClassDef))
        for node in functions
    ]
    concrete = next(
        (item for item, node in zip(overloads, functions, strict=True)
         if not _has_decorator(node, "overload")),
        overloads[0],
    )
    fields = _fields(owner, parsed.source)
    return {
        "status": "ok",
        "class": target,
        "method": concrete["signature"],
        "methodSource": concrete["methodSource"],
        "fields": fields,
        "overloadCount": len(overloads),
        "overloads": overloads,
    }


def _find_class(body: list[ast.stmt], names: list[str], target: str) -> ast.ClassDef:
    cursor: list[ast.stmt] = body
    found: ast.ClassDef | None = None
    for name in names:
        found = next(
            (node for node in cursor
             if isinstance(node, ast.ClassDef) and node.name == name),
            None,
        )
        if found is None:
            raise ExtractionException(
                ErrorCode.TARGET_NOT_FOUND,
                f"class {target} is not declared in its Python module",
            )
        cursor = found.body
    return cast(ast.ClassDef, found)


def _function_fact(node: Function, source: str, class_member: bool) -> dict[str, Any]:
    decorator_names = ["@" + _render(decorator, source) for decorator in node.decorator_list]
    static = any(item.lstrip("@").split(".")[-1] == "staticmethod"
                 for item in decorator_names)
    parameters = []
    all_args = list(node.args.posonlyargs) + list(node.args.args)
    if class_member and not static and all_args and all_args[0].arg in {"self", "cls"}:
        all_args = all_args[1:]
    defaults: list[ast.expr | None] = [None] * (
        len(all_args) - len(node.args.defaults)
    ) + list(node.args.defaults)
    for argument, default in zip(all_args, defaults, strict=True):
        parameters.append(_parameter(argument, default, source))
    if node.args.vararg:
        parameters.append(_parameter(node.args.vararg, None, source, "vararg"))
    for argument, default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True):
        parameters.append(_parameter(argument, default, source, "kwonly"))
    if node.args.kwarg:
        parameters.append(_parameter(node.args.kwarg, None, source, "kwarg"))
    modifiers = []
    if isinstance(node, ast.AsyncFunctionDef):
        modifiers.append("async")
    for name in ("staticmethod", "classmethod", "property"):
        if any(item.lstrip("@").split(".")[-1] == name for item in decorator_names):
            modifiers.append(name)
    rendered = _function_source(node, source)
    return {
        "signature": _signature(node, source, class_member and not static),
        "returns": _annotation(node.returns, source),
        "modifiers": " ".join(modifiers),
        "decorators": decorator_names,
        "parameters": parameters,
        "methodSource": rendered,
    }


def _signature(node: Function, source: str, skip_receiver: bool) -> str:
    args = []
    positional = list(node.args.posonlyargs) + list(node.args.args)
    if skip_receiver and positional and positional[0].arg in {"self", "cls"}:
        positional = positional[1:]
    defaults = [None] * (len(positional) - len(node.args.defaults)) + list(node.args.defaults)
    for argument, default in zip(positional, defaults, strict=True):
        args.append(_signature_parameter(argument, default, source))
        if node.args.posonlyargs and argument is node.args.posonlyargs[-1]:
            args.append("/")
    if node.args.vararg:
        args.append("*" + _signature_parameter(node.args.vararg, None, source))
    elif node.args.kwonlyargs:
        args.append("*")
    for argument, default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True):
        args.append(_signature_parameter(argument, default, source))
    if node.args.kwarg:
        args.append("**" + _signature_parameter(node.args.kwarg, None, source))
    return f"{node.name}({', '.join(args)})"


def _signature_parameter(
    argument: ast.arg, default: ast.expr | None, source: str
) -> str:
    result = argument.arg
    annotation = _annotation(argument.annotation, source)
    if annotation:
        result += f": {annotation}"
    if default is not None:
        result += f" = {_render(default, source)}"
    return result


def _parameter(
    argument: ast.arg,
    default: ast.expr | None,
    source: str,
    kind: str = "positional",
) -> dict[str, Any]:
    return {
        "type": _annotation(argument.annotation, source),
        "name": argument.arg,
        "default": _render(default, source) if default is not None else None,
        "kind": kind,
        "varArgs": kind in {"vararg", "kwarg"},
    }


def _fields(owner: ast.Module | ast.ClassDef, source: str) -> str:
    fields: list[str] = []
    if isinstance(owner, ast.ClassDef):
        for class_member in owner.body:
            if (isinstance(class_member, ast.AnnAssign)
                    or isinstance(class_member, ast.Assign) and len(class_member.targets) == 1
                    or isinstance(class_member, ast.ClassDef) and class_member.name == "Config"):
                fields.append(_render(class_member, source))
    for candidate in ast.walk(owner):
        if (isinstance(candidate, (ast.FunctionDef, ast.AsyncFunctionDef))
                and candidate.name == "__init__"):
            for item in candidate.body:
                for child in ast.walk(item):
                    if (isinstance(child, (ast.Assign, ast.AnnAssign))
                            and _self_target(child)):
                        rendered = _render(child, source)
                        if rendered not in fields:
                            fields.append(rendered)
    return "\n".join(fields)


def _self_target(node: ast.Assign | ast.AnnAssign) -> bool:
    targets: list[ast.expr]
    if isinstance(node, ast.Assign):
        targets = list(node.targets)
    else:
        targets = [node.target]
    return any(
        isinstance(target, ast.Attribute)
        and isinstance(target.value, ast.Name)
        and target.value.id == "self"
        for target in targets
    )


def _annotation(node: ast.expr | None, source: str) -> str:
    return _render(node, source) if node is not None else ""


def _has_decorator(node: Function, name: str) -> bool:
    return any(
        _decorator_name(decorator).split(".")[-1] == name
        for decorator in node.decorator_list
    )


def _decorator_name(node: ast.expr) -> str:
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_decorator_name(node.value)}.{node.attr}"
    return ast.unparse(node)


def _function_source(node: Function, source: str) -> str:
    lines = source.splitlines(keepends=True)
    start = min(
        [node.lineno, *(decorator.lineno for decorator in node.decorator_list)]
    )
    end = node.end_lineno or node.lineno
    return "".join(lines[start - 1:end]).strip()


def _render(node: ast.AST, source: str) -> str:
    return (ast.get_source_segment(source, node) or ast.unparse(node)).strip()

