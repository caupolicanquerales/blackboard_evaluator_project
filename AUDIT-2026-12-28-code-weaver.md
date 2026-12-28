# Audit (re-run) — `ast_weaver_java`: resilience hardened; structural genericity still open

**Date:** 2026-12-28 (re-audit after the genericity refactor)
**Scope:** `ast_weaver_tools/ast_weaver_java` — the deterministic single-file Java weaver.
**Method:** first-hand re-read of every changed file + the new test; full suite run. Read-only.
**Pre-flight:** `./mvnw -o test` → **360 tests, 0 failures, 0 errors, 0 skipped** (was 324; the new
`AuditFixesTest` and extended coverage added 36).

> Headline: the refactor **closed most of the resilience/correctness gaps** (R2, R3, R4, R6, R9) and
> **extended partial-restatement to more member kinds** — real, pinned improvements. But the
> **structural genericity goal** (one kind registry replacing the ~15 scattered per-kind dispatches,
> and a *total* merge) was **not** achieved: the "a new case forces a fix" maintenance surface is
> essentially unchanged (NodeMerger actually grew two more `instanceof` branches). The tool is now
> **more robust**, and *more kinds are handled uniformly*, but not yet **more generic in the
> architectural sense**. R1, R5, R7, R8 and Moves A/B-total/C remain.

---

## 1. What was fixed — verified site-by-site (each with a pin in `AuditFixesTest`)

| Gap | Was | Now (file:line) | Pin |
|---|---|---|---|
| **R3** annotation identity | simple-name only; never updated; repeatable couldn't accumulate | `AnnotationWeaver.merge`: identity = name **+ normalized arguments** (`@A("x")`≡`@A(value="x")`); stated args **update** the single existing annotation; repeatable (several of a name) **only added, never removed**; merely-named (no args) left alone | `statedAnnotationArgumentsUpdateAndRepeatablesAccumulate` (update + idempotent `no_op`) |
| **R4** dangling-reference heuristic | name-in-message OR name-on-pointed-line (comment/string false positives) | `SourceFiles.identifiersByLine`: parses rendered source, collects **AST `SimpleName` identifiers per line**; comments/literals no longer count as references | `aCommentNamingARemovedMemberIsNotADanglingReference` |
| **R2** whole-file reprint signal | only a capped warning string | `WeaveContext.markWholeFileReprint()` + `WeaveResult.wholeFileReprint` **typed field**; both fallback sites mark it (`SourceFiles:244,450`); wired in `JavaASTWeaver:198` | `aBraceInACommentBeforeTheBodyDoesNotForceAReprint` asserts `wholeFileReprint()==false` |
| **R6** swallowed signals | `mergeType` passed `warning->{}`; annotation-owner supertype clauses silently dropped | `NodeMerger.merge/mergeType` thread the real `warn` (via `MemberWeaver:108`, `DeclarationWeaver:122,155`); `SuperTypeWeaver.warnUnsupported` reports ignored extends/implements/permits, wired `JavaASTWeaver:133` | `aClauseTheOwnerCannotDeclareIsReported` ("ignored extends") |
| **R9** `bodyOpenAfter` scanner | didn't skip comments between name and `{` | `FileSnapshot:247-252` now skips `//` and `/* */` | `aBraceInACommentBeforeTheBodyDoesNotForceAReprint` |
| **Merge coverage** | enum constants / annotation members fell to wholesale REPLACE | `NodeMerger.defaultPolicy` now PATCHes them; new `patchEnumConstant` (args/classBody/annotations/comment) + `patchAnnotationMember` (modifiers/type/default/annotations/comment) | `restatingAnEnumConstantKeepsWhatItOmits` |

These are genuine, well-scoped fixes with regression pins — the tool is meaningfully more robust and
handles more member kinds with partial-restatement semantics.

## 2. What remains OPEN — the structural genericity goal

### Move A — one `KindHandler` registry: **NOT done**
The per-kind `instanceof`/switch dispatch is still scattered across ~15 sites (`TypeDeclarations.kindOf`,
`TypeSkeletons.shell`, `PayloadNames.KINDS`, `NodeMerger.merge`/`replaceContents`,
`OperationExecutor.applyName`/`nameNodeOf`, `SuperTypeWeaver`, `RangeRenderer`, `FileSnapshot.signatureOf`/
`bodyOf`, `MemberWeaver`, `SourceFiles.declarationKeys`, `PayloadParser` ladder, `LegacyPayloadAdapter`).
**NodeMerger grew two more branches** (enum-constant, annotation-member) rather than collapsing into a
registry. A new type kind still ≈ 15 edits; a new member kind still ≈ 6. **The "new case forces a fix"
friction — the stated motivation — is essentially unchanged.**

