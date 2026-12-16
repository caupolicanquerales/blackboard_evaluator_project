"""Static layout and pipeline vocabulary shared by every orchestrator module.

Roots and script locations derive from this file's position: the repository root
is one level above the ``witness/`` folder. Backend and entry scripts import
this module as a namespace (``settings.ROOT``) so tests can patch values at runtime.
"""
import os
import re
from pathlib import Path

import family_paths  # noqa: F401  - puts the family folders (
                      # task_contract, task_creation) on sys.path BEFORE any
                      # module in this tree imports a family by flat name.
                      # Every module imports settings first (verified at split
                      # time), so this single hook covers the whole engine.

ROOT = Path(__file__).resolve().parents[1]
# The planning scratch channel: digests, per-context slices, drafts, symbol tables,
# the planner context file. Live it is the machine temp dir the prompts name; an
# isolated world (a test boot, a parallel worker) re-points it so two boots on one
# machine cannot share a slug-keyed file - the channel was hardcoded in 6 modules
# and keyed only by slug (2026-12-03 audit).
TMP_BASE = Path(os.environ.get("BLACKBOARD_TMP_BASE") or "/tmp")
import board_paths  # noqa: E402  (witness/ root: always importable beside settings)

# BOARD paths (BLACKBOARD, QUEUE_DIR, COMPLETE_DIR, ERROR_DIR, ATTEMPTS_DIR, DOMAIN_DIR,
# CONTEXT_MAP_DIR, CODER_CHANGES_DIR, WEAVE/EVALUATE_RESULTS_DIR, RED_PHASE_DIR,
# GATE_CACHE_DIR, AST_CONTEXT_DIR, ARCHIVE/SNAPSHOTS/REVIEW_DIR) are not constants: they
# resolve at ACCESS through `board_paths` (SWARM_BOARD_DIR), so the engine, the watchers and
# every child session name one board. Assigning `settings.X = path` still pins that single
# name (a world that isolates by hand), and a pinned BLACKBOARD is the base the unpinned
# siblings derive from; `set_board()` drops every pin.


def __getattr__(name):
    if name == "BLACKBOARD":
        return board_paths.board_root()
    if name in board_paths.BOARD_SUBDIRS:
        return board_paths.subdir(name, globals().get("BLACKBOARD"))
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def board_path(*parts):
    """A file or folder under the board that has no named setting (honours a pinned
    BLACKBOARD like the named dirs do)."""
    return Path(globals().get("BLACKBOARD") or board_paths.board_root()).joinpath(*parts)


def display_path(path):
    """A path for messages and prompts: repo-relative when inside ROOT, else absolute (a
    board moved by SWARM_BOARD_DIR lives outside the repo; relative_to would raise)."""
    path = Path(path)
    try:
        return path.relative_to(globals()["ROOT"])
    except ValueError:
        return path


def set_board(path=None):
    """Redirect the whole board (env-backed, see board_paths) and release every pinned
    board attribute, so nothing keeps pointing at the previous board. Returns the previous
    redirect for restore."""
    for name in ("BLACKBOARD", *board_paths.BOARD_SUBDIRS):
        globals().pop(name, None)
    return board_paths.set_board(path)


PROJECTS_DIR = ROOT / "projects"
SEED_DIR = ROOT / "seed"

# CARRIER tree, not board state: computed from ROOT at import, so a gauntlet world
# that redirects settings.ROOT afterwards still reads the REAL skill carriers here
# (2026-12-04 audit: six sites restated ".opencode/skills/..." as literals and one
# helper made the tree call-time - which would starve carriers inside a sandbox.
# Board paths resolve at access; carrier paths are this constant, ONE home).
SKILLS_DIR = ROOT / ".opencode" / "skills"
SKILLS_REL = SKILLS_DIR.relative_to(ROOT).as_posix()
READER_SCRIPT = SKILLS_DIR / "read-write-file-ddd" / "reader-file" / "scripts" / "reader_file.py"
AST_DISPATCHER = SKILLS_DIR / "ast-dispatcher" / "ast-dispatcher.py"
CODE_WEAVER_DISPATCHER = SKILLS_DIR / "code-weaver-dispatcher" / "code-weaver-dispatcher.py"
RUN_TEST_TOOL = SKILLS_DIR / "tester-framework" / "run-test-tool.py"
RED_PHASE_WRITER = SKILLS_DIR / "read-write-file-ddd" / "writer-red-phase" / "write-red-phase.py"
CODER_WRITER = SKILLS_DIR / "read-write-file-ddd" / "writer-coder-changes" / "write-coder-changes.py"
# Cross-pass TDD attempt memory (blackboard/attempts/<task-id>.json): the number of
# coder sessions a unit may still be billed for. See witness/attempt_ledger.py.

