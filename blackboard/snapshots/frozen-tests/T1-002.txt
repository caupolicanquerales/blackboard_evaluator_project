import uuid

import pytest

from app.platform.request_id import RequestIdMiddleware, request_id_var


HEADER = b"x-request-id"


class RecordingApp:
    def __init__(self) -> None:
        self.calls = 0
        self.seen_ids: list[str | None] = []

    async def __call__(self, scope, receive, send) -> None:
        self.calls += 1
        self.seen_ids.append(request_id_var.get())
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})


def _scope(headers: list[tuple[bytes, bytes]] | None = None) -> dict:
    return {"type": "http", "method": "GET", "path": "/", "headers": headers or []}


async def _noop_receive():
    return {"type": "http.request", "body": b"", "more_body": False}


async def _run(middleware, scope) -> list[dict]:
    messages: list[dict] = []

    async def send(message):
        messages.append(message)

    await middleware(scope, _noop_receive, send)
    return messages


def _response_request_id(messages: list[dict]) -> str | None:
    start = next(m for m in messages if m["type"] == "http.response.start")
    for name, value in start.get("headers", []):
        if name.lower() == HEADER:
            return value.decode()
    return None


@pytest.mark.asyncio
async def test_request_id_middleware_incoming_header_echoed_on_response() -> None:
    app = RecordingApp()
    middleware = RequestIdMiddleware(app)

    messages = await _run(middleware, _scope([(HEADER, b"abc-123")]))

    assert _response_request_id(messages) == "abc-123"


@pytest.mark.asyncio
async def test_request_id_middleware_incoming_header_visible_in_handler() -> None:
    app = RecordingApp()
    middleware = RequestIdMiddleware(app)

    await _run(middleware, _scope([(HEADER, b"abc-123")]))

    assert app.seen_ids == ["abc-123"]


@pytest.mark.asyncio
async def test_request_id_middleware_missing_header_generates_uuid4() -> None:
    app = RecordingApp()
    middleware = RequestIdMiddleware(app)

    messages = await _run(middleware, _scope())

    generated = _response_request_id(messages)
    assert generated is not None
    parsed = uuid.UUID(generated)
    assert parsed.version == 4
    assert app.seen_ids == [generated]


@pytest.mark.asyncio
async def test_request_id_middleware_downstream_called_once_per_request() -> None:
    app = RecordingApp()
    middleware = RequestIdMiddleware(app)

    await _run(middleware, _scope([(HEADER, b"abc-123")]))

    assert app.calls == 1


@pytest.mark.asyncio
async def test_request_id_middleware_variable_reset_second_request_not_first_id() -> None:
    app = RecordingApp()
    middleware = RequestIdMiddleware(app)

    await _run(middleware, _scope([(HEADER, b"first-id")]))
    second_messages = await _run(middleware, _scope())

    second_id = _response_request_id(second_messages)
    assert second_id != "first-id"
    assert app.seen_ids[1] == second_id
    assert app.seen_ids[1] != "first-id"
