# --- G5: the multi-file mechanics are policed STATICALLY (2026-12-04: the _lib
#         split shipped one missing import - park() calling ensure_dirs - and
#         NOTHING caught it until a smoke test walked the park path minutes later.
#         An unresolved free name is a NameError with a timer attached; the class
#         is decidable without running anything, so it is decided that way. This
#         check runs no role, imports no engine module, and reads only the
#         watchers/ tree: pure structure, the same law-shape as every G case.
import ast as _g5ast
import builtins as _g5b

_g5_dunder = {"__file__", "__name__", "__package__", "__spec__",
              "__loader__", "__builtins__", "__doc__"}
_g5_bad = []
for _g5_p in sorted((REPO / "watchers").rglob("*.py")):
    if "__pycache__" in str(_g5_p):
        continue
    try:
        _g5_tree = _g5ast.parse(_g5_p.read_text(encoding="utf-8"))
    except SyntaxError as _g5e:
        _g5_bad.append(f"{_g5_p.name}: syntax error line {_g5e.lineno}")
        continue
    _g5_names = set(dir(_g5b)) | _g5_dunder
    for _g5_n in _g5ast.walk(_g5_tree):
        if isinstance(_g5_n, _g5ast.Import):
            for _g5_a in _g5_n.names:
                _g5_names.add(_g5_a.asname or _g5_a.name.split(".")[0])
        elif isinstance(_g5_n, _g5ast.ImportFrom):
            for _g5_a in _g5_n.names:
                _g5_names.add(_g5_a.asname or _g5_a.name)
        elif isinstance(_g5_n, (_g5ast.FunctionDef, _g5ast.AsyncFunctionDef, _g5ast.ClassDef)):
            _g5_names.add(_g5_n.name)
            if isinstance(_g5_n, (_g5ast.FunctionDef, _g5ast.AsyncFunctionDef)):
                for _g5_a in _g5ast.walk(_g5_n.args):
                    if isinstance(_g5_a, _g5ast.arg):
                        _g5_names.add(_g5_a.arg)
        elif isinstance(_g5_n, _g5ast.ExceptHandler) and _g5_n.name:
            _g5_names.add(_g5_n.name)
        elif isinstance(_g5_n, _g5ast.Name) and isinstance(_g5_n.ctx, _g5ast.Store):
            _g5_names.add(_g5_n.id)  # every binding store: assign, for, with, walrus, comps
    for _g5_n in _g5ast.walk(_g5_tree):
        if (isinstance(_g5_n, _g5ast.Name) and isinstance(_g5_n.ctx, _g5ast.Load)
                and _g5_n.id not in _g5_names):
            _g5_bad.append(f"{_g5_p.name}: unresolved '{_g5_n.id}' (line {_g5_n.lineno})")
check("G5 every file under watchers/ - scripts and the _lib package alike - has NO "
      "unresolved free name: the split-class NameError is decided statically, not "
      "discovered at runtime through whichever smoke path happens to reach the line",
      not _g5_bad, str(_g5_bad)[:400])