# A declared language that resolves to no tech-stack profile silences every profile-driven
# law. False = warn (stdout + a `warned` ledger event on strategy-<slug>); True = refuse
# the strategy. Flip only once every stack the operators use ships a profile.
STRICT_STACK_RESOLUTION = True
# M5: typed task/strategy fields are LAW. With True a gate that used to be satisfied by prose
# (a cross-owner case, a file artifact, a promised mechanism, an ingress dedup identity) now
# needs the typed field; `watchers/board.py migrate-typed --apply` upgrades a gen-1 draft.
STRICT_TYPED_FIELDS = True
# Who drains stages 1-4: only the ADR-002 stage watchers remain (`agent-tester`, `agent-coder`,
# `agent-evaluator`, `agent-assembly`). "orchestrator" named the deleted drain entry; a stage
# watcher refuses to run under any other value rather than guess.
DRAIN_MODES = ("watchers",)
DRAIN_MODE = os.environ.get("SWARM_DRAIN_MODE") or "watchers"

DISCOVERY_AGENT = "domain-boundary-discovery-specialist"
MAPPING_AGENT = "domain-context-mapping-specialist"
# 2026-11-20 architect split: the monolithic planning agent became two carriers so each
# phase starts with a clean, small context window. Phase 1 (strategy) and phase 2 (planner)
# share no prompt bytes; the planner runs ONE session per bounded context.
ARCHITECT_STRATEGY_AGENT = "agent-strategy-architect"
ARCHITECT_PLANNER_AGENT = "agent-planner-architect"
DATABASE_AGENT = "agent-database-architect"
SECURITY_AGENT = "agent-security-architect"
PERFORMANCE_AGENT = "agent-performance-architect"
AI_AGENT = "agent-ai-architect"

STAGE_AGENTS = {
    0: "agent-container",
    1: "agent-tester",
    2: "agent-coder",
    3: "agent-evaluator",
    4: "agent-assembly",
}
# Sessions billed while NOTHING else can proceed are the plan phase's wall-clock:
# decode-bound and, until 2026-11-26, serialized by a pin law that only existed because
# ids are minted at claim. With {type, context} sibling anchors (plan_wiring resolves
# them before the batch), bounded-context sessions are independent work. This is the
# concurrency of that wave: 1 restores the exact serial order; the root pass stays
# serial in every mode (the symbol table is the siblings' only shared input).
PLAN_PARALLEL = 3

STAGE_KINDS = {
    0: ("bootstrap",),
    1: ("test", "integration"),   # `integration` = the typed mark of a real-substrate / request-path slice
    2: ("code",),
    3: ("refactor",),
    4: ("assembly",),
}

# Stage-0 family export markers (S16's lesson: families are keyed by EXPORT marker, never
# by path shape). task_queue re-exports these names; both trees read one source.
SCAFFOLD_EXPORT = "project_scaffold"
BUILD_MANIFEST_EXPORT = "build-manifest"
ALLOWED_AGENTS = tuple(STAGE_AGENTS.values())

# --- model choice: an OPERATOR decision, never a prompt or profile one -------------
# The two roles in this swarm think differently: the planning wave reasons over specs
# (and its refusals ARE the quality gate), the execution wave writes code inside a
# gate-enforced contract. Naming a model per class - from the environment, not from a
# profile file - keeps the profiles model-free (a prompt must not know which model runs
# it) and makes a graded run reproducible: record the two names, rerun the same.
SUPERVISOR_AGENTS = frozenset({
    DISCOVERY_AGENT, MAPPING_AGENT, ARCHITECT_STRATEGY_AGENT, ARCHITECT_PLANNER_AGENT,
    DATABASE_AGENT, SECURITY_AGENT, PERFORMANCE_AGENT, AI_AGENT,
})


