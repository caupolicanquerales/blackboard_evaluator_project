"""The engine and its suite state rules, never the history that produced them."""
import io
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# a calendar date or a seed number inside a comment or a prose string; fixture data
# (timestamps, file names) has no whitespace around it and stays lawful
HISTORY = re.compile(r"\b20\d\d-[01]\d-[0-3]\d\b|\bseed[- ]00\d\b", re.I)


def _history_lines(path):
    tokens = tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline)
    for tok in tokens:
        prose = tok.type == tokenize.COMMENT or (
            tok.type == tokenize.STRING and len(tok.string.split()) > 2
            and "generated_at" not in tok.line and "source_description" not in tok.line
            and ".dumpstream" not in tok.line and "Created at" not in tok.line)
        if prose and HISTORY.search(tok.string):
            yield f"{path.relative_to(ROOT)}:{tok.start[0]}"


def test_no_history_in_engine_or_suite_prose(engine_world):
    offenders = [line for folder in ("witness", "gauntlet")
                 for path in sorted((ROOT / folder).rglob("*.py"))
                 if "__pycache__" not in path.parts and path != Path(__file__).resolve()
                 for line in _history_lines(path)]
    assert not offenders, "move dates and seed numbers to a process report: " + ", ".join(offenders)
