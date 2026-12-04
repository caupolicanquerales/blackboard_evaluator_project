# --- M9: the board is READ WHEN USED. These paths were import-time constants, so in one
#         process the first module to import _lib fixed the board for every later module:
#         an order-dependent gauntlet failure where a lock file "vanished" (it was written
#         to another module's temp board all along) - the same class settings.model_for
#         already forbids.
_m9_token = _lib.snapshot_board()
try:
    os.environ["SWARM_BOARD_DIR"] = str(TMP / "board-one")
    _m9_a = (_lib.PARKS, _lib.ATTEMPTS, _lib.LEDGER)
    os.environ["SWARM_BOARD_DIR"] = str(TMP / "board-two")
    _m9_b = (_lib.PARKS, _lib.ATTEMPTS, _lib.LEDGER)
    os.environ["SWARM_BOARD_DIR"] = ""
    _m9_empty = _lib.BLACKBOARD
    _m9_strict = all(hasattr(_lib, n) is False for n in ("NO_SUCH_ATTR", "PARK"))
finally:
    _lib.restore_board(_m9_token)
check("M9 _lib resolves board paths at access time, not at import: two env values in one "
      "process yield two boards, an EMPTY value falls back to the repo board rather than "
      "the cwd, and the compat attributes still refuse unknown names (so a typo cannot "
      "silently read None)",
      all(_x.parent == TMP / "board-one" for _x in _m9_a)
      and all(_x.parent == TMP / "board-two" for _x in _m9_b)
      and _m9_empty == _lib.ROOT / "blackboard" and _m9_strict,
      f"{_m9_a} {_m9_b} {_m9_empty}")
_m9_shadow = [k for k in ("BLACKBOARD", "LOCKS", "PARKS", "ATTEMPTS", "LEDGER", "BOARD_DIRS")
              if k in _lib.__dict__]
check("M9b no redirect leaves a SHADOW behind: a setattr-style snapshot installs a real "
      "module attribute that outranks the accessor forever, pinning the whole process (and "
      "every later child session) to one board - the live-board leak this replaces",
      not _m9_shadow, str(_m9_shadow))
