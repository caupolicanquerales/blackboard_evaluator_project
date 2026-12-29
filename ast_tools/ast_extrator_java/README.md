# AST Extractor for Java

`ast_extrator_java` is a deterministic, read-only Java CLI that extracts compact JSON
contracts with JavaParser. It is the Java-specific backend used by the blackboard
factory's `tool-ast-extractor` stage.

The project name and Maven artifact are intentionally spelled
`ast_extrator_java`, matching `AST_TOOL_ROOT` in the repository `.env`.

The extractor serves two different cases:

1. **Existing production type** — describe a method already present in a Java class.
2. **Greenfield production type** — derive the API demanded by a unit's own test before
   the production type exists.

It does not edit source files, compile the target project, resolve a classpath, run the
tests, or decide whether generated production code is correct. Its responsibility ends
with producing structured facts for the coder and the next deterministic gate.

## Where it sits in the system

```mermaid
flowchart LR
  T1["agent-tester<br/>writes test"] --> RED["red_guard<br/>seals red + freezes test"]
  RED --> WATCHER["watchers/ast-extractor.py"]
  WATCHER --> DISPATCH["ast-dispatcher.py"]
  DISPATCH --> BUILDER["Java builder"]
  BUILDER --> JAR["ast_extrator_java JAR"]
  JAR -->|JSON on stdout| CONTEXT["blackboard/ast-context/T1.json"]
  CONTEXT --> CODER["agent-coder<br/>writes payload, not source"]
```

The outer orchestration stays language-neutral:

- `watchers/ast-extractor.py` decides whether a contract is owed or stale.
- `witness/dispatchers.py` invokes the AST carrier and classifies tool outcomes.
- `.opencode/skills/ast-dispatcher/ast-dispatcher.py` selects a language builder.
- `.opencode/skills/ast-dispatcher/builders/java.py` resolves the target, method, and JAR.
- this project parses Java and emits the contract.

The Java builder can automatically build the JAR if it is absent. Build errors are
reported to stderr so that the dispatcher's stdout remains valid JSON.

## Modes

### 1. Existing source extraction

```bash
java -jar target/ast_extrator_java-0.0.1-SNAPSHOT.jar \
  -s src/main/java \
  -t com.example.TaxCalculator \
  -m calculate
```

Equivalent long flags:

```bash
--src-dir --target-class --target-method
```

The engine derives the source path from the fully qualified target class:

```text
com.example.TaxCalculator
  -> <src-dir>/com/example/TaxCalculator.java
```

It then:

1. reads that file as strict UTF-8;
2. parses it with JavaParser at `BLEEDING_EDGE` language level;
3. finds the named type;
4. finds every overload with the requested method name;
5. returns the first overload in backward-compatible top-level fields;
6. returns all overloads in a typed array;
7. includes the type's field source text.

Example result:

```json
{
  "status": "ok",
  "class": "com.example.TaxCalculator",
  "method": "calculate(double)",
  "methodSource": "public BigDecimal calculate(double amount) { ... }",
  "fields": "private final RateProvider rates;",
  "overloadCount": 2,
  "overloads": [
    {
      "signature": "calculate(double)",
      "returns": "BigDecimal",
      "modifiers": "public",
      "parameters": [
        {
          "type": "double",
          "name": "amount",
          "varArgs": false
        }
      ],
      "methodSource": "public BigDecimal calculate(double amount) { ... }"
    }
  ]
}
```

This mode is used when the production file already exists and the coder must preserve
or extend its actual API.

### 2. Test-derived greenfield contract

```bash
java -jar target/ast_extrator_java-0.0.1-SNAPSHOT.jar \
  --test-file src/test/java/com/example/TaxCalculatorTest.java \
  --target-type com.example.TaxCalculator
```

This mode treats the frozen test as the executable specification. It walks the test's
syntax tree and extracts only facts that refer to the named production type:

