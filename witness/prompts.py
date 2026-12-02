"""All prompt templates and prompt builders for the pipeline agents.

Backend modules render these messages and hand them to their agent CLI.
The `{runner}` placeholder carries the backend-specific emit command.
"""
import json
import re
from pathlib import Path

import ddd
import settings
import stacks
import task_queue
import workspace





def _resolved_stack_skills(slug):
    """STACK-SKILL RESOLUTION (2026-11-24 agnosticism fix): the planner profile must not
    name Java, Spring or any other stack - the strategy already spells the planned stack,
    so the engine maps the strategy's language/framework tokens onto the skill tree by
    NAME PATTERN and the brief hands the session the exact paths. Data-driven, so a new
    stack needs only directories following the repo's naming law:
    `tech-stack/<language>-<framework>/SKILL.md` (spelling source) and, when they exist,
    `tech-stack-architect/<language>-*/SKILL.md` (counterpart) and
    `tech-stack-architect/<framework>-*-architect/SKILL.md` (mapping tables)."""
    strategy = ddd.strategy_for(slug) or {}
    stack = strategy.get("tech_stack") or {}
    language = str(stack.get("language") or strategy.get("language") or "").strip().lower()
    lang_tokens = re.findall(r"[a-z]+", language)
    lang_token = lang_tokens[0] if lang_tokens else ""
    framework_tokens = re.findall(r"[a-z]+", str(stack.get("framework") or "").strip().lower())
    fam_token = framework_tokens[0] if framework_tokens else ""
    base = settings.ROOT / ".opencode" / "skills"
    stack_docs, counterpart, tables = [], [], []
    tech_dir = base / "tech-stack"
    arch_dir = base / "tech-stack-architect"
    if lang_token and tech_dir.is_dir():
        stack_docs = [f".opencode/skills/tech-stack/{p.parent.name}/SKILL.md"
                      for p in sorted(tech_dir.glob("*/SKILL.md"))
                      if p.parent.name.lower().startswith(lang_token + "-")]
    if arch_dir.is_dir():
        for p in sorted(arch_dir.glob("*/SKILL.md")):
            name = p.parent.name.lower()
            rel = f".opencode/skills/tech-stack-architect/{p.parent.name}/SKILL.md"
            if lang_token and name.startswith(lang_token + "-"):
                counterpart.append(rel)
            elif fam_token and name.startswith(fam_token + "-") and name.endswith("-architect"):
                tables.append(rel)
    return stack_docs, counterpart, tables


def build_stack_skills_line(slug):
    stack_docs, counterpart, tables = _resolved_stack_skills(slug)
    parts = []
    if stack_docs:
        parts.append("tech-stack skill (the technology names and spelling source; ALREADY "
                     "CONCATENATED into the brief as its STACK SKILL sections - the paths "
                     "are recovery references only): " + ", ".join(stack_docs))
    if counterpart:
        parts.append("its architect counterpart (also a brief section - do not open it "
                     "again): " + ", ".join(counterpart))
    if tables:
        parts.append("mapping tables (open ONLY when the digest lists unmapped_duties, "
                     "and then only the table that lists the duty): " + ", ".join(tables))
    else:
        parts.append("mapping tables: NONE exists for this stack - an unmapped duty is a "
                     "reported flow defect for phase 1, never an invented mechanism")
    if not stack_docs:
        parts.insert(0, "(NO tech-stack skill resolves from this strategy's planned stack - "
                        "report it as a phase-1 defect and stop; do not glob a skills folder)")
    return "; ".join(parts)


def write_planner_context(slug, context, strategy_slice_path, slice_path, symbols_path):
    """ONE read instead of four round-trips (2026-11-24 planner performance pass): the
    engine concatenates the session's whole input - strategy slice, digest slice, symbol
    table (when any), contract quickref - into one marked file at prompt-build time, so
    the first turn is a single read of bytes already chosen for it. Section banners are
    exact strings the law names; a missing component prints its absence rather than a
    path to hunt. Returns the context path."""
    from pathlib import Path as _P
    root = settings.ROOT
    quickref = root / ".opencode/skills/architect-practices/task-decomposition-dag/QUICKREF.md"
    stem = ddd.context_stem(context)
    path = _P(f"/tmp/planner-context-{slug}-{stem}.md")
    # (2026-11-26 call-budget root fix) the two ALWAYS-read stack skills ride the same
    # file: the engine resolves their paths deterministically, so making the session
    # open them separately only multiplies windowed reads of bytes already chosen.
    stack_docs, counterpart, _tables = _resolved_stack_skills(slug)
    sections = [("STRATEGY SLICE", _P(strategy_slice_path)),
                ("DIGEST SLICE", _P(slice_path)),
                ("SYMBOL TABLE", _P(symbols_path) if symbols_path else None),
                ("CONTRACT QUICKREF", quickref)]
    sections += [(f"STACK SKILL: {_P(rel).parts[-2]}", root / rel)
                 for rel in [*stack_docs, *counterpart]]
    parts = [f"# Planner session context - {slug} / {context}\n"]
    for label, p in sections:
        parts.append(f"\n===== SECTION: {label} =====\n")
        try:
            parts.append(p.read_text(encoding="utf-8") if p else "(absent)")
        except OSError as exc:
            parts.append(f"(unreadable: {exc})")
    try:
        path.write_text("".join(parts), encoding="utf-8")
    except OSError:
        return None
    return path


def worked_draft_example(slug):
    """STACK-SOURCED exemplar (2026-11-24 agnosticism fix): the planner's concrete
    example is the ACTIVE tech-stack skill's `# Worked draft example` section, lifted
    verbatim into the per-domain brief. Profiles and the contract skill teach the
    SHAPE and name no stack; the flavor lives where the stack vocabulary is allowed.
    A stack skill without the section prints its absence - the shape above still
    governs, and no Java bytes leak back into a Python plan."""
    stack_docs, _c, _t = _resolved_stack_skills(slug)
    for rel in stack_docs:
        try:
            text = (settings.ROOT / rel).read_text(encoding="utf-8")
        except OSError:
            continue
        i = text.find("# Worked draft example")
        if i < 0:
            continue
        fence = re.search(r"```json\n(.*?)\n```", text[i:], re.S)
        if fence:
            body = fence.group(1)
            # (2026-11-25 bleeding stop) the example's `project` is a placeholder -
            # sessions copy the exemplar faithfully, and the static `"telemetry"`
            # taught three drafts a fake slug each one then had to sed/edit away
            # (the repair tier later sed'd it AGAIN). The engine prints the domain's
            # real slug into the example exactly as it prints every other concrete.
            try:
                units = json.loads(body)
                for u in units if isinstance(units, list) else [units]:
                    if isinstance(u, dict):
                        u["project"] = slug
                body = json.dumps(units, indent=1)
            except (ValueError, TypeError):
                body = re.sub(r'("project":\s*)"[^"]*"', lambda m: m.group(1) + json.dumps(slug), body)
            return ("Worked draft example - THIS domain's stack flavor, lifted from "
                    f"`{rel}` (the SHAPE is the law for every stack; the paths, names "
                    "and signatures below belong to this stack only; `project` is this "
                    "domain's slug):\n```json"
                    + body + "\n```")
    return ("(no worked example is published by the resolved tech-stack skill - the "
            "record shape and the stage graph above are the whole teaching; ask the "
            "skill by path, never by a stack you assume)")


