# read-write-file-ddd — carrier scripts, not knowledge skills

Every folder here is a **path-invoked carrier script** (`write-*.py` / `reader_file.py`): a
deterministic tool the agents run by its exact path — the path is handed to the session in its
TOOL PATHS block and via `settings` (`RED_PHASE_WRITER`, `CODER_WRITER`, …). Nothing here is
loaded as prose, and that is why these folders hold a `.py` and **no `SKILL.md`**, unlike the
knowledge-skill folders.

| Folder | Script | What it does |
|---|---|---|
| `reader-file/` | `scripts/reader_file.py` | reads a board record and validates its shape |
| `writer-red-phase/` | `write-red-phase.py` | seals the tester's red record (`blackboard/red-phase/<id>.json`) |
| `writer-coder-changes/` | `write-coder-changes.py` | validates and writes one coder payload (`blackboard/coder-changes/<id>.json`) |
| `writer-evaluate-results/` | `write-evaluate-results.py` | writes a refactor outcome (`blackboard/evaluate-results/`) |
| `writer-architect-file/` | `scripts/writer_architect_file.py` | writes an architect's spec artifact |
| `writer-file/` | `scripts/writer_file.py` | writes a DDD record (slice, context-map, …) |

**Why no `SKILL.md`?** A `SKILL.md` is what registers a folder as a *loadable knowledge skill*
(the `coder-framework/`, `tester-framework/`, `assembly-framework/`, `tech-stack*/`,
`architect-practices/` folders are those). These writers are **scripts, not knowledge**: putting a
`SKILL.md` here would surface them as skills you can load, which is exactly the confusion this
note exists to prevent. Run them by path; read the `*/SKILL.md` tiers for the rules.

This file is documentation only — it is never loaded as a skill and changes no behavior.