- constructor invocations and their arguments;
- static calls such as `TaxCalculator.rate(...)`;
- instance calls through variables, fields, or parameters typed as the target;
- explicit return types from assignments such as `Money result = unit.calculate(...)`;
- Mockito-style stub values from `when(...).thenReturn(...)`;
- verified interactions from `verify(unit).method(...)`;
- bounded usage lines for surrounding context.

Mentions in comments or strings are not interpreted as API calls. The behavior is based
on AST nodes, not regular-expression searches.

Example result:

```json
{
  "status": "ok",
  "type": "TaxCalculator",
  "constructors": [
    ["provider", "\"USD\""],
    []
  ],
  "static_calls": [
    {
      "method": "zeroRate",
      "args": []
    }
  ],
  "calls": [
    {
      "receiver": "calculator",
      "method": "calculate",
      "args": ["money"],
      "returns": "Money",
      "stubbed_to": "expected"
    }
  ],
  "verified": ["publish"],
  "usage_lines": [
    "TaxCalculator calculator = new TaxCalculator(provider, \"USD\");",
    "Money result = calculator.calculate(money);"
  ]
}
```

`usage_lines` is deliberately supplementary. The structured constructor, call, return,
stub, and verification arrays are the primary contract. Lines are generated from
JavaParser's normalized compilation-unit text, filtered to lines containing the target
type or a known target-typed variable.

## Architecture

```mermaid
flowchart TD
  CLI["AstExtractorApplication<br/>argument + exit-code boundary"]
  SP["SourceParser<br/>UTF-8 + JavaParser"]
  PROD["AstExtractorEngine<br/>existing class contract"]
  TEST["TestContractEngine<br/>greenfield test contract"]
  JSON["Jackson JSON nodes"]

  CLI -->|source mode| PROD
  CLI -->|test mode| TEST
  PROD --> SP
  TEST --> SP
  PROD --> JSON
  TEST --> JSON
  JSON --> OUT["one JSON document on stdout"]
```

### `AstExtractorApplication`

The process boundary:

- parses the two mutually exclusive command forms;
- constructs the correct engine;
- prints one JSON result;
- sends human-readable diagnostics to stderr;
- prints a stack trace only with `--verbose`;
- maps typed extraction failures to process exit codes.

There is no Spring context or other framework runtime. The Spring Boot parent in
`pom.xml` is used for dependency and plugin version management only.

### `SourceParser`

The common syntax boundary:

- reads one file as UTF-8;
- creates an invocation-local JavaParser;
- uses `ParserConfiguration.LanguageLevel.BLEEDING_EDGE`;
- translates missing files and I/O failures into typed extractor errors;
- refuses unsuccessful parser results before an engine can inspect them.

The parser is state-local to the process. No module-global parse configuration is
mutated.

### `AstExtractorEngine`

The existing-source engine:

- converts the fully qualified class name to a relative source path;
- locates a matching `TypeDeclaration`;
- retrieves every overload by method name;
- records method signatures, return types, modifiers, typed parameters, varargs, and
  rendered method bodies;
- emits the complete field source block.

It intentionally does not infer the correct overload from the test. Returning every
overload lets the caller retain all existing alternatives.

### `TestContractEngine`

The greenfield engine:

- indexes variables and parameters declared with the target type;
- detects AST construction and method-call expressions;
- follows Mockito stubbing and verification call shapes;
- deduplicates equivalent findings while preserving first-seen order;
- derives a declared return type only when the call initializes a non-`var` variable;
- rejects a test that never constructs, calls, stubs, verifies, or otherwise names the
  target through a known usage line.

## Output and exit-code contract

Success always has `status: "ok"` and exits `0`.

Failures emit:

```json
{
  "status": "error",
  "errorCode": "METHOD_NOT_FOUND",
  "message": "method calculate is not declared in com.example.TaxCalculator"
}
```