def model_for(agent):
    """The --model value for one role ('' = no override).

    Empty is the NORMAL case: the agent then inherits the model the operator selected in
    the Copilot chat (github backend) or the CLI's own configuration (opencode backend) -
    the swarm never second-guesses that choice. An override forces one explicitly, read at
    call time: a bench run or test sets the environment and every later session follows."""
    return ((os.environ.get("SWARM_SUPERVISOR_MODEL")
             if agent in SUPERVISOR_AGENTS else os.environ.get("SWARM_MODEL")) or "").strip()


DEFAULT_MODEL_DENY = ("sonnet",)   # explicit overrides only; SWARM_MODEL_DENY owns the list


def model_deny():
    """Substrings of model ids an EXPLICIT override may never name (comma list, case-
    insensitive). Applied only to values this engine passes as --model - the operator's
    chat-selected model is outside the swarm's reach and its own decision."""
    raw = os.environ.get("SWARM_MODEL_DENY")
    items = [t.strip().lower() for t in raw.split(",")] if raw is not None \
        else list(DEFAULT_MODEL_DENY)
    return [t for t in items if t]


def model_veto(agent):
    """Pre-launch policy: a refusal reason string, or '' when a session may be billed.

    An UNSET override is the normal, legitimate path: on the github backend the agent
    inherits whatever model the operator selected in the Copilot chat, and the engine must
    not fight that choice - so an empty value is never vetoed. The veto guards only an
    EXPLICIT override (SWARM_MODEL / SWARM_SUPERVISOR_MODEL): the operator's "never select
    claude-sonnet" rule, so an explicit id matching the deny list is refused before any
    billing. This gates BILLING only; the argv builders keep the '' = no-flag law intact."""
    model = model_for(agent)
    if not model:
        return ""            # the agent inherits the chat's model - the operator's call
    for token in model_deny():
        if token in model.lower():
            return (f"model '{model}' matches the denied token '{token}' "
                    "(SWARM_MODEL_DENY) - never select it explicitly")
    return ""


# The scope law's bans, machine-readable. `SCOPE_RULES` (appended to EVERY agent message)
# says "never run `git`" and "do not list or search skill folders", yet the copilot path runs
# with `--allow-all-tools` - so on that backend both sentences were advice: a live session ran
# `git diff --stat` and self-reported it, and another burned 15 `skill` + 5 `glob` + 14 `bash`
# calls hunting the skill-tier layout before its budget killed it without writing (2026-12-03).
# Verified by probe: `shell(git:*)` IS denied live; path-scoped rules for other tools are
# accepted by the CLI but NOT enforced, so they are deliberately absent here.
CLI_DENY_SHELL_COMMANDS = ("git",)

# Per-agent shell bans, mirrored as --deny-tool on the backend that otherwise allows all tools.
# The tester observes red through run-test-tool only (python3): builds, installs, network,
# destructive or privileged commands are never its business - the engine re-runs the test itself.
_CODER_BANS = ("mvn", "mvnw", "gradle", "gradlew", "npm", "npx", "pnpm", "yarn", "pip", "pip3", "cargo", "go",
               "dotnet", "make", "docker", "curl", "wget", "ssh", "scp", "sudo", "rm", "mv", "cp", "chmod",
               "chown", "sed", "awk", "perl", "node", "bash", "sh", "tee", "dd", "python", "pytest")
AGENT_DENY_SHELL = {
    "agent-coder": _CODER_BANS,
    "agent-evaluator": _CODER_BANS,
    "agent-tester": ("mvn", "mvnw", "gradle", "gradlew", "npm", "npx", "pnpm", "yarn", "pip", "pip3",
                     "cargo", "go", "dotnet", "make", "docker", "curl", "wget", "ssh", "scp", "sudo",
                     "rm", "mv", "cp", "chmod", "chown", "sed", "awk", "perl", "node", "bash", "sh"),
}


