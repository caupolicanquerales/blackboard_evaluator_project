# --- G4: the header is a DATA SLIP, judged on what the session RECEIVES. The
#         profile carries identity, law, scope and budget; the session store carries
#         attribution (agent_of_session). The old guard greped builder source for
#         banned prose; this one RENDERS the brief over the fixture board and reads
#         the slip - an unresolved {placeholder} or an identity sentence in the
#         RENDERED message is the regression; a reflow of the builder source is not.
#         (Profile-side guards - headers, budgets, permissions, mirror parity -
#         moved to the registry suite gauntlet/test_agent_contracts.py.)
import importlib  # noqa: E402
import session_audit  # noqa: E402  (the law tree is on sys.path via _lib)


def _classify_by_store():
    role, _unit = session_audit.classify("DOMAIN: demo\nWRITE: x.json",
                                         agent_name="Blackboard Security Architect")
    legacy, _ = session_audit.classify("You are the blackboard security architect for "
                                       "this repository. Run your workflow...")
    return role == "security" and legacy == "security"


_UNRESOLVED = re.compile(r"\{[a-z_][a-z_0-9]*\}")
_G4_KEYS = {"discovery": None, "mapping": None, "strategy": "strategies",
            "database": "ai-chat-agent", "security": "ai-chat-agent",
            "performance": "ai-chat-agent", "ai": "ai-chat-agent"}
for _name, _key in _G4_KEYS.items():
    _rendered = agents[_name].brief(_key)
    check(f"G4.{_name} the rendered brief is a complete working set: engine-computed "
          "paths, zero unresolved placeholders (template correctness of a Python "
          "function - what the model reads is graded by bench_live, not here)",
          not _UNRESOLVED.findall(_rendered)
          and any(k in _rendered for k in ("DOMAIN", "SEED:", "READ FOLDER", "DOMAINS")),
          _rendered[:160])
check("G4d attribution comes from the store, not the prose: session_audit.classify "
      "maps the recorded agentDisplayName to a role, so a header that never says who "
      "the agent is still costs-audit-tracks (historic message markers keep working)",
      _classify_by_store())

shutil.rmtree(TMP, ignore_errors=True)
print(f"\nSWARM-WATCHERS SUITE: {_n - _f}/{_n}")
print(f"   FAILED: {'none' if _f == 0 else str(_f) + ' case(s)'}")
_rc = 1 if _f else 0
