from uuid import UUID

import pytest

from app.orchestration.domain import ToolCallExecuted

SESSION_ID = UUID("8f3c2a10-5b7e-4d9a-9c1f-2e6b4a7d0c11")
TURN_ID = UUID("1d9e4b75-0a2c-4f3e-8b6d-7c5a9e1f2b33")


def _build(result_token_count: int = 42) -> ToolCallExecuted:
    return ToolCallExecuted(
        session_id=SESSION_ID,
        turn_id=TURN_ID,
        tool_name="search_documents",
        result_token_count=result_token_count,
    )


def test_construction_valid_fields_round_trip():
    event = _build(result_token_count=42)

    assert event.session_id == SESSION_ID
    assert event.turn_id == TURN_ID
    assert event.tool_name == "search_documents"
    assert event.result_token_count == 42


def test_construction_zero_result_token_count_accepted():
    event = _build(result_token_count=0)

    assert event.result_token_count == 0


def test_construction_negative_result_token_count_refused():
    with pytest.raises(ValueError):
        _build(result_token_count=-1)


def test_assignment_after_construction_refused():
    event = _build()

    with pytest.raises(AttributeError):
        event.result_token_count = 99

    assert event.result_token_count == 42