# Tool calls per agent session. Every turn re-sends the whole transcript, so a session's cost is
# its number of calls: these caps are stated in the prompt and checked again when the session ends.
AGENT_CALL_BUDGETS = {
    STAGE_AGENTS[0]: 14,   # 2026-12-04 recalibrated on two measured sessions: the live
                           # Initializr catalog retired Boot 3.x, so EVERY compliant scaffold
                           # now runs metadata-check + generate + surefire-inspect +
                           # sanctioned repin-parent + profile-file + composition-root
                           # relocation + test + move + emit inside one session. At 10 the
                           # compliant attempt-1 died honestly mid-flow (calls ~10, marker
                           # not yet moved); the planner-22 precedent applies: size the
                           # budget to the work the law demands, then pin it.
    STAGE_AGENTS[1]: 8,
    STAGE_AGENTS[2]: 6,
    STAGE_AGENTS[3]: 12,
    STAGE_AGENTS[4]: 12,
    ARCHITECT_STRATEGY_AGENT: 16,  # phase 1: read 2 reports, write 1 strategy, emit 1 scaffold
                                   # (2026-11-26 measured: three sessions took 14-15 calls even
                                   # when the strategy already existed - the report reads plus
                                   # the skill loads of a resuming run are not cheaper)
                                   # task; the three strategy skills load once. The old 15 was
                                   # sized for BOTH phases (2026-11-19); the split moves phase 2
                                   # bytes out of this context entirely.
    ARCHITECT_PLANNER_AGENT: 22,   # per BOUNDED CONTEXT session (2026-11-26 recalibrated
                                   # on two measured sessions): reads 1-2 (the brief now
                                   # carries EVERY section - strategy slice, digest, symbols,
                                   # quickref, stack skills - in ONE file, read once in full;
                                   # windowed `view` crawling cost a root session 10 reads),
                                   # draft 1 create, lint <=3 (the brief caps the loop), fix
                                   # passes ~8-12 EDIT CALLS - copilot counts parallel edits
                                   # in one turn as separate calls, and a 9-unit draft with one
                                   # repeated defect shape fixes in ~10. 16 + cap 32 killed a
                                   # COMPLIANT session one lint round from done (measured: 33
                                   # calls, draft complete, 7 ERRs of a single shape left).
                                   # 22 + cap 44 leaves an honest loop room without arming a
                                   # runaway: the [budget] line still logs every overshoot.
    DATABASE_AGENT: 16,    # 2026-12-10 (seed 003: killed at 29 vs cap 28 while holding unwritten work); 2026-12-04: measured twice at 25/24 - the draft channel resumed
                           # to done, but a compliant fix-pass loop (lint ERRs -> edit
                           # passes -> emit) is the same shape the planner-22 note records.
                           # One unit over cap on two consecutive waves is calibration, not
                           # behaviour. (14 was needed ONLY because the profile had no exact skill
                           # paths and the agent globbed tech-stack/** (A4, 2026-11-18);
                           # with paths given, 12 is the honest ceiling and it is pinned
    SECURITY_AGENT: 8,
    PERFORMANCE_AGENT: 8,
    AI_AGENT: 8,
    DISCOVERY_AGENT: 10,
    MAPPING_AGENT: 10,
}
CODER_BATCH_FIRST_CALLS = 4
CODER_BATCH_CALLS_PER_UNIT = 3
# A tester batch shares the cold start (skill, manifest) and pays per unit: write test,
# run-test-tool red (+ one wrong-reason fix), write the red-phase record. Each unit's red
# is still validated independently at close-out, so a thin batch red degrades to a
# per-task rerun rather than a wrong freeze.
TESTER_BATCH_FIRST_CALLS = 3
TESTER_BATCH_CALLS_PER_UNIT = 4


PROFILE_REQUIRED_KEYS = {".github": ("name", "description", "tools"),
                         ".opencode": ("description", "permission")}


