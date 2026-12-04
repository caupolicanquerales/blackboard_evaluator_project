# --- W5: the backend INDICATION. A watcher must state which profile tree starts
#         its agent; nothing resolves by silent default. The declaration is tested
#         BEHAVIORALLY (the resolved launch + the profile preflight), never by
#         greping the file: an agent that resolves and preflights is declaring.
_saved_backend_env = os.environ.pop("SWARM_BACKEND", None)
try:
    for _name, _ag in agents.items():
        _declared = type(_ag).backend
        _lbl, _pth = _ag.profile_source()
        check(f"W5.{_name} declares a backend the precedence honors: the class "
              "declaration resolves (no env, no flag) and its profile preflight is "
              "FOUND before any bill",
              _declared in _lib.BACKENDS and _ag.resolved_backend() == _declared
              and _lbl is not None, f"{_declared} {_lbl} {_pth}")
finally:
    if _saved_backend_env is not None:
        os.environ["SWARM_BACKEND"] = _saved_backend_env
_d = agents["discovery"]
_label, _path = _d.profile_source()
check("W5b github backend resolves the agent id to its .github profile file and the "
      "frontmatter launch name",
      _label == "Domain Boundary Discovery Specialist"
      and str(_path).endswith(".github/agents/domain-boundary-discovery-specialist.agent.md"),
      f"{_label} {_path}")
_d.__dict__["backend"] = "opencode"  # simulates --backend / SWARM_BACKEND precedence
_label2, _path2 = _d.profile_source()
check("W5c the SAME watcher on the opencode backend points at the .opencode tree "
      "(agent id as label) - one indication, two possible homes, never ambiguous",
      _label2 == "domain-boundary-discovery-specialist"
      and str(_path2).endswith(".opencode/agents/domain-boundary-discovery-specialist.md"),
      f"{_label2} {_path2}")
_d.__dict__["backend"] = "github"
_d.target_agent = "no-such-agent-xyz"
_bad, _why = _d.profile_source()
check("W5-selftest a missing profile REFUSES with the exact path it looked for - "
      "the indication is checked, not decorative (a resolver that always passed "
      "would make W5b/c meaningless)",
      _bad is None and "no-such-agent-xyz" in str(_why) and ".agent.md" in str(_why),
      str(_why)[:140])
_d.target_agent = "domain-boundary-discovery-specialist"
