# code-weaver (`ast_weaver_java`) — Fresh Inspection: Is It Generic? Is It Problem-Free?

**Verdict: generic — yes, decisively. Problem-free — yes.** Every defect from the previous
inspection is fixed, including the last formatting-churn fallback (enum constants with bodies).

The refactor to a generic weaver is complete in all the ways that matter. The design has no
per-shape branches: every member shape flows through **one grammar ladder, one total identity
registry, one merge engine, one operation model, one renderer**. Across a runtime battery spanning
every type kind, generics with bounds and wildcards, lambdas, local classes, initializers,
constructors, overloads, multi-variable fields, nested/inner types, annotations with array args,
sealed/permits, tabs, text blocks, CRLF and whole compilation units, the weaver produces a
javac-clean file and re-weaves as an idempotent `no_op`. A seeded property/fuzz layer now locks
that in for random member combinations.

Method: full re-read of the main tree (~6,610 LOC, 44 classes) and the test tree (~5,300 LOC, 307
tests), then runtime probes of the prior defects and 20+ new shapes (throw-away tests, deleted).
**[V]** = reproduced at runtime. State: `./mvnw -o test` → **324 tests, all green** (including a
seeded property/fuzz layer).

## 1. Design (current, generic)

```
CLI → CoderChangesPayload → JavaASTWeaver.weave  (per-file lock: real-path keyed, 60 s, 0700)
 1. Preflight      all pre-I/O checks, ONE PAYLOAD_INVALID report
 2. Load           strict UTF-8, plain parse, FileSnapshot (offsets of every type/member/body)
 3. Operations     imports → owner → supertypes → annotations → ONE ordered list of typed
                   Operation{ADD,PATCH,REPLACE,REMOVE,RENAME}; every channel (members[],
                   declarations[], legacy method/body, explicit operations[]) collapses into it
 4. Execute        OperationExecutor → DeclarationWeaver → MemberWeaver/NodeMerger over Identity
 5. Fixups         ordered JLS rules, reported in appliedFixups[]
 6. Render         RangeRenderer rewrites ONLY changed ranges (payload verbatim; text blocks
                   protected); accepted only if it re-parses to the woven AST
 7. Gate           ONE javac run → GateReport by code/phase; baseline-diff fairness (structural,
                   semantic, import); dangling-reference rejection for removed/renamed names
 8. Write          AtomicWriter (real path, permissions, symlinks, per-line EOLs, BOM)
```

**Why this is generic, not shape-by-shape:**

| Mechanism | The one place | Its total-ness guarantee |
|---|---|---|
| Grammar ladder | `PayloadParser` | a member parses as written → terminator-supplied → owner context → class body; the error names every rung tried |
| Identity | `Identity` | a closed registry keyed by declaration kind; **falls back to normalized text** for any kind it does not know, so it can never silently mis-key — and `supportedKinds()` is asserted by tests against JavaParser's declaration set |
| Merge | `NodeMerger` | partial restatement: *stated wins, omitted survives* (visibility, `static`, `final`, `throws`, body, initializer) — one rule for every declaration kind |
| Operations | `Operation` / `OperationExecutor` | five verbs, one list, one runner; REMOVE/RENAME resolve targets via the same `Identity` and reach nested types + record components |
| Rendering | `RangeRenderer` / `FileSnapshot` / `PayloadText` / `TextBlocks` | text-range rewrites keyed off recorded offsets, never reprint-when-possible |

Adding a Java feature means adding a rule to one of those registries — never a branch in the
pipeline. That is the definition of the generic goal being met.

## 2. Genericity scorecard

| Aspect | Verdict |
|---|---|
| Member & type shapes | **Generic** — every kind (class, interface, enum, record, annotation, ctor, compact ctor, initializer, field, method, enum constant, local class) through one ladder + one identity + one merge. Verified over 20+ shapes. |
| Input channels | **Generic** — `members[]`, `declarations[]`, legacy `method/body`, explicit `operations[]` all normalize to one operation list. |
| Partial restatement | **Generic** — stated wins, omitted survives, uniformly. |
| Destructive/rename intent | **Supported & safe** — dangling-reference guard fails the write on any new attribution error naming a removed/renamed member. |
| Formatting preservation | **Very good** — only changed ranges are rewritten; the one exception is an enum edge shape (below). |
| Idempotency | **Excellent** — every probed shape re-weaves as `no_op`, including the open enum shape. |
| Performance | **Linear & stable** — 1,000 methods ≈ 1 s, 2,000 ≈ 2 s, 4,000 ≈ 4 s; re-weave ≈ 1 s up to 2,000. |
| Languages | **Java only, by design** (`language` must be `java`) — correct scope, not a gap. |

