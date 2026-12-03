"""schema_check - a dependency-free validator for the JSON-Schema SUBSET the
handoff artifacts use (the runner images have no pip, and a hand-rolled subset is
auditable law, not a dependency).

Supported keywords: type (object/array/string/integer/number/boolean), required,
properties, items, enum, pattern, minItems. Anything else in a schema is inert, so
the subset stays honest about what it checks.

Error MESSAGES copy the shapes the gates already emit ("missing keys ['duties']",
"expected object, found list"), so a schema refusal reads like a gate refusal and
nothing downstream has to learn a second vocabulary. The law functions in ddd/tasks
remain the SEMANTIC judges (cross-artifact joins, verbatim keys, closed vocabularies
that JSON Schema cannot express); schema_check owns only STRUCTURE, and
artifact_schemas.py derives from the same live constants the gates use - one
representation, enforced twice, never a third copy in a test regex.
"""
import re

_TYPES = {"object": dict, "array": list, "string": str,
          "integer": int, "number": (int, float), "boolean": bool}


def validate(schema, doc, path="$"):
    """List of human-readable violations ([] = the document conforms)."""
    errors = []
    want = schema.get("type")
    if want:
        wants = list(want) if isinstance(want, (list, tuple)) else [want]
        shaped = False
        for w in wants:
            if w == "null":
                shaped = shaped or doc is None
            else:
                py = _TYPES[w]
                shaped = shaped or (isinstance(doc, py)
                                    and not (w in ("integer", "number") and isinstance(doc, bool)))
        if not shaped:
            found = "null" if doc is None else type(doc).__name__
            return [f"{path}: expected {'/'.join(wants)}, found {found}"]
    if isinstance(doc, dict):
        missing = [k for k in schema.get("required", ()) if k not in doc]
        if missing:
            errors.append(f"{path}: missing keys {missing}")
        for key, sub in (schema.get("properties") or {}).items():
            if key in doc:
                errors.extend(validate(sub, doc[key], f"{path}.{key}"))
    if isinstance(doc, list):
        if "minItems" in schema and len(doc) < schema["minItems"]:
            errors.append(f"{path}: at least {schema['minItems']} item(s) required, "
                          f"found {len(doc)}")
        items = schema.get("items")
        if items:
            for i, value in enumerate(doc):
                errors.extend(validate(items, value, f"{path}[{i}]"))
    if "enum" in schema and doc not in schema["enum"]:
        errors.append(f"{path}: {doc!r} must be one of {list(schema['enum'])}")
    if "pattern" in schema and isinstance(doc, str):
        if not re.search(schema["pattern"], doc):
            errors.append(f"{path}: {doc!r} does not match {schema['pattern']!r}")
    return errors


def clean(schema, doc):
    return validate(schema, doc) == []
