# --- C. THE coder payload contract is ONE shared authority, stack-neutral.
#         The divergence that makes a VALID coder payload refused (kind=interface unsupported,
#         extends vs bases) happens because the emitted shape and each weaver's parser were
#         defined in two places. `base_weaver` is the single authority (CANONICAL_UNIT_KINDS +
#         supertypes) and the dispatcher validates against it before selecting a weaver. This
#         guard checks the authority is coherent AND that an implemented weaver tool actually
#         accepts every canonical kind - so a future language that forgets one fails HERE, not
#         as a live PAYLOAD_INVALID bounce.
bw = load_module(REPO / ".opencode/skills/code-weaver-dispatcher/builders/base_weaver.py", "base_weaver")
KINDS = tuple(bw.CANONICAL_UNIT_KINDS)
check("C0 the shared payload vocabulary is non-empty and unique",
      len(KINDS) == len(set(KINDS)) and len(KINDS) >= 6, str(KINDS))
# every canonical kind must pass the shared shape validator; a bogus one must be refused
for k in KINDS:
    check(f"C1 kind '{k}' is accepted by payload_shape_problem",
          bw.payload_shape_problem({"targetFile": "a.py", "export": "X", "kind": k}) is None, "")
# a language-specific kind is DEFERRED to that language's weaver (not refused here - the shared
# layer names no framework); a structurally-invalid kind (non-string) is refused
check("C2 a language-specific string kind is deferred (floor, not ceiling)",
      bw.payload_shape_problem({"targetFile": "a.py", "export": "X", "kind": "record"}) is None)
check("C2b a non-string kind is refused",
      bw.payload_shape_problem({"targetFile": "a.py", "export": "X", "kind": 7}) is not None)
# supertypes fold from EITHER spelling (the extends/bases divergence)
check("C3 supertypes read from 'extends'", bw.supertypes_of({"extends": "Protocol"}) == ["Protocol"])
check("C3b supertypes read from 'bases' list", bw.supertypes_of({"bases": ["A", "B"]}) == ["A", "B"])
check("C3c malformed supertypes refused",
      bw.payload_shape_problem({"targetFile": "a.py", "export": "X", "extends": 7}) is not None)
# the dispatcher validates against the authority BEFORE choosing a builder (single choke point)
disp = (REPO / ".opencode/skills/code-weaver-dispatcher/code-weaver-dispatcher.py").read_text(encoding="utf-8")
check("C4 dispatcher enforces the shared payload contract (not per-weaver only)",
      "payload_shape_problem" in disp)
# every IMPLEMENTED weaver tool must accept the whole canonical set - cross-language agreement
# (source scan, import-free: the Python tool is a separate venv; we read its accepted KINDS text).
pytool = REPO / "ast_weaver_tools" / "ast_weaver_python" / "src" / "ast_weaver_python" / "payload.py"
if pytool.is_file():
    src = pytool.read_text(encoding="utf-8")
    missing = [k for k in KINDS if f'"{k}"' not in src]
    check("C5 the Python weaver accepts every canonical kind (no coder/weaver drift)",
          not missing, f"missing={missing}")

# --- D. the PLANNING contract floor is shared and stack-neutral (not a language special case):
#         a data unit has an expression (`record`) and every realized security duty is proven.
import settings as _s
check("D1 the data-unit `record` table is in the closed ast_hints vocabulary",
      "record" in _s.AST_HINT_OPTIONAL_KEYS)
check("D1b `record` is interface-mirrored (not a per-side claim) so T1 inherits it from T2",
      "record" not in _s.AST_HINT_SIDE_KEYS)
import task_contract.task_identity as _ti
_good = _ti.validate_ast_hints({"package": "a", "implements": [], "dependencies": [],
                                "methods": [], "record": [{"name": "x", "type": "int", "null": False}]})
_anydefault = _ti.validate_ast_hints({"package": "a", "implements": [], "dependencies": [],
                                      "methods": [], "record": [{"name": "n", "default": 12},
                                                                {"name": "tags", "default": []},
                                                                {"name": "on", "default": True},
                                                                {"name": "ref", "default": None}]})
_bad = _ti.validate_ast_hints({"package": "a", "implements": [], "dependencies": [],
                               "methods": [], "record": [{"bogus": 1}]})