def build_planner_prompt(project_root, runner, slug, context, draft, slice_path,
                         symbols_path, next_free, undrafted, gaps_path=None,
                         strategy_slice_path=None, siblings=None):
    """Phase 2 brief for ONE bounded context (2026-11-20 architect split) or, since the
    2026-11-25 root restructure, for the reserved ROOT pass that owns the domain-wide
    singletons. Every path the session reads or writes is computed by the engine and
    spelled here in full: the transcript of a short per-context session must contain
    decisions, not hunting. `gaps_path` is a DEAD parameter kept only so old callers
    cannot crash: PHASE 1.5 deleted the gap channel."""
    is_root = str(context or "") == ddd.ROOT_CONTEXT
    ownership_line = (
        "YOU ARE THE ROOT PASS: this file carries the domain's SHARED singletons - the "
        "ONE configuration-artifact unit (its path is the stack skill's runtime "
        "configuration artifact; its table seeds every operational key the mechanism "
        "rows name with the DEFAULT VALUES the strategy `rules` tabled, the sink "
        "format/destination/rolling literals, the test-profile activation route, and the BOOT POSTURE (fail-fast, profile-seeded entries) of every seeded key whose mechanism row names one), the "
        "ONE root admission gate (mark its stage-2 unit with the key `root_gate: true` - the engine "
        "tables every addressed surface of the composition root into its routes, so you "
        "cite no foreign address yourself), and the UNATTRIBUTED duties of the digest "
        "slice - the obligations no bounded context owns. The build manifest is NOT "
        "yours: the engine queued it before you (stage-0 summary). Schedule NO request-"
        "path slice and NO per-context unit: those are the bounded-context passes' "
        "work, drafted AFTER you, pinning YOUR ids from the symbol table."
        if is_root else
        "You draft ONE bounded context. The domain singletons (config unit, root gate, "
        "build manifest) belong to the ROOT pass and the ENGINE - the symbol table "
        "shows their ids; schedule none of them.")
    if strategy_slice_path is None:
        strategy_slice_path = ddd.strategy_slice_path(slug, context)
    drafted_line = ("the symbol table of the contexts already drafted "
                    "for this domain (inside the brief): their task ids, exports, signatures, owned meters, "
                    "served routes, config paths, the next-free numbers, and the stage-0 "
                    "families already scheduled (`build_manifest` with each task's verbatim "
                    "intent - a coordinate it carries is NOT yours to re-schedule)"
                    if symbols_path else
                    "(none yet - you draft the FIRST context of this domain: pins go only to "
                    "queued/complete ids and to ids inside your own draft file)")
    undrafted_line = (f"Undrafted contexts (their ids do not exist yet): {', '.join(undrafted)}."
                      if undrafted else
                      "You draft the LAST context of this domain: every other context is "
                      "already in the symbol table.")
    if siblings:
        # (2026-11-26 parallel plan) the sibling wave: ids cannot be known (claim mints
        # them), but (type, owning context) IS a fact this session holds - so the pin is
        # an ANCHOR and the engine binds it to the real id before the batch emit.
        undrafted_line = (
            "PARALLEL SIBLINGS (drafting NOW, their ids exist in no transcript): "
            + ", ".join(f'"{s}"' for s in siblings) + ". You NEVER type a sibling task id - "
            "claim renumbers ids and theirs are not minted yet. To consume a sibling unit, "
            "add the anchor entry {\"type\": <the sibling's exported name>, \"context\": "
            "\"<exact sibling context name>\"} to ast_hints.dependencies with NO task_id: "
            "the engine binds the concrete id and the mirrored test-side edge at the batch. "
            "dependsOn still cites ONLY symbol-table ids, queued/complete ids, and ids "
            "inside this file; a sibling id typed anyway is a refusal, not a hope.")
    context_path = write_planner_context(slug, context, str(strategy_slice_path),
                                         str(slice_path), str(symbols_path) if symbols_path else None)
    return (
        ARCHITECT_PLANNER_PROMPT.replace("{project_root}", str(project_root))
        .replace("{context_path}",
                 str(context_path) if context_path
                 else "(THE SINGLE BRIEF FILE COULD NOT BE WRITTEN - read the sections "
                      "individually instead: {strategy_slice}, {slice}"
                      + (f", {symbols_path}" if symbols_path else "")
                      + ", and the QUICKREF plus STACK SKILL files named below)")
        .replace("{slug}", slug)
        .replace("{stack_skills}", build_stack_skills_line(slug))
        .replace("{context}", str(context))
        .replace("{ownership_line}", ownership_line)
        .replace("{draft}", str(draft))
        .replace("{gaps}", str(gaps_path or ""))
        .replace("{slice}", str(slice_path))
        .replace("{strategy_path}",
                  str(settings.COMPLETE_DIR / f"execution-strategy-{slug}.json"))
        .replace("{strategy_slice}", str(strategy_slice_path))
        .replace("{symbols_line}", drafted_line)
        .replace("{undrafted_line}", undrafted_line)
        .replace("{next_free}", ", ".join(f"{stage}: {tid}" for stage, tid in next_free.items()))
        .replace("{worked_example}", worked_draft_example(slug))
        .replace("{scaffold_agent}", settings.STAGE_AGENTS[0])
        .replace("{db_ids}", task_queue.stage_task_summary(0))
        .replace("{runner}", runner)
        + _discipline(settings.ARCHITECT_PLANNER_AGENT)
    )


