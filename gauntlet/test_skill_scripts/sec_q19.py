# --- Q19-Q20: the security step's inputs, proven by running the tool it is told to run.
#     (2026-11-17) The profile first said "read the three plan files with the reader" - and the
#     reader REFUSES an execution strategy, which carries no `schema_version`. A doc that names
#     a command which fails on its own input does not slow the agent down: it costs the session
#     its budget, and the phase dies reporting an unreadable board.
import subprocess as _sp  # noqa: E402

READER = REPO / ".opencode/skills/read-write-file-ddd/reader-file/scripts/reader_file.py"
_TMP = REPO / "gauntlet" / "__pycache__"


def _reader_report(payload, extra=()):
    target = _TMP / "sec-docs-reader-fixture.json"
    target.write_text(json.dumps(payload))
    done = _sp.run([sys.executable, str(READER), "--report", str(target),
                    "--expect", "any", *extra], capture_output=True, text=True,
                   cwd=str(REPO))
    return done.returncode, (done.stderr or done.stdout).strip(), done.stdout


_rc_strategy, _msg_strategy, _ = _reader_report({"slug": "demo", "modules": [], "layers": [],
                                                 "bounded_contexts": [], "persistence": {}})
check("Q19a the reader really does refuse a strategy file (the fact the routing rests on, "
      "asserted against the tool rather than remembered in prose)",
      _rc_strategy != 0 and "schema_version" in _msg_strategy, f"{_rc_strategy} {_msg_strategy[:90]}")
_rc_slice, _msg_slice, _out_slice = _reader_report({
    "schema_version": "1.0", "report_type": "domain-slice",
    "metadata": {"generated_at": "2026-11-17T00:00:00-03:00", "agent": "domain-boundary-discovery"},
    "subdomain": {"name": "Demo", "type": "core", "capability": "c", "why_distinct": "w"},
    "ubiquitous_language": [{"term": "Sample", "context": "Intake", "definition": "d"}],
    "bounded_contexts": [{"name": "Intake", "responsibility": "r", "in_scope": [], "out_of_scope": [],
                          "ubiquitous_language": [], "invariants": [], "source_of_truth": [],
                          "publishes": [], "consumes": [], "actors": ["device"],
                          "external_systems": [], "confidence": "high"}],
    "assumptions": []})
check("Q19b and it really does accept the DDD report the same profile tells the agent to "
      "read through it (a refusal test alone proves nothing about the working path) - and "
      "ACCEPTANCE PRINTS THE PAYLOAD: the taught command must return the fields the carrier "
      "orders the agent to use, exit-0-with-empty-stdout is a blind session (2026-12-02)",
      _rc_slice == 0 and '"bounded_contexts"' in _out_slice,
      f"{_rc_slice} out={len(_out_slice)}B {_msg_slice[:90]}")
_rc_summary, _msg_summary, _out_summary = _reader_report(
    json.loads((REPO / "gauntlet" / "__pycache__" / "sec-docs-reader-fixture.json").read_text()),
    extra=("--summary",))
check("Q19c the reader's --summary mode survives the single-slice schema (2026-12-02 live: "
      "build_summary still indexed the retired report['subdomains'] list and answered a "
      "lawful slice with a KeyError traceback - an agent's improvisation fallback must not "
      "be a crash)",
      _rc_summary == 0 and '"bounded_contexts"' in _out_summary,
      f"{_rc_summary} {_msg_summary[:120]}")
