# ast_weaver_python

Deterministic LibCST weaving for Python 3.11+ and FastAPI projects. The CLI keeps the
`ast_weaver_java` JSON envelope, operation ordering, exit-code meanings, path jail,
per-file lock, and atomic-write behavior.

```bash
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
ast-weaver-python --root <project> --changes-json <payload.json>
```

Required payload keys are `targetFile` and `export`. Supported content channels are
ordered `operations[]`, followed by `members[]` and `declarations[]` as PATCH sugar.
`export` is a dotted module/class owner; `""` and `__module__` name the module. Methods,
async functions, decorators, class bases, Pydantic fields, and dataclass fields are CST
nodes, so untouched source regions retain their original text.

Optional semantic checking uses `--venv <dir>` or `--python-executable <path>`.
New syntax, ruff, or mypy findings block the write; pre-existing findings are warnings.
If ruff or mypy is not installed, their optional gate is reported as a warning.

Run the regression suite with:

```bash
python -m pytest
```