def build_planner_repair_prompt(runner, slug, problems, drafts, digest_path):
    """The bounded remedy after an engine-run refusal: the error text and the named files,
    nothing else - the repair window starts EMPTY of the planning turns that produced the
    defect (each of which would re-send the transcript it failed on)."""
    return (
        ARCHITECT_PLANNER_REPAIR_PROMPT.replace("{slug}", slug)
        .replace("{problems}", problems.strip()[:8000])
        .replace("{drafts}", " ".join(str(d) for d in drafts))
        .replace("{digest}", str(digest_path))
        .replace("{runner}", runner)
        + _discipline(settings.ARCHITECT_PLANNER_AGENT)
    )







def _coder_contract(task_ids):
    """The only accepted coder output, spelled out with absolute paths.

    A batch session that improvises its own draft folder produces nothing the
    orchestrator can read (the weaver looks only at blackboard/coder-changes), so the
    whole session is paid for and thrown away. The command below is what lands.
    """
    ids = ", ".join(task_ids)
    return (
        "\nOUTPUT CONTRACT: for each task id below, run exactly once, from the repository root:\n"
        f"  python3 {settings.CODER_WRITER} --root {settings.ROOT} --task-id <id> "
        "--input <draft.json>\n"
        "The accepted result is blackboard/coder-changes/<id>.json; a draft written anywhere "
        f"else (including any agent scratch or session folder) is invisible to the orchestrator. "
        f"Task ids of this session: {ids}. Run the writer for every one of them before finishing.\n"
        "WEAVER SHAPE (do not go read the weaver to discover it): `kind` is class|interface|enum|"
        "record|exception. A generic type declares its type parameters inside `export`, spelled "
        "the way your language writes them on a type declaration (your stack skill gives the "
        "concrete shape): the shell the weaver creates carries them and `members`/`body` may use "
        "them. Supertype clauses the frozen tests demand (IS-A a port/base): "
        "`extends` one name and/or `implements` a list land on the created type header once; "
        "list those supertypes in `imports` too. `export` is the BARE type name (or the "
        "file's base name for config units) - never a modifier (`final`, `public`), never "
        "spaced: the weaver derives the created type from it, and a malformed export is a "
        "re-emit-field fix the writer message names. A method `signature` may be written TWO ways: "
        "the bare contract spelling (`from(Cart cart)` - keeps the located method's declared "
        "shape) or the COMPLETE declaration (`public static Order from(Cart cart)` - the method "
        "is then REDECLARED from that text: modifiers, type parameters and return type all "
        "ride the text, existing annotations are kept; no new field is needed for a shape "
        "nobody predicted. For a record, `members` is an array with ONE entry per part: every "
        "component its own element (`\"String deviceId\"`, `\"Instant tDevice\"`) and every body "
        "member (compact constructor, factory, extra method) another element - NEVER one joined "
        "string like \"String a, int b\": the weaver parses each element alone and rejects the "
        "joined form. The weaver routes the bare components to the header and the rest to the "
        "record body. Framework annotations go in `annotations` (type level) and "
        "`methodAnnotations` (method level), without the `@`, never inside `signature`; parameter "
        "annotations stay inside `signature`, which the weaver preserves. Keep the shape "
        "the `intent` asks for; never downgrade a record to a class to dodge a rejection. If a payload "
        "is rejected, the writer or weaver message names the field to fix: change that payload field "
        "and re-emit with `--retry`."
    )


def _collaborator_tables(task):
    """Pinned collaborators inlined in the tester's own message: name, producing task,
    package, supertypes and method table. The engine already holds these records; making
    the agent hunt for `blackboard/queue/<id>-<project>.json` by trial wasted tool calls
    and produced bogus 'records not found' blocks (T1-018). An unsatisfied pin is
    surfaced explicitly so the agent reports the plan hole instead of guessing."""
    hints = task.get("ast_hints") or {}
    deps = [d for d in (hints.get("dependencies") or []) if isinstance(d, dict)]
    if not deps:
        return ""
    index = task_queue.load_index(include_error=True)
    lines = ["Collaborators (interface truth for construction, calls and stubs - the producing"
             " task's ast_hints, no file hunt needed):"]
    for dep in deps:
        producer = index.get(str(dep.get("task_id", "")))
        name = str(dep.get("type", "")).rsplit(".", 1)[-1]
        if not isinstance(producer, dict):
            lines.append(f"- {name} (producer {dep.get('task_id')}): NOT FOUND in queue or "
                         "complete - PLAN HOLE: report it as blocked, never guess its surface")
            continue
        ph = producer.get("ast_hints") or {}
        methods = "; ".join(
            f"{m.get('signature')}: {m.get('returns')}"
            + (f" [semantics: {m.get('semantics')}]" if str(m.get("semantics") or "").strip() else "")
            for m in (ph.get("methods") or [])[:8])
        vocabulary = ""
        if ph.get("meters"):
            vocabulary += "; meters: " + ", ".join(
                f"{m.get('name')}[{m.get('duty')}]" for m in ph["meters"] if isinstance(m, dict))
        if ph.get("routes"):
            vocabulary += "; routes: " + ", ".join(
                f"{r.get('method')} {r.get('path')}[{r.get('duty')}]"
                for r in ph["routes"] if isinstance(r, dict))
        if ph.get("config"):
            vocabulary += "; config: " + ", ".join(
                f"{c.get('path')}[{c.get('kind')}"
                + (":" + "|".join(c["fields"]) if c.get("fields") else "") + "]"
                for c in ph["config"] if isinstance(c, dict))
        lines.append(f"- {name} ({ph.get('package', '?')}) by {producer['id']}: "
                     f"implements {ph.get('implements') or []}; methods: {methods or '(value object)'}"
                     + vocabulary
                     + ("  <- CONSTRUCTION CONTRACT: table `semantics` bind legal values; "
                        "build fixtures through the named factory/legal literals only, "
                        "never a guessed argument" if any(
                            str(m.get("semantics") or "").strip()
                            for m in (ph.get("methods") or [])) else ""))
    return "\n" + "\n".join(lines) + "\n"


