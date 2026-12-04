"""_lib facts: the sha256 digests the park/fact machinery compares - over files
and over bytes that are not files (derived board state)."""
import hashlib
from pathlib import Path


def sha256(path):
    p = Path(path)
    if not p.is_file():
        return "missing"
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def sha256_text(text):
    """The same digest over bytes that are not a file (queue state, records):
    facts() must be able to hash derived inputs, not only on-disk artifacts."""
    import hashlib
    return "sha256:" + hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def facts_of(paths):
    return {str(p): sha256(p) for p in paths}