check("D2 validate_ast_hints accepts a well-formed record and rejects a malformed one",
      _good is None and _bad is not None, f"good={_good!r} bad={str(_bad)[:60]!r}")
check("D2b a field default of ANY JSON value (number/list/bool/null) is accepted, not string-forced",
      _anydefault is None, str(_anydefault)[:80])
qr = (REPO / ".opencode/skills/architect-practices/task-decomposition-dag/QUICKREF.md").read_text(encoding="utf-8")
check("D3 the planner contract documents `record` (so the planner emits it for data units)",
      "`record`" in qr and "data-only" in qr)
for skill in ("python-unit-test", "java-junit5"):
    txt = (REPO / ".opencode/skills/tester-framework" / skill / "SKILL.md").read_text(encoding="utf-8")
    check(f"D4 {skill} tester falls back to `record` as the oracle when methods empty",
          "record" in txt)
# duty proof: case vocabulary + a live law that refuses a realized-but-unproven security duty
check("D5 the test-row case vocabulary is stack-neutral and has a generic effect case",
      "asserts" in _s.TEST_ROW_CASES and "cross-owner" in _s.TEST_ROW_CASES)
_slaw = (REPO / "witness/task_creation/plan_laws/_security_laws.py").read_text(encoding="utf-8")
check("D6 the security law PROVES every realized duty (not only authorization rows)",
      "proven by NO" in _slaw and "settings.TESTER_STAGE" in _slaw)
check("D7 the duty-proof law names no language/framework (pure token tables)",
      not any(tok in _slaw for tok in ("fastapi", "spring", "django", "nestjs", ".java", "pom.xml")))

# --- E. tree-lock scheduling gives the fast deterministic tools priority over long LLM roles.
#         Without it the tester re-claims the shared `stage-project` lock the instant it releases,
#         the sub-second weaver/gate starve, and NO code is woven in a live run. Stack-neutral:
#         it is pure scheduling (no language is named).
_lk = (REPO / "witness" / "locks.py").read_text(encoding="utf-8")
check("E0 the lock layer exposes the awaiting primitive with a self-expiring freshness bound",
      all(x in _lk for x in ("def mark_await", "def clear_await", "def is_awaited", "AWAIT_FRESH")))
_ta = (REPO / "watchers" / "_tool_agent.py").read_text(encoding="utf-8")
check("E1 a waiting tool raises AND clears the awaiting marker (never leaks a stale yield)",
      "mark_await(" in _ta and "clear_await(" in _ta)
_sa = (REPO / "watchers" / "_stage_agent.py").read_text(encoding="utf-8")
check("E2 a long LLM role yields its tree-lock re-claim to a waiting tool (bounded)",
      "is_awaited(" in _sa and "TOOL_YIELD_WAIT" in _sa)

# --- F. the shared test runner resolves the project interpreter ABSOLUTELY, so a relative
#         --cwd never turns a real venv into a spurious EXEC_ERROR `not_run` (which the tester
#         pair-heal then deletes -> false "was not created" + cascade). Stack-neutral: the fix
#         is path resolution, applied for every language the runner drives (pytest/mvnw/npm/go).
rtt = (REPO / ".opencode/skills/tester-framework/run-test-tool.py").read_text(encoding="utf-8")
check("F0 run-test-tool has an absolute-path helper (_abs)", "def _abs(" in rtt)
check("F1 run() absolutizes cwd before subprocess", "cwd = _abs(cwd)" in rtt)
check("F2 the interpreter resolution absolutizes cwd", "cwd = _abs(cwd)" in rtt)
check("F3 main() absolutizes --cwd once for all downstream uses", "args.cwd = _abs(args.cwd)" in rtt)
# functional: _abs of a relative path returns an absolute, existing, resolvable directory
if rtt:
    import importlib.util as _iu
    _spec = _iu.spec_from_file_location("rtt_mod", str(REPO / ".opencode/skills/tester-framework/run-test-tool.py"))
    _m = _iu.module_from_spec(_spec); _spec.loader.exec_module(_m)
    _rel = str(REPO / "witness")
    import os as _os
    _os.chdir(str(REPO)); _absout = _m._abs("witness")
    check("F4 _abs turns a relative project dir into an absolute path",
          _os.path.isabs(_absout) and _os.path.isdir(_absout), _absout)