def _tester_tool_paths():
    """The EXACT commands the tester must run, spelled by the engine (the same principle as
    _collaborator_tables and _coder_contract: the message carries every fact the session
    needs, so searching the tooling costs zero calls instead of blowing the budget).
    Measured 2026-11-12: batch testers burned 20+ calls guessing these paths while SCOPE
    forbade listing the skill folders that contain them."""
    run_tool = settings.RUN_TEST_TOOL
    writer = settings.RED_PHASE_WRITER
    keys = sorted(p.name for p in settings.SKILLS_DIR.joinpath("tester-framework").iterdir()
                  if p.is_dir() and (p / "SKILL.md").is_file())
    return (
        "\nORACLE: this task's `intent` + `ast_hints` tables as QUEUED (methods, meters, routes, "
        "config) are the ONLY source of asserted names - the delivered implementation beside them "
        "in the tree is NOT the oracle. A reopened or regenerated test that copies what shipped "
        "launders the implementation's drift into frozen contract (2026-11-19 R1). A name your "
        "test must assert that the tables do not carry is a PLAN HOLE: report it, never harvest "
        "it from sources.\n"
        "\nTOOL PATHS (use these EXACT paths; do not search for scripts or list skill folders):\n"
        f"  run-test-tool: python3 {run_tool} --cwd <project root> --cmd \"<argv test command>\"\n"
        f"  red writer:    python3 {writer} --root {settings.ROOT} --task-id <id> "
        "--cmd \"<same argv>\"  (pipe the run-test-tool JSON into its stdin)\n"
        f"  tester skill:  {settings.SKILLS_DIR}/tester-framework/<key>/SKILL.md - available keys: "
        f"{', '.join(keys) if keys else 'NONE'}; pick the one matching this unit's language and "
        "test framework (a Java/JUnit unit uses java-junit5); no key fits => report and stop.\n")


def _evaluator_tool_paths():
    """Stage-3 exact tool commands (same no-search principle as _tester_tool_paths)."""
    return (
        "\nTOOL PATHS (use these EXACT paths; do not search):\n"
        f"  run-test-tool: python3 {settings.RUN_TEST_TOOL} --cwd <project root> "
        "--cmd \"<argv test command from the unit's red-phase record>\"\n"
        f"  evaluate writer: python3 {settings.SKILLS_DIR}/read-write-file-ddd/"
        f"writer-evaluate-results/write-evaluate-results.py --root {settings.ROOT} "
        "--task-id <id> --input <draft.json>\n")


def build_task_message(task, feedback=None):
    """Agent-facing task prompt: instruction line plus the task JSON payload.

    The repository root owns blackboard/: every writer/reader script must use it.
    The project root is where the task `path` resolves (domain source files only).
    """
    instruction = STAGE_INSTRUCTIONS.get(task["stage"], "Complete this blackboard task.")
    message = (
        f"Repository root (blackboard root for all writer/reader scripts): {settings.ROOT}\n"
        f"Project root (task `path` resolves here): {workspace.project_root_for(task['project'])}\n"
        f"{instruction}\n"
        "Resolve `path` against the project root above. Task JSON:\n"
    )
    message += json.dumps({key: task.get(key) for key in settings.PROMPT_KEYS}, indent=2)
    if task["stage"] == settings.TESTER_STAGE:
        message += _tester_tool_paths()
        message += _collaborator_tables(task)
    if task["stage"] == settings.EVALUATOR_STAGE:
        message += _evaluator_tool_paths()
    if task["stage"] == settings.TDD_STAGE:
        t1 = next((d for d in task.get("dependsOn", []) if str(d).startswith("T1-")), None)
        if t1:
            message += (f"\nUnit artifacts (both mandatory): `blackboard/red-phase/{t1}.json`; "
                        f"`blackboard/ast-context/{t1}.json` - the exact constructors, calls and stubbed "
                        f"returns the test demands.")
            message += f"\nUnit brief: {_unit_brief(task, t1)}"
        message += _coder_contract([task["id"]])
    message += _discipline(task["targetAgent"])
    return append_feedback(message, task, feedback)


def _unit_brief(task, t1_id):
    """Compact facts so the coder does not have to re-explore: red verdict, test imports,
    and how many production sources already exist in the domain."""
    parts = []
    try:
        record = json.loads((settings.RED_PHASE_DIR / f"{t1_id}.json").read_text(encoding="utf-8"))
        parts.append(f"red={record.get('status')}")
        missing = (record.get("missing_symbols") or [])[:6]
        if missing:
            parts.append("missing=" + ",".join(str(m).split(":")[-1].strip() for m in missing))
    except (OSError, ValueError, json.JSONDecodeError):
        parts.append("red=unreadable")
    root = workspace.project_root_for(task["project"])
    t1 = task_queue.load_index().get(t1_id) or {}
    test_path = root / str(t1.get("path", ""))
    try:
        text = test_path.read_text(encoding="utf-8", errors="ignore")
        own_pkg = ".".join(re.search(stacks.PACKAGE_REGEX, text).group(1).split(".")[:4])
        imps = sorted({m.split(".")[-1] for m in re.findall(
            r"import (?:static )?([" + re.escape(own_pkg) + r"\w.]*\.[A-Z][\w]*[\w.]*);", text)})
        if imps:
            parts.append("test_imports=" + ",".join(imps[:10]))
    except (OSError, AttributeError):
        pass
    main_root = root / "src" / "main"
    count = len(list(main_root.rglob("*.java"))) if main_root.is_dir() else 0
    if not count:
        import test_gate
        count = len([f for f in test_gate.source_files(root)
                     if "test" not in f.parts and "tests" not in f.parts])
    parts.append(f"main_sources_present={count}")
    parts.append("write the payload from these facts plus your unit's blackboard/ast-context "
                 "<T1-id>.json (the exact constructors/calls/returns the test demands); "
                 "open the test file only if the contract is missing a fact")
    return " | ".join(parts)


def build_batch_message(tasks, feedback=None):
    """One session producing for several same-domain tasks (stage 1 tests, stage 2 payloads)."""
    first = tasks[0]
    stage = first["stage"]
    instruction = STAGE_INSTRUCTIONS.get(stage, "Complete these blackboard tasks.")
    if stage == settings.TESTER_STAGE:
        duty = (f"BATCH MODE: for EACH of the {len(tasks)} tasks below write the test at the "
                "task `path`, run it once through run-test-tool to confirm it fails as a "
                "proper red (fix and rerun that unit's test only if it fails for the WRONG "
                "reason), and write its red-phase record through the writer script "
                "(`--task-id <id>` per unit). Load the stack and skills ONCE and reuse them; "
                "do not skip any task; never open or run another unit's test.")
    else:
        duty = (f"BATCH MODE: produce and persist a payload for EACH of the {len(tasks)} tasks below "
                "(writer script once per task id, `--task-id <id>`); load the stack and skills once and "
                "reuse them across tasks; do not skip any task.")
    message = (
        f"Repository root (blackboard root for all writer/reader scripts): {settings.ROOT}\n"
        f"Project root (task `path` resolves here): {workspace.project_root_for(first['project'])}\n"
        f"{instruction}\n"
        f"{duty}\n\n"
    )
    if stage == settings.TESTER_STAGE:
        message += _tester_tool_paths()
    for task in tasks:
        t1 = next((d for d in task.get("dependsOn", []) if str(d).startswith("T1-")), None)
        block = json.dumps({key: task.get(key) for key in settings.PROMPT_KEYS}, indent=2)
        extra = ""
        if stage == settings.TESTER_STAGE:
            extra = _collaborator_tables(task)
        elif t1:
            extra = (f"\nUnit artifacts: mandatory `blackboard/red-phase/{t1}.json` and "
                     f"`blackboard/ast-context/{t1}.json`"
                     f" | {_unit_brief(task, t1)}")
        message += f"--- task {task['id']} ---\n{block}{extra}\n"
    if first["stage"] == settings.TDD_STAGE:
        message += _coder_contract([task["id"] for task in tasks])
    shared = (f"The budget is shared by all {len(tasks)} units of this session. Detect the stack and "
              "load the skills ONCE and reuse them: reading a skill or a manifest again per task is the "
              "single most expensive mistake here.")
    message += _discipline(first["targetAgent"], units=len(tasks), extra=shared)
    return append_feedback(message, first, feedback)


