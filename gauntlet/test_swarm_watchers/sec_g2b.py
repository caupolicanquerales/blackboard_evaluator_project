# --- G2b: the launch seam is EXECUTED here, not merely inspected. On 2026-12-03 a free
#         name (`settings`) inside _lib.Agent._session passed G2 - which checks the
#         namespace - and then raised NameError inside every real github session, parking
#         three roles without billing a single call. The CLI is stubbed, so this proves the
#         path, the argv and the ledger line for BOTH trees at zero cost.
import agent_runners as _ar
import opencode_backend as _ob  # noqa: F401  (patched through the same module object)
import copilot_backend as _cb
_cb_hard_ceiling = _cb.hard_kill_ceiling
_Seam = type("Seam", (_lib.Agent,), {
    "role": "seam", "target_agent": settings.ARCHITECT_STRATEGY_AGENT,
    "wake": lambda s: [], "brief": lambda s, k: "SEAM-MESSAGE", "gate": lambda s, k: None})
_seen_cmd = {}

def _cap_o(command, timeout, cwd, *a, **k):
    _seen_cmd["opencode"] = list(command)
    return (True, "")

def _cap_g(command, timeout, cwd, *a, **k):
    _seen_cmd["github"] = list(command)
    _seen_cmd["github_hard"] = k.get("hard_calls")
    return (True, "", 0)

_real_runners = (_ar.run_agent, _cb.run_agent)
os.environ["SWARM_SUPERVISOR_MODEL"] = "seam-model-id"
seam_err = {}
try:
    _ar.run_agent = _cap_o
    s_o = _Seam()
    s_o.backend = "opencode"
    try:
        ok_o, note_o = s_o._session("SEAM-MESSAGE", "k")
    except Exception as exc:          # a broken seam must REPORT, not abort the suite
        ok_o, note_o = False, f"{type(exc).__name__}: {exc}"
        seam_err["opencode"] = note_o
    _cb.run_agent = _cap_g
    s_g = _Seam()
    s_g.backend = "github"
    try:
        ok_g, note_g = s_g._session("SEAM-MESSAGE", "k")
    except Exception as exc:
        ok_g, note_g = False, f"{type(exc).__name__}: {exc}"
        seam_err["github"] = note_g
finally:
    _ar.run_agent, _cb.run_agent = _real_runners
    os.environ.pop("SWARM_SUPERVISOR_MODEL", None)

def _model_of(cmd):
    return cmd[cmd.index("--model") + 1] if cmd and "--model" in cmd else None

_seam_launch = sum(1 for e in ([json.loads(l) for l in
                                (_lib.LEDGER / "swarm.jsonl").read_text().splitlines()]
                               if (_lib.LEDGER / "swarm.jsonl").is_file() else [])
                   if e.get("event") == "launch" and e.get("role") == "seam")
check("G2b the launch seam runs on BOTH backends: no NameError from _lib (which must never "
      "import settings), the argv that would actually be exec'd carries the operator's "
      "--model for each tree, the ledger records both launches, and the copilot kill "
      "ceiling is the BACKEND's policy - not a second, stricter number invented per entry "
      "point (2026-12-03: the watcher armed the raw budget, the pipeline armed the slacked "
      "one, and every role died 'one call past the cap' with its work unfinished)",
      bool(ok_o) and bool(ok_g)
      and _model_of(_seen_cmd.get("opencode", [])) == "seam-model-id"
      and _model_of(_seen_cmd.get("github", [])) == "seam-model-id"
      and _seam_launch == 2
      and _seen_cmd.get("github_hard") == _cb_hard_ceiling(s_g.max_calls)
      and _seen_cmd.get("github_hard") != s_g.max_calls,
      f"ok=({ok_o},{note_o},{ok_g},{note_g}) seam_err={seam_err} models="
      f"{ {k: _model_of(v) for k, v in _seen_cmd.items() if isinstance(v, list)} } "
      f"hard={_seen_cmd.get('github_hard')} budget={getattr(s_g, 'max_calls', None)} "
      f"launches={_seam_launch}")
r_bad = subprocess.run([sys.executable, str(REPO / "watchers" / "board.py"),
                        "--lint", str(TMP / "definitely-missing.json")],
                       capture_output=True, text=True)
check("G3b the writer CLI is real, not a stub: --lint on a missing file exits "
      "nonzero with an ERR line (the lint contract the carriers quote)",
      r_bad.returncode != 0 and "ERR" in r_bad.stdout, f"{r_bad.returncode} {r_bad.stdout[:120]}")
