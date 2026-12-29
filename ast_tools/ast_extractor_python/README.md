# AST Extractor for Python

`ast_extractor_python` is a deterministic, read-only Python 3.11+ CLI that extracts
structured API contracts with the standard-library `ast` module. It is the Python
backend for the blackboard factory's `tool-ast-extractor` stage.

It mirrors the Java extractor's outer contract:

- two extraction modes;
- one JSON document on stdout;
- typed errors on stdout and human diagnostics on stderr;
- the same process exit-code meanings;
- bounded, deduplicated findings;
- no source-file writes.

The extractor is intentionally separate from the Python code weaver. Extraction uses
`ast` because it needs syntax facts, not formatting preservation. `ast_weaver_python`
uses LibCST because it must preserve untouched formatting while editing source.

## Where it sits

```mermaid
flowchart LR
  TEST["agent-tester"] --> RED["sealed red-phase record"]
  RED --> WATCH["watchers/ast-extractor.py"]
  WATCH --> DISPATCH["ast-dispatcher.py"]
  DISPATCH --> PY["Python builder"]
  PY --> EXTRACT["ast-extractor-python"]
  EXTRACT --> CONTEXT["ast-context/T1.json"]
  CONTEXT --> CODER["agent-coder"]
```

The Python builder:

- detects `pyproject.toml`, `requirements.txt`, or `setup.py`;
- resolves the Python extractor from `AST_PYTHON_TOOL_ROOT`;
- prefers its `.venv` executable;
- falls back to an installed `ast-extractor-python` entrypoint;
- invokes native extraction for an existing production class/module;
- invokes test-contract extraction for a greenfield production unit;
- falls back to the dispatcher's raw usage contract if the tool is unavailable.

Tool identity includes the Python extractor's `.py` and `.toml` sources, so a fixed
extractor makes old AST refusals stale and eligible for re-extraction.

## Existing-source mode

Extract a class method:

```bash
ast-extractor-python \
  --src-dir src \
  --target-class app.services.tax.TaxCalculator \
  --target-method calculate
```

Extract a module-level FastAPI route:

```bash
ast-extractor-python \
  --src-dir src \
  --target-module app.api.routes \
  --target-method create_session
```

Target resolution accepts a dotted module plus an optional nested class:

```text
app.services.tax.TaxCalculator
  -> src/app/services/tax.py
  -> class TaxCalculator

app.api.routes
  -> src/app/api/routes.py
  -> module-level definitions
```

A package target may also resolve through `__init__.py`.

The engine returns:

```json
{
  "status": "ok",
  "class": "app.services.tax.TaxCalculator",
  "method": "calculate(amount: float)",
  "methodSource": "@router.post(...)\nasync def calculate(...): ...",
  "fields": "currency: str = \"USD\"\nself.provider = provider",
  "overloadCount": 2,
  "overloads": [
    {
      "signature": "calculate(amount: int)",
      "returns": "int",
      "modifiers": "",
      "decorators": ["@overload"],
      "parameters": [
        {
          "type": "int",
          "name": "amount",
          "default": null,
          "kind": "positional",
          "varArgs": false
        }
      ],
      "methodSource": "@overload\ndef calculate(...): ..."
    }
  ]
}
```

The returned overload list contains every matching `FunctionDef` or `AsyncFunctionDef`
in source order, including `@overload` stubs and the concrete implementation. When a
concrete implementation exists, that entry is repeated in `method` and `methodSource`;
an overload-only target falls back to the first entry. This prevents backward-compatible
readers from receiving an ellipsis stub instead of the implemented body.

Extracted function facts include:

- positional, positional-only, keyword-only, vararg, and kwarg parameters;
- annotations and defaults rendered from the original source;
- `async`, `staticmethod`, `classmethod`, and `property` modifiers;
- complete decorator source, including FastAPI decorator arguments;
- annotated return type;
- original method source.

Fields include:

- class-body `AnnAssign` fields such as Pydantic model fields;
- class-body assignments;
- `self.<attribute>` assignments inside `__init__`.
- `model_config = ConfigDict(...)` assignments and nested Pydantic v1 `class Config:`
  blocks.

Extracting a requested `@field_validator` or `@model_validator` method preserves its
decorators, parameters, annotations, and complete body. FastAPI parameter annotations
such as `Annotated[..., Depends(...)]` are rendered from the original AST source.

## Greenfield test-contract mode

```bash
ast-extractor-python \
  --test-file tests/test_tax_calculator.py \
  --target-type TaxCalculator
```

This mode reads a pytest or unittest test as the executable specification when the
production type does not exist yet.

It extracts:

- constructors;
- static/class calls through `TargetType.method(...)`;
- instance calls through variables, fixtures, and parameters typed as or assigned from
  the target type;
