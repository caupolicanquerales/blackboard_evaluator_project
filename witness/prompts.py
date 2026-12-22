"""All prompt templates and prompt builders for the pipeline agents.

Backend modules render these messages and hand them to their agent CLI.
The `{runner}` placeholder carries the board-writer CLI PATH (settings.BOARD_CLI).
The interpreter token belongs to the template, never to the caller: a call site that
also prefixes it renders `python3 python3 ...` - a LINT line the session cannot run.
"""
import json
import re
from pathlib import Path

import ddd
import settings
import stacks
import task_queue
import workspace

# Engine-convention section headings. ONE definition each, referenced by every site, so a skill
# that renames its own heading and the planner that reads it can never drift apart. These are
# section NAMES in the engine's own documents (the contract quickref, the stack-skill example) -
# they carry no framework vocabulary; a stack skill supplies the CONTENT under the heading, not
# the heading name.
WORKED_EXAMPLE_HEADING = "# Worked draft example"
STACK_SKILL_SECTION_PREFIX = "STACK SKILL:"
# A top-level heading carrying this mark is omitted from the PLANNER bundle (the section is read by
# a later tier - the coder or tester - not by the planning session). The engine knows ONLY the mark
# string, never which section it tags: a skill opts its own coder-tier content out, so no framework
# vocabulary enters the law. Headings WITHOUT the mark are ALWAYS kept (a skill that never uses the
# tag is bundled whole - zero regression), and the worked example is the one always-omitted section
# because the engine delivers it separately (the prompt's {worked_example}) rather than tagging it.
PLANNER_SKIP_MARK = "{planner-skip}"





def _resolved_stack_skills(slug):
    """STACK-SKILL RESOLUTION: the planner profile must not
    name any stack - the strategy already spells the planned stack,
    so the engine maps the strategy's language/framework tokens onto the skill tree by
    NAME PATTERN and the brief hands the session the exact paths. Data-driven, so a new
    stack needs only directories following the repo's naming law:
    `tech-stack/<language>-<framework>/SKILL.md` (spelling source) and, when they exist,
    `tech-stack-architect/<language>-*/SKILL.md` (counterpart) and
    `tech-stack-architect/<framework>-*-architect/SKILL.md` (mapping tables)."""
    strategy = ddd.strategy_for(slug) or {}
    language, framework = ddd.stack_terms(strategy)
    lang_tokens = re.findall(r"[a-z]+", language.lower())
    lang_token = lang_tokens[0] if lang_tokens else ""
    framework_tokens = re.findall(r"[a-z]+", (framework or "").lower())
    fam_token = framework_tokens[0] if framework_tokens else ""
    base = settings.SKILLS_DIR
    rel_base = settings.SKILLS_REL  # carrier constant (a redirected sandbox ROOT would break relative_to)
    stack_docs, counterpart, tables = [], [], []
    tech_dir = base / "tech-stack"
    arch_dir = base / "tech-stack-architect"
    if lang_token and tech_dir.is_dir():
        stack_docs = [f"{rel_base}/tech-stack/{p.parent.name}/SKILL.md"
                      for p in sorted(tech_dir.glob("*/SKILL.md"))
                      if p.parent.name.lower().startswith(lang_token + "-")]
    if arch_dir.is_dir():
        for p in sorted(arch_dir.glob("*/SKILL.md")):
            name = p.parent.name.lower()
            rel = f"{rel_base}/tech-stack-architect/{p.parent.name}/SKILL.md"
            if lang_token and name.startswith(lang_token + "-"):
                counterpart.append(rel)
            elif fam_token and name.startswith(fam_token + "-") and name.endswith("-architect"):
                tables.append(rel)
    return stack_docs, counterpart, tables


SKILL_TIERS = (("tech-stack", "the language/framework spelling source: version pins, record keys, `# Scaffold facts` - THIS is the tier a plan reads"),
               ("tech-stack-architect", "the architect mapping tables (capability token -> mechanism) for the active stack"),
               ("assembly-framework", "stage-4 assembly only - NOT a planning input; loading it here wastes a call and names no scaffold fact"))


