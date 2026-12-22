"""typed_fields - dual-read helpers: typed task/strategy fields beside the prose they
replace.

Every gate that used to infer a fact from English (a file named in an intent, a cross-owner
case in a test intent, a T1/T2 pair by id suffix, a mechanism promised in a sentence) now asks
for the TYPED field first. Only when the field is absent does the prose regex answer, and then
the gate prints `[legacy-prose] <rule>: <what answered>` so the board's remaining gen-1 drafts
are visible (`watchers/board.py migrate-typed` upgrades them at zero billing). Both spellings
reach the same verdict; a claim neither spelling makes is refused as before.

`Refusal` is the structured `(pointer, message)` form of a rule's refusal line. It IS a `str`
(the legacy `pointer: message` line, so every existing consumer keeps working) and also
unpacks as a tuple through `.as_tuple()`; `normalize()` accepts either shape.
"""
import re


class Refusal(str):
    """One refusal: the `pointer` names the offending record/field, `message` the demand.
    `explicit` is True when a rule stated the pointer itself (`ERR [pointer]: message`),
    False when it was parsed off a legacy line (the text then renders exactly as before)."""
    def __new__(cls, pointer, message, explicit=True):
        obj = super().__new__(cls, f"{pointer}: {message}")
        obj.pointer = str(pointer)
        obj.message = str(message)
        obj.explicit = explicit
        return obj

    @classmethod
    def from_line(cls, line):
        """Structure a legacy `pointer: message` line WITHOUT changing its text."""
        match = re.match(r"^([^\n:]{1,110}):([\s\S]*)$", str(line))
        obj = str.__new__(cls, str(line))
        obj.pointer = match.group(1).strip() if match else ""
        obj.message = match.group(2).strip() if match else str(line)
        obj.explicit = False
        return obj

    def as_tuple(self):
        return (self.pointer, self.message)


def normalize(entry):
    """(pointer, message) for a Refusal, a 2-tuple or a plain line (pointer parsed off the
    `pointer: message` shape, '' when the line carries none)."""
    if isinstance(entry, Refusal):
        return entry.as_tuple()
    if isinstance(entry, (tuple, list)) and len(entry) == 2:
        return (str(entry[0]), str(entry[1]))
    text = str(entry)
    match = re.match(r"^([^\n:]{1,110}):([\s\S]*)$", text)
    return (match.group(1).strip(), match.group(2).strip()) if match else ("", text)


def as_line(entry):
    """The `ERR [pointer]: message` line of one structured refusal; a plain string is
    returned unchanged (the string fallback)."""
    if isinstance(entry, str) and not (isinstance(entry, Refusal) and entry.explicit):
        return str(entry)
    pointer, message = normalize(entry)
    return f"ERR [{pointer}]: {message}" if pointer else message


def legacy_prose(rule, detail=""):
    """The one fallback log line: a gate was satisfied (or judged) by PROSE alone."""
    print(f"[legacy-prose] {rule}: {detail}".rstrip(": "))


def hints_of(record):
    hints = record.get("ast_hints") if isinstance(record, dict) else None
    return hints if isinstance(hints, dict) else {}


def typed_list(record, key):
    value = hints_of(record).get(key)
    return value if isinstance(value, list) else []


def norm_path(path):
    """Path equality form: slashes, case and a leading ./ are not identity."""
    text = str(path or "").replace("\\", "/")
    while text.startswith(("./", "/")):
        text = text[2:] if text.startswith("./") else text[1:]
    return text.lower()


def pair_of(unit, by_id, by_suffix=None):
    """The T1 record a T2/T3 unit is paired with: the typed `pairs` id first, the id suffix
    second (`by_suffix` maps '<num>' -> {'T1': record, ...}; built from `by_id` when absent)."""
    ref = str(unit.get("pairs") or "").strip()
    if ref and ref in by_id:
        return by_id[ref]
    num = str(unit.get("id", "")).rsplit("-", 1)[-1]
    if by_suffix is None:
        by_suffix = {}
        for ident, record in by_id.items():
            mark = str(ident).rsplit("-", 1)
            if len(mark) == 2 and mark[1].isdigit():
                by_suffix.setdefault(mark[1], {})[mark[0]] = record
    return (by_suffix.get(num) or {}).get("T1")


def schema_gen(batch):
    """2 when any record of a draft carries a typed field, else 1 (prose-only)."""
    import settings
    for task in batch if isinstance(batch, list) else []:
        if not isinstance(task, dict):
            continue
        if task.get("pairs") or task.get("kind") == "integration":
            return settings.SCHEMA_GEN_TYPED
        hints = hints_of(task)
        if any(hints.get(k) for k in ("test_rows", "files", "security", "installs")):
            return settings.SCHEMA_GEN_TYPED
    return settings.SCHEMA_GEN_PROSE
