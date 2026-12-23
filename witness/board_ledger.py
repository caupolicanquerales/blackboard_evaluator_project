"""board_ledger - the ONE writer of `ledger/swarm.jsonl`, plus the planning-refusal
records: which law refused which context, at which tier and repair round."""
import fcntl
import json
import re
import threading
import time

import settings

_writer = None
_LAW_OF = {}
repair_round = None    # set by the wave while it re-judges a repaired draft


def append(directory, event, role=None, key=None, **fields):
    """One JSON line per transition, serialized under a LOCK_EX flock."""
    global _writer
    line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event,
            "role": role, "key": str(key) if key is not None else None}
    line.update({k: v for k, v in fields.items() if v is not None})
    record = json.dumps(line, ensure_ascii=False) + "\n"
    with open(directory / "swarm.jsonl", "a", encoding="utf-8") as fh:
        # a signal handler interrupting a write on this thread must not wait on its own lock
        nested = _writer == threading.get_ident()
        if not nested:
            fcntl.flock(fh, fcntl.LOCK_EX)
            _writer = threading.get_ident()
        try:
            fh.write(record)
            fh.flush()
        finally:
            if not nested:
                _writer = None
                fcntl.flock(fh, fcntl.LOCK_UN)


def tag(law, line):
    """Remember which law produced a refusal line."""
    _LAW_OF[str(line).split("\n", 1)[0]] = law


def retag(raw, formatted):
    """A gate may re-spell a refusal line; its law follows it."""
    head = str(raw).split("\n", 1)[0]
    if head in _LAW_OF:
        tag(_LAW_OF[head], formatted)


def rule_id(line):
    head = str(line).split("\n", 1)[0]
    law = _LAW_OF.get(head, "unclassified")
    marker = re.search(r"\brule \((\w+)\)", str(line))
    return f"{law}:{marker.group(1)}" if marker else law


def refusals(slug, context, tier, lines):
    """One ledger line per refusal of a domain that has a strategy on this board, written
    beside it (a redirected world keeps its own). Never fails the gate that reports it."""
    try:
        if not (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").is_file():
            return
        directory = settings.COMPLETE_DIR.parent / "ledger"
        directory.mkdir(parents=True, exist_ok=True)
        for line in lines:
            append(directory, "plan-refusal", key=slug,
                   context=context, tier=tier, repair_round=repair_round,
                   rule=rule_id(line), note=str(line)[:400])
    except OSError as exc:
        print(f"[ledger] plan refusal not recorded: {exc}")
