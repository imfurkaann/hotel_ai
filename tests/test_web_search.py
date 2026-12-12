"""Web search is paid per call: cached for an hour and limited per conversation."""

import asyncio
from types import SimpleNamespace

from backend.core.web_search import WebSearch


class _Cache:
    def __init__(self):
        self.data = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ttl=None):
        self.data[key] = value


class _Client:
    def __init__(self, fail=False):
        self.requests = []
        self.fail = fail
        self.responses = SimpleNamespace(create=self._create)

    async def _create(self, **request):
        self.requests.append(request)
        if self.fail:
            raise RuntimeError("down")
        return SimpleNamespace(output_text="KA07 bus", usage=SimpleNamespace(
            input_tokens=8000, output_tokens=100,
            input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0)))


def _search(client, limit=5, domains=()):
    return WebSearch(client, "gpt-6-luna", city="Kemer", domains=list(domains),
                     daily_limit=limit, cache=_Cache())


def test_same_question_is_paid_once():
    client = _Client()
    search = _search(client, domains=["antalya.bel.tr"])

    async def twice():
        return (await search("Antalya bus", "s1"), await search("  antalya BUS ", "s2"))

    (first, first_cost), (second, second_cost) = asyncio.run(twice())

    assert first == second == {"result": "KA07 bus"}
    assert first_cost > 0.01 and second_cost == 0 and len(client.requests) == 1
    tool = client.requests[0]["tools"][0]
    assert tool["search_context_size"] == "low"
    assert tool["filters"] == {"allowed_domains": ["antalya.bel.tr"]}


def test_a_conversation_has_a_daily_limit():
    client = _Client()
    search = _search(client, limit=1)

    async def two():
        await search("one", "s1")
        return await search("two", "s1")

    result, cost = asyncio.run(two())

    assert "limit" in result["error"] and cost == 0 and len(client.requests) == 1


def test_a_failed_search_is_reported_to_the_model():
    result, cost = asyncio.run(_search(_Client(fail=True))("x", "s1"))

    assert "unavailable" in result["error"] and cost == 0
