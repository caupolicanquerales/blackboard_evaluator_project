# --- M9: the ledger append is serialized under a flock: two watchers finishing the
#         same instant land WHOLE lines, never interleaved halves (this file IS the
#         observability - a corrupt line is a lost transition)
_led = BOARD / "ledger" / "swarm.jsonl"
_before = len(_led.read_text(encoding="utf-8").splitlines()) if _led.is_file() else 0


def _spam(tag):
    for i in range(120):
        _lib.ledger("gauntlet-spam", role="spam", key=tag, note=("x" * 300) + f"#{i}")


_threads = [threading.Thread(target=_spam, args=(_t,)) for _t in ("A", "B")]
[o.start() for o in _threads]
[o.join() for o in _threads]
_bad = 0
for _ln in _led.read_text(encoding="utf-8").splitlines()[_before:]:
    try:
        _rec9 = json.loads(_ln)
        if _rec9.get("event") != "gauntlet-spam" or not str(_rec9.get("note", "")).startswith("xxx"):
            _bad += 1
    except json.JSONDecodeError:
        _bad += 1
check("M9 concurrent ledger appends never interleave: 240 fat lines from two "
      "writers land 240 parseable records",
      _bad == 0, f"{_bad} corrupt line(s)")
