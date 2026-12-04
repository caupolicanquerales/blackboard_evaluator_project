# --- M10: state-file writes are atomic (sibling tmp + os.replace): a reader can
#          never catch attempts or park mid-truncation - a killed writer used to
#          leave torn JSON that park_state() GUESSED as parked and attempts_bump()
#          silently reset to zero (the ceiling, defeated by a SIGKILL)
_atq = _lib.ATTEMPTS / "atomic.job.json"
_reads, _corrupt = [], []
_stop = threading.Event()


def _reader():
    while not _stop.is_set():
        try:
            _reads.append(json.loads(_atq.read_text(encoding="utf-8")).get("attempts"))
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            _corrupt.append("torn")


def _bumps():
    for _ in range(400):
        _lib.attempts_bump("atomic", "job")


_w = threading.Thread(target=_bumps)
_rs = [threading.Thread(target=_reader) for _ in range(3)]
_w.start()
[o.start() for o in _rs]
_w.join()
_stop.set()
[o.join() for o in _rs]
_final = json.loads(_atq.read_text(encoding="utf-8"))
check("M10 attempts_bump never exposes a torn record: every concurrent reader parse "
      f"succeeded ({len(_reads)} reads), the counter landed exact ({_final['attempts']}"
      "/400), and no .tmp litter survives",
      not _corrupt and _final["attempts"] == 400
      and not list(_lib.ATTEMPTS.glob("*.tmp")) and not list(_lib.PARKS.glob("*.tmp")),
      f"corrupt={len(_corrupt)} reads={len(_reads)} final={_final.get('attempts')}")
_lib.park("atomic", "job", {"f": "1"}, "gauntlet: atomicity")
_pq = _lib.PARKS / "atomic.job.json"
check("M10b park() lands whole: the record parses straight away (no half-written JSON "
      "for park_state to misread) and the tmp sibling is gone",
      json.loads(_pq.read_text(encoding="utf-8"))["reason"] == "gauntlet: atomicity"
      and not list(_lib.PARKS.glob("*.tmp")))
_pq.unlink()
_atq.unlink()
