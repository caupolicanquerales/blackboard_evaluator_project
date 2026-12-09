# --- CP6-CP9 (M2): PID + heartbeat locks and cross-plane exclusion.
import locks as _wl  # noqa: E402  (witness/locks.py, on the path via _lib)


def _cp_lock(name, pid, heartbeat, age=5000, ttl=10):
    p = _lib.LOCKS / f"{name}.lock"
    body = {"pid": pid, "token": f"tok{name}", "at": 0, "ttl": ttl}
    if heartbeat is not None:
        body["heartbeat"] = heartbeat
    p.write_text(json.dumps(body), encoding="utf-8")
    old = __import__("time").time() - age
    os.utime(p, (old, old))
    return p


_dead = subprocess.Popen([sys.executable, "-c", "pass"])
_dead.wait()
_now = __import__("time").time()

_cp_lock("twincp6.k", os.getpid(), _now)
_got = _lib.claim("twincp6", "k", ttl=10)
check("CP6 a live PID with a fresh heartbeat is NEVER stolen, however far past ttl",
      _got is None and _wl.lock_verdict(_lib.LOCKS / "twincp6.k.lock")[0] == "live")

_cp_lock("twincp7.k", _dead.pid, None)
_got7 = _lib.claim("twincp7", "k", ttl=10)
check("CP7 a dead-PID (and a heartbeat-less legacy) lock past ttl is stolen",
      _got7 is not None)
_lib.release(_got7)
_cp_lock("twincp7.j", os.getpid(), None)
_got7b = _lib.claim("twincp7", "j", ttl=10)
check("CP7b a legacy lock without heartbeat keeps the TTL-only rule", _got7b is not None)
_lib.release(_got7b)

_held = _lib.claim("agent-container", "cpslug", ttl=300)
with _wl.claimed([("agent-container", "cpslug")], 300) as _busy:
    _contend = _busy
_lib.release(_held)
with _wl.claimed([("agent-container", "cpslug"), ("agent-planner-architect", "cpslug")],
                 300) as _free:
    _both = sorted(p.name for p in _lib.LOCKS.glob("*cpslug.lock"))
check("CP8 the drain/planner wrapper and a watcher contend cleanly: busy while the watcher "
      "holds the key, all-or-nothing claims otherwise, released afterwards",
      _contend == "agent-container.cpslug" and _free is None and len(_both) == 2
      and not list(_lib.LOCKS.glob("*cpslug.lock")), (_contend, _free, _both))

_cp_lock("twincp9.a", os.getpid(), _now)
_cp_lock("twincp9.b", _dead.pid, None)
import importlib.util as _iu  # noqa: E402
_spec = _iu.spec_from_file_location("doctor_cp", REPO / "watchers" / "doctor.py")
_doc = _iu.module_from_spec(_spec)
_spec.loader.exec_module(_doc)
_buf = io.StringIO()
with contextlib.redirect_stdout(_buf):
    _doc._locks_and_parks()
_out = _buf.getvalue()
_la = [l for l in _out.splitlines() if "twincp9.a.lock" in l][0]
_lb = [l for l in _out.splitlines() if "twincp9.b.lock" in l][0]
check("CP9 doctor's lock verdict is claim()'s own: live heartbeat reads LIVE, a dead past-ttl "
      "holder reads STEALABLE NOW",
      "LIVE" in _la and "STEALABLE NOW" in _lb, (_la, _lb))
for _cp_lk in _lib.LOCKS.glob("twincp*.lock"):
    _cp_lk.unlink()
