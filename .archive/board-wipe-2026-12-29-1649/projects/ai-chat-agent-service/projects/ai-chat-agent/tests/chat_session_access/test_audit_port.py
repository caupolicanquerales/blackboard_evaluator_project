from datetime import datetime, timezone

import pytest

from app.chat_session_access import AuditPort


class RecordingAuditPort(AuditPort):
    def __init__(self) -> None:
        self.records: list[dict[str, object]] = []

    async def append(
        self, actor: str, action: str, outcome: str, timestamp: datetime
    ) -> None:
        self.records.append(
            {
                "actor": actor,
                "action": action,
                "outcome": outcome,
                "timestamp": timestamp,
            }
        )


@pytest.mark.asyncio
async def test_append_single_call_captures_actor_action_outcome_and_timestamp() -> None:
    port = RecordingAuditPort()
    occurred_at = datetime(2026, 1, 15, 10, 30, tzinfo=timezone.utc)

    await port.append("user-42", "session.read", "allowed", occurred_at)

    assert len(port.records) == 1
    record = port.records[0]
    assert record["actor"] == "user-42"
    assert record["action"] == "session.read"
    assert record["outcome"] == "allowed"
    assert record["timestamp"] == occurred_at


@pytest.mark.asyncio
async def test_append_returns_none() -> None:
    port = RecordingAuditPort()
    occurred_at = datetime(2026, 1, 15, 10, 30, tzinfo=timezone.utc)

    result = await port.append("user-42", "session.read", "allowed", occurred_at)

    assert result is None


@pytest.mark.asyncio
async def test_append_multiple_calls_preserves_call_order() -> None:
    port = RecordingAuditPort()
    first_at = datetime(2026, 1, 15, 10, 30, tzinfo=timezone.utc)
    second_at = datetime(2026, 1, 15, 10, 31, tzinfo=timezone.utc)

    await port.append("user-1", "session.open", "allowed", first_at)
    await port.append("user-2", "session.close", "denied", second_at)

    assert [r["actor"] for r in port.records] == ["user-1", "user-2"]
    assert [r["action"] for r in port.records] == ["session.open", "session.close"]
    assert [r["outcome"] for r in port.records] == ["allowed", "denied"]
    assert [r["timestamp"] for r in port.records] == [first_at, second_at]
