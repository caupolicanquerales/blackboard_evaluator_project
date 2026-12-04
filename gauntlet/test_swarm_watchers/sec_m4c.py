# --- M4c/M4d: the silent-skip fix (2026-12-04 live: the mapping watcher waited on a
#         dead holder's ttl for 13 minutes with an EMPTY log - indistinguishable from
#         a broken or hung process, because the generic busy path printed nothing).
#         A lock wait is a waiting STATE: it announces itself once per reason and
#         closes once on takeover, exactly like every other waiting line in the engine.
class _Waiter(_lib.Agent):
    role = "twin4"

    def __init__(self):
        self.ran = []

    def wake(self):
        return ["job"]

    def facts(self, key):
        return {"stub": _lib.sha256_text("waiter")}

    def brief(self, key):
        return "stub-message"

    def gate(self, key):
        return None

    def _session(self, message, key=None):
        self.ran.append(message)
        return (True, "stub")

_w4 = _lib.LOCKS / "twin4.job.lock"
_w4.write_text(json.dumps({"pid": os.getpid(), "token": "livegen00001",
                           "at": 0, "ttl": 1080}), encoding="utf-8")
_w = _Waiter()
_buf = io.StringIO()
with contextlib.redirect_stdout(_buf):
    _r1 = _w.run_once(verbose=False)
    _r2 = _w.run_once(verbose=False)
_waits = [x for x in _buf.getvalue().splitlines() if "waiting (nothing billed)" in x]
check("M4c a LIVE holder's lock: the skipped tick says so exactly ONCE across ticks "
      "(the age moves, the reason does not), bills nothing and runs no session - the "
      "generic busy path is no longer silence",
      _r1 == [("job", "busy-elsewhere")] and _r2 == [("job", "busy-elsewhere")]
      and len(_waits) == 1 and "twin4.job" in _waits[0]
      and not _w.ran, _buf.getvalue()[:220])
_lib.release(_w4)
_buf2 = io.StringIO()
with contextlib.redirect_stdout(_buf2):
    _r3 = _w.run_once(verbose=False)
_txt2 = _buf2.getvalue()
check("M4d the takeover after release prints exactly one clear line and runs the "
      "session - the wait bookend closes (verbose=False keeps DONE silent)",
      _r3 == [("job", "done")] and len(_txt2.splitlines()) == 1
      and "wait cleared" in _txt2 and len(_w.ran) == 1, _txt2[:200])
(TMP / "done.flag").unlink(missing_ok=True)
(BOARD / "swarm-attempts" / "twin4.job.json").unlink(missing_ok=True)
