from __future__ import annotations

import libcst as cst

from .decorators import merge_decorators


def merge_function(old: cst.FunctionDef, new: cst.FunctionDef) -> cst.FunctionDef:
    new_body = new.body
    if _placeholder_body(new_body):
        new_body = old.body
    return old.with_changes(
        asynchronous=old.asynchronous,
        params=new.params,
        returns=new.returns or old.returns,
        type_parameters=new.type_parameters or old.type_parameters,
        decorators=merge_decorators(old.decorators, new.decorators),
        body=new_body,
    )


def _placeholder_body(body: cst.BaseSuite) -> bool:
    if not isinstance(body, cst.IndentedBlock):
        return False
    return len(body.body) == 1 and (
        isinstance(body.body[0], cst.SimpleStatementLine)
        and len(body.body[0].body) == 1
        and isinstance(body.body[0].body[0], cst.Expr)
        and isinstance(body.body[0].body[0].value, (cst.Ellipsis, cst.Name))
        and (isinstance(body.body[0].body[0].value, cst.Ellipsis)
             or body.body[0].body[0].value.value in {"pass", "NotImplemented"})
    )

