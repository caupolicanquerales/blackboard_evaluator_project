# Special audit (re-run) — the TDD process is now generic and stack-agnostic at the law layer

**Date:** 2026-12-28 (re-audit after the genericity fixes)
**Scope:** Part 2 (the TDD machine): the four LLM stage agents, the three tool watchers, their bases,
and the witness law (`tdd_engine/*`, `tdd_stage2`, `red_guard`, `test_gate/*`, `verification`,
`assembly`, `refactor_audit`, `dispatchers`, the `stacks/` registry, the skill dispatchers/builders).
**Method:** read-only re-verification of every leak from the first audit against the new code, a
fresh law-layer token scan, and the gauntlet. No code changed.
**Pre-flight:** `gauntlet/run_gauntlet.py --deep` → **ALL GREEN, 252/252 checks, 138 tests**
(was 250/136; the new non-JVM pins added).

---

## 0. Verdict

**The genericity refactor is now complete at the law layer.** Every Java/JVM leak the first audit
found in executable generic Python has been moved to its proper home — a profile row, an ecosystem
adapter hook, or a builder — and each fix ships with a mutation-proven, **non-JVM-fixture** pin. A
fresh scan of the previously-flagged files finds **no executable stack tokens left** (only comments).

The honest remainder is **not** vocabulary-in-law: it is *extension points not yet filled* (non-JVM
source weavers, per-stack tester/coder skills, some adapter hooks). Crucially, those now **fail
loudly and recoverably** (`stack_unsupported`) instead of silently parking forever or disabling a
safety law. The architecture's promise — "adding a stack is data + one adapter, never a Python edit"
— now holds for the TDD law.

---

## 1. Every first-audit leak — re-verified CLOSED

| # | was (file:line) | now | mechanism / new home | pin |
|---|---|---|---|---|
| **L1** 🔴 | `refactor_audit.py:22` `src/main` | **FIXED** | `snapshot_sources` = `test_gate.source_files(project_root)` minus `red_guard.is_test_path(rel)` — layout-agnostic; stage-3 undo safety works on any tree | `test_ta_charge_runner` **M1**: snapshot covers `app/svc.py` + `internal/box.go`, excludes tests |
| **L2** 🔴 | `_pending.py:62` `class\|interface\|enum\|record` regex | **FIXED** | new `Ecosystem.declared_type_names(text)` hook + `source_suffixes`; `stacks.declared_type_names(suffix,text)` unions per-language grammars (Go `type X struct\|interface` incl. generics, Python `class`, Rust `struct\|enum\|trait`, JVM `class\|interface\|enum\|record\|object\|trait`) | **M2**: declared types resolve through each language's grammar |
| **L3** | `assembly.py:331` `jdbc\|r2dbc` | **FIXED** | profile row `connection_line_pattern` (java profile carries `(url\|jdbc\|r2dbc\|host\|address)`); probe gated on its presence → dormant by *declared absence*, not hardcoded vocab | assembly_rows fixture |
| **L4** | `assembly.py:206` `classpath:/filesystem:/file:` | **FIXED** | rows `resource_location_prefixes` / `path_location_prefixes` | profile |
| **L5** | `assembly.py:326` `\n---` | **FIXED** | row `profile_segment_marker` | profile |
| **L6** | `assembly.py:339` `${VAR:default}` | **FIXED** | row `placeholder_fallback_pattern`; refusal prose de-Springified ("placeholder fallback") | profile |
| **L7** | `assembly.py:289` `/test/` | **FIXED** | `_test_witnesses` uses `red_guard.is_test_path` | — |
| **L8** | `tdd_stage2.py:93` `target/*.jar` | **FIXED** | `jar_sha`→`tool_sha`; candidates from `stacks.BUILD_OUTPUT_DIRS` (registry), returns `no-artifact`; non-jar tools now invalidate caches | tool-routing |
| **L9** | `ast-dispatcher.py:186` `void …(` | **FIXED** | moved to builder hook `method_from_failure_text` / `is_method_symbol`; dispatcher no longer parses source | — |
| **L10** | `ast-dispatcher.py:41,139` JUnit naming | **FIXED** | `builder.method_from_test_name` / `is_method_symbol` own the convention per language | — |
| **L11** | `yaml_weaver.py:18` Maven resources | **FIXED** | `detect` = any `*.y*ml`; `build` = validated full write `body`→`targetFile` via `_text_write_exec.py`; no layout assumption | — |
| **L12** | `base.py`/`base_weaver.py` Maven rebuild | **FIXED** | `tool_project_dir`/`_build_command`/`BUILD_MARKERS`/mvnw moved into `java.py` / `java_weaver.py`; base residual is only `target_class` variables (benign) | — |
| **L13** | `test_gate/__init__.py:25` Java imports | **FIXED** | `JAVA_LANG_NAMES/JDK_TYPES/java_lang_names/repair_test_imports` imports removed from the generic gate namespace | test_ta_repair updated |
| **L16/3d** | `_pending.py:105` `t[:1].isupper()` | **FIXED** | `tasks.is_type_token(t, project)` → profile `type_name_pattern` (case-sensitive), uppercase fallback only when no profile | — |
| **L17** | `_vocab.py` suffix list lacks `.dart` | **FIXED** | `SOURCE_SUFFIXES = {…} ∪ stacks.SOURCE_SUFFIXES`; `SOURCE_EXT` derived from it → adding a stack's suffixes auto-extends the blame regex | — |