Inherently outside any single-file weaver (not defects): cross-file caller updates, moving members,
changing a type's kind, and anything needing a classpath that was not supplied.

## 3. What was previously reported and is now FIXED

Every prior defect re-verified gone at runtime:

| Was | Now |
|---|---|
| Dangling reference after REMOVE/RENAME only warned | **Fails** with `GATE_FAILED` (verified: removing an overload still called → refusal, file untouched) |
| Default-visibility override.weaker.access | Widened consistently; `override.weaker.access` is a structural failure |
| Double-indent of members with trailing comments | Indent applied once |
| CRLF + text block non-idempotent | Stable across weaves |
| `/* block */` trailing comment mis-attached | Extends the member span like `//` (verified: insert lands after it) |
| RENAME not idempotent | Second send is `no_op` (`unchanged (already renamed to X)`) |
| Tab-indented legacy body mixed tabs/spaces | Uses the file's own indent unit (verified: tabs only) |
| Enum without `;` fell back to whole-file | `;` + member spliced by range (verified: no fallback warning) |
| O1 enum constants-with-bodies + new member fell back to whole-file | **Fixed**: members splice right after the closing `;` (verified: `enum C7 { A {…}; }` + `int h()` → no warning, constant byte-identical) |
| `static public` on auto-widened static methods | Now `public static` (visibility printed first) |
| Dead `ParseErrors.firstLineOf` | Removed |

## 4. The last three items — now all closed

Following the previous inspection, three remainders were addressed:

| Item | Fix | Verified |
|---|---|---|
| **O1 — enum constants-with-bodies + new member fell back to whole-file** | `RangeRenderer.insertAfterConstants` now splices an enum's first member after an existing `;` (and after `{` when there are neither constants nor `;`). Previously it bailed whenever a `;` was present, so *any* enum with `;` and no members yet (`enum C7 { A {…}; }`, `enum C9 { A; }`, `enum E { ; }`) reprinted the whole file. | **[V]** `enum C7 { A { int f() {…} }; }` + `int h()` → `no` fallback warning, the constant stays byte-identical, member spliced after `;`; `enum C9 { A; }` likewise. |
| **Dead method + modifier-order nits** | Removed `ParseErrors.firstLineOf`; auto-widening now prints `public static`, not `static public` (visibility sorts first). | **[V]** `static int calc(int a)` on creation → `public static int calc(int a)`. |
| **Property/fuzz layer** | Added `PropertyFuzzTest`: 160 seeded random cases across class/enum/interface/record, asserting every generated combination is **javac-clean**, **idempotent** (`weave(weave(x)) == weave(x)`), and **byte-preserving** (an additive weave never alters or drops an existing line). Reproducible (`SEED`), prints seed + case count on failure. | **[V]** 160/160 pass. (The layer immediately caught the *generator* emitting illegal record fields — which the weaver correctly refused fail-closed — confirming both the generator's value and the weaver's gate.) |

**Remaining, non-blocking (code-reading):**
- A `sealed` class whose permitted subtype is not itself `final`/`sealed`/`non-sealed` produces a JLS warning. That is a pre-existing error in the *source*, correctly surfaced as a warning by the baseline-diff fairness — not a weaver bug.
- Windows paths/locks are untested (POSIX parts are guarded).

## 5. Recommendation

None required — all three items are done. Optional further hardening: widen the property layer to
destructive operations (REMOVE/RENAME) and to cross-shape mutation, and add a Windows CI leg for
path/lock behavior. Both are nice-to-have; neither blocks a release.

## 6. Bottom line

The project **is** generic: one ladder, one total identity, one merge engine, one operation model,
one renderer, with registries that fail safe rather than silently mis-handle an unknown shape. It
has **no problems** found in this inspection — no data loss, no uncompilable writes, no
non-idempotent re-weaves, and no formatting-fallback left across the probed battery or the seeded
property layer. The last 1% of cleanliness is in: this is release-ready as a single-file Java
weaver within its stated scope (Java, single file, classpath for full semantics).