def agent_profiles_problems(root=None):
    """Launch preflight (2026-11-20 live-line stop): the Copilot CLI SILENTLY skips any
    agent profile whose YAML header does not parse - the failure then surfaces as
    'No such agent' mid-run, only at the first spawn of that carrier, after every prior
    planning session was already billed. The engine therefore parses both profile trees
    itself before phase 0 starts: a header must be a mapping with its backend's required
    keys. When PyYAML is absent the colon heuristic below catches the known poison shape
    (an unquoted 'x: y' sequence inside a value line)."""
    base = Path(root) if root else ROOT
    try:
        import yaml
    except ImportError:
        yaml = None
    problems = []
    for tree in (".github", ".opencode"):
        folder = base / tree / "agents"
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            if not text.startswith("---\n"):
                problems.append(f"{path}: no frontmatter header")
                continue
            parts = text.split("---\n", 2)
            if len(parts) < 3:
                problems.append(f"{path}: unterminated frontmatter")
                continue
            header = parts[1]
            fields = {}
            if yaml is not None:
                try:
                    parsed = yaml.safe_load(header)
                except Exception as exc:
                    problems.append(f"{path}: header is not parseable YAML: {str(exc)[:120]}")
                    continue
                if not isinstance(parsed, dict):
                    problems.append(f"{path}: header is not a mapping")
                    continue
                fields = parsed
            else:
                for line in header.splitlines():
                    if not line.strip() or (line[:1] in (" ", "\t")):
                        continue
                    key, sep, value = line.partition(":")
                    if not sep:
                        problems.append(f"{path}: header line without a key: {line[:60]!r}")
                        continue
                    value = value.strip()
                    if ": " in value and not value.startswith(('"', "'", "[")):
                        problems.append(
                            f"{path}: unquoted ': ' inside {key.strip()!r} - the CLI's YAML "
                            "loader will reject the header")
                    fields[key.strip()] = value
            for key in PROFILE_REQUIRED_KEYS[tree]:
                if key not in fields:
                    problems.append(f"{path}: header lacks the required key {key!r}")
    return problems


def call_budget(target_agent, units=1):
    """Tool calls allowed to one session of `target_agent`; a coder batch shares more."""
    budget = AGENT_CALL_BUDGETS.get(target_agent)
    if budget is None:
        return None
    if target_agent == STAGE_AGENTS[TESTER_STAGE] and units > 1:
        return TESTER_BATCH_FIRST_CALLS + TESTER_BATCH_CALLS_PER_UNIT * units
    if target_agent == STAGE_AGENTS[TDD_STAGE] and units > 1:
        return CODER_BATCH_FIRST_CALLS + CODER_BATCH_CALLS_PER_UNIT * units
    return budget


# A session streaming past this multiple of its budget is KILLED mid-run: every extra turn
# re-sends the whole transcript, so an overshooting agent is not a warning, it is the burn.
# Degrades to the after-the-fact warning when the CLI stream exposes no tool events.
BUDGET_HARD_KILL_FACTOR = 2.0
BUDGET_HARD_KILL_SLACK = 4

REQUIRED_KEYS = (
    "id",
    "targetAgent",
    "stage",
    "dependsOn",
    "path",
    "kind",
    "layer",
    "feature",
    "export",
    "intent",
    "project",
)
# Optional structural key: the API contract table the architect must emit for planning
# stages (see validate): package, implements, dependencies pinned to producer task ids,
# and the boundary methods with their exact parameter/return spellings. Testers write
# assertions ONLY against this table; boards recorded before it existed remain readable.
OPTIONAL_KEYS = ("ast_hints", "observability", "root_gate", "pairs",
                 # build-manifest only: the ENGINE-adjudicated coordinates [{coordinate, scope, because}]
                 "build_coordinates")
AST_HINT_KEYS = ("package", "implements", "dependencies", "methods")
# THE SHARED-LITERAL VOCABULARY (rule (z), 2026-11-19 - R1/R2 roots): meter names and
# request-path routes are literals used by >= 2 units (owner, consumers, the frozen test
# pair). While they lived ONLY in intent prose, two frozen contracts could spell one
# meter or one route differently and every per-unit gate stayed green - a coder then died
# 3/3 on a pair no payload can satisfy. The machine fields below are their only lawful
# home; the emit gate joins them across units (owner per literal, consumers verbatim,
# prose spelled into the table). Optional keys: boards recorded before they existed stay
# readable (subset validation, planning-time-only demands).
AST_HINT_OPTIONAL_KEYS = ("meters", "routes", "config",
                          # M4 TYPED FIELDS (dual-read: each sits beside the prose it replaces,
                          # and the gates read it FIRST, the prose regex second, logging
                          # `[legacy-prose]` when only the prose answers):
                          "test_rows",   # [{ref, case}]  a security row a test asserts (case below)
                          "files",       # [path]         file artifacts this unit's duties name
                          "security",    # [{ref, capability}]  the duties this unit claims
                          "installs")    # [token]        mechanisms this unit installs
