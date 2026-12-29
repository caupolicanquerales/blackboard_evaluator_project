from __future__ import annotations

from collections.abc import Sequence
from typing import cast

import libcst as cst

from .errors import payload_error
from .matchers.classes import identity, merge_class, merge_statement
from .matchers.decorators import merge_decorators
from .matchers.imports import _clean_fence, merge_imports
from .payload import Operation, Payload

Statement = cst.SimpleStatementLine | cst.BaseCompoundStatement


class WeaveOutcome:
    def __init__(self, source: str, changes: list[str], imports: list[str]) -> None:
        self.source = source
        self.changes = changes
        self.imports = imports


def _class_export(payload: Payload) -> bool:
    """True when the export names a class container the payload may need to materialize."""
    return payload.is_class_container()


def _binds_self(declaration: str) -> bool:
    try:
        module = cst.parse_module(declaration)
    except cst.ParserSyntaxError:
        return False
    for statement in module.body:
        if isinstance(statement, cst.FunctionDef):
            params = [*statement.params.posonly_params, *statement.params.params]
            return bool(params) and params[0].name.value in {"self", "cls"}
    return False


def weave(source: str, payload: Payload) -> WeaveOutcome:
    try:
        module = cst.parse_module(source)
    except cst.ParserSyntaxError as error:
        raise payload_error(f"target cannot be parsed by LibCST: {error}") from error
    module, added_imports = merge_imports(module, payload.imports)
    changes = [f"added import {item}" for item in added_imports]

    path = [part for part in payload.export.split(".") if part and part != "__module__"]

    # A brand-new unit carries no container to patch into: materialize the export class first,
    # with the payload's decorators and bases, so members and the unit method have a home.
    created = False
    if path and _class_export(payload) and _find_path(module.body, path) is None:
        module = _create_container(module, path, payload)
        created = True
        changes.append(f"created class:{path[-1]}")

    for operation in payload.channels():
        module, accounting = _apply(module, payload.export, operation, payload)
        changes.extend(accounting)

    # Where the unit's single method lands: inside the export class when it is a real method
    # (binds self/cls) or a Protocol/port declaration (self-less methods still belong to the
    # class); otherwise (a plain class's module-level factory) at module scope.
    declaration = payload.unit_method()
    if declaration:
        into_class = payload.is_protocol_like() or _binds_self(declaration)
        scope = payload.export if (payload.is_class_container() and into_class) else "__module__"
        module, accounting = _apply(module, scope, Operation("ADD", text=declaration), payload)
        changes.extend(accounting)

    if created:
        module = _strip_placeholder_pass(module, path)
    return WeaveOutcome(module.code, changes, added_imports)


def _create_container(module: cst.Module, path: list[str], payload: Payload) -> cst.Module:
    decorators = payload.class_annotations()
    bases = payload.bases

    def build(names: list[str]) -> cst.ClassDef:
        name = names[0]
        if len(names) == 1:
            deco = "".join(f"@{item.lstrip('@')}\n" for item in decorators)
            base_text = f"({', '.join(bases)})" if bases else ""
            shell = cst.parse_module(f"{deco}class {name}{base_text}:\n    pass\n")
        else:
            child = cst.Module(body=[]).code_for_node(build(names[1:])).rstrip("\n")
            indented = "\n".join(("    " + line) if line.strip() else "" for line in child.splitlines())
            shell = cst.parse_module(f"class {name}:\n{indented}\n")
        node = shell.body[0]
        assert isinstance(node, cst.ClassDef)
        return node

    return module.with_changes(body=[*module.body, build(path)])


def _strip_placeholder_pass(module: cst.Module, path: list[str]) -> cst.Module:
    owner = _find_path(module.body, path)
    if not isinstance(owner, cst.ClassDef) or not isinstance(owner.body, cst.IndentedBlock):
        return module
    body = list(cast(Sequence[Statement], owner.body.body))
    kept = [item for item in body if not _is_pass(item)]
    if not kept or len(kept) == len(body):
        return module
    return _replace_path(module, path, kept)


def _is_pass(node: cst.CSTNode) -> bool:
    return (isinstance(node, cst.SimpleStatementLine) and len(node.body) == 1
            and isinstance(node.body[0], cst.Pass))