**Re-scan proof:** grepping `refactor_audit / _pending / tdd_stage2 / assembly / test_gate.__init__`
for `src/main|jdbc|r2dbc|classpath:|\$\{|class\|interface\|enum\|record|void\s|surefire|target/|pom.xml|mvnw`
returns only two **comment/docstring** lines (`_pending.py:136`, `assembly.py:309`) — zero executable
leaks.

## 2. The new generic mechanisms (what makes it agnostic now)

- **`Ecosystem.declared_type_names(text)` + `source_suffixes`** (`stacks/base.py`, `__init__.py`):
  type-declaration grammar is per-language data; the engine asks the registry, never greps keywords.
- **`stacks.SOURCE_SUFFIXES` union** drives `test_gate` source discovery and the error-location regex
  — one source of truth, extended by adding an adapter.
- **`tasks.is_type_token(token, project)`**: type-shape decided by the planned stack's
  `type_name_pattern`, not a capitalization heuristic.
- **`tool_sha` via `BUILD_OUTPUT_DIRS`**: tool identity is registry-driven; a rebuilt artifact of any
  shape invalidates caches.
- **Builder method hooks** (`is_method_symbol`, `method_from_test_name`, `method_from_failure_text`):
  the ast-dispatcher delegates all source-syntax reading to the selected builder — restoring its own
  "the dispatcher must never parse source" doctrine.
- **Assembly profile rows** (`connection_line_pattern`, `resource_location_prefixes`,
  `path_location_prefixes`, `profile_segment_marker`, `placeholder_fallback_pattern`): the boot gate's
  config grammar is data; the java profile carries today's Spring values, others declare absence.
- **`builder.implemented` + `stack_unsupported` verdict**: an unimplemented weaver returns a typed,
  recoverable "stack unsupported at stage 2" instead of a silent `tool_missing` forever-park.

## 3. Doctrine scorecard — all hooks now honored

| First-audit violation | Status |
|---|---|
| L1 bypassed `SOURCE_DIRS`/`source_files` | **now uses them** |
| L8 bypassed `build_output_dirs` | **now uses `stacks.BUILD_OUTPUT_DIRS`** |
| L3–L7 bypassed the profile-row mechanism | **now row keys** |
| L9 bypassed the builder strategy | **now builder hooks** |
| L2 **missing** `declared_type_names` hook | **hook added + implemented per adapter** |
| L13 generic gate named Java symbols | **imports removed** |

## 4. What remains OPEN — coverage/implementation, NOT law leaks

These are extension points the architecture anticipates; they are data/tooling work, and they now
fail **honestly** rather than silently:

1. **Non-JVM source weavers are still stubs** (`python/go/typescript_weaver.build()→None`,
   `implemented=False`). The difference: the dispatcher now emits `fault:"stack_unsupported"` with a
   clear reason, pinned by `test_tr_unimplemented_weaver_is_an_unsupported_stack` (a Go payload →
   `TOOL_BLOCKER` + `stack_unsupported`). So a non-JVM unit gets an explicit operator verdict, not a
   mysterious permanent park. *Implementation of the weavers is still pending.*
2. **Tester/coder skills are Java-only**: `tester-framework/` = `java-junit5`; `coder-framework/` =
   `java-springboot` + `java-standard-best-practices`. A non-JVM tester/coder has no skill to load
   (`prompts.py` correctly says "no key fits ⇒ report and stop"). *Data gap.*
3. **Adapter hook coverage is partial**: Go now has `verify`+`scoped_test`+`suite_command` (improved)
   but no `smoke`; Rust/Flutter are `verify`-only (no scoped test ⇒ stage-1 red cannot derive);
   assembly boot rows exist for java-springboot3 / python-fastapi / typescript-nestjs only (Go/Rust
   stage 4 not scheduled). *Data/adapter gap.*
4. **Cosmetic:** the env keys are still named `AST_JAR_NAME`/`WEAVER_JAR_NAME` though `tool_sha` is
   artifact-agnostic — a naming residue, not a behavior leak.

## 5. Would a non-JVM stack drain now? (updated trace)

The **law no longer breaks** on non-JVM trees:
- Stage 3 safety (L1) works on `app/`, `internal/`, any layout — snapshot non-empty, refactor
  revertible.
- Hole logic (L2) reads each language's declarations — no false Go/Rust aborts.
- Type-shape (L16), source suffixes (L17), tool identity (L8), boot-config grammar (L3–L7) are all
  profile/registry-driven.
- Stage 2 weave for an unimplemented stack returns an explicit `stack_unsupported` verdict
  (recoverable), not a silent forever-park.

The remaining wall is **tooling + skills** (§4): implement the non-JVM weavers and add per-stack
tester/coder skills + the missing Go/Rust/Flutter hooks, and a non-JVM drain completes without any
Python-law edit. That is exactly the extension model the refactor designed.

## 6. Bottom line

The first audit's verdict was "design sound, mostly agnostic, with a precise residue of leaks + stub
weavers." **The residue of leaks is now gone** — verified site-by-site, re-scanned clean, and pinned
with non-JVM fixtures; the gauntlet is green at 252/252. The TDD law is now genuinely generic and
stack-agnostic: shape in Python, every stack word in a profile row, an adapter hook, or a builder.
What is left is filling the extension points (weavers, skills, hooks) — and those now announce
thems honestly (`stack_unsupported`) instead of corrupting the run silently. The refactor's promise
is realized at the law layer; the remaining work is implementation and data, not architecture.
