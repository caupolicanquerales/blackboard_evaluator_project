# code-weaver (`ast_weaver_java`) – Design, Structure & Robustness Review

Scope: all of `src/main` (~1,300 LOC) and the test suite. `./mvnw -o test` is green at review time.
Findings come from code reading; items marked **(unverified)** were not reproduced at runtime.

## 1. Purpose and flow

CLI: `java -jar code-weaver.jar --root <root> --changes-json <payload>` → reads a `CoderChangesPayload`
(agent-coder output), splices it into a Java file, exits 0/1 (stderr `ERROR: <msg>` is the retry-loop signal).

Pipeline (`JavaASTWeaver.weave`):
`PayloadNames` (kind/type/package) → `TypeSkeletons` | `SourceFiles.loadExisting` → `ImportWeaver` →
`TypeDeclarations.findOrCreate` → `SuperTypeWeaver` → `PayloadParser.members` (grammar ladder) →
`MemberWeaver.merge` (identity via `MemberIdentity`/`TypeIdentity`) → `AnnotationWeaver` →
`MethodWeaver` (constructor / full declaration / bare signature / interface abstract) →
`SemanticFixups` → `SourceFiles.writeValidated` (render → `SyntaxGate` (javac parse-only) → write-if-changed).

Package layout: `AstWeaverJavaApplication` (CLI/Spring shell), `records.CoderChangesPayload`,
`services.JavaASTWeaver` (orchestrator), `services.weave.*` (11 single-purpose stages).

## 2. Strengths

- Clean stage decomposition; language knowledge confined to `PayloadParser`, `MemberIdentity`, `SemanticFixups`.
- AST-based edits (no text concatenation), identity-based merge → idempotent re-weave.
- Final javac syntax gate before any write; path-escape check on `targetFile`; payload hygiene
  (dead void-constructor rejection, public default visibility, record/enum constructor access).
- Good regression-driven comments and a generic-shapes test suite.

## 3. Defects and risks (by priority)

### High
1. **Non-atomic, non-backed-up write** (`SourceFiles.writeIfChanged`): `Files.writeString` truncates then writes;
   a crash/kill mid-write corrupts the user's source. Fix: write to temp file in same dir + `ATOMIC_MOVE`.
2. **Fail-open syntax gate** (`SyntaxGate.problems`): if `ToolProvider.getSystemJavaCompiler()` is null (JRE-only
   runtime) or any exception occurs, it returns "no problems" and the unvalidated file is written silently.
   The gate is the main safety net; it should fail closed (or at least warn on stderr / exit with a distinct code).
   Same for `catch (RuntimeException | IOException)` swallowing real internal errors.
3. **Global mutable static state** (`SourceFiles.reshaped`, `SyntaxGate.compiler`, `StaticJavaParser` config set in
   a static initializer): not thread-safe, leaks between weaves in the same JVM (tests, future batch/daemon mode);
   if `weave` throws before `writeValidated`, the flag stays set for the next call. Replace by a per-weave
   `WeaveContext` object (flag, parser configuration, compiler handle) passed through stages; use a
   per-instance `JavaParser` with its own `ParserConfiguration` instead of the `StaticJavaParser` singleton.