def _apply(module: cst.Module, export: str, operation: Operation, payload: Payload
           ) -> tuple[cst.Module, list[str]]:
    path = [part for part in export.split(".") if part and part != "__module__"]
    owner = _find_path(module.body, path)
    if path and owner is None:
        raise payload_error(f"export not found: {payload.export}")
    if not path and operation.op != "PATCH":
        target = _parse_statement(operation.text or operation.target)
        body = list(module.body)
        return _edit_module(module, body, operation, target)

    if isinstance(owner, cst.Module):
        body = list(owner.body)
    elif isinstance(owner, cst.ClassDef) and isinstance(owner.body, cst.IndentedBlock):
        body = list(cast(Sequence[Statement], owner.body.body))
    else:
        raise payload_error(f"export is not a module or class owner: {payload.export}")

    if operation.op in {"ADD", "PATCH", "REPLACE"}:
        target = _parse_statement(operation.text)
        if operation.op == "ADD":
            key = identity(target)
            if any(identity(item) == key for item in body):
                accounting = [f"unchanged {key or operation.text}"]
            else:
                body.append(target)
                accounting = [f"added {key or operation.text}"]
        else:
            key = identity(target)
            index = next((i for i, item in enumerate(body) if identity(item) == key), -1)
            if index < 0 and operation.op == "REPLACE":
                raise payload_error(f"operation target not found: {key or operation.text}")
            if index < 0:
                body.append(target)
                accounting = [f"added {key or operation.text}"]
            else:
                previous = body[index]
                merged = merge_statement(previous, target)
                if operation.op == "REPLACE":
                    merged = target
                if payload.decorators and isinstance(merged, cst.FunctionDef):
                    decorators = tuple(_parse_decorator(item) for item in payload.decorators)
                    merged = merged.with_changes(
                        decorators=merge_decorators(merged.decorators, decorators))
                if payload.bases and isinstance(merged, cst.ClassDef):
                    merged = merge_class(merged, merged, payload.bases)
                body[index] = merged
                state = "unchanged" if module_code(previous) == module_code(merged) else "replaced"
                accounting = [f"{state} {key or operation.text}"]
    else:
        target = _parse_statement(operation.target)
        key = identity(target)
        index = next((i for i, item in enumerate(body) if identity(item) == key), -1)
        if index < 0:
            raise payload_error(f"operation target not found: {operation.target}")
        if operation.op == "REMOVE":
            del body[index]
            accounting = [f"removed {key}"]
        else:
            renamed = _rename(body[index], operation.to)
            body[index] = renamed
            accounting = [f"renamed {key} -> {operation.to}"]
    replaced = _replace_path(module, path, body)
    return replaced, accounting


def _edit_module(module: cst.Module, body: list[Statement],
                 operation: Operation, target: Statement
                 ) -> tuple[cst.Module, list[str]]:
    key = identity(target)
    index = next((i for i, item in enumerate(body) if identity(item) == key), -1)
    if operation.op == "ADD":
        if index >= 0:
            return module, [f"unchanged {key}"]
        body.append(target)
        return module.with_changes(body=body), [f"added {key}"]
    if operation.op == "REMOVE" or operation.op == "RENAME":
        if index < 0:
            raise payload_error(f"operation target not found: {operation.target}")
        if operation.op == "REMOVE":
            del body[index]
            return module.with_changes(body=body), [f"removed {key}"]
        body[index] = _rename(body[index], operation.to)
        return module.with_changes(body=body), [f"renamed {key} -> {operation.to}"]
    if index < 0:
        body.append(target)
        return module.with_changes(body=body), [f"added {key}"]
    merged = target if operation.op == "REPLACE" else merge_statement(body[index], target)
    body[index] = merged
    return module.with_changes(body=body), [f"replaced {key}"]


def _find_path(body: Sequence[Statement], path: list[str]) -> cst.Module | cst.ClassDef | None:
    if not path:
        return cst.Module(body=body)
    cursor = body
    found: cst.ClassDef | cst.FunctionDef | None = None
    for part in path:
        found = next((node for node in cursor
                      if isinstance(node, (cst.ClassDef, cst.FunctionDef))
                      and node.name.value == part), None)
        if found is None:
            return None
        if isinstance(found.body, cst.IndentedBlock):
            cursor = list(cast(Sequence[Statement], found.body.body))
        else:
            return None
    return found if isinstance(found, cst.ClassDef) else None


def _replace_path(module: cst.Module, path: list[str], new_body: list[Statement]) -> cst.Module:
    def replace_body(body: list[Statement], depth: int) -> list[Statement]:
        if depth == len(path):
            return new_body
        name = path[depth]
        result = list(body)
        for index, node in enumerate(result):
            if isinstance(node, cst.ClassDef) and node.name.value == name:
                assert isinstance(node.body, cst.IndentedBlock)
                child = replace_body(list(cast(Sequence[Statement], node.body.body)), depth + 1)
                result[index] = node.with_changes(body=node.body.with_changes(body=child))
                return result
        raise payload_error(f"export not found: {'.'.join(path)}")
    return module.with_changes(body=replace_body(list(module.body), 0))


def _parse_statement(text: str) -> Statement:
    try:
        statement = cst.parse_statement(_clean_fence(text))
    except (cst.ParserSyntaxError, Exception) as error:
        raise payload_error(f"invalid Python declaration: {error}") from error
    if identity(statement) is None:
        raise payload_error("operation text must be a class, function, or annotated/assigned field")
    return statement


def _parse_decorator(text: str) -> cst.Decorator:
    expression = text.lstrip()[1:] if text.lstrip().startswith("@") else text
    parsed = cst.parse_module(f"{'@' + expression}\ndef __x():\n    pass\n")
    function = parsed.body[-1]
    assert isinstance(function, cst.FunctionDef) and function.decorators
    return function.decorators[0]


def _rename(node: Statement, new_name: str) -> Statement:
    if not new_name.isidentifier():
        raise payload_error(f"rename target is not an identifier: {new_name}")
    if isinstance(node, (cst.FunctionDef, cst.ClassDef)):
        return node.with_changes(name=cst.Name(new_name))
    if isinstance(node, cst.SimpleStatementLine):
        part = node.body[0]
        if isinstance(part, cst.AnnAssign) and isinstance(part.target, cst.Name):
            return node.with_changes(body=(part.with_changes(target=cst.Name(new_name)), *node.body[1:]))
        if isinstance(part, cst.Assign) and part.targets:
            target = part.targets[0]
            if isinstance(target.target, cst.Name):
                targets = (target.with_changes(target=cst.Name(new_name)), *part.targets[1:])
                return node.with_changes(body=(part.with_changes(targets=targets), *node.body[1:]))
    raise payload_error("declaration cannot be renamed")


def module_code(node: cst.CSTNode) -> str:
    return cst.Module(body=[]).code_for_node(node)