def skill_tier_map():
    """Every skill tier and the directories it actually contains, read from the tree.

    WHY: a skill tier's directory names are not guessable and the same name may exist under
    several tiers, so the session that DECIDES the stack burns its call budget hunting.
    The tree is the
    only source of truth here: this prints what exists, so no name, tier or stack is
    hardcoded and a new stack directory appears on its own."""
    base = settings.SKILLS_DIR
    out = []
    for tier, purpose in SKILL_TIERS:
        d = base / tier
        names = sorted(p.parent.name for p in d.glob("*/SKILL.md")) if d.is_dir() else []
        if names:
            out.append(f"  {settings.SKILLS_REL}/{tier}/  ({purpose})")
            out.append("      " + ", ".join(names))
    return "\n".join(out) if out else "  (no skill tree found - report it, do not search)"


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


def _is_skip_heading(line):
    """A top-level heading the planner bundle omits: the worked example (delivered separately by
    the engine) or any heading the skill author marked with the planner-skip convention."""
    return line.startswith(WORKED_EXAMPLE_HEADING) or PLANNER_SKIP_MARK in line


def _without_planner_skip_sections(text):
    """Drop from a bundled stack-skill file every planner-omitted section (see `_is_skip_heading`):
    the `# Worked draft example` (delivered separately as `{worked_example}`, so re-embedding it
    makes the largest block ride EVERY turn a second time) plus any section the skill marked
    `{planner-skip}` (coder/tester-tier content a planning session never reads). Generic and
    lossless for the planner: the omitted bytes reach the session that needs them through its own
    prompt, never the planning transcript. Untagged sections are always kept, so a skill that does
    not use the convention is bundled whole."""
    lines = str(text or "").split("\n")
    keep, skip = [], False
    for ln in lines:
        if ln.startswith("# "):
            skip = _is_skip_heading(ln)
        if not skip:
            keep.append(ln)
    return "\n".join(keep)


def write_planner_context(slug, context, strategy_slice_path, slice_path, symbols_path):
    """ONE read instead of four round-trips: the
    engine concatenates the session's whole input - strategy slice, digest slice, symbol
    table (when any), contract quickref - into one marked file at prompt-build time, so
    the first turn is a single read of bytes already chosen for it. Section banners are
    exact strings the law names; a missing component prints its absence rather than a
    path to hunt. Returns the context path."""
    from pathlib import Path as _P
    root = settings.ROOT
    quickref = settings.SKILLS_DIR / "architect-practices" / \
        "task-decomposition-dag" / "QUICKREF.md"
    stem = ddd.context_stem(context)
    path = ddd.tmp_base() / f"planner-context-{slug}-{stem}.md"
    # The two ALWAYS-read stack skills ride the same
    # file: the engine resolves their paths deterministically, so making the session
    # open them separately only multiplies windowed reads of bytes already chosen.
    stack_docs, counterpart, _tables = _resolved_stack_skills(slug)
    flows = _flows_text(slug, context)
    sections = [("STRATEGY SLICE", _P(strategy_slice_path)),
                ("DIGEST SLICE", _P(slice_path)),
                ("CROSS-BOUNDARY FLOWS", flows),
                ("SYMBOL TABLE", _P(symbols_path) if symbols_path else None),
                ("CONTRACT QUICKREF", quickref)]
    sections += [(f"{STACK_SKILL_SECTION_PREFIX} {_P(rel).parts[-2]}", root / rel)
                 for rel in [*stack_docs, *counterpart]]
    parts = [f"# Planner session context - {slug} / {context}\n"]
    for label, p in sections:
        parts.append(f"\n===== SECTION: {label} =====\n")
        if isinstance(p, str):
            parts.append(p)
            continue
        try:
            text = p.read_text(encoding="utf-8") if p else "(absent)"
        except OSError as exc:
            parts.append(f"(unreadable: {exc})")
            continue
        # The planner never writes code: a stack skill's coder/tester-tier sections would ride the
        # planning transcript for nothing. The worked example is delivered separately (the prompt's
        # {worked_example}), and any section a skill marks {planner-skip} is read only by a later
        # tier, so both are dropped from the bundle. Untagged sections are always kept, so a skill
        # with no {planner-skip} heading - and the engine with no stack vocabulary - loses nothing.
        if label.startswith(STACK_SKILL_SECTION_PREFIX):
            text = _without_planner_skip_sections(text)
        parts.append(text)
    try:
        path.write_text("".join(parts), encoding="utf-8")
    except OSError:
        return None
    return path


