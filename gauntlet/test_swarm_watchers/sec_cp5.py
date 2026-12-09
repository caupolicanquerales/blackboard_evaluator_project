# --- BR1-BR4 (M3): ONE board resolver. `SWARM_BOARD_DIR` names the board for the watcher
#     `_lib`, the lock plane AND every `settings` board path (resolved at access through
#     witness/board_paths.py), and status.py / doctor.py read the swarm plane through the
#     same board_view, so two tools asked about one board cannot print two truths.
import re as _br_re

_br_probe = r'''
import json, os, sys
sys.path.insert(0, os.path.join(sys.argv[1], "watchers"))
import _lib, settings, board_paths
repo_board = os.path.join(sys.argv[1], "blackboard")
names = ["BLACKBOARD", *board_paths.BOARD_SUBDIRS]
first = {n: str(getattr(settings, n)) for n in names}
os.environ["SWARM_BOARD_DIR"] = sys.argv[3]
second = {n: str(getattr(settings, n)) for n in names}
lib = [str(_lib.PARKS), str(_lib.LOCKS)]
settings.QUEUE_DIR = "/pinned"
pinned = str(settings.QUEUE_DIR)
settings.set_board(sys.argv[2])
after = {n: str(getattr(settings, n)) for n in names}
print(json.dumps({"first": first, "second": second, "pinned": pinned, "after": after,
                  "repo_board": repo_board, "lib": lib}))
'''
_br_one, _br_two = str(TMP / "br-one"), str(TMP / "br-two")
_br_env = dict(os.environ, SWARM_BOARD_DIR=_br_one)
_br_run = subprocess.run([sys.executable, "-c", _br_probe, str(REPO), _br_one, _br_two],
                         capture_output=True, text=True, env=_br_env)
_br = json.loads(_br_run.stdout) if _br_run.returncode == 0 else {}
_br_repo = _br.get("repo_board", "?")
check("BR1 with SWARM_BOARD_DIR set, ZERO settings board paths (BLACKBOARD and every named "
      "board directory) point at <repo>/blackboard - they were import-time constants, so a "
      "child or a second world silently wrote the live board",
      bool(_br) and all(v.startswith(_br_one) and not v.startswith(_br_repo)
                        for v in _br["first"].values()), _br_run.stderr[-300:] or str(_br)[:300])
check("BR2 the paths follow the environment AT ACCESS (a new SWARM_BOARD_DIR moves every "
      "name in one process), assigning a name pins only that name, and settings.set_board() "
      "releases every pin and redirects the whole board in one call",
      bool(_br) and all(v.startswith(_br_two) for v in _br["second"].values())
      and _br["pinned"] == "/pinned"
      and all(v.startswith(_br_one) for v in _br["after"].values())
      and _br["lib"][0].startswith(_br_two), str(_br)[:300])

_br_offenders = []
for _br_dir in (REPO / "watchers", REPO / "witness"):
    for _br_file in sorted(_br_dir.rglob("*.py")):
        if _br_file.name == "board_paths.py":
            continue
        for _br_no, _br_line in enumerate(_br_file.read_text(encoding="utf-8").splitlines(), 1):
            if _br_re.search(r"\bsettings\.BLACKBOARD\b", _br_line):
                _br_offenders.append(f"{_br_file.relative_to(REPO)}:{_br_no}")
check("BR3 no code under watchers/ or witness/ reads settings.BLACKBOARD (the frozen root): "
      "board paths come from the named settings directories or board_paths, and the "
      "duplicate _lib._law_paths() bootstrap is gone in favour of family_paths.install()",
      not _br_offenders and not hasattr(_lib, "_law_paths"), str(_br_offenders[:5]))

_br_cnt = _br_re.compile(r"parks (\d+)\s+locks (\d+)")
_lib.park("twinbr", "job", {"f": "1"}, "br4 park")
_br_lock = _lib.claim("twinbr", "held", ttl=300)
try:
    _br_status = subprocess.run([sys.executable, str(REPO / "witness" / "status.py")],
                                capture_output=True, text=True, env=dict(os.environ))
    _br_doctor = subprocess.run([sys.executable, str(REPO / "watchers" / "doctor.py")],
                                capture_output=True, text=True, env=dict(os.environ))
finally:
    _lib.release(_br_lock)
    _lib.unpark("twinbr", "job")
_br_s = _br_cnt.search(_br_status.stdout)
_br_d = _br_cnt.search(_br_doctor.stdout)
check("BR4 status.py and doctor.py report IDENTICAL park/lock counts for one board (both "
      "render the swarm plane from board_view; status used to know nothing of parks, locks "
      "or the ledger)",
      bool(_br_s and _br_d) and _br_s.groups() == _br_d.groups() and _br_s.groups() == ("1", "1"),
      f"{_br_s and _br_s.groups()} {_br_d and _br_d.groups()} {_br_status.stderr[-200:]}")