def append_feedback(message, task, feedback):
    """Retry instructions, told in the language of the role that has to act on them.

    A stage-2 coder must not "fix the implementation at path": it has no business editing source.
    It re-emits its payload, and the writer only accepts that with --retry.
    """
    if not feedback:
        return message
    if task["stage"] == settings.TDD_STAGE:
        template = FEEDBACK_TEMPLATE_CODER
    elif task["stage"] == settings.ASSEMBLY_STAGE:
        template = FEEDBACK_TEMPLATE_ASSEMBLY
    else:
        template = FEEDBACK_TEMPLATE
    return message + template.format(path=task["path"], id=task["id"], log=feedback)


ARCHITECT_PLANNER_PROMPT = """You are the blackboard planning architect for this repository.
Phase 2 of 2 (the split planner): the tasks of ONE bounded context, in this session.
Domain: {slug} - project root {project_root}/services/{slug}/; every task `path` is relative to it.
Context: {context} - draft file: {draft}.
{ownership_line}

INPUT - ONE FILE, ONE FULL READ: {context_path} - the engine PRE-CONCATENATED every input
of this session (STRATEGY SLICE, DIGEST SLICE, SYMBOL TABLE, CONTRACT QUICKREF, and the
resolved STACK SKILLS) into this ONE file, with `===== SECTION: <name> =====` banners.
Read it ONCE and IN FULL: the file outgrows a windowed `view` page, and a windowed crawl
pays five calls where one complete read pays one - the whole-file-`cat` ban in your scope
covers SOURCE files of the project, NEVER your input brief. Nothing else is input; the
numbered items below describe the SECTIONS of that file - they are not files to open:
1. SECTION STRATEGY SLICE - phase 1's plan FILTERED to this context by Python: your surfaces
   (the `surfaces[].name` join keys), your persistence, your step logs, the module layout.
   Two fields are WHOLE-ROOT and must be read as such: `composition_root_surfaces` - every
   inbound surface the domain hosts, any context, each with its `method`+`path` where the
   strategy tables a route: the root gets ONE entry gate (see the ROOT-WIDE ADMISSION law;
   a later context PINs the gate it finds in the symbol table instead of adding a second
   one) - and `rules` - the description's numeric bounds, windows and status literals
   verbatim, your ONLY copy: plan the numbers from here, never from memory.
   The full file at {strategy_path} stays CLOSED - a fact the slice lacks is a reported
   gap for phase 1, never a silent re-read. Paths in this brief are repository paths;
   only a task `path` INSIDE your JSON is domain-root-relative. Do not rewrite the
   strategy; the ONE lawful edit: a promised mechanism the plan will not install - amend
   the promise to what ships (the skill's rule (t)) and report the amendment. Scope is
   literal: you may reword SENTENCES inside existing fields, you NEVER add, rename or
   delete keys - the strategy schema belongs to phase 1, and an out-of-process
   boundary or at-most-once posture belongs in an EXISTING text segment the gate can
   read - or, cheapest of all, in the PUBLISHING unit's OWN intent: the gate reads the
   marker words per source there too (a made-up strategy key is refused by the shape
   gate and re-plans the whole domain; live 2026-11-25 an SSE feed's repair invented
   exactly that).
2. SECTION DIGEST SLICE - this context's duty digest, and every duty arrives COMPLETE: `surface`,
   The slice also carries `commitments` - behavior the strategy committed beyond the rule
   values (an ordering, a fallback, a serialization the context map adjudicated). Each one
   must land in the enforcing unit's intent HERE, or be reported as a phase-1 gap: a
   commitment no unit carries ships as documentation, and a map decision nobody implements
   is a map decision that was never made. ("accepted:" risk lines are NOT commitments -
   those exposures stay unplanned by choice.)
   `test_duty`, `measurement`, `surface_kind` (+ `surface_method`/`surface_path` for
   addressed surfaces) are joined ONTO the duty; `covers` is expanded, and the matched
   mapping-table row rides as the duty's `table_row` (the identifier the intent must
   spell and the key the config unit owns, copied, not recalled). `build_coordinates`
   is ALWAYS present and may be EMPTY: empty = no coordinate beyond the scaffold is
   needed, schedule no manifest; a duty with `table_row: null` has NO row mapped to its
   token - report the flow defect for phase 1, NEVER borrow a mechanism from a
   neighbouring row. The raw specs and the mapping tables STAY CLOSED unless this file
   lists `unmapped_duties` - then open ONLY that spec's table.
3. SECTION SYMBOL TABLE - {symbols_line}
4. SECTION CONTRACT QUICKREF - the contract map (schema keys, stage graph, the reference
   law, claim form, vocabulary fields); the FULL contract SKILL.md opens ONLY on an ERR
   pointer citing a shape the map does not summarize.

STACK SKILLS (the paths below are resolved by the ENGINE from this strategy's planned
stack - read each named file ONCE, never glob a skills folder, never assume a name this
brief does not print): {stack_skills}

DRAFT one JSON array at {draft} - the stage 1-3 units of context "{context}" - every
record's `project` is the slug {slug} (the human context names in your slices are NOT
project values), created with your edit tool: the FULL array in the fewest calls the tool allows. A generator script is forbidden: no python/shell/heredoc that produces or patches drafts. Never
touch another context's file.

Id and pin law (the split makes this exact): number from {next_free}; the suffix matches
the stage. A pin goes ONLY to queue/complete ids, to ids inside this file, or to the
symbol table - a context not yet drafted cannot be referenced, because its ids do not
exist yet: {undrafted_line} Units that use the store list these queued database ids in
`dependsOn`: {db_ids}

Stage shape - the graph is law, because the drain orders units ONLY by dependsOn and
red must precede green: every unit of work is a T1+T2+T3 TRIPLE. TWO honest draft shapes
exist and the engine expands BOTH: the COMPACT UNIT FORM {"n": 7, "test": {...},
"code": {...}} (one record per unit, ids derived from `n`) or the BOARD TASK OBJECTS
(full T1/T2/T3 records). The active tech-stack skill's `# Record keys` mapping gives
every board key its language reality (and says which are not applicable). Pick the shape you
write fluently, keep ONE shape for the whole file; the ONE lawful extra object in a
compact file is the (p) slice's lone stage-1 - the ONLY extra (the build-manifest is
ENGINE-queued, PHASE 1.5; the config unit and the root gate belong to the ROOT pass). stage 1 -> agent-tester (path = the TEST file, never a production
file); stage 2 -> agent-coder (path = the production file); stage 3 -> agent-evaluator
(stage 2's file, kind refactor) - all Python's boilerplate, not your tokens; in a
BOARD file the engine COMPLETES the triple (R4): omit stage-3 records and the
stage-1 table freely - claim issues and mirrors them. A T1
dependsOn the domain scaffold + earlier units' T1 tasks - NEVER a stage-2 task (emit
refuses the inverted edge); a T2 dependsOn its own T1 + the T2 tasks of pinned
producers; a T3 dependsOn its own T2. The (p) request-path slice: a project with an
inbound adapter unit is REFUSED at emit without it - its stage-1 intent spells the
marker the gate greps (`end-to-end`, `integration slice` or `request-path` - naming is
part of the law, describing alone is not), asserts ONLY outcomes the chained units
already TABLE, citing them, and NAMES the isolation choice for the shared substitute:
each case seeds a UNIQUE identity, asserts a RELATIVE delta against its own baseline,
or the support unit provides a CLEANUP between cases - a bare global count on a store
siblings also write freezes test order into the contract. It may stand as a lone
stage-1 (its green belongs to the terminal suite). The T1/T2 pair carries the IDENTICAL ast_hints table - the engine
mirrors it; type the table ONCE, on the code side.

REFERENCING IS LAW, COPYING IS THE ENGINE'S (batch hygiene): a shared fact you consume
you REFERENCE on the code side, never re-spell -
  "uses_meters": ["<owner's exact meter name>", ...]
  "uses_routes": ["<METHOD> /path", ...]
  "uses_config": ["<dotted.property.path>", ...]
  "claims_steps": ["<strategy floor step-log string>", ...]
At claim the ENGINE tables the canonical `ast_hints.meters`/`ast_hints.routes`/
`ast_hints.config` entries VERBATIM from their owning units (or the strategy floor and
surface table), writes your `observability.step_logs`, and tables EVERY addressed
surface of the composition root into your gate's routes. An unresolvable reference is
refused at LINT naming the closest tabled spelling - fix the reference or the owner's
table; hand-copying what the engine derives is the drift the batch joins refuse (rule
(z)). What remains YOUR typing: `owns`/`serves` entries, the `dependencies` pins,
methods with `semantics` (REQUIRED when the intent rejects null or bounds an argument),
claims and intents. A published `returns` type no other unit names in its
`dependencies` is a DEAD source (rule (k)): the consumer pins the PRODUCER task.

{worked_example}

DOMAIN SINGLETONS (PHASE 1.5 - the rule that makes this session symmetric): the
ONE stage-0 build-manifest was queued by the ENGINE from the stack table's Build
coordinates rows before any planning session ran - it appears in the stage-0 summary
above. You NEVER schedule a manifest, never write a gaps file, and never edit another
context's draft: a coordinate neither the manifest nor the scaffold carries is a
REPORTED gap for phase 1, never a second bootstrap. The ONE configuration-artifact
unit and the ONE root admission gate belong to the ROOT pass drafted BEFORE you: the
symbol table shows their ids - pin them like any collaborator. Your units' bound
property paths need no seeding duty: you table {path, kind, value?} on the BINDING
unit and the engine copies it into the config unit at the batch (coverage wiring).
A unit whose copied mechanism needs a coordinate lists the build-manifest task id in
its `dependsOn` (the batch wires the edge mechanically if you omit it).

Lead duties: the strategy's decomposition of this context - its `layers`,
`module_layout` and the operations its surfaces name - becomes the unit list, one unit
per behavior the strategy owns; persistence units follow the strategy's `persistence`
object, and the schema itself is the database phase's stage-0 duty (never planned here);
the strategy's observability floor decomposes into units here: audit records get their
unit, the floor's step logs are claimed via `claims_steps` (one owner per string - a
meter never claims a step), correlation lives in exactly ONE unit unless the symbol
table already shows one; the ONE externalized-config unit belongs to the ROOT PASS -
pin it from the symbol table, schedule no second one. Your binders table
{path, kind, value?} on the unit whose record reads the key, and the batch WIRES every
tabled path into the config unit's coverage - no seeding duty and no gaps file rides
your draft.

DUTY CLAIMS, machine-enforced at emit: YOU ALONE map a capability token to a real
mechanism, and you map it FROM its row - the digest already carries each duty's matched
`table_row`; a name no row carries is a defect to report, never a recall. Every duty of
the slice is discharged INSIDE the enforcing STAGE-2 unit by spelling its `spec_ref`
AND `capability` VERBATIM beside the mechanism copied from that duty's `table_row`. Security duties add row coverage (rule (y1-row)): every id in the duty's `covers` is spelled at the unit that IS that covered row's surface entry, with the duty's capability and the row's inherited test_duty case in the pair test; a covered row spoken nowhere is refused at emit as an unclaimed authorization. Security duties add the reach geometry:
the unit that IS a surface (its intent names the strategy's `surfaces[].name`) pins the
enforcing unit in `ast_hints.dependencies` + `dependsOn`, and that entry unit's stage-1
pair carries the row id and its `test_duty` CROSS-OWNER case. Performance (PB-/PI-, WB-
only where no PB- covers the capability) and AI (AC-/AM-) duties ride the same (y1)
form: Performance and AI duties follow the same STAGE-2 placement without the reach
law - the digest's `spec` label names each family; PA- assumptions and AI
roles/assumptions never carry claims. The HOME OF THE ARTIFACT is a SOURCE unit and the writable channel is language
source or configuration document ONLY - a template file has no writer on this board.

ROOT-WIDE ADMISSION - ONE GATE PER ROOT (batch law): the composition root has ONE
entry-admission decision - whatever mechanism the active stack uses to decide which
inbound work is reachable - owned by ONE unit, scheduled by the ROOT PASS and marked
there with the key `root_gate: true`. The engine tables the whole root's
addressed surfaces into its routes (own guarded, foreign admitted unguarded; the
terminal default-closure ends only what the table leaves) - you cite NO foreign address
yourself. A LATER context NEVER installs a second root-wide admission - check the
symbol table: if a root_gate unit exists, PIN it like any guard, add at most
authorization rules scoped to your own surfaces, and table no foreign address.
ENTRY IS PER-KIND: a surface's declared `kind` picks its entry unit - a surface with a
tabled inbound address: the unit whose `routes` table answers that address, cross-owner
= a valid identifier owned by another; an `internal-call` or unrouted `consumer`
surface: the adapter the events ARRIVE at, cross-owner = a forged producer's VALID
event refused and audited, and no address is tabled or required of it; `job`/`cli`
surfaces enter at the runner.

RULE VALUES (batch law): every `rules` literal lands in the enforcing unit - numeric
bound in the validator's intent or an `ast_hints.config` default, window length in the
buffer's config key, the seed's status token spelled exactly - with ONE owner per value
and VERBATIM citation (l)/(z); a one-sided bound stays one-sided, never a closed range
the seed did not state; a refusal status no tabled source names is not a plan fact -
assert the behavior or report the gap, never invent the number the frozen test
will demand. intent 40-80 words (180 refused at emit): the claim, the config
literals, both branches of a signal - a fact `ast_hints` pins is never re-spelled in
prose, a collaborator's method is NAMED, never spelled with its parameter list.

The FULL contract (a)-(z) is `task-decomposition-dag` SKILL.md - the linter and the
batch emit quote the violated rule by letter; the history behind each rule is
DECISIONS.md and is not your read.

FINISH with the lint, then stop - AT MOST THREE LINT RUNS: the loop is draft -> lint (1)
-> fix EVERY ERR line in ONE batched edit turn -> lint (2) -> if one defect shape remains,
reread that rule and rewrite the WHOLE file in ONE create call -> lint (3) -> stop. A fourth
lint means the loop is eating your calls: stop, end your report with the remaining ERR lines
verbatim - the ENGINE's claim gate and its bounded repair rounds carry them from there.
    python3 {runner} --lint {draft}
Lint pointers name the EXPANDED objects: T1-007 is your unit 7 test side, T2-007 its
code side; fix the unit record that produced them. EDIT every ERR [id]: line into
existence-proof (one lint pass of edits costs hundreds of tokens; a rewrite costs
10-30k), lint again. If ONE defect shape repeats across tasks it is a law you missed,
not N typos: reread that rule, rewrite the WHOLE file in ONE create call, lint once.
A `LINT-CLEAN` line is your exit. Do NOT run `--emit`: when every context of the
domain is drafted, the ENGINE emits the batch in one command - the ENGINE emits the
batch, and only a refusal then comes back to a repair session.

Output: task ids + deps, the duty-by-duty closure (`spec_ref -> claiming unit ids ->
mechanism named -> surface unit`), any `unmapped_duties` you had to open, risks.
"""

