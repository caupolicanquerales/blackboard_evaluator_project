# --- M: _lib mechanics under stubbed sessions ----------------------------------
(TMP / "watchme.md").write_text("v1")


_start = threading.Barrier(2)
_held = threading.Event()
_rival_skipped = threading.Event()
_outcomes = {}

class _Twin(_lib.Agent):
    role = "twin"
    max_attempts = 3

    def __init__(self):
        self.ran = []
        self.fail = True

    def wake(self):
        return ["job"]

    def facts(self, key):
        return {"seed": _lib.sha256(TMP / "watchme.md")}

    def brief(self, key):
        return "stub-message"

    def gate(self, key):
        return None if (TMP / "done.flag").is_file() else "flag not written"

    def _session(self, message, key=None):
        # HOLD the claim while the rival attempts it. Without the hold a fast first tick
        # releases before the second thread is even scheduled, the second claim is then
        # legitimately granted, and M1 reports "two sessions ran" for a law that held -
        # a load-dependent false red (seen while a parallel deep run competed for CPU).
        # The wait is bounded, so a real deadlock fails the check instead of hanging.
        _held.set()
        _rival_skipped.wait(10)
        self.ran.append(message)
        if not self.fail:
            (TMP / "done.flag").write_text("ok")
        return (True, "stub")


a, b = _Twin(), _Twin()

def _tick(name, agent):
    _start.wait()                       # both instances enter run_once together
    _outcomes[name] = agent.run_once(verbose=False)
    if not agent.ran:                   # this one found the claim held: it skipped
        _rival_skipped.set()

threads = [threading.Thread(target=_tick, args=(n, x)) for n, x in (("a", a), ("b", b))]
[o.start() for o in threads]
_held.wait(10)
[o.join(30) for o in threads]
_res = sorted(str(v) for v in _outcomes.values())
check("M1 two live instances of the SAME agent, one work key: exactly one "
      "session ran - the O_EXCL lock IS the claim, the loser skips the tick "
      "without error, retry or coordination traffic",
      len(a.ran) + len(b.ran) == 1
      and _res.count("[('job', 'busy-elsewhere')]") == 1
      and not any("parked" in r or "brief-error" in r for r in _res),
      f"a={len(a.ran)} b={len(b.ran)} outcomes={_res}")

sweep_parks()
a.ran.clear()
ticks = [a.run_once(verbose=False) for _ in range(4)]
attempts = json.loads((BOARD / "swarm-attempts" / "twin.job.json").read_text())
check("M2 a failing obligation burns exactly max_attempts sessions and parks: "
      "the ceiling is a file, so it also holds across process restarts - and "
      "the tick after the park runs NO session at all",
      attempts["attempts"] == a.max_attempts
      and (BOARD / "parked" / "twin.job.json").is_file()
      and len(a.ran) == a.max_attempts
      and ticks[-1] == [("job", "parked")],
      f"attempts={attempts} ran={len(a.ran)} last={ticks[-1]}")

(TMP / "watchme.md").write_text("v2 - the re-plan moved the bytes")
a.fail = False
before = len(a.ran)
out = a.run_once(verbose=False)
check("M3 a fact change OPENS the park by itself: the next tick runs again with "
      "a fresh attempt budget, and the satisfied gate lands DONE (§1.4's "
      "anti-storm rule, now expressed entirely as file state)",
      out == [("job", "done")] and not (BOARD / "parked" / "twin.job.json").is_file()
      and len(a.ran) == before + 1, str(out))
