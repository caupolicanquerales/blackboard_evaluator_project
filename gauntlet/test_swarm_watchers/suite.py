"""test_swarm_agents - the distributed-watcher gauntlet (ADR-002).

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
        'sec_w.py',
        'sec_w0.py',
        'sec_w7.py',
        'sec_w9.py',
        'sec_w5.py',
        'sec_w6.py',
        'sec_w11.py',
        'sec_g5.py',
        'sec_m.py',
        'sec_m4.py',
        'sec_m4c.py',
        'sec_m5.py',
        'sec_m6.py',
        'sec_m8.py',
        'sec_m9.py',
        'sec_m7.py',
        'sec_m815.py',
        'sec_m916.py',
        'sec_m10.py',
        'sec_g.py',
        'sec_g2b.py',
        'sec_g4.py',
        'sec_cp1.py',
        'sec_cp2.py',
        'sec_cp3.py',
        'sec_cp4.py',
        'sec_cp5.py',
    ]:
        code = (HERE / name).read_text(encoding="utf-8")
        _src[name] = compile(code, str(HERE / name), "exec")
    for name in [
        'sec_00_setup.py',
        'sec_w.py',
        'sec_w0.py',
        'sec_w7.py',
        'sec_w9.py',
        'sec_w5.py',
        'sec_w6.py',
        'sec_w11.py',
        'sec_g5.py',
        'sec_m.py',
        'sec_m4.py',
        'sec_m4c.py',
        'sec_m5.py',
        'sec_m6.py',
        'sec_m8.py',
        'sec_m9.py',
        'sec_m7.py',
        'sec_m815.py',
        'sec_m916.py',
        'sec_m10.py',
        'sec_g.py',
        'sec_g2b.py',
        'sec_g4.py',
        'sec_cp1.py',
        'sec_cp2.py',
        'sec_cp3.py',
        'sec_cp4.py',
        'sec_cp5.py',
    ]:
        exec(_src[name], G)
    # sec_g4 prints the summary and sets _rc BEFORE the later sections (cp*) run: a check that
    # fails in one of them must still fail the suite
    return int(G.get("_rc", 0)) or (1 if G.get("_f") else 0)


def test_swarm_watchers():
    assert run_suite() == 0


if __name__ == "__main__":
    sys.exit(run_suite())
