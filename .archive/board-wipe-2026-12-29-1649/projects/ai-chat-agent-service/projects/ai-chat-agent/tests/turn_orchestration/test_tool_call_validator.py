import pytest

from app.turn_orchestration import parse_tool_call


def test_parse_tool_call_emptyMapping_raisesValueError():
    raw: dict[str, object] = {}

    with pytest.raises(ValueError):
        parse_tool_call(raw)
