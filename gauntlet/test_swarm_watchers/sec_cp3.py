# --- LF3-LF7 (M2): raw-byte law_fp on the park side. A legacy park adopts the current
#     law_fp, a moved law_fp releases a park exactly once (a repeat failure re-parks and
#     stays parked), prose edits never release, board.py unpark writes the ledger event,
#     and doctor displays law_fp[:8] / released.
_lib._law_paths()
import law_fingerprint as _lfp  # noqa: E402

_real_fp = _lib._park._current_fp
_fp_box = {"v": "a" * 64}
_lib._park._current_fp = lambda role: _fp_box["v"]


def _lf_clean():
    for d in (_lib.PARKS, _lib.ATTEMPTS):
        for f in d.glob("twinlf.*"):
            f.unlink()


try:
    _lf_clean()
    _facts = {"f": "1"}
    _legacy = _lib.PARKS / "twinlf.job.json"
    _legacy.write_text(json.dumps({"parked_at": 1, "facts": _facts, "reason": "old"}))
    _s = _lib.park_state("twinlf", "job", _facts)
    _adopted = json.loads(_legacy.read_text())
    check("LF3 a legacy park (no law_fp) adopts the current law_fp on first read: still parked, "
          "no mass release at deploy",
          _s == "parked" and _adopted["law_fp"] == "a" * 64 and _adopted["released"] == 0, _adopted)

    _fp_box["v"] = "b" * 64
    _s1 = _lib.park_state("twinlf", "job", _facts)
    check("LF4 a moved law_fp releases the park once (free re-validation, no hand edit)",
          _s1 is None and not _legacy.exists()
          and json.loads((_lib.ATTEMPTS / "twinlf.job.json").read_text())["released"] == 1)
    _lib.park("twinlf", "job", _facts, "still refused")
    _s2 = _lib.park_state("twinlf", "job", _facts)
    _s3 = _lib.park_state("twinlf", "job", _facts)
    check("LF5 a repeat failure under the SAME law_fp re-parks and stays parked "
          "(released carried, never a second release)",
          _s2 == "parked" and _s3 == "parked"
          and json.loads(_legacy.read_text())["released"] == 1)

    check("LF5b SKILL.md/carrier prose is outside law_fp (an edit can never unpark)",
          not any(p.name == "SKILL.md" for p in _lfp.law_files("planner")))

    _out = _lib.LEDGER / "swarm.jsonl"
    _lfrc = subprocess.run([sys.executable, str(REPO / "watchers" / "board.py"), "unpark",
                          "twinlf", "job", "--note", "operator fixed it"],
                         capture_output=True, text=True, env=dict(os.environ))
    _lines = [l for l in _out.read_text().splitlines() if "operator fixed it" in l]
    check("LF6 board.py unpark deletes the park, resets attempts and writes an 'unparked' ledger event",
          _lfrc.returncode == 0 and not _legacy.exists()
          and not (_lib.ATTEMPTS / "twinlf.job.json").exists()
          and len(_lines) == 1 and json.loads(_lines[0])["event"] == "unparked", _lfrc.stdout + _lfrc.stderr)

    _lib.park("twinlf", "job", _facts, "again")
    _spec = __import__("importlib.util").util.spec_from_file_location("doctor_lf", REPO / "watchers" / "doctor.py")
    _doc = __import__("importlib.util").util.module_from_spec(_spec)
    _spec.loader.exec_module(_doc)
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _doc._locks_and_parks()
    check("LF7 doctor shows law_fp[:8] and the released counter for every park",
          "law_fp bbbbbbbb released 0" in _buf.getvalue(), _buf.getvalue()[-300:])
finally:
    _lib._park._current_fp = _real_fp
    _lf_clean()
