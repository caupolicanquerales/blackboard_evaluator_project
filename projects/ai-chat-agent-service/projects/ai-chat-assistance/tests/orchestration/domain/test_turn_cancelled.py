from uuid import UUID, uuid4

import pytest

from app.orchestration.domain import TurnCancelled


def _turn_cancelled(
    session_id: UUID | None = None,
    turn_id: UUID | None = None,
    partial_reply: str = "The answer begins with",
    token_count: int = 7,
) -> TurnCancelled:
    return TurnCancelled(
        session_id=session_id if session_id is not None else uuid4(),
        turn_id=turn_id if turn_id is not None else uuid4(),
        partial_reply=partial_reply,
        token_count=token_count,
    )


def test_turn_cancelled_construction_keeps_session_and_turn_ids() -> None:
    session_id = uuid4()
    turn_id = uuid4()

    event = _turn_cancelled(session_id=session_id, turn_id=turn_id)

    assert event.session_id == session_id
    assert event.turn_id == turn_id


def test_turn_cancelled_construction_keeps_partial_reply_unchanged() -> None:
    partial_reply = "The answer begins with   a partial  sentence"

    event = _turn_cancelled(partial_reply=partial_reply)

    assert event.partial_reply == partial_reply


def test_turn_cancelled_construction_keeps_token_count_unchanged() -> None:
    event = _turn_cancelled(token_count=42)

    assert event.token_count == 42


def test_turn_cancelled_construction_zero_token_count_accepted() -> None:
    event = _turn_cancelled(token_count=0)

    assert event.token_count == 0


def test_turn_cancelled_construction_negative_token_count_refused() -> None:
    with pytest.raises(ValueError):
        _turn_cancelled(token_count=-1)


def test_turn_cancelled_assignment_partial_reply_refused() -> None:
    event = _turn_cancelled(partial_reply="original text")

    with pytest.raises((AttributeError, TypeError, ValueError)):
        event.partial_reply = "rewritten text"  # type: ignore[misc]

    assert event.partial_reply == "original text"


def test_turn_cancelled_assignment_token_count_refused() -> None:
    event = _turn_cancelled(token_count=5)

    with pytest.raises((AttributeError, TypeError, ValueError)):
        event.token_count = 9  # type: ignore[misc]

    assert event.token_count == 5
