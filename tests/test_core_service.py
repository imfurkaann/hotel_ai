"""The chat service keeps the API contract the frontend and the evals rely on."""

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

import backend.core.service as service_module
from backend.core.assistant import AssistantReply, Status
from backend.core.service import ChatService


@pytest.fixture
def stored(monkeypatch):
    messages = []

    async def add_message(**kwargs):
        messages.append(kwargs)
        return SimpleNamespace(id=uuid4())

    async def history(db, session_id):
        return [{"role": "user", "content": "before"}]

    async def exists(db, session_id):
        return True

    fake = SimpleNamespace(
        add_message=add_message, get_context_messages=history, session_exists=exists
    )
    monkeypatch.setattr(service_module, "SessionService", fake)
    return messages


class _Assistant:
    def __init__(self, fail=False, error="secret internals"):
        self.fail = fail
        self.error = error
        self.calls = []

    async def answer(self, message, history, now, image_url=None, **context):
        self.calls.append((message, history, image_url))
        if self.fail:
            raise RuntimeError(self.error)
        return AssistantReply(
            answer="Hi", intent="bar", needs_clarification=True,
            missing_information=["bar"], llm_calls=1, input_tokens=10,
            output_tokens=2, cost_usd=0.0001,
        )

    async def stream(self, message, history, now, image_url=None, **context):
        reply = await self.answer(message, history, now, image_url)
        yield "H"
        yield "i"
        yield reply


def test_reply_is_stored_and_returned_in_the_api_shape(stored):
    assistant = _Assistant()
    session = uuid4()

    result = asyncio.run(ChatService(assistant).process_message(None, session, "hello"))

    assert result["content"] == "Hi"
    assert (result["intent"], result["needs_clarification"]) == ("bar", True)
    assert (result["tokens_used"], result["cost_usd"]) == (12, 0.0001)
    assert result["session_id"] == str(session)
    assert [m["role"] for m in stored] == ["user", "assistant"]
    assert assistant.calls[0][1] == [{"role": "user", "content": "before"}]


def test_failure_gives_a_friendly_message_in_the_guests_language(stored):
    result = asyncio.run(
        ChatService(_Assistant(fail=True)).process_message(None, uuid4(), "Во сколько заезд?")
    )

    assert "secret internals" not in result["content"]
    assert "ресепшен" in result["content"]


def test_failure_with_braces_in_the_error_still_answers(stored):
    # Provider errors carry JSON ({'error': ...}); logging must not choke on it.
    error = "429 - {'error': {'code': 'insufficient_quota'}}"
    service = ChatService(_Assistant(fail=True, error=error))

    result = asyncio.run(service.process_message(None, uuid4(), "hello"))
    events = asyncio.run(_collect(service.process_message_stream(None, uuid4(), "hello")))

    assert result["error"] is True
    assert json.loads(events[-1])["type"] == "error"


async def _collect(stream):
    return [item async for item in stream]


def test_uploaded_image_becomes_a_data_url(stored):
    assistant = _Assistant()

    asyncio.run(ChatService(assistant).process_message(
        None, uuid4(), "", has_image=True, image_base64="QUJD"
    ))

    assert assistant.calls[0][2] == "data:image/jpeg;base64,QUJD"


def test_stream_emits_metadata_tokens_then_final(stored):
    async def collect():
        return [
            json.loads(line) async for line in
            ChatService(_Assistant()).process_message_stream(None, uuid4(), "hello")
        ]

    events = asyncio.run(collect())

    assert [event["type"] for event in events] == ["metadata", "token", "token", "final"]
    assert events[-1]["cost_usd"] == 0.0001
    assert stored[-1]["content"] == "Hi"


def test_nothing_is_written_before_the_model_answers(stored):
    class _Checking(_Assistant):
        async def answer(self, message, history, now, image_url=None, **context):
            assert stored == []
            return await super().answer(message, history, now, image_url)

    asyncio.run(ChatService(_Checking()).process_message(None, uuid4(), "hello"))

    assert [m["role"] for m in stored] == ["user", "assistant"]


def test_guest_message_is_kept_when_the_model_fails(stored):
    asyncio.run(ChatService(_Assistant(fail=True)).process_message(None, uuid4(), "hello"))

    assert [(m["role"], m["content"]) for m in stored] == [("user", "hello")]


def test_stream_tells_the_guest_what_is_being_looked_up(stored):
    class _Looking(_Assistant):
        async def stream(self, message, history, now, image_url=None, **context):
            yield Status("web")
            yield await self.answer(message, history, now)

    async def collect():
        return [json.loads(line) async for line in
                ChatService(_Looking()).process_message_stream(None, uuid4(), "Yarın konser var mı?")]

    events = asyncio.run(collect())

    assert events[1] == {"type": "status", "code": "web", "content": "İnternette aranıyor…"}
