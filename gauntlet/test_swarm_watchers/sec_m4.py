# --- M4: the stale-lock takeover is race-free. A lock file carries a creation
#         TOKEN; a steal needs the O_EXCL takeover marker for THAT token, and the
#         post-marker re-read refuses to delete bytes the stealer never observed.
#         (The old sequence let two watchers waking on one dead lock unlink each
#         other's fresh claim and BOTH believe they hold it.)
_lk = _lib.LOCKS / "twin3.job.lock"
_stale = {"pid": 999998, "token": "cafebabe000011112222333344445555", "at": 0, "ttl": 1}
_lk.write_text(json.dumps(_stale), encoding="utf-8")
os.utime(_lk, (0, 0))
_got = _lib.claim("twin3", "job", ttl=60)
_rec = json.loads(_got.read_text(encoding="utf-8")) if _got else {}
check("M4 a stale lock is stolen once: the takeover writes a fresh unique token and "
      "this pid, and a second claim on that fresh lock finds nothing to steal",
      _got is not None and _rec.get("token") and _rec["token"] != _stale["token"]
      and _rec.get("pid") == os.getpid()
      and _lib.claim("twin3", "job", ttl=60) is None, str(_rec)[:120])
if _got is not None:
    _lib.release(_got)
# a rival that won the takeover marker first: this watcher skips the tick AND
# leaves the observed lock alone - it may not plow through a live takeover
_lk.write_text(json.dumps(_stale), encoding="utf-8")
os.utime(_lk, (0, 0))
_marker = _lib.LOCKS / f"twin3.job.{_stale['token']}.takeover"
_marker.touch()
_rival = _lib.claim("twin3", "job", ttl=60)
check("M4b while a rival owns the takeover marker for the stale generation, claim "
      "REFUSES without unlinking anything: the double-kill of the fresh lock is gone",
      _rival is None and _lk.is_file())
_marker.unlink()
_lk.unlink(missing_ok=True)