| Exit | `errorCode` | Meaning |
|---:|---|---|
| `0` | — | extraction completed |
| `1` | `USAGE_ERROR` | missing/unknown CLI argument or argument combination |
| `1` | `INTERNAL_ERROR` | unexpected extractor failure |
| `2` | `TARGET_NOT_FOUND` | source/test file missing, type absent, or test pins no target use |
| `3` | `METHOD_NOT_FOUND` | existing type has no method with the requested name |
| `4` | `SOURCE_UNPARSEABLE` | JavaParser could not parse the source |
| `6` | `IO_ERROR` | file could not be read |

The dispatcher consumes this JSON as typed tool output. Human-readable stderr text is
diagnostic only and is not used as the semantic contract.

## Safety and determinism

The extractor is read-only:

- it does not create or update target source files;
- it does not run generated code;
- it does not make network requests;
- it does not build or mutate the inspected project.

Deterministic limits prevent an unusually large test from creating unbounded prompts:

| Item | Limit |
|---|---:|
| constructors/calls/static calls/verifications | 20 of each |
| constructor/call arguments | 8 per fact |
| usage lines | 40 |
| individual argument/value or usage text | 80 characters |
| usage line | 160 characters |

Duplicate constructor argument lists and duplicate structured call facts are removed.
Ordering is AST traversal order.

## Semantic limits

This is syntactic extraction, not semantic compilation.

- A call is recognized from source shapes and declared Java syntax.
- It does not use symbol solving or the target project's classpath.
- Type aliases and fully resolved generic relationships are not inferred.
- Instance calls are associated with variables, fields, and parameters whose written
  type is the requested simple type.
- Inference beyond explicit declarations, such as a `var` receiver's resolved type,
  is intentionally not attempted.
- `usage_lines` cannot replace the structured arrays and should not be treated as a
  formal parser.

These constraints keep the tool fast and independent of the generated project's build
state. Compilation and semantic correctness remain the responsibility of the code
weaver and green gate.

## Build

Prerequisites:

- Java 21;
- Maven or the checked-in Maven wrapper.

Run tests and build the fat JAR:

```bash
./mvnw test
./mvnw -DskipTests package
```

The shade plugin packages JavaParser and Jackson dependencies and sets
`com.capo.ast_extractor.AstExtractorApplication` as the manifest main class.

Default output:

```text
target/ast_extrator_java-0.0.1-SNAPSHOT.jar
```

The dispatcher normally resolves the project root, this exact `AST_JAR_NAME`, or the
newest eligible fat JAR under `target/`.

## Tests

`src/test/java/com/capo/ast_extractor/AstExtractorApplicationTest.java` covers:

- all overloads and the backward-compatible first-overload fields;
- parameters, varargs, modifiers, fields, and rendered method source;
- typed exit codes and one JSON error document;
- no stack trace unless `--verbose` is requested;
- constructors, static calls, instance calls, return types, stubs, and verification;
- exclusion of comments and string literals;
- rejection of tests that do not use the target type.

Run:

```bash
./mvnw test
```

## Integration configuration

The repository root `.env` configures the dispatcher:

```dotenv
AST_TOOL_ROOT=ast_tools/ast_extrator_java
AST_JAR_NAME=ast_extrator_java-0.0.1-SNAPSHOT.jar
```

The tool's executable identity participates in the stage-2 freshness checks. A rebuilt
extractor changes the tool input identity, so stale extraction or refusal records can
be reconsidered without rewriting the task contract.

## Project layout

```text
ast_extrator_java/
├── pom.xml
├── README.md
└── src/
    ├── main/java/com/capo/ast_extractor/
    │   ├── AstExtractorApplication.java
    │   ├── AstExtractorEngine.java
    │   ├── TestContractEngine.java
    │   ├── SourceParser.java
    │   ├── ExtractionException.java
    │   └── ErrorCode.java
    └── test/java/com/capo/ast_extractor/
        └── AstExtractorApplicationTest.java
```

The design boundary is intentionally narrow: parse Java, extract facts, emit JSON.
Selection, freshness, persistence, retries, and policy remain in the language-neutral
dispatcher and witness layers.