4. **Lossy / unsafe lexical-preservation fallback** (`SourceFiles.writeValidated`/`render`): when `reshaped` or the
   lexical print fails, `cu.toString()` re-prints the *whole file*, dropping the author's comments/formatting and
   producing large diffs. A syntax-valid but comment-stripped rewrite is accepted silently. Surface it (log) and
   prefer a diff-minimal strategy (modify nodes in place without `setX` on children, or replace only the member's text range).
5. **No semantic validation after weave**: only syntax is checked. Missing imports, wrong types, final-field
   assignment, abstract-method conflicts pass the gate and surface later in the compile stage. Consider an optional
   second gate (`--classpath` → javac attribute/`analyze` without codegen) with diagnostics fed back to the coder.

### Medium
6. **Silent skip on unknown record owner** (`TypeDeclarations.findOrCreate` returns null for absent record,
   `JavaASTWeaver` then writes only imports and reports "Successfully spliced"). Exit 0 with nothing spliced is a
   false green; should be an error (or create the record from `members` components).
7. **Success message is unconditional** (`AstWeaverJavaApplication`): `MemberWeaver.merge` returns `changed`
   but it's ignored; the tool cannot distinguish "applied", "no-op/idempotent", "nothing woven". Return a structured result.
8. **Exit-code/error contract is coarse**: everything is exit 1 + free text. The caller (agent loop) must parse prose
   ("payload-reject bounce, zero attempts charged" is encoded only in message text). Define error classes
   (`PAYLOAD_INVALID`, `TARGET_UNPARSEABLE`, `GATE_FAILED`, `IO`), distinct exit codes and optionally a JSON result on stdout.
9. **Existing-file parse failure** (`StaticJavaParser.parse(file)` throws `ParseProblemException`) is unwrapped and
   unhelpful; `SourceFiles.loadExisting` should report file + first problems; also uses default charset/BOM-unsafe handling —
   read/write explicitly as UTF-8 (`Files.writeString` default is UTF-8, `StaticJavaParser.parse(Path)` uses the
   configured charset; make both explicit and preserve line endings (CRLF files are normalized by re-print) **(unverified)**.
10. **Fragile text heuristics despite "no text matching" claim**:
    - `MethodWeaver.ASSIGNS_COMPONENT` regex `this\.\w+\s*=[^=]` decides compact vs canonical constructor; matches
      inside comments/strings/lambdas and misses `this . x =`; use the parsed body AST (`AssignExpr` with `FieldAccessExpr` on `this`).
    - `reconcileFromSignature` tokenizes the signature by whitespace: breaks on generic return types with spaces
      (`Map<String, Integer> f(...)` → tokens split inside `<>`), annotations, `<T> T f(...)`.
    - `PayloadNames.typeParameters/headOf/simpleTypeName` hand-parse `<`/`$`; `$` in a legal Java name truncates it.
    - `TypeIdentity.simpleText` regex qualified-name stripping treats `a.b.Outer.Inner` ≈ `Inner`; lowercase class
      names or fields (`java.util.Map.Entry`) can mis-key. Overloads differing only by qualified vs simple types of different
      packages collapse (`java.util.List` vs `java.awt.List`) → wrong twin replaced.
    - `PayloadParser.mayNeedTerminator`/`splitTopLevelParameters` count `<`/`>` as nesting (breaks on `->`, `>>`, comparison inside annotations).
11. **Overload selection weaknesses** (`MethodWeaver.selectOrCreate`): with a signature present but no matching
    overload it silently *creates a new method* (potentially duplicating via erasure clash with generics); with no signature
    and a single candidate it picks it blindly even if the payload intended a different overload. Also first-match
    (`findFirst`) with no ambiguity detection when two candidates match after identity normalization.
12. **`addAbstractIfAbsent` ignores overloads**: any existing method with the same *name* counts as present (it checks
    `getMethodsByName`, not parameters) → a second overload in an interface is never added, annotations go to the wrong method.
13. **`SuperTypeWeaver` is additive only and name-keyed**: cannot correct a wrong `extends`; `class X extends A` + payload
    `extends B` ends as two extends types (invalid for classes — gate only reports syntax; javac parse accepts it? multiple
    `extends` is a *parse*-level error in javac only for classes, so confirm) **(unverified)**; type arguments are ignored for identity (`Foo<A>` vs `Foo<B>`).
14. **Imports**: `ImportWeaver` adds `java.lang.*` skip by prefix only (`java.lang.reflect.Method` is also skipped — wrong,
    only direct `java.lang.X` is implicit); static imports (`static a.B.c`), wildcard-vs-explicit duplicates, same-package
    imports and blank/invalid import strings are not validated; invalid text goes straight into `cu.addImport` (may throw an unclear error).
15. **Enum/annotation/`exception` kind coverage**: `@interface` (annotation types), `sealed/permits`, nested/inner-type targets,
    and multiple top-level types in one file (`findOrCreate` picks the first name match, nested searched via `findAll`
    can hit a same-named nested type) are not modeled.
16. **Resilience of the Spring shell**: a full Spring Boot context is started for a one-shot CLI (startup ~1s+, 40 MB jar,
    banner/logging config just to silence it). Only `ObjectMapper` is used. A plain `main` (or picocli) removes the dependency,
    startup cost and the `CommandLineRunner` indirection. `catch (Exception)` prints only `getMessage()` (NPE → "ERROR: null"); no stack trace/verbose option.
17. **CLI parsing**: unknown flags and missing values are silently ignored; `--root` is not checked to be an existing directory;
    symlinks can still escape the root (`normalize()` is lexical; use `toRealPath` on the existing parent) **(unverified)**.
18. **Payload validation is shallow** (`CoderChangesPayload`): only 4 non-null checks; blank `export`/`targetFile`, targetFile not ending in
    `.java`, `language != java`, name/file mismatch (public type `Foo` in `Bar.java`) are not rejected, producing files javac refuses later.
    Redundant constructor overloads (three constructors) add maintenance cost; `executed`, `project`, `framework`, `missing`, `returns` are carried but mostly unused.
19. **Concurrency of file writes**: two weaves on the same file (parallel agents) have a read-modify-write race with no lock.
    Use a lock file / `FileChannel.lock` or document single-writer.

### Low
20. `JavaASTWeaver` has fully qualified `com.github.javaparser...BodyDeclaration` inline and several `java.util.*` inline FQNs in
    `MethodWeaver`/`PayloadNames` (style).
21. `JavaASTWeaver.weave` is a ~70-line method with nested branches; the constructor-vs-method-vs-full-declaration decision tree
    belongs in `MethodWeaver` (e.g. `MethodWeaver.splice(owner, payload)`).
22. `MethodWeaver.selectOrCreate` has a formatting defect (two statements on one line: `...signature());        if (...`).
23. Javadoc typo in `PayloadNames.typeParameters` (`[K, V extends Comparable<V]]`).
24. `SourceFiles.writeIfChanged` compares with `Files.readString` (re-reads the file; fine) but `getParent()` can be null for a root-relative path.
25. Tests: no CLI-level tests (exit codes, path escape, missing args); no property/fuzz tests; no golden-file idempotency test
    suite (`weave(weave(x)) == weave(x)`) across all kinds; Mockito self-attach warnings in test output.

## 4. Is a refactor needed?

Not a rewrite — the stage architecture is sound. Recommended targeted refactors, in order:

1. **`WeaveContext` + instance `JavaParser`** (removes statics, item 3, 4 flag handling, thread safety).
2. **`WeaveResult` + typed exceptions + exit codes** (items 6, 7, 8) — biggest win for the agent retry loop.
3. **Atomic write + fail-closed gate** (items 1, 2). Cheapest, highest value.
4. **Replace text heuristics with AST decisions** (item 10): constructor shape, signature modifiers/return type (parse full
   signature through `parseMethodDeclaration` and copy modifiers/type/typeParameters/throws, as `fullDeclaration` already does).
5. **Move method-splice decision tree out of `JavaASTWeaver`** (item 21) and strengthen overload logic (11, 12).
6. **Drop Spring Boot** for plain Java CLI (item 16) — optional, shrinks the jar and start time.
7. **Optional semantic gate** with classpath (item 5).
8. **Payload validation** (item 18) up-front: fail fast with `PAYLOAD_INVALID` before touching files.

## 5. Suggested test additions

- CLI: missing args, nonexistent root, `../` and symlink escape, invalid JSON, unknown flag.
- Idempotency matrix: every kind × (new file, existing file) re-weave yields byte-identical output.
- Preservation: existing file with comments/CRLF/tabs — assert comments survive on both lexical and fallback paths.
- Gate: run with a simulated null compiler → expect failure (after fix 2).
- Interface overloads, generic return types with spaces, `java.lang.reflect.*` import, record absent from file, record canonical body with comment containing `this.x =`.
- Concurrency: two parallel weaves on distinct files (static state) and the same file (lock).

## 6. Suggested target structure

```
cli/        Main, ArgsParser, ExitCode, WeaveResult(JSON)
payload/    CoderChangesPayload (+ PayloadValidator)
weave/      WeaveContext, JavaASTWeaver (pipeline only)
  stages/   Imports, SuperTypes, Members, Annotations, MethodSplice, SemanticFixups
  grammar/  PayloadParser (instance), MemberIdentity, TypeIdentity
io/         SourceFiles (atomic write, lock), SyntaxGate (fail-closed)
```

## 7. Resolution status (phases 1-4 implemented)

All findings in section 3 were addressed across four phases: atomic writes, fail-closed gate, UTF-8/CRLF/BOM
preservation, real-path containment and per-file locking (phase 1); `WeaveContext`, `WeaveResult`, typed
`ErrorCode`/exit codes and `PayloadValidator` (phase 2); AST-based identity, overload, supertype, import,
type-kind and nested-path handling plus `MethodWeaver.splice` (phase 3); plain-Java CLI (no Spring Boot,
~3.9 MB shaded jar, ~0.8 s vs ~2.9 s start), optional `--classpath` semantic gate with
`--semantic-mode fail|warn`, `--verbose`, and the golden/CLI/concurrency/semantic suites (phase 4).
Not done: GraalVM native image (optional in the plan).