- annotated assignment return types;
- `mock.method.return_value` stubs;
- `assert_called*` verification interactions;
- bounded usage statements.

Example:

```json
{
  "status": "ok",
  "type": "TaxCalculator",
  "constructors": [["provider", "\"USD\""], []],
  "static_calls": [
    {"method": "zero_rate", "args": ["\"USD\""]}
  ],
  "calls": [
    {
      "receiver": "calculator",
      "method": "calculate",
      "args": ["amount"],
      "returns": "Money",
      "stubbed_to": "expected"
    }
  ],
  "verified": ["flush"],
  "usage_lines": [
    "calculator = TaxCalculator(provider, \"USD\")"
  ]
}
```

Contract discovery is AST-based. Comments and string literals do not create calls.
`usage_lines` is also derived from AST statements containing real target names, not
from raw line matching.

Known target variables are discovered from:

- typed parameters such as `calculator: TaxCalculator`;
- typed assignments such as `calculator: TaxCalculator = ...`;
- assignments initialized by `TaxCalculator(...)`.

This remains syntactic extraction: the tool does not import or execute the inspected
test module and does not resolve dynamic fixture return types at runtime.

## Exit codes and error envelope

| Exit | `errorCode` | Meaning |
|---:|---|---|
| `0` | — | extraction completed |
| `1` | `USAGE_ERROR` | missing/unknown argument or invalid mode |
| `1` | `INTERNAL_ERROR` | unexpected tool defect |
| `2` | `TARGET_NOT_FOUND` | file/module/class absent or test pins no target |
| `3` | `METHOD_NOT_FOUND` | module/class has no matching method |
| `4` | `SOURCE_UNPARSEABLE` | invalid UTF-8 or Python syntax |
| `6` | `IO_ERROR` | file could not be read |

Failure example:

```json
{
  "status": "error",
  "errorCode": "METHOD_NOT_FOUND",
  "message": "method calculate is not declared in app.services.tax.TaxCalculator"
}
```

With `--verbose`, traceback details go to stderr. Stdout remains a single JSON result.

## Deterministic limits

| Item | Maximum |
|---|---:|
| constructors, static calls, calls, or verifications | 20 each |
| arguments per call | 8 |
| usage lines | 40 |
| argument/value text | 80 characters |
| usage line | 160 characters |

Equivalent findings are deduplicated while preserving first AST traversal order.

## Design

```mermaid
flowchart TD
  CLI["cli.py<br/>argument + exit-code boundary"]
  PARSER["source_parser.py<br/>strict UTF-8 + ast.parse"]
  SOURCE["source_engine.py<br/>module/class/function extraction"]
  TEST["test_engine.py<br/>test-derived API contract"]
  JSON["stdlib json"]

  CLI --> SOURCE
  CLI --> TEST
  SOURCE --> PARSER
  TEST --> PARSER
  SOURCE --> JSON
  TEST --> JSON
```

### `source_parser.py`

The parser owns input failures:

- missing file → `TARGET_NOT_FOUND`;
- other read failures → `IO_ERROR`;
- invalid UTF-8 or `SyntaxError` → `SOURCE_UNPARSEABLE`.

Parsing uses `type_comments=True` and never executes imports or application code.

### `source_engine.py`

The source engine resolves the module/class path and extracts syntax-preserving
segments with `ast.get_source_segment`. No symbol solver or classpath is used.

### `test_engine.py`

The test engine indexes target-typed receivers, tracks constructor assignments, walks
method calls and mocks, and creates bounded structured facts. Dynamic behavior is not
evaluated.

### `cli.py`

The CLI is the only process boundary. It enforces mutually exclusive source/test
modes, maps typed exceptions, emits one JSON document, and controls traceback output.

## Safety properties

The extractor:

- is read-only;
- does not import the target project;
- does not execute test code;
- does not run a shell command;
- does not access the network;
- never writes into the generated project or blackboard.

The outer `tool-ast-extractor` watcher owns freshness, claims, locks, persisted results,
and retry policy.

## Build and run

There are no runtime dependencies.

```bash
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/ast-extractor-python --help
```

Verification:

```bash
.venv/bin/ruff check src tests
.venv/bin/mypy src
.venv/bin/pytest -q
```

## Integration configuration

Repository root `.env`:

```dotenv
AST_PYTHON_TOOL_ROOT=ast_tools/ast_extractor_python
```

The Java extractor remains independently configured through `AST_TOOL_ROOT` and
`AST_JAR_NAME`. The dispatcher selects the executable by task/project language; the
presence of the Python extractor does not replace the Java tool.

## Project layout

```text
ast_extractor_python/
├── pyproject.toml
├── README.md
├── src/ast_extractor_python/
│   ├── cli.py
│   ├── errors.py
│   ├── source_parser.py
│   ├── source_engine.py
│   └── test_engine.py
└── tests/test_extractor.py
```
