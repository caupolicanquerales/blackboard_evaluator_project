"""Stage 4: application assembly (stack-agnostic engine, stack rules in skills).

Every scoped gate in the pipeline proves ONE unit; none of them boots the
application. Unit tests build collaborators directly with `new`/mocks, so a
production class the framework container cannot supply (an unregistered service, a
port without an adapter, a driver without configuration) passes every unit gate and
still cannot start. The scaffold's own smoke test is the only contract that boots the
whole application, and it exists in every stack this factory scaffolds.

The engine only DETECTS that smoke test per stack and re-runs it as a deterministic gate
after every assembly session. Stacks are DATA: the `STACKS` registry carries each stack's
skill path, composition-root probe (glob + marker + launch requirement) and schema-runner
markers; the probes below only pick smoke test + command. Adding a language/framework
means adding ONE registry row + one probe + one skill - no structural rule in this module
branches on a stack name. All framework vocabulary - failure reading, the ordered fix
menu, the editable roots - lives in one skill per stack:
`.opencode/skills/assembly-framework/<language>-<framework>/`.
`assembly.ensure_tasks()` queues ONE stage-4 task per domain (structurally drained
last: the engine walks stages in ascending order). No blackboard artifact:
completion is the green boot itself, evaluated by the engine, never reported
by the agent.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import settings
import stack_profile
import stacks
import task_queue
import tasks
import test_gate
import workspace

SKILL_FAMILY = "assembly-framework"

# Assembly contract rows: DATA in each tech-stack skill's `stack-profile.json` under `assembly`
# (one row per framework; groups entry/schema/locations/request/slice/base_config/config_doc/
# package, an inapplicable group is an explicit `null`). `stack_profile.assembly_rows()` flattens
# them; entry uniqueness and schema-wiring rules are evaluated generically from these rows, and
# no structural decision reads a stack name through if/elif anywhere in the module.
STACKS = stack_profile.assembly_rows()

# Build markers whose ecosystem the pipeline knows (the ONE toolchain registry,
# stacks.ROWS, owns this list): when one exists but no assembly probe matched, that is
# a scaffold defect, NOT an unknown stack - the log must say which.
_ECOSYSTEM_MARKERS = stacks.BUILD_MARKERS


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _matched(service_root: Path, patterns, excludes=()):
    found = set()
    for pattern in patterns:
        for f in service_root.glob(pattern):
            if f.is_file() and not any(x in f.name for x in excludes):
                found.add(f)
    return sorted(found)


def _entry_problems(service_root: Path, stack: str) -> list:
    """One composition root only, and it must be launchable: rules from STACKS data."""
    row = STACKS.get(stack) or {}
    marker = row.get("entry_marker")
    if not marker or not row.get("entry_globs"):
        return []
    candidates = [f for f in _matched(service_root, row["entry_globs"],
                                      row.get("entry_excludes", ()))
                  if marker in _read(f)]
    problems = []
    if len(candidates) > 1:
        problems.append(f"multiple {row['entry_label']} found: "
                        + ", ".join(str(f.relative_to(service_root)) for f in candidates)
                        + " - keep exactly one composition root (collapse the duplicate)")
    if candidates and row.get("entry_launch") and \
            not any(row["entry_launch"] in _read(f) for f in candidates):
        problems.append(f"{row['entry_label']} exist but none can start the application "
                        f"(no {row['entry_launch']!r} in any of them)")
    return problems


def _coverage_problems(service_root: Path, stack: str) -> list:
    """Hollow-boot guard: the booted context only contains what the entry can SEE. An
    entry outside the planned code root boots green over none of the application.
    Rules read the STACKS row only; stacks without package grammar skip it.

    Two halves, one exemption each:
      (1) MAIN sources under packages the entry cannot see - waivable by declaring scan
          coverage (the directive genuinely fixes component scanning);
      (2) context-DISCOVERING tests (test slices) whose package does not contain the
          entry - NOT waivable by any marker, because the upward package search never
          reads scan directives. The only fix is moving the composition root to the
          shared root package of code and tests."""
    row = STACKS.get(stack) or {}
    pkg_re, markers = row.get("package_regex"), row.get("coverage_markers", ())
    if not pkg_re or not row.get("entry_globs") or not row.get("entry_marker"):
        return []
    candidates = [f for f in _matched(service_root, row["entry_globs"],
                                      row.get("entry_excludes", ()))
                  if row["entry_marker"] in _read(f)]
    if not candidates:
        return []
    entry_texts = [(f, _read(f)) for f in candidates]
    roots = set()
    for _, text in entry_texts:
        for match in re.finditer(pkg_re, text, re.M):
            roots.add(match.group(1))
    if not roots:
        return []
    declared = any(marker in text for _, text in entry_texts for marker in markers)
    problems = []
    if not declared:                      # (1) component scan: the marker waives it
        seen = {f for f, _ in entry_texts}
        invisible = set()
        for f in _matched(service_root, row["entry_globs"], row.get("entry_excludes", ())):
            if f in seen:
                continue
            match = re.search(pkg_re, _read(f), re.M)
            if not match:
                continue
            pkg = match.group(1)
            if not any(pkg == root or pkg.startswith(root + ".") for root in roots):
                invisible.add(pkg)
        if invisible:
            problems.append(
                f"composition root {sorted(roots)} cannot see main sources under other "
                f"package roots [{', '.join(sorted(invisible)[:3])}]: the boot smoke test "
                "loads a context with NONE of the application and stays green over a dead "
                f"service - move the entry above the code root or declare "
                f"scan coverage ({', '.join(markers)})")
    discovering = set()                   # (2) slice discovery: NO marker waives it
    for f in _matched(service_root, row.get("test_globs", ())):
        text = _read(f)
        if not any(marker in text for marker in row.get("slice_markers", ())):
            continue
        if row.get("slice_exempt_regex") and re.search(row["slice_exempt_regex"], text):
            continue                      # explicit configuration classes: no search
        match = re.search(pkg_re, text, re.M)
        if not match:
            continue
        pkg = match.group(1)
        if not any(pkg == root or pkg.startswith(root + ".") for root in roots):
            discovering.add(pkg)
    if discovering:
        problems.append(
            f"context-discovering test(s) under [{', '.join(sorted(discovering)[:3])}] search "
            f"UPWARDS for the configuration and cannot reach the entry {sorted(roots)} - "
            "scan directives do NOT fix this search: move the composition root to the shared "
            "root package of the code and the tests")
    return problems


def _schema_problems(service_root: Path, stack: str) -> list:
    """db/migrations SQL must be APPLIED by something, or the schema is fiction.

    The runner evidence is searched per the stack row's markers; additionally an
    in-tree migrations package satisfies the rule. The assembly unit - the only stage
    allowed to touch wiring - is what this failure redirects.
    """
    migrations = service_root / "db" / "migrations"
    if not migrations.is_dir() or not any(migrations.glob("*.sql")):
        return []
    row = STACKS.get(stack) or {}
    blob = " ".join(_read(f) for f in _matched(service_root, row.get("schema_globs", ())))
    blob = blob.lower()
    if any(marker in blob for marker in row.get("schema_markers", ())):
        return _migration_alignment_problems(service_root, stack)
    if any((service_root / d).is_dir() for d in stacks.MIGRATION_DIRS):
        return _migration_alignment_problems(service_root, stack)
    hint = row.get("schema_hint", "declare the stack's `assembly.schema` group in its stack-profile.json")
    return [f"db/migrations/*.sql exist but nothing applies them - {hint}: "
            "the app boots and dies on its first real query"]


def _configured_location_tokens(service_root: Path, stack: str) -> list:
    """Locations the RUNTIME is told to read, from the framework's own property
    namespace (the row's `locations_keys`). Keys outside
    the runtime namespace are inert and only match inside files the probe reads."""
    row = STACKS.get(stack) or {}
    keys = row.get("locations_keys") or ()
    tokens = []
    if not keys:
        return tokens
    for f in _matched(service_root, row.get("locations_props_globs", ())):
        text = _read(f)
        for key in keys:
            for match in re.finditer(re.escape(key) + r"\s*[=:]\s*[\"']?([^\"'\n;,]+)", text):
                tokens.extend(tok.strip() for tok in match.group(1).split(",") if tok.strip())
    return tokens


def _resolve_location(service_root: Path, token: str, stack: str) -> list:
    """Concrete folders one location token addresses: a resource-prefixed token resolves
    under the stack's resource roots; path-prefixed and plain ones under the service root."""
    row = STACKS.get(stack) or {}
    roots = row.get("classpath_roots") or (".",)
    raw = token.strip()
    for prefix in row.get("resource_location_prefixes") or ():
        if raw.startswith(prefix):
            return [service_root / r / raw[len(prefix):] for r in roots]
    for prefix in row.get("path_location_prefixes") or ():
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
            break
    return [service_root / raw]


def _migration_alignment_problems(service_root: Path, stack: str) -> list:
    """Alignment-deep schema check, not just marker presence.

    When db/migrations/*.sql exist and a runner is wired, every migration filename
    must be discoverable under the locations the runtime actually reads. Boot-green
    over an empty locations folder is a schema-less runtime, not a green gate.
    """
    wanted = {f.name for f in (service_root / "db" / "migrations").glob("*.sql")}
    tokens = _configured_location_tokens(service_root, stack)
    if tokens:
        dirs = [d for token in tokens for d in _resolve_location(service_root, token, stack)]
        seen = {str(d) for d in dirs}
        if not any(d.is_dir() for d in dirs):
            return [f"configured schema locations {sorted(seen)} resolve to no existing folder "
                    f"- the {len(wanted)} db/migrations scripts would never run"]
        visible = set()
        for d in dirs:
            if d.is_dir():
                visible |= {f.name for f in d.rglob("*") if f.is_file()}
        missing = sorted(wanted - visible)
        if missing:
            return [f"db/migrations/*.sql exist but the configured locations "
                    f"({', '.join(sorted(seen))}) carry none of them ({missing[:3]}...) - "
                    "copy the scripts under the locations folder or point the runner at "
                    "db/migrations; boot-green over an empty locations folder is a "
                    "schema-less runtime"]
        return []
    # No location key configured anywhere: the migrations must at least live under a
    # conventional runner folder the marker implies (in-tree package = its own location).
    script_suffixes = {".sql", *test_gate.SOURCE_SUFFIXES}
    candidates = [f for f in _matched(service_root, stacks.MIGRATION_GLOBS)
                  if f.suffix in script_suffixes and f.name != "__init__.py"]
    if wanted and candidates:
        return []
    return [f"db/migrations has {len(wanted)} scripts and the wired runner names no locations "
            "folder that contains them - configure the locations in the runtime property "
            "namespace (the key the runtime actually reads) pointing at a folder holding these "
            "files (a location key in an unread profile file is inert)"]


# One boot-smoke probe per ecosystem adapter that offers one.
DETECTORS = stacks.smoke_probes()


def _request_path_problems(service_root: Path, stack: str) -> list:
    """The delivered suite must send at least one REAL request through the entry
    surface: boot-only smoke tests and mocked-client adapter tests stay green while
    every production write fails, because nothing crosses entry -> store -> row.
    Vocabulary is row data."""
    row = STACKS.get(stack) or {}
    markers = tuple(row.get("request_markers") or ())
    globs = tuple(row.get("request_globs") or ())
    if not markers or not globs:
        return []
    for pattern in globs:
        for f in service_root.glob(pattern):
            if f.is_file() and any(marker in _read(f) for marker in markers):
                return []
    return ["no delivered test sends a request through the entry surface "
            f"(none of {', '.join(markers[:4])} appears in the test tree): a booted "
            "context and mocked-store unit tests never prove the wired components AGREE "
            "against the real schema - schedule the request-path slice (drive the entry, "
            "assert durable rows for valid AND invalid payloads)"]


def _test_witnesses(service_root: Path) -> str:
    """Concatenated delivered-test text: the witness surface for 'a pinned value is a
    decision, not fiction' exemptions: a frozen test asserting a base-document value
    forbids the assembler from removing it.
    Bounded read: test trees are small; a huge one simply witnesses nothing."""
    chunks = []
    total = 0
    import red_guard
    for f in service_root.rglob("*"):
        try:
            if not f.is_file() or not red_guard.is_test_path(f.relative_to(service_root).as_posix()):
                continue
            if f.suffix.lower() not in test_gate.SOURCE_SUFFIXES:
                continue
            size = f.stat().st_size
            if size > 256_000 or total + size > 4_000_000:
                continue
            total += size
            chunks.append(_read(f))
        except OSError:
            continue
    return "\n".join(chunks)


def _base_config_problems(service_root: Path, stack: str) -> list:
    """Embedded-substitute discipline in the BASE configuration document: a substitute
    datasource spelled as a LITERAL base value is production wiring
    fiction - the substitute belongs in the test-profile document behind the activation
    route, the base carries ${...} placeholders.
    SCOPE NOTE: migration LOCATION portability is enforced at EMIT time (plan rule r),
    never here - a delivered unit's FROZEN test pins the planned string, and a second
    gate demanding a different value asks the assembler to break a contract it may not
    touch. Likewise, when a delivered test asserts the exact base value verbatim, the
    embedded default was DECIDED by the plan and this probe is silent for that line.
    Row-data vocabulary; profile segments (after `---`) are exempt - the substitute
    belongs exactly there."""
    row = STACKS.get(stack) or {}
    globs = tuple(row.get("base_config_globs") or ())
    schemes = tuple(s.lower() for s in (row.get("substitute_value_markers") or ()))
    connection = str(row.get("connection_line_pattern") or "")
    segment_marker = str(row.get("profile_segment_marker") or "")
    fallback = str(row.get("placeholder_fallback_pattern") or "")
    problems = []
    if globs and schemes and connection:
        witnesses = ""
        for pattern in globs:
            for f in service_root.glob(pattern):
                if not f.is_file():
                    continue
                text = _read(f)
                base_segment = text.split(segment_marker)[0] if segment_marker else text
                for line in base_segment.splitlines():
                    low = line.lower()
                    if not any(s in low for s in schemes):
                        continue
                    if not re.search(connection, low):
                        continue
                    quoted = re.search(r"['\"]([^'\"]+)['\"]", line)
                    if quoted:
                        value = quoted.group(1)
                    else:
                        parts = line.split(":", 1)
                        value = parts[1].strip() if len(parts) > 1 else ""
                    inner = re.sub(fallback, "", value).rstrip("}") if fallback else value
                    if len(value) >= 8 or len(inner) >= 8:
                        if not witnesses:
                            witnesses = _test_witnesses(service_root)
                        if (len(value) >= 8 and value in witnesses) or \
                                (len(inner) >= 8 and inner in witnesses):
                            continue  # the frozen suite pins this exact base value:
                                      # a decided posture, never relitigated here
                    problems.append(
                        f"{f.name}: base document carries the embedded substitute "
                        f"({line.strip()[:90]}) - production fiction whether spelled as a "
                        "literal default or inside a placeholder fallback: the base "
                        "value must be a bare placeholder (or the production "
                        "store the description names), and the substitute reaches the "
                        "boot ONLY through the test-profile document + activation route "
                        "UNLESS a delivered test pins this exact value (then the posture "
                        "is planned and disclosed: leave it)")
    return problems


def _config_format_problems(service_root: Path, stack: str) -> list:
    """Plan rule (v), delivered-time machine half: a structured configuration document
    (YAML-family) spelled as a flat list of dotted property keys is the PROPERTIES form
    smuggled into YAML - the runtime binder accepts it but the file no longer carries
    the format its KIND defines. FORMAT CARRIES NO VALUES: re-serialization is
    therefore the exception to the (r) "never relitigate at a delivered gate"
    doctrine - same keys, same values, no test edits (config oracles go through the
    runtime loader, which flattens both forms). Text-shape detection only,
    opt-in per stack row (`config_doc_globs`); never a value rule."""
    row = STACKS.get(stack) or {}
    globs = tuple(row.get("config_doc_globs") or ())
    problems = []
    # a root-level (unindented) assignment whose KEY contains dots: in a native
    # nested document root keys are NAMESPACES; a dotted root
    # key = a flattened property path (index segments like `boundaries[0]` included).
    # Comments, sequence items, '---' and indented (nested) lines are skipped; URLs in
    # values never reach the key position ([^\s:=]+ stops at the first separator).
    root_key = re.compile(r"^([^\s:=]+)[ ]*[:=]")
    for pattern in globs:
        for f in service_root.glob(pattern):
            if not f.is_file():
                continue
            offenders = []
            for ln in _read(f).splitlines():
                if ln.startswith(("#", " ", "\t", "---", "-")):
                    continue
                key = root_key.match(ln)
                if key and "." in key.group(1):
                    offenders.append(ln)
            if offenders:
                problems.append(
                    f"{f.name}: structured configuration document spells {len(offenders)} "
                    f"FLAT dotted property keys at root level "
                    f"(e.g. '{offenders[0].strip()[:90]}') - the properties form "
                    "smuggled into a YAML document. Re-SERIALIZE (never re-VALUE): "
                    "nested mappings and sequences, same keys, same values, leaf "
                    "segments that contain dots stay one key at their nesting level; "
                    "the runtime loader flattens both spellings to identical property "
                    "paths, so bind and every test stay green - do NOT edit any test "
                    "or any value")
    return problems


def detect(service_root: Path):
    """Assembly contract for one domain service, or None when no registered probe matches.

    Structural problems (composition-root uniqueness, schema wiring, request-path
    evidence, base-document discipline) are evaluated for EVERY stack from the
    STACKS row; a probe returning an unregistered stack is reported instead of
    crashing the drain.
    """
    for probe in DETECTORS:
        found = probe(service_root)
        if not found:
            continue
        row = STACKS.get(found["stack"])
        found.setdefault("problems", [])
        if row is None:
            found["skill"] = None
            found["problems"].append(
                f"stack {found['stack']!r} has no `assembly` row in any tech-stack "
                "stack-profile.json: cannot evaluate entry/schema rules or load a skill - add "
                "the row to that stack's profile or extend the probe")
            return found
        found["skill"] = row["skill"]
        # an inapplicable group is REPORTED, never a silent empty list
        found["not_applicable"] = list(row.get("not_applicable", ()))
        found["problems"] = found["problems"] + _entry_problems(service_root, found["stack"]) \
            + _coverage_problems(service_root, found["stack"]) \
            + _schema_problems(service_root, found["stack"]) \
            + _request_path_problems(service_root, found["stack"]) \
            + _base_config_problems(service_root, found["stack"]) \
            + _config_format_problems(service_root, found["stack"])
        return found
    return None


def ensure_tasks(report=print):
    """Queue one stage-4 assembly task per domain that has a smoke test. Idempotent."""
    root = workspace.get_project_root()
    services = sorted((root / settings.PROJECTS_SUBDIR).glob("*")) \
        if (root / settings.PROJECTS_SUBDIR).is_dir() else []
    for service in services:
        slug = service.name
        # error/ counts: a QUARANTINED stage-4 task still owns the domain's assembly. Reading
        # only queue+complete would re-emit a fresh T4 on the next tick (reusing the
        # quarantined id), re-running the boot gate forever and keeping the queue non-empty
        # so the terminal suite gate never fires. Recovery is `board.py retry`, never a respawn.
        index = task_queue.load_index(include_error=True)
        if any(t.get("project") == slug and t.get("stage") == settings.ASSEMBLY_STAGE
               for t in index.values()):
            continue  # already queued, completed or quarantined: ids are never re-emitted
        upstream = sorted(t["id"] for t in index.values() if t.get("project") == slug
                          and int(t.get("stage") or 0) in range(1, settings.ASSEMBLY_STAGE))
        if not upstream:
            continue  # nothing planned on THIS board for the domain: a tree on disk is not a plan
        contract = detect(service)
        if contract is None:
            known = next((m for m in _ECOSYSTEM_MARKERS if (service / m).exists()), None)
            report(f"[asm  ] {slug}: " + (
                f"known ecosystem ({known}) but no smoke-test contract - the scaffold task did "
                f"not produce the boot test; assembly not scheduled" if known else
                "stack not registered in assembly detectors; assembly not scheduled"))
            continue
        task = {
            "id": task_queue.next_task_id(settings.ASSEMBLY_STAGE),
            "targetAgent": settings.STAGE_AGENTS[settings.ASSEMBLY_STAGE],
            "stage": settings.ASSEMBLY_STAGE,
            # Watcher mode has no drain ordering: stage-readiness gates only on
            # dependsOn, so stage 4 names every upstream unit of its domain.
            "dependsOn": upstream,
            "path": str(contract["entry"].relative_to(service)).replace("\\", "/"),
            "kind": settings.STAGE_KINDS[settings.ASSEMBLY_STAGE][0],
            "layer": "root",
            "feature": None,
            "export": contract["entry"].stem,
            "intent": (f"Bounded context {slug}: boot the generated application. The scaffold "
                       f"smoke test {contract['class']} proves the full application wiring "
                       f"resolves: every collaborator the framework must construct at startup "
                       f"(services, adapters for ports, drivers, configuration) exists. Detect "
                       f"the stack and load your assembly skill ({contract['skill']}); its fix "
                       f"menu and editable roots govern everything you change. Assembly gate "
                       f"command (argv-only, run it through run-test-tool, never invent "
                       f"another): {contract['command']}. Edit production sources only; never "
                       f"touch tests, build manifests, migrations, or another domain."),
            "project": slug,
        }
        tmp = Path(tempfile.mkdtemp(prefix="assembly-"))
        p = tmp / tasks.task_file_name(task)
        p.write_text(json.dumps(task, indent=2) + "\n", encoding="utf-8")
        reason = task_queue.emit_tasks([str(p)])
        report(f"[asm  ] {slug}: {'queued ' + task['id'] if not reason else reason}")


def gate(task):
    """(ok, reason): the deterministic stage-4 verification - boot the application, no LLM."""
    service = workspace.project_root_for(task["project"])
    contract = detect(service)
    if contract is None:
        return False, "assembly smoke test vanished from the tree"
    problems = contract.get("problems") or []
    if problems:
        return False, "assembly gate (structural): " + "; ".join(problems)
    if contract.get("not_applicable"):
        print(f"[asm  ] {task['id']} {contract['stack']}: not-applicable rule groups "
              f"{', '.join(contract['not_applicable'])} (the profile declares them null)")
    test_gate.ensure_wrapper_executables(service)
    tool_command = [
        sys.executable, str(settings.RUN_TEST_TOOL),
        "--cwd", str(service),
        "--cmd", contract["command"],
        "--timeout", str(settings.TEST_GATE_TIMEOUT),
    ]
    print(f"[asm  ] {task['id']} booting the application ({contract['stack']}): "
          f"{contract['command']}")
    try:
        completed = subprocess.run(
            tool_command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=settings.TEST_GATE_TIMEOUT + 30,
            cwd=str(settings.ROOT),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"assembly gate could not run: {exc}"
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return False, f"assembly gate produced unparseable output: {completed.stdout.strip()[:400]}"
    if not isinstance(result, dict):
        return False, f"assembly gate produced unexpected output: {str(result)[:400]}"
    if result.get("status") == "passed":
        counts = result.get("counts") or {}
        print(f"[asm  ] {task['id']} green ({counts.get('run', '?')} tests passed): "
              "the application boots")
        return True, ""
    detail = test_gate._failure_detail(result) if hasattr(test_gate, "_failure_detail") \
        else json.dumps(result)[:400]
    return False, f"assembly gate: {detail[:900]}"
