"""typed_fields - typed task fields and the structured refusal line.

`Refusal` is the structured `(pointer, message)` form of a refusal line. It IS a `str`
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


def hints_of(record):
    hints = record.get("ast_hints") if isinstance(record, dict) else None
    return hints if isinstance(hints, dict) else {}


def typed_list(record, key):
    value = hints_of(record).get(key)
    return value if isinstance(value, list) else []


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
