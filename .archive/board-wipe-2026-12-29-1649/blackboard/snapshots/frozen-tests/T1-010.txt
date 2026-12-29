from collections.abc import Mapping

from app.chat_session_access import RedactionPort

MASK = "***"
MASKED_KEYS = frozenset({"email"})


class ConformingRedactionFake:
    def redact(self, fields: Mapping[str, object]) -> dict[str, object]:
        return {key: (MASK if key in MASKED_KEYS else value) for key, value in fields.items()}


def test_redact_masked_field_returns_masked_value():
    port: RedactionPort = ConformingRedactionFake()
    fields = {"email": "ana@example.com", "name": "Ana"}

    result = port.redact(fields)

    assert result["email"] == MASK
    assert result["name"] == "Ana"


def test_redact_input_mapping_unmodified_after_call():
    port: RedactionPort = ConformingRedactionFake()
    fields = {"email": "ana@example.com", "name": "Ana"}
    snapshot = dict(fields)

    port.redact(fields)

    assert fields == snapshot


def test_redact_returns_new_mapping_not_input_instance():
    port: RedactionPort = ConformingRedactionFake()
    fields = {"email": "ana@example.com", "name": "Ana"}

    result = port.redact(fields)

    assert isinstance(result, dict)
    assert result is not fields