OPTIONAL_AST_HINT_KEYS = AST_HINT_OPTIONAL_KEYS
# per-UNIT typed claims: the T1/T2 twins share ONE interface table (mirror_pair_tables copies
# the code side onto the test side) but each side keeps its own claims
AST_HINT_SIDE_KEYS = ("test_rows", "files", "security", "installs")
TEST_ROW_CASES = ("cross-owner",)   # the closed vocabulary of a typed test row's `case`
INGRESS_DELIVERIES = ("at-least-once", "at-most-once")
INGRESS_CORRECTION_POLICIES = ("revision", "no-op", "reject")
# The correction vocabulary (single source: the plan-level rule (s) AND the strategy schema
# gate read the SAME pattern - one detection, one rule; a second copy would drift).
CORRECTION_VOCAB_RE = re.compile(r"correct\w*|backfill\w*|supersed\w*", re.I)
STRATEGY_SCHEMA_VERSIONS = (1, 2)    # v1 = prose-only strategy, v2 adds ingress / correlation
SCHEMA_GEN_PROSE, SCHEMA_GEN_TYPED = 1, 2   # draft sidecar `schema_gen`
METER_DUTIES = ("owns", "uses")     # owns = this unit registers the name (exactly one per name)
ROUTE_DUTIES = ("serves", "uses")   # serves = this unit answers the (method, path) (exactly one per pair)
# z5 (2026-11-19, R4): a property path is a shared literal too. The seed-002 board carried
# one prefix in two incompatible shapes - the binding record declared `devices` as a LIST of
# (id, secret-hash, scope) entries while the config unit's contract seeded
# `devices.secret-hash` as a SCALAR - and no document or gate could see the pair until two
# frozen tests paid for it. kind is the shape; fields lists the element/entry keys of a
# structured path (kebab or camel - relaxed binding canonicalizes both). The join: units
# table the SAME path with the SAME kind and fields, a value/map child of a list path is an
# impossible shape, and once any unit tables a path, the config-artifact unit tables every
# path its document seeds.
CONFIG_KINDS = ("value", "list", "map")
# The step-log CLAIM surface (2026-11-13): a task record that owns planned observability
# step logs declares them verbatim here; emit refuses strategies whose entries have no
# owner. Optional on the schema: legacy boards carry neither key nor claim, and the
# attempt-ledger digest ignores absent fields (continuity preserved).
PROMPT_KEYS = ("id", "path", "kind", "layer", "feature", "export", "intent", "dependsOn",
               "project", "ast_hints", "observability")
PROJECTS_SUBDIR = "projects"
# ADR-002: the writer verbs have exactly one home, and the brief must PRINT that home.
# 2026-12-04 live: the plan wave still passed the pre-ADR drain entry as {runner}, so every
# planner session was told "python3 witness/drain_github.py --lint" - a flag the script
# no longer accepts (exit: unrecognized arguments). The agent behaved honestly (drafted,
# could not verify, refused to bypass) and the wave stalled on an instruction, not a model.
BOARD_CLI = "watchers/board.py"
# FALLBACK ONLY (2026-12-03 boundary law: strict on process, permissive on
# structure): tasks.py accepts any layer the PLAN declares in its strategy
# `layers`; this tuple serves solely for legacy plans that declare none.
# Do NOT widen it for a new architecture - the architecture belongs to the seed.
LAYERS = ("root", "domain", "application", "infrastructure", "interface", "shared", "features")
# The build manifest of each supported stack. A stage-0 bootstrap task whose path names one of
# these files is a BUILD-MANIFEST duty: it rewrites the classpath the red-phase gap check reads.
# The resume gate defers such a project's fatal to the per-task close-out, which re-checks AFTER
# stage 0 ran (heap order) - fataling on a gap the duty itself would fill is a deadlock
# (2026-11-18 live: the manifest duty the security mapping owed could be emitted, but the gate
# read the pre-duty pom on every relaunch and died before the drain could run it).
# The scaffold-absent sentinel task_queue returns when a domain has no T0 record:
# a literal restated at 4 sites was a rename waiting to happen (2026-12-04 audit).
SCAFFOLD_NONE = "T0-000"
BUILD_FILE_NAMES = ("pom.xml", "build.gradle", "build.gradle.kts", "package.json")
STAGE_CLASS = "0-4"  # the drain's stage span, ONE home (session_audit used to
                     # restate "T[0-3]" and silently missed every T4 record)
