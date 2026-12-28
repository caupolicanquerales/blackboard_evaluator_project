# ast_weaver_java (code-weaver)

Applies ONE agent-produced payload (JSON) to ONE Java file, deterministically, and prints ONE JSON result.
AST edits (JavaParser) → javac gate → atomic write. Only the text of what changed is rewritten; the rest of the
file stays byte-identical. Design and history: [CODE_WEAVER_REVIEW.md](CODE_WEAVER_REVIEW.md).

```
./mvnw -o package            # target/ast_weaver_java-<version>.jar (plain fat jar, no framework)
java -jar target/ast_weaver_java-<version>.jar --root <project_root> --changes-json <payload.json> [flags]
```

## Flags

| Flag | Meaning |
|------|---------|
| `--root <dir>` | Project root; `targetFile` must stay inside it (symlinks resolved). Required |
| `--changes-json <file>` | The payload. Required |
| `--classpath <cp>` / `@<file>` | Enables the semantic gate. `@file` reads a classpath file (e.g. `mvn dependency:build-classpath -Dmdep.outputFile=cp.txt`) |
| `--semantic-mode fail\|warn` | Semantic findings refuse the write (default with `--classpath`) or only warn |
| `--release <n>` | Compile the gate at Java `n` (`javac --release`), 8–99 |
| `--default-visibility public\|keep` | Members created without visibility become `public` (default) or stay package-private |
| `--source-root-pattern <regex>` | Where the source root is in a target path (default `src/<x>/java`) |
| `--corpus-dir <dir>` `--corpus-max-files <n>` | Opt-in: copy payload-caused failures there (capped, default 100) |
| `--no-op-exit-zero` | Exit `0` instead of `2` when nothing had to change |
| `--verbose` | Stack trace on stderr |

Without `--classpath` the nearest `target/classes` / `build/classes/java/main` above the target is used and its
findings are warnings.

## Payload

Required: `targetFile`, `export` (e.g. `com.x.Box<T>` or `Outer.Inner`). Optional: `kind` (`class|interface|enum|record|exception|annotation`),
`language` (`java`), `imports[]`, `annotations[]`, `extends`, `implements[]`, `permits[]`.

At least ONE content channel must be populated with a non-blank entry (blank-only entries are refused as
`PAYLOAD_INVALID`, not a silent no-op):

| Channel | Fields | Meaning |
|---------|--------|---------|
| `members[]` | member texts | PATCH each (add when absent, otherwise merge what the text states) |
| `declarations[]` | members, types or a whole compilation unit (markdown fences allowed) | same as members |
| `operations[]` | `{op, text, target, to}` | `ADD` (leave existing alone), `PATCH`, `REPLACE` (swap wholesale — on a whole type: its members, clauses and record components, never its kind), `REMOVE`, `RENAME`; run first |
| legacy | `method`, `signature`, `returns`, `body`, `methodAnnotations` | one method/constructor (an interface body becomes a `default` method); `returns` must agree with a full `signature` |

Channel order is fixed: `operations[]` is the ordered channel and runs first (a REMOVE/RENAME must act before
additions that reuse the name); `members[]`, `declarations[]` and the legacy method are unordered sugar appended
after it, all PATCH. To interleave steps, put them all in `operations[]`.

A member is a *partial declaration*: what it states wins, what it omits survives (visibility, `static`, `final`,
`throws`, body, field initializer, enum constant arguments, annotation member default). Default visibility applies only when a member is created.
An annotation is matched by simple name: stating new arguments updates the single existing one, naming it without
arguments keeps it, and several of one name (repeatable) are only added, never removed.
`REMOVE`/`RENAME` targets are written without a body: `"int n(String a)"`, `"int count"`. They resolve in the owner
first, then in its nested types — a unique nested match acts there (accounted `(in Outer.Inner)`), an ambiguous one
is refused with the `export` to use. On a record, a single-variable field target (`"int x"`) names a header
component: `REMOVE`/`RENAME` edit the header, and a type mismatch is refused precisely.

## Result (stdout, one JSON object)

`status` (`applied|no_op|error`), `changed`, `errorCode`, `category`, `diagnostics[]`, `targetFile`, `warnings[]`,
`changedMembers[]` (`added|replaced|unchanged|removed|renamed …`), `appliedFixups[]` (JLS rules the weaver applied,
e.g. `[JLS 9.4.3] Api.a(): added 'default' …`), `hints[]` (closest legal form of a rejected input),
`wholeFileReprint` (the file was re-printed whole, so formatting may differ beyond the change).

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | applied |
| `2` | no-op (idempotent re-weave); `0` with `--no-op-exit-zero` |
| `1` | usage error or internal error |
| `3` | payload invalid |
| `4` | target file unparseable / not UTF-8 |
| `5` | gate failed (syntax, structural, or semantic) |
| `6` | I/O (including lock timeout) |

## Gates

One `javac` run per weave: syntax errors (classified by compiler phase), **structural** errors that need no
classpath (duplicates, erasure clashes, illegal modifiers, public type vs file name, …) and — with a classpath —
unresolved/semantic errors. The same baseline-diff fairness applies everywhere: only findings the weave
*introduced* fail; pre-existing structural errors, semantic findings and import clashes are warnings. A type
parameter declared in the file but used out of scope is a local structural failure even without a classpath; a
type name declared nowhere stays an "unresolved" warning (a sibling may not exist yet in a TDD flow). The gate
fails closed: a diagnostic is structural unless its code is listed as context-dependent. Nothing is written when a
gate fails.

## Extending

A declaration kind is one `DeclarationKind` (identity, merge, rename, remove, body) registered in
`DeclarationKinds`; a type also implements `TypeKind` (members, clauses, header). Registering a type without
`TypeKind` is rejected.

## Rendering

Edits are spliced into the original text. When a node cannot be placed by range, only the changed top-level types
and the import block are re-printed; the whole file is re-printed only if that fails verification.

## Safety

Per-file lock keyed by the real path (60 s timeout, lock files in a `0700` per-user directory); atomic write keeping
permissions and symlinks; strict UTF-8; line endings kept per line. Nothing is written outside the target except the
lock file and the opt-in corpus.
