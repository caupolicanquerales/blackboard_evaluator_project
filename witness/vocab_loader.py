"""vocab_loader: reads the closed vocabularies from each strategy skill's
references/vocab.json. The JSON file is the single source; the Python constants and the
rendered skill carriers are derived from it. Fails loudly on a missing file, a missing key,
or a malformed entry - a silent fallback would let the two copies drift again."""
import json

import settings

_CACHE = {}

_ROOT = settings.SKILLS_DIR / "architect-practices"


def _path(skill):
    return _ROOT / f"{skill}-strategy" / "references" / "vocab.json"


def load(skill):
    """Return the parsed vocab.json for skill ('security' | 'performance' | 'ai')."""
    if skill not in _CACHE:
        path = _path(skill)
        if not path.is_file():
            raise FileNotFoundError(f"vocab.json missing for {skill}-strategy: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{path}: top level must be an object")
        _CACHE[skill] = data
    return _CACHE[skill]


def rel_path(skill, key):
    """A skills-dir-relative path value (carrier / mapping_table) as a repo-relative path."""
    data = load(skill)
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise KeyError(f"{skill}-strategy vocab.json has no path key {key!r}")
    if not (settings.SKILLS_DIR / value).is_file():
        raise FileNotFoundError(f"{skill}-strategy vocab.json {key!r} -> missing {value}")
    return f"{settings.SKILLS_REL}/{value}"


def tokens(skill):
    """The closed capability-token set for skill."""
    return frozenset(get(skill, "capability_tokens"))


def get(skill, key):
    """Return the tuple of closed values under key; refuse a missing or malformed key."""
    data = load(skill)
    if key not in data:
        raise KeyError(f"{skill}-strategy vocab.json has no key {key!r}")
    values = data[key]
    if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
        raise ValueError(f"{skill}-strategy vocab.json key {key!r} must be a list of strings")
    if len(set(values)) != len(values):
        raise ValueError(f"{skill}-strategy vocab.json key {key!r} has duplicates")
    return tuple(values)