def _flows_text(slug, context):
    """The authoritative cross-boundary CONTRACT for this context, rendered from the
    context map's provider -> consumer relationships (`context_map_relations`): each line
    names the PRODUCTS one party publishes verbatim, exactly as the map states them.

    This is the single source that makes a parallel sibling's product name knowable. The
    map already declares who publishes what; showing only the narrative
    `cross_boundary_flows` would HIDE that contract, so each side would guess the name. Showing the
    authoritative names to BOTH sides is what lets the sibling anchor bind by construction.
    The narrative flows ride below as process/consistency context, never as the vocabulary."""
    name = str(context or "").strip()
    rels = ddd.context_map_relations(slug)
    provides, consumes = [], []
    for r in rels:
        up = str(r.get("upstream") or "").strip()
        down = str(r.get("downstream") or "").strip()
        info = " ".join(str(r.get("exchanged_information") or "").split())
        prods = ddd.relationship_products(r)   # authoritative identifiers (or prose-scraped)
        if not info and not prods:
            continue
        ids = f" [{', '.join(prods)}]" if prods else ""
        if up == name:
            provides.append(f"- you PUBLISH{ids} to {down}: {info}")
        elif down == name:
            if up == "external":
                consumes.append(f"- external supplies{ids} (the boundary/identity source, NOT "
                                f"a sibling unit to anchor): {info}")
            else:
                consumes.append(f"- {up} PUBLISHES{ids} (anchor one of these names verbatim): {info}")

    out = []
    if provides:
        out.append("YOU PUBLISH (schedule a unit that IS each product name below - a "
                   "consumer anchors it by exactly this spelling):\n" + "\n".join(provides))
    if consumes:
        out.append("PROVIDERS PUBLISH TO YOU (anchor {\"type\": <name>, \"context\": "
                   "<provider>} with this exact name; the engine binds the id):\n"
                   + "\n".join(consumes))
    narrative = ddd.context_map_flows(slug, context)
    if narrative:
        notes = "\n".join(
            "- process: {p} | consistency: {k}".format(
                p=str(f.get("business_process") or "").strip(),
                k=str(f.get("consistency_expectation") or "").strip())
            for f in narrative if isinstance(f, dict))
        out.append("BUSINESS PROCESS (context, not vocabulary):\n" + notes)
    if not out:
        return ("(none: the context map declares no provider->product relationship or flow "
                "naming this context - a sibling product you cannot name is REPORTED as a "
                "gap, never guessed)")
    return "\n\n".join(out)