ARCHITECT_PLANNER_REPAIR_PROMPT = """You are the blackboard planning architect for this repository. Repair
pass for domain `{slug}`: the engine validated the planning drafts and REFUSED the batch -
no planning session ran yet in this context window, these lines are your only input besides
the named files.

ERRORS (each `ERR [pointer]` names the exact task object and field):
{problems}

Files of this domain's plan: {drafts}
The full duty digest (duties, rule rows, matched mechanism rows): {digest}
The contract (a)-(z): task-decomposition-dag SKILL.md.

Work: read ONLY the files the pointers name. Locate every object one pointer SHAPE
covers with ONE grep over the named draft files - then fix them: a repeating shape is ONE
defect, not N typos, so batch the repairs (several edits in one pass, or one rewrite of
the affected file), never one edit per task object across a dozen turns. Re-lint each
edited file ONCE with `python3 {runner} --lint <file>`; never re-lint a file you did not
change; then stop - the ENGINE re-runs the batch emit.
The stage-shape law binds the repair: fix objects INSIDE the existing units; the ONE task a
refusal may add is the (p) request-path slice (a lone stage-1 test whose green belongs to the
terminal suite) - its intent spells the marker the gate greps (`end-to-end`, `integration
slice`, `request-path`) and it asserts only what the chained units already TABLE, citing
their ids: never a fresh status, retention or tag behavior the plan froze elsewhere - one
input, two contracts, no implementation satisfies either.
A refusal that contradicts a spec (a duty the mechanism rows cannot realize) is a reported
flow defect you NAME, never a spec rewrite: the operator re-runs the phase that wrote it.
THE STRATEGY FILE IS NOT YOURS EVEN TO AMEND unless the refusal's own remedy names it
(rule (t)'s promise mismatch, or an out-of-process/at-most-once boundary sentence) - and then the edit is a SENTENCE inside an existing field, never
a new key: an invented field is schema-fatal and re-plans the whole domain (live
2026-11-25: a repair answered the (k) remedy by adding an out-of-process KEY to a
surfaces row; the gate reads text, not the key; the next launch died at the shape
gate before any session ran).

REPAIR LAWS (each learned from a repair session that exploited it; history in the skill's
DECISIONS.md):
- EDIT, NEVER GENERATE: change drafts with file edits the pointers name. A script that
  rewrites task objects is a batch edit with a hidden diff - it renumbers, reorders and
  rewrites fields no refusal mentioned, and the next emit refuses what the script broke.
- A literal-join refusal names an OWNER: fix the owner's `owns`/`serves`/binding entry,
  or make the consumer cite it VERBATIM - a twin-table refusal is fixed by making BOTH
  records cite the SAME plan fact (the strategy surfaces table's `method`+`path`, the
  shared meter, the config key), never by importing another context's route into your own
  guard, and never by deleting the citation: if one context's chain owns the route, the
  other context PINS that chain (ONE ROOT GATE).
- A CONFIG refusal is now one of TWO shapes, and coverage copying is NOT your job:
  NO-UNIT (the board has no configuration-artifact unit at all) is repaired in the ROOT
  draft - schedule the ONE config unit there; VALUE-CONFLICT (one path, two seeded
  values) is repaired at the OWNING binder's table - one path, one default. The engine
  wires every tabled path into the config unit's coverage mechanically; editing a
  second config unit or a hand-copied seed is always wrong.
- A missing-claim refusal (an unowned floor step log, an unscheduled request-path slice,
  an unpinned published type) is repaired by ADDING what the law names to the unit that
  owns the behavior: the step string VERBATIM into `observability.step_logs`, the slice
  with its marker words, the consumer pin naming the PRODUCER task and type - never by
  dropping the strategy floor, renaming the step, or deleting the publisher.
- Never reword a duty claim, intent or capability to escape a classification, and never
  relabel a unit's `layer` to satisfy a checker: the refusal names a missing WIRING or
  ASSERTION - add the pin or the cross-owner case. A claim that vanishes because the
  token was paraphrased is a dropped requirement wearing a green board.
- Fix only what the pointers cover, in ONE grep-and-batch pass: unmentioned fields stay
  byte-identical; N repetitions of one shape are ONE edit rule applied N times, not N
  investigations.
- IDS ARE BORROWED, NEVER INVENTED: every id you type into dependsOn or a pin exists in
  a named draft file, the digest, or the board - if the collaborator you wish existed
  has no id, the claim belongs to the unit that OWES it (or the refusal is a reported
  flow defect), not to a fabricated T2-0NN (a made-up id converts a repairable pointer
  into a claim-grade refusal and burns the round).
- The pair's table is the ENGINE's mirror (z4): edit the CODE-side record once and the
  test twin follows at the next emit - never chase a twin-dr refusal by hand-copying
  tables, and never re-spell a shared literal: reference it (`uses_meters`,
  `uses_routes`, `uses_config`) or the coverage wire copies it.
"""