ID_PATTERN = re.compile(rf"^T([{STAGE_CLASS}])-(\d{{3}})$")

VERIFY_MODES = ("none", "typecheck", "build")
MAX_TDD_RETRIES = 3
# A watch pass that bills nothing and completes nothing while tasks stay blocked is
# provably waiting on events only the OPERATOR can create (a --retry restore, a new
# emitted producer, a source fix): the drain's own outcomes cannot change it. After
# this many consecutive zero-progress blocked passes the watch loop stops loudly with
# the remedy instead of re-running skip-agent + cached verdicts forever (measured:
# 2,900+ passes after one root quarantine + cascade reverted the domain's classes).
STUCK_PASSES_FATAL = 4
# A quarantined unit whose LAST recorded failure was never shown to a coder session
# (signature != fed) can still advance: the watch loop auto-restores such units for
# one informed attempt per restore, capped in total per contract by this grant count
# (the ledger clears them on green; contract moves are budgeted separately). Units
# that only repeat an already-shown failure stay quarantined: the replay closes them
# at zero sessions, and nothing here re-arms a retry storm (§13.1 cap holds).
MAX_INFORMED_GRANTS = 3
# Cross-stage, cross-contract hard caps (`lifecycle.py`, blackboard/lifecycle/<id>.json). The
# per-stage budgets above reset when a unit goes green or its contract moves; these never do,
# so no cycle of reopens, restores or tool reruns can bill forever. Hitting any of them is the
# terminal `exhausted` state: the task sits in error/ and only an explicit operator budget
# override (`board.py retry --override-budget`) can leave it.
MAX_SESSIONS_PER_TASK = 8       # billed agent sessions, all stages, all contracts
MAX_REOPENS = 2                 # times a COMPLETED unit may be handed back to the queue
MAX_TOOL_RERUNS = 1             # reruns of a tool on the SAME input hash after it failed
MAX_RESTORES = 2                # operator `board.py retry` restores of a charged quarantine
# Weaver TOOL rejections bounce back to the coder free of charge, capped so a
# tool-vs-agent disagreement cannot spin unbounded sessions.
MAX_WEAVE_REJECT_BOUNCES = 2
TDD_STAGE = 2
TESTER_STAGE = 1
EVALUATOR_STAGE = 3
ASSEMBLY_STAGE = 4
# Both tools are sub-second JVM runs: a hung one must not hold the task lock and the per-project
# `stage-project` lock for an hour. The dispatcher is also told this budget (minus a margin) and
# the whole process group is killed on expiry, so no orphan JVM survives.
# Optional semantic gate of the code-weaver (javac attribution of the woven file against this
# classpath, nothing emitted). Off by default: a TDD wave weaves units whose siblings do not exist
# yet, so `warn` is the mode for a live wave and `fail` the mode for a delivery check.
WEAVER_CLASSPATH = os.environ.get("SWARM_WEAVER_CLASSPATH", "")
WEAVER_SEMANTIC_MODE = os.environ.get("SWARM_WEAVER_SEMANTIC_MODE", "warn")
AST_DISPATCH_TIMEOUT = 120
WEAVER_DISPATCH_TIMEOUT = 120
TEST_GATE_TIMEOUT = 600
# Whole-module wave build: one shared suite run adjudicates every unit's green gate.
WAVE_GATE_TIMEOUT = 1200
# A batch session writes one payload per task, so it needs a budget that scales with the batch.
BATCH_TIMEOUT_PER_TASK = 240


def batch_timeout(single_timeout, count):
    """Seconds allowed for one agent session that carries ``count`` tasks."""
    return max(int(single_timeout), BATCH_TIMEOUT_PER_TASK * max(1, int(count)))
