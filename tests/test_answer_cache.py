"""A frequent first question is answered again without a model call."""

import asyncio
import json
from uuid import uuid4

from backend.core.assistant import AssistantReply
from backend.core.service import ChatService
from tests.test_core_service import stored  # noqa: F401  (fixture)


class _Cache(dict):
    async def get(self, key):
        return dict.get(self, key)

    async def set(self, key, value, ttl=None):
        self[key] = value


class _Assistant:
    model = "gpt-6-luna"

    def __init__(self, **reply):
        self.reply = reply
        self.calls = 0

    async def knowledge(self, now):
        return "FACTS", "open"

    async def answer(self, message, history, now, image_url=None, **context):
        self.calls += 1
        return AssistantReply(answer="Pool closes at 19:00", **self.reply)


def _ask(service, message):
    return service.process_message(None, None, message)


def _service(monkeypatch, assistant, cache):
    async def begin(self, db, session_id, message, *rest):
        return uuid4(), message, [], None

    monkeypatch.setattr(ChatService, "_begin", begin)
    return ChatService(assistant, cache=cache)


def test_a_cacheable_answer_costs_nothing_the_second_time(stored, monkeypatch):  # noqa: F811
    assistant = _Assistant(cacheable=True, cost_usd=0.001, llm_calls=1)
    service = _service(monkeypatch, assistant, _Cache())

    async def twice():
        return await _ask(service, "Havuz kaçta kapanıyor?"), await _ask(service, "havuz kaçta  kapanıyor?")

    first, second = asyncio.run(twice())

    assert assistant.calls == 1
    assert second["content"] == first["content"] and second["cost_usd"] == 0


def test_answers_that_depend_on_the_moment_or_a_tool_are_not_cached(stored, monkeypatch):  # noqa: F811
    for reply in ({"cacheable": False}, {"cacheable": True, "used_web": True},
                  {"cacheable": True, "used_reservation": True}):
        assistant = _Assistant(**reply)
        service = _service(monkeypatch, assistant, _Cache())

        async def twice():
            await _ask(service, "q")
            await _ask(service, "q")

        asyncio.run(twice())

        assert assistant.calls == 2, reply
