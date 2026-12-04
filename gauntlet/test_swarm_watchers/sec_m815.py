# --- M8: board --emit refuses a cross-agent id collision CLEANLY and NAMES the
#         next free id: the brief computes NEXT FREE T0 ID before the session runs,
#         so a racing agent may have taken it - the retry must not re-derive blind
import task_queue  # noqa: E402  (the law tree is on sys.path via _lib)
_dup_src = sorted((BOARD / "queue").glob("T0-*.json"))[0]
_dup = json.loads(_dup_src.read_text(encoding="utf-8"))
(TMP / "colliding-draft.json").write_text(json.dumps([_dup]), encoding="utf-8")
_reason = task_queue.emit_tasks([str(TMP / "colliding-draft.json")]) or ""
_m = re.search(r"renumber this task to (T\d-\d{3})", _reason)
check("M8 an emit against a taken id is refused with the exact next free id, free "
      "on the board (collision -> clean retry, never a silent double-write)",
      bool(_reason) and _dup["id"] in _reason and _m is not None
      and _m.group(1) not in task_queue.load_index(), _reason[:220])