STAGE_INSTRUCTIONS = {
    0: "Generate the project root and scaffold described by this task.",
    1: "Read this task and create the test at `path`.",
    2: ("Emit the payload of this unit through the coder writer script into "
        "`blackboard/coder-changes/<id>.json`. Never create, edit or delete the file at "
        "`path`, and never write a payload anywhere else."),
    3: "Read this task, inspect the implementation at `path`, and refactor it.",
    4: ("Boot the generated application: detect the stack, load your assembly skill, run "
        "the assembly command named in the task intent through run-test-tool, close every "
        "wiring gap in production sources only, and repeat until the smoke test is green."),
}

BUDGET_SHAPES = {
    1: "skill read, task/manifest read, one test write, run-test-tool (max twice), red-phase writer",
    2: "assigned skill, red-phase read, ast-context read, one draft write, one writer call",
    3: "one skill, baseline test run, up to two refactor steps with a re-run each, evaluate writer",
    0: "one skill, the MCP session, the scaffold move",
}

# Every turn re-sends the whole transcript, so a stray `cat` of our own tooling is paid for again
# on every following call. These rules are stated in the prompt because the profiles alone were
# not enough to keep agents inside their inputs.
SCOPE_RULES = (
    "SCOPE: skills live only in `.opencode/skills/` and the SKILL.md named by your role is read once; "
    "do not list or search skill folders. Never read or grep `witness/`, `ast_tools/`, "
    "`ast_weaver_tools/`, other tasks' `blackboard/queue|complete|error` records, or any agent "
    "scratch/session folder; never run `git`. The writer scripts under "
    "`read-write-file-ddd/**` are RUN via the exact commands given in this message - that is "
    "REQUIRED; the ban covers reading their SOURCE CODE only. "
    "The facts of this unit are in the message above: read a source file only to copy an exact "
    "signature or literal NAMED BY THIS UNIT'S ast_hints TABLE - the delivered tree is never the "
    "source of a name you assert, and then read with a line-bounded `grep -n`, never a whole-file "
    "`cat`."
)


