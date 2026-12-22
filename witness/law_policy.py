"""law_policy - which plan verdicts may REFUSE a draft.

A refusal needs a typed or structural fact (ids, dependencies, tables, declared
fields). A verdict reached by matching words in free prose - an intent, a
`semantics` note, a strategy sentence - is a guess: it flips on a paraphrase and
assumes a language. Those verdicts are printed as advice and never block.

`SWARM_TEXT_LAWS=enforce` restores refusal (used to test the detectors)."""
import os
import sys

_noted = set()


def text_laws_enforced():
    return os.environ.get("SWARM_TEXT_LAWS", "").strip().lower() == "enforce"


def text_signal(errors, line, about=""):
    """File a prose-derived verdict: an error only under enforcement."""
    if text_laws_enforced():
        errors.append(line)
        return
    note = f"{about}: {line}" if about else str(line)
    if note not in _noted:
        _noted.add(note)
        print(f"[advice] (not blocking, no edit required) {note}", file=sys.stderr)
