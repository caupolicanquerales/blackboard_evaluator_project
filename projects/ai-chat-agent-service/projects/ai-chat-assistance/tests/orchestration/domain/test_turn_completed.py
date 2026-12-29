from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest

from app.orchestration.domain.turn_completed import TurnCompleted


SESSION_ID = UUID("11111111-1111-4111-8111-111111111111")
TURN_ID = UUID("22222222-2222-4222-8222-222222222222")
REPLY = "Full assistant reply for the completed turn."
TOKEN_COUNT = 42


def build_turn_completed(token_count: int = TOKEN_COUNT) -> TurnCompleted:
    return TurnCompleted(
        session_id=SESSION_ID,
        turn_id=TURN_ID,
        reply=REPLY,
        token_count=token_count,
    )


def test_turn_completed_session_id_round_trips_unchanged():
    event = build_turn_completed()

    assert event.session_id == SESSION_ID


def test_turn_completed_turn_id_round_trips_unchanged():
    event = build_turn_completed()

    assert event.turn_id == TURN_ID


def test_turn_completed_reply_round_trips_unchanged():
    event = build_turn_completed()

    assert event.reply == REPLY


def test_turn_completed_token_count_round_trips_unchanged():
    event = build_turn_completed()

    assert event.token_count == TOKEN_COUNT


def test_turn_completed_negative_token_count_is_refused():
    with pytest.raises(ValueError):
        build_turn_completed(token_count=-1)


def test_turn_completed_reply_assignment_is_refused():
    event = build_turn_completed()

    with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
        event.reply = "tampered reply"


def test_turn_completed_token_count_assignment_is_refused():
    event = build_turn_completed()

    with pytest.raises((FrozenInstanceError, AttributeError, TypeError)):
        event.token_count = 0