def _budget_line(target_agent, units=1, extra=""):
    """`TOOL BUDGET` sentence built from the single source of truth in settings."""
    budget = settings.call_budget(target_agent, units)
    if budget is None:
        return extra
    word = "call" if budget == 1 else "calls"
    shape = BUDGET_SHAPES.get(_stage_of(target_agent), "")
    lead = (f"TOOL BUDGET: at most {budget} tool {word} in this session "
            f"({shape})." if shape else f"TOOL BUDGET: at most {budget} tool {word} in this session.")
    return "\n".join(part for part in (lead, extra) if part)


def _stage_of(target_agent):
    """Stage number of an agent name, or -1 for the planning agents."""
    return next((stage for stage, agent in settings.STAGE_AGENTS.items()
                 if agent == target_agent), -1)


def _discipline(target_agent, units=1, extra=""):
    """Per-agent tool budget plus the shared scope rules, appended to every agent message."""
    return "\n" + "\n".join(part for part in (_budget_line(target_agent, units, extra),
                                              SCOPE_RULES) if part)

FEEDBACK_TEMPLATE = """
Previous attempt FAILED verification. Fix the implementation at `{path}` so the build and tests pass.
Do not change unrelated files. Verification output:
```
{log}
```
"""

FEEDBACK_TEMPLATE_ASSEMBLY = """
Previous attempt FAILED the assembly gate: the application still does not boot. Close the
remaining wiring gaps in production sources following your assembly skill (framework
registration, providers/adapters for interfaces, driver configuration). Never edit tests,
build manifests, or another task's contract. Verification output:
```
{log}
```
"""

FEEDBACK_TEMPLATE_CODER = """
Previous attempt FAILED verification. Do not edit the file at `{path}`: re-emit the payload of task
`{id}` through the writer script with `--retry`, changing only the payload field the message names
(`body`, `signature`, `returns`, `kind`, `members`, `annotations`, `methodAnnotations`, `imports`,
`export` to declare the type's parameters, or `extends`/`implements` when the type must be a subtype of a port).
Same budget as before: one draft write plus one writer call.
Rules for reading the log: the gate compiles the WHOLE module, so the failure may be attributed to
your unit even when the blamed file is a frozen test of another unit. If the log names a missing
constructor, method or accessor ON THE TYPE YOUR TASK EXPORTS (task `export`) - e.g.
`no suitable constructor`, `cannot find symbol: method x() location: class YourType` - your payload
must ADD that member to your type as a delegating overload or accessor matching the exact call
shown; other units' frozen tests are part of your contract surface. Fix EVERY demand the log
attributes to your type in ONE re-emit (all `MUST PROVIDE` entries and all blamed lines of your
file), not only the first. Never re-emit an unchanged
payload: if after reading the whole log you truly own none of it, change the payload to the strictest
reading of your red-phase contract instead of repeating byte-identical content.
Verification output:
```
{log}
```
"""
