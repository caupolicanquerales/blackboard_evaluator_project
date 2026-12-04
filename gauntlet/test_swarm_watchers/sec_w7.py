# --- W7: the planner delegates the wave; it must not lose the base class's promises ---
# The risk in a delegating watcher is silent: if the profile preflight or the backend
# resolution is bypassed, the run bills sessions on the wrong tree (or on a missing
# profile) and the ledger looks healthy. So both are judged on the CALL, stubbed at the
# flow boundary - no CLI, no token.
import plan_flow as _pf
_planner, _seen, _wave = agents["planner"], {}, _pf._plan_domain_tasks
_pf._plan_domain_tasks = lambda args, impl, slug: (
    _seen.update(args=args, impl=impl.__name__, slug=slug) or (True, ""))
try:
    _want_impl = ("opencode_backend"
                  if _planner.resolved_backend() == "opencode" else "copilot_backend")
    _ok, _note = _planner._session("header", _FIX_SLUG)
    _a = _seen.get("args")
    _delegated = (_ok and _seen.get("slug") == _FIX_SLUG
                  and _seen.get("impl") == _want_impl
                  and getattr(_a, "timeout", None) == _planner.session_timeout
                  and getattr(_a, "no_auto", None) == (not _planner.auto_approve)
                  and hasattr(_a, "copilot_bin")
                  == (_planner.resolved_backend() == "github"))
    _seen.clear()
    _planner.backend = "gitlab"
    _ok2, _note2 = _planner._session("header", _FIX_SLUG)
    _refused = (_ok2 is False and not _seen and "gitlab" in str(_note2))
finally:
    _pf._plan_domain_tasks = _wave
    _planner.backend = None
check("W7 the planner hands the wave to plan_flow with the RESOLVED backend module and "
      "the args that path reads (session timeout, no_auto, and copilot's bin/tool only on "
      "the github tree), and an unresolvable profile refuses BEFORE the wave runs - no "
      "session is billed on a tree it cannot name",
      _delegated and _refused, f"delegated={_delegated} refused={_refused} {_note2}")