### Move B — *total* merge: **PARTIAL**
Coverage extended (enum constants, annotation members now PATCH), but the merge is still `instanceof`
dispatch with a wholesale `twin.replace(node)` fallback for any unrecognized kind (`NodeMerger:96`).
A genuinely new `BodyDeclaration` kind still loses partial-restatement. The "total like Identity"
attribute-carrier merge (via `NodeWithModifiers`/`NodeWithAnnotations`/body interfaces) was not built.

### Move C — region-splicer generalization: **not done** (the ~200 lines of enum rendering remain).

### Resilience gaps still open
| Gap | Status | Evidence |
|---|---|---|
| **R1** frozen structural-code whitelist | **OPEN** | `SyntaxGate.STRUCTURAL_CODES:45` unchanged; an unknown future javac code still demotes to SEMANTIC → warning-only without classpath |
| **R5** baseline identity = code+message | **OPEN** | `GateReport.identity():32` unchanged; a pre-existing error whose message text shifts still counts as "introduced" → false refusal |
| **R3** qualified-name collision | **PARTIAL** | identity is still the **simple** identifier; `@com.foo.A` vs `@org.bar.A` (same simple name) still collide. The argument/update/repeatable behavior is fixed; resolved-name identity is not |
| **R2** surgical reprint | **PARTIAL** | the fallback is now *typed* (good) but still reprints the **whole file**, not just the changed type |
| **R7** Windows/CI | **OPEN** | POSIX-only tests still unguarded; no CI config; non-POSIX degradation path untested |
| **R8** fuzz widening | **OPEN** | `PropertyFuzzTest` still additive-only / members-channel / class-enum-interface-record; no REMOVE/RENAME/PATCH/REPLACE fuzz |

## 3. Genericity verdict (honest)

The refactor advanced **behavioral genericity** — more member kinds now flow through partial-restatement,
and annotations behave uniformly across qualified/simple/repeatable forms — and **robustness** (AST-based
dangling detection, typed reprint signal, loud warnings, comment-aware scanner). These are real wins.

It did **not** advance **architectural genericity**: the single-registry/total-merge design that would
turn a 15-site "new case" edit into one registration (Move A/B) was not implemented. So the answer to
"is it now more generic?" is: **more kinds are handled generically, but the cost of adding the *next*
new kind is unchanged.** The maintenance surface the user wanted to shrink is still wide.

## 4. Test coverage

**360 green** (was 324). `AuditFixesTest` pins each resilience fix; `UnifiedPipelineTest` updated for the
new `NodeMerger.merge` signature. The incident-driven regression discipline holds. **Gaps unchanged:**
fuzz still additive-only (R8); no destructive-op/PATCH/REPLACE property layer; no Windows leg (R7);
corpus still tiny; no cross-JDK gate matrix.

## 5. Recommended next order (to actually reach "more generic")

1. **Move A — `KindHandler` registry** (highest leverage; directly shrinks the new-case surface). Extend
   the `Identity` reflection meta-test to assert every kind has a handler.
2. **Move B — total merge** via the `NodeWith*` interfaces; per-kind specialization only for record
   components / enum entries. Removes the unknown-kind REPLACE cliff.
3. **R1 — fail-closed unknown javac codes** (structural when no classpath) — the one gap that can let bad
   code through.
4. **R5 — baseline identity by code+symbol** (not full message) — removes false refusals.
5. **R3 qualified-name identity**, **R2 surgical reprint**, **Move C region-splicer**.
6. **R7 Windows CI leg + OS guards**, **R8 destructive-op fuzz**.

Each behind the existing suite + a new regression pin (the project's "no merge without a case" rule).

## 6. Bottom line

The refactor is a **solid resilience/correctness hardening pass** — R2/R3/R4/R6/R9 closed and pinned,
360 tests green, more member kinds handled with partial-restatement. It is **not yet the structural
genericity refactor**: the ~15-site per-kind dispatch (the heart of "a new case forces a fix") remains,
and the total-merge/registry design (Moves A/B) is still open, as are R1/R5/R7/R8. To deliver the stated
goal — *a new case becomes one registration instead of fifteen edits* — Move A + Move B are the next
work, with R1 the most urgent correctness fix still outstanding.