def worked_draft_example(slug):
    """STACK-SOURCED exemplar: the planner's concrete
    example is the ACTIVE tech-stack skill's `# Worked draft example` section, lifted
    verbatim into the per-domain brief. Profiles and the contract skill teach the
    SHAPE and name no stack; the flavor lives where the stack vocabulary is allowed.
    A stack skill without the section prints its absence - the shape above still
    governs, and no other stack's bytes leak into the plan."""
    stack_docs, _c, _t = _resolved_stack_skills(slug)
    for rel in stack_docs:
        try:
            text = (settings.ROOT / rel).read_text(encoding="utf-8")
        except OSError:
            continue
        i = text.find(WORKED_EXAMPLE_HEADING)
        if i < 0:
            continue
        fence = re.search(r"```json\n(.*?)\n```", text[i:], re.S)
        if fence:
            body = fence.group(1)
            # The example's `project` is a placeholder sessions would copy faithfully:
            # the engine prints the domain's real slug into it like every other concrete.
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
    """Phase 2 brief for ONE bounded context (the split architect) or,
    for the reserved ROOT pass that owns the domain-wide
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
        # The sibling wave: ids cannot be known (claim mints
        # them), but (type, owning context) IS a fact this session holds - so the pin is
        # an ANCHOR and the engine binds it to the real id before the batch emit.
        undrafted_line = (
            "PARALLEL SIBLINGS (drafting NOW, their ids exist in no transcript): "
            + ", ".join(f'"{s}"' for s in siblings) + ". You NEVER type a sibling task id - "
            "claim renumbers ids and theirs are not minted yet. To consume a sibling unit, "
            "add the anchor entry {\"type\": <the product the sibling provides>, \"context\": "
            "\"<exact sibling context name>\"} to ast_hints.dependencies with NO task_id: "
            "the type is the PRODUCT NAME the CROSS-BOUNDARY FLOWS section states verbatim "
            "for that sibling (the context map's authoritative provider->product contract - "
            "the same names your own PROVIDES line shows, so both sides spell one product "
            "one way). The engine binds the concrete id and the mirrored test-side edge at "
            "the batch. A provider publishes what its line names; a consumer pins exactly "
            "that name - neither invents the other's spelling. "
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
        .replace("{sub}", settings.PROJECTS_SUBDIR)
        .replace("{stack_skills}", build_stack_skills_line(slug))
        .replace("{context}", str(context))
        .replace("{ownership_line}", ownership_line)
        .replace("{draft}", str(draft))
        .replace("{slice}", str(slice_path))
        .replace("{strategy_path}",
                  str(settings.COMPLETE_DIR / f"execution-strategy-{slug}.json"))
        .replace("{strategy_slice}", str(strategy_slice_path))
        .replace("{symbols_line}", drafted_line)
        .replace("{undrafted_line}", undrafted_line)
        .replace("{next_free}", ", ".join(f"{stage}: {tid}" for stage, tid in next_free.items()))
        .replace("{worked_example}", worked_draft_example(slug))
        .replace("{db_ids}", task_queue.stage_task_summary(0))
        .replace("{runner}", runner)
        + _discipline(settings.ARCHITECT_PLANNER_AGENT)
    )


CITED_ROW_FIELDS = (
    # the specs' own contract vocabulary (schemas in artifact_schemas / the ddd trio) -
    # field NAMES, never a domain value, so this resolves for any stack or seed
    "id", "spec_ref", "capability", "unit_kind", "owner_context", "covers", "test_duty",
    "obligation", "rule", "measurement", "limit", "target", "surface", "operation",
    "principal_ids", "roles", "ownership_rule", "enforcement_layer", "failure_mode")

_CITED_ID_RE = re.compile(r"\b(?:AZ|SI|SD|P|R|AS|DC|PB|PI|WB|PA|AC|AM|AA|AR)-\d{2}\b")


def cited_rows(slug, problems, max_rows=40, budget=6000, per_artifact_rows=14):
    """Every spec row a refusal cites, resolved VERBATIM from the domain's own artifacts.

    THE ROOT CAUSE THIS REMOVES: the repair round is instructed to discharge a duty by
    spelling its `spec_ref` + `capability` beside the mechanism copied from `table_row`, and
    to carry the row's `test_duty` into the pair test - and then it is handed the refusal
    text, a file list and a digest PATH. Re-finding a dozen rows in a large digest plus three
    specs costs the round most of its call budget, and a bucket that runs out changes no
    byte: the engine correctly starves it and reports 'exhausted without progress'.

    The rows are the engine's own data, already joined and validated - so the engine passes
    them. Nothing here names a rule letter's meaning, a stack, or a domain: any id token that
    appears in the refusal is looked up in whichever registered artifact holds it.

    The budget is SPLIT across the artifacts that were cited, and the header is emitted even
    when rows are dropped: a round handed 22 security rows and no performance rows would fix
    the half it can see and exhaust again on the half it cannot (both found by K6's bound)."""
    tokens = sorted(set(_CITED_ID_RE.findall(problems or "")))
    if not tokens:
        return ""
    found, artifacts = [], []
    for name in ("security", "performance", "ai"):
        getter = getattr(ddd, f"{name}_spec_path", None)
        if getter is None:
            continue
        path = getter(slug)
        if not path.is_file():
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict):
            continue
        rows = []
        for section, entries in doc.items():
            if not isinstance(entries, list):
                continue
            for row in entries:
                if not isinstance(row, dict):
                    continue
                rid = str(row.get("id") or row.get("spec_ref") or "")
                if rid in tokens:
                    keep = {k: row[k] for k in CITED_ROW_FIELDS if k in row}
                    rows.append(f"{rid} [{name}:{section}] "
                                f"{json.dumps(keep, ensure_ascii=False)}")
        if rows:
            artifacts.append(name)
            found.append((name, rows))
    if not found:
        return ""
    share = max(1200, budget // len(artifacts))
    lines, dropped = [], 0
    for name, rows in found:
        used, taken = 0, 0
        for line in rows:
            if taken >= per_artifact_rows or used + len(line) > share:
                dropped += len(rows) - taken
                break
            lines.append(line)
            used += len(line) + 1
            taken += 1
    out = ("\nCITED ROWS (verbatim from the domain's own specs - claim THESE, do not "
           "re-read the artifacts to find them):\n" + "\n".join(lines))
    if dropped:
        out += (f"\n(+{dropped} further cited rows not printed - read those from the digest "
                "and the named specs)")
    return out + "\n"


def build_planner_repair_prompt(runner, slug, problems, drafts, digest_path):
    """The bounded remedy after an engine-run refusal: the error text, the named files and
    the CITED ROWS themselves, nothing else - the repair window starts EMPTY of the planning
    turns that produced the defect (each of which would re-send the transcript it failed on).

    `cited_rows` is why this round can finish at all: the laws command the session to carry a
    duty's `spec_ref` + `capability` and the row's `test_duty` VERBATIM, and a round that must
    hunt those rows through a large digest burns its bounded calls and changes no byte."""
    return (
        ARCHITECT_PLANNER_REPAIR_PROMPT.replace("{slug}", slug)
        .replace("{problems}", problems.strip()[:8000])
        .replace("{drafts}", " ".join(str(d) for d in drafts))
        .replace("{digest}", str(digest_path))
        .replace("{cited_rows}", cited_rows(slug, problems))
        .replace("{runner}", runner)
        + _discipline(settings.ARCHITECT_PLANNER_AGENT)
    )







def spec_state_lines(slug, name):
    """The state of one spec artifact, printed into the brief of the role that owns it.

    Facts, not law: the profiles already require a lawful, question-free spec. What no
    profile can know is whether the file exists yet, whether it validates, and WHICH
    questions remain - and a session that has to answer one open question while its brief
    implies a blank page spends its whole call budget re-reading the domain.

    `name` is the registry key (security | performance | ai) and resolves the ddd trio by
    the established naming law, so a new spec role needs no change here."""
    path = getattr(ddd, f"{name}_spec_path")(slug)
    reason = getattr(ddd, f"validate_{name}_spec")(slug)
    questions = getattr(ddd, f"{name}_open_questions")(slug) or []
    if not path.is_file():
        state = "ABSENT - this session writes it"
    elif reason:
        state = f"present but REFUSED by the gate: {str(reason)[:280]}"
    elif questions:
        state = ("present and VALID - the ONLY remaining work is the open question(s) below; "
                 "answer them, do not rewrite the artifact")
    else:
        state = "present, lawful, no open questions - nothing remains"
    lines = [f"SPEC ON DISK: {path.name} - {state}",
             f"OPEN QUESTIONS REMAINING: {len(questions)}"]
    for q in questions[:5]:
        text = str(q)[:240].replace("{", "<").replace("}", ">")
        lines.append(f"  - {text}")
    return "".join(ln + "\n" for ln in lines)


def _coder_contract(task_ids):
    """The only accepted coder output, spelled out with absolute paths.

    A batch session that improvises its own draft folder produces nothing the
    engine can read (the weaver looks only at blackboard/coder-changes), so the
    whole session is paid for and thrown away. The command below is what lands.
    """
    ids = ", ".join(task_ids)
    return (
        "\nOUTPUT CONTRACT: for each task id below, run exactly once, from the repository root:\n"
        f"  python3 {settings.CODER_WRITER} --root {settings.ROOT} --task-id <id> "
        "--input <draft.json>\n"
        "The accepted result is blackboard/coder-changes/<id>.json; a draft written anywhere "
        f"else (including any agent scratch or session folder) is invisible to the engine. "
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
        "component its own element (`\"String orderId\"`, `\"Instant createdAt\"`) and every body "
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
    the agent hunt for `blackboard/queue/<id>-<project>.json` by trial wastes tool calls
    and produces bogus 'records not found' blocks. An unsatisfied pin is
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
    needs, so searching the tooling costs zero calls instead of blowing the budget)."""
    run_tool = settings.RUN_TEST_TOOL
    writer = settings.RED_PHASE_WRITER
    keys = sorted(p.name for p in settings.SKILLS_DIR.joinpath("tester-framework").iterdir()
                  if p.is_dir() and (p / "SKILL.md").is_file())
    return (
        "\nORACLE: this task's `intent` + `ast_hints` tables as QUEUED (methods, meters, routes, "
        "config) are the ONLY source of asserted names - the delivered implementation beside them "
        "in the tree is NOT the oracle. A reopened or regenerated test that copies what shipped "
        "launders the implementation's drift into frozen contract. A name your "
        "test must assert that the tables do not carry is a PLAN HOLE: report it, never harvest "
        "it from sources.\n"
        "\nTOOL PATHS (use these EXACT paths; do not search for scripts or list skill folders):\n"
        f"  run-test-tool: python3 {run_tool} --cwd <project root> --cmd \"<argv test command>\"\n"
        f"  red writer:    python3 {writer} --root {settings.ROOT} --task-id <id> "
        "--cmd \"<same argv>\"  (pipe the run-test-tool JSON into its stdin)\n"
        f"  tester skill:  {settings.SKILLS_DIR}/tester-framework/<key>/SKILL.md - available keys: "
        f"{', '.join(keys) if keys else 'NONE'}; pick the one matching this unit's language and "
        "test framework; no key fits => report and stop.\n")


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
        imps = stacks.test_imports(test_path.read_text(encoding="utf-8", errors="ignore"))
        if imps:
            parts.append("test_imports=" + ",".join(imps[:10]))
    except OSError:
        pass
    import test_gate
    count = len([f for f in test_gate.source_files(root)
                 if not {"test", "tests"} & set(f.relative_to(root).parts)])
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


ARCHITECT_PLANNER_PROMPT = """Phase 2 of 2 (the split planner): the tasks of ONE bounded context, in this session.
Your profile IS the role contract. The SECTION CONTRACT QUICKREF inside your context file
IS the contract map: draft shapes, the stage graph and edges, the (p) slice, the reference
keys, the claim form, persistence/config and security law, intent economy. This message
restates NEITHER. It carries the run's facts, and the handful of prohibitions that a
static file cannot know about a board it has not seen.

DOMAIN: {slug}
CONTEXT: {context}
{ownership_line}
PROJECT ROOT (task `path` values resolve inside {sub}/{slug}/): {project_root}
PATHS: every path printed below is a REPOSITORY path; only a task `path` INSIDE your JSON
is domain-root-relative.
CONTEXT FILE - ONE read, IN FULL: {context_path}
STRATEGY: {strategy_path}
STACK SKILLS (engine-resolved for this plan; read each ONCE, never glob a skills folder):
{stack_skills}
DRAFT FILE (the FULL JSON array, written with your edit tool): {draft}
LINT (the exact and only command): python3 {runner} --lint {draft}
NEXT FREE IDS: {next_free}
STAGE-0 TASKS ON THE BOARD (pin these ids; units that use the store list them): {db_ids}
SYMBOL TABLE: {symbols_line}
{undrafted_line}

HARD PROHIBITIONS (the run cannot derive these from a file it has not read):
- Every record's `project` is the slug {slug}. The human context names in your slices are
  NOT project values.
- No generator script: no python, shell or heredoc that produces or patches drafts. Never
  another context's file.
- Never `--emit`, never a queue write: the engine claims, hydrates, wires, emits and
  repairs. What you type is the draft file - and the ONE strategy amendment for a promised
  mechanism the plan will not install (reword a SENTENCE in an existing field; adding,
  renaming or deleting a key is schema-fatal and re-plans the domain).
- The strategy file stays CLOSED beyond its slice: a fact the slice lacks is a REPORTED gap
  for phase 1, never a silent re-read, and never an invented mechanism.
- Pins go only to queued/complete ids, ids inside this file, or the symbol table.

{worked_example}
"""

ARCHITECT_PLANNER_REPAIR_PROMPT = """Repair pass for domain `{slug}`: the engine validated the planning drafts and REFUSED
the batch. No planning session ran in this window, so the ERR lines below and the named
files are your whole input. Your profile governs the edit-lint cycle; the QUICKREF shapes
and claim forms govern what a fix must satisfy. Stated here is only the repair-specific
law - each rule below was learned from a repair session that exploited its absence.

ERRORS (each `ERR [pointer]` names the exact task object and field):
{problems}

DRAFT FILES: {drafts}
FULL DUTY DIGEST (duties, rule rows, matched mechanism rows): {digest}
LINT each edited file ONCE - never a file you did not change: python3 {runner} --lint <file>
Then stop: the ENGINE re-runs the batch emit, you never run it.
{cited_rows}
REPAIR LAWS:
- IDS ARE BORROWED, NEVER INVENTED: every id you put in a dependsOn or a pin exists in a
  named draft file, the digest, or the board. If the collaborator you wish existed has no
  id, the claim belongs to the unit that OWES it - or the refusal is a reported flow defect.
  A fabricated T2-0NN turns a repairable pointer into a claim-grade refusal and burns the
  round.
- A CYCLE refusal and a WIRING/GUARD refusal naming the SAME pair are ONE decision, never
  two edits: if removing the edge that cycles also leaves a guard with no path, moving the
  pin back re-cycles the pair - the lawful repair moves the ENFORCEMENT instead: transfer
  the duty token, the predicate and the tabled members that spell it onto the unit that
  performs the lookup, or onto a shared unit both sides already name, so the guard sits ON
  the path the drain can schedule. An edge both laws demand in opposite directions is a
  placement error at the enforcement, not a formatting error at the pin.
- A CONFIG refusal is one of TWO shapes, and coverage copying is NOT your job: NO-UNIT (the
  board has no configuration-artifact unit) is repaired in the ROOT draft - schedule the ONE
  config unit there; VALUE-CONFLICT (one path, two seeded values) is repaired at the OWNING
  binder's table - one path, one default. The engine wires every tabled path into the config
  unit's coverage mechanically; editing a second config unit or a hand-copied seed is always
  wrong.
- NEVER REWORD to escape a classification, and never relabel a unit's `layer` to satisfy a
  checker: the refusal names a missing WIRING or ASSERTION - add the pin or the cross-owner
  case. A claim that disappears because its token was paraphrased is a dropped requirement
  wearing a green board.
- A literal-join refusal names an OWNER: fix the owner's entry, or make the consumer cite
  the SAME plan fact VERBATIM. Never import another context's route into your own guard, and
  never delete the citation - if one context's chain owns the route, the other PINS it.
- Fix ONLY what the pointers cover, in ONE grep-and-batch pass: unmentioned fields stay
  byte-identical, and N repetitions of one shape are ONE edit rule applied N times.
- A refusal that contradicts a spec (a duty the mechanism rows cannot realize) is a reported
  flow defect you NAME, never a spec rewrite: the operator re-runs the phase that wrote it.
- The strategy file is NOT yours even to amend unless the refusal's own remedy names it -
  and then the edit is a SENTENCE inside an existing field, never a new key (an invented
  field is schema-fatal and re-plans the whole domain).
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
constructor, method or accessor ON THE TYPE YOUR TASK EXPORTS (task `export`) - e.g. a missing
constructor overload or an unresolved method on your type - your payload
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
