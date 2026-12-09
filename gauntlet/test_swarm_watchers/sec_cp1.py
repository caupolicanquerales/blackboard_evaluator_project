# --- CP1-CP5 (M2): park/attempt correctness. A park reason is stored intact, a brief()
#     exception loop parks at max_attempts, a session that mutates its own hashed inputs
#     stays parked (facts are read AFTER the session), a crash burns no attempt and
#     repeated stale-lock crashes park the key.
class _CpAgent(_lib.Agent):
    role = "twincp"
    max_attempts = 1

    def __init__(self, key="job", brief_error=False, mutate=None, crash=False, reason="x"):
        self.key, self.brief_error, self.mutate = key, brief_error, mutate
        self.crash, self.reason = crash, reason
        self.sessions = 0

    def wake(self):
        return [self.key]

    def facts(self, key):
        f = TMP / "cp-facts.txt"
        return {"f": _lib.sha256_text(f.read_text() if f.is_file() else "")}

    def brief(self, key):
        if self.brief_error:
            raise RuntimeError("boom")
        return "m"

    def gate(self, key):
        return None

    def _session(self, message, key=None):
        self.sessions += 1
        if self.crash:
            raise KeyboardInterrupt("simulated death")
        if self.mutate:
            (TMP / "cp-facts.txt").write_text(self.mutate)
        return (False, self.reason)


def _cp_clean(role="twincp"):
    for d in (_lib.PARKS, _lib.ATTEMPTS, _lib.LOCKS):
        for f in d.glob(f"{role}.*"):
            f.unlink()
    (TMP / "cp-facts.txt").unlink(missing_ok=True)


_cp_clean()
_long = "r" * 1200
_a = _CpAgent(reason=_long)
_a.run_once(verbose=False)
_pk = json.loads((_lib.PARKS / "twincp.job.json").read_text())
check("CP1 a 1,200-char park reason is stored intact (no [:600] cut; the 1,800 cap is park()'s)",
      _long in _pk["reason"] and len(_pk["reason"]) >= 1200, len(_pk["reason"]))
_cp_clean()

_a = _CpAgent(brief_error=True)
_a.max_attempts = 3
_outs = [_a.run_once(verbose=False)[0][1] for _ in range(3)]
_pk = (_lib.PARKS / "twincp.job.json")
check("CP2 a brief() exception loop parks at max_attempts with 'brief-error: <exc>' instead of "
      "storming the ledger forever",
      _outs[:2] == ["brief-error: boom"] * 2 and _outs[2] == "parked" and _pk.is_file()
      and "brief-error: boom" in json.loads(_pk.read_text())["reason"], _outs)
_cp_clean()

_a = _CpAgent(mutate="changed-by-session")
_o1 = _a.run_once(verbose=False)
_o2 = _a.run_once(verbose=False)
check("CP3 a session that mutates its own hashed inputs stays parked (the park records the "
      "facts AFTER the session; the old pre-session facts self-unparked a failed wave)",
      _o1 == [("job", "parked")] and _o2 == [("job", "parked")] and _a.sessions == 1,
      (_o1, _o2, _a.sessions))
_cp_clean()

_a = _CpAgent(crash=True)
_a.max_attempts = 3
_ran = []
for _i in range(5):
    try:
        _ran.append(_a.run_once(verbose=False)[0][1])
    except KeyboardInterrupt:
        _ran.append("crashed")
        for _l in _lib.LOCKS.glob("twincp.job.lock"):
            _l.unlink()   # the stale-lock takeover a dead holder's ttl would have allowed
_att = json.loads((_lib.ATTEMPTS / "twincp.job.json").read_text())
check("CP4 a crashed session burns NO attempt (attempts count outcomes, not claims)",
      _att["attempts"] == 0 and _att.get("inflight"), _att)
check("CP5 after 3 stale-lock crashes the key parks (a 4th claim bills nothing)",
      _ran[:3] == ["crashed"] * 3 and _ran[3] == "parked" and _a.sessions == 3
      and "stale-lock-crashes" in json.loads((_lib.PARKS / "twincp.job.json").read_text())["reason"],
      (_ran, _a.sessions))
_cp_clean()
