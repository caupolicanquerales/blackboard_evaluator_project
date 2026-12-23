# task_contract — the tasks family (root: `tasks.py`)

What a task record IS. `tasks.py` is the root: the MINIMAL `validate()` + the stable
`tasks.X` re-export surface every caller uses. The gate refuses only what would break
the queue — required keys, stage/id/agent/kind consistency, safe project-relative
paths, a resolvable acyclic graph, `ast_hints` for stages 1–2. Unknown extra keys are
tolerated; `intent` is free text and is never judged. What a plan MEANS is judged by
the execution gates that compile and run it.

| Module | One-line failure home |
|---|---|
| `tasks.py` | the record contract front door: minimal `validate`, re-exports |
| `task_identity.py` | schema & shape: ids, file names, exports, produced types, ast_hints rules, stage-0 family membership, publisher/signal return grammar |
| `task_signals.py` | filesystem facts read off a record's path (config-artifact tails from the stack profiles); nothing here reads prose |
| `task_rules.py` | strategy readers shared by the phase-1 gates and the prompts: stack terms, declared layers, the observability floor, the correlation carrier; nothing here judges a task record |
| `typed_fields.py` | typed-field accessors and the structured `Refusal` pointer form (a `str` that also unpacks as a tuple) |

DAG (no cycles): identity → signals/rules → tasks; typed_fields serves the gates.
