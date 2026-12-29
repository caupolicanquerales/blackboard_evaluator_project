"""Gauntlet: skill-script contracts (writer schema + runner grammar).

Split by section (folder = the suite, ONE shared namespace across the
fragments - identical semantics to the old single function body). This file is
the script entry run_gauntlet launches; the sections are sec_*.py next door.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))                 # _carrier + fragments resolve here
sys.path.insert(0, str(HERE.parent))          # gauntlet_lib / conftest path parity
import _carrier


def run_suite(base=None):
    G = dict(vars(_carrier))                  # ONE namespace for all fragments,
    G["__file__"] = str(HERE / "suite.py")    # exactly the shared scope the
    G["HERE"] = HERE                          # monolith's function locals gave
    G["base"] = base
    _src = {}
    for name in [
        'sec_00_setup.py',
        'sec_1.py',
        'sec_2.py',
        'sec_k5.py',
        'sec_p.py',
        'sec_manifest.py',
        'sec_payload.py',
        'sec_q19.py',
        'sec_sc.py',
        'sec_truth.py',
        'sec_doc.py',
    ]:
        code = (HERE / name).read_text(encoding="utf-8")
        _src[name] = compile(code, str(HERE / name), "exec")
    for name in [
        'sec_00_setup.py',
        'sec_1.py',
        'sec_2.py',
        'sec_k5.py',
        'sec_p.py',
        'sec_manifest.py',
        'sec_payload.py',
        'sec_q19.py',
        'sec_sc.py',
        'sec_truth.py',
        'sec_doc.py',
    ]:
        exec(_src[name], G)
    return int(G.get("_rc", 0))


def test_skill_scripts():
    assert run_suite() == 0


if __name__ == "__main__":
    sys.exit(run_suite())
