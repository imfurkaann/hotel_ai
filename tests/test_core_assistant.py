"""One model call per turn; a second only for an authenticated reservation lookup."""

import asyncio
import json
from datetime import datetime
from types import SimpleNamespace

from backend.core.assistant import AnswerStream, Assistant, Status
from backend.utils.cost_tracker import calculate_cost


NOW = datetime(2026, 7, 10, 9, 0)


def _usage():
    return SimpleNamespace(
        prompt_tokens=1000, completion_tokens=100,
        prompt_tokens_details=SimpleNamespace(cached_tokens=800, cache_write_tokens=0),
    )


def _response(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=_usage())


def _reply(answer, **extra):
    return json.dumps({
        "answer": answer, "intent": "general", "needs_clarification": False,
        "missing_information": [], **extra,
    })


class _Client:
    def __init__(self, *responses):
        self.requests = []
        self._responses = list(responses)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **request):
        self.requests.append(request)
        return self._responses.pop(0)


async def _no_reservation(code, surname):
    raise AssertionError("must not be looked up")


def _assistant(client, lookup=_no_reservation, model="gpt-6-luna"):
    async def knowledge(now):
        return "HOTEL FACTS", "Open now: Lobby Bar"

    return Assistant(client, model=model, knowledge=knowledge, find_reservation=lookup)


def test_answers_in_one_call_with_knowledge_first_and_time_last():
    client = _Client(_response(_reply("Hello")))

    reply = asyncio.run(_assistant(client).answer(
        "hi", history=[{"role": "assistant", "content": "earlier"}], now=NOW
    ))

    assert (reply.answer, reply.llm_calls) == ("Hello", 1)
    messages = client.requests[0]["messages"]
    assert "HOTEL FACTS" in messages[0]["content"]
    assert messages[1] == {"role": "assistant", "content": "earlier"}
    assert "Open now: Lobby Bar" in messages[-1]["content"] and "hi" in messages[-1]["content"]
    assert client.requests[0]["reasoning_effort"] == "none"
    assert reply.cost_usd > 0


def test_reservation_needs_a_lookup_and_a_second_call():
    call = SimpleNamespace(
        id="call_1", type="function",
        function=SimpleNamespace(
            name="get_reservation",
            arguments=json.dumps({"reservation_code": "AB1234", "surname": "Smith"}),
        ),
    )
    client = _Client(_response(tool_calls=[call]), _response(_reply("Room 101")))
    seen = []

    async def lookup(code, surname):
        seen.append((code, surname))
        return {"room_number": "101"}

    reply = asyncio.run(_assistant(client, lookup).answer("AB1234 Smith", now=NOW))

    assert seen == [("AB1234", "Smith")]
    assert (reply.answer, reply.llm_calls) == ("Room 101", 2)
    tool_message = client.requests[1]["messages"][-1]
    assert tool_message["role"] == "tool" and "101" in tool_message["content"]


def test_image_is_sent_with_the_question():
    client = _Client(_response(_reply("A plate")))

    asyncio.run(_assistant(client).answer(
        "what is this?", now=NOW, image_url="https://img.test/a.jpg"
    ))

    content = client.requests[0]["messages"][-1]["content"]
    assert content[-1] == {"type": "image_url", "image_url": {"url": "https://img.test/a.jpg"}}


def test_answer_text_streams_before_the_json_is_complete():
    stream = AnswerStream()
    pieces = ['{"ans', 'wer": "Sat', 'ur\\n', '\\"A\\" \\u00', 'fc', '", "intent": "x"}']

    shown = [stream.feed(piece) for piece in pieces]

    assert shown[1] == "Sat"
    assert "".join(shown) == 'Satur\n"A" ü'
    assert json.loads(stream.raw)["intent"] == "x"


def test_cached_and_cache_written_tokens_are_priced_separately():
    cost = calculate_cost(
        "gpt-6-luna", 1_000_000, 0, cached_tokens=600_000, cache_write_tokens=200_000
    )

    # 200k plain at 0.10 + 600k cached at 0.01 + 200k written at 0.125, per million
    assert round(cost, 6) == 0.051


def _chunk(content=None, tool_calls=None, usage=None):
    choices = [] if usage else [
        SimpleNamespace(delta=SimpleNamespace(content=content, tool_calls=tool_calls))
    ]
    return SimpleNamespace(choices=choices, usage=usage)


async def _chunks(*items):
    for item in items:
        yield item


def test_stream_announces_the_lookup_before_the_answer():
    part = SimpleNamespace(index=0, id="c1", function=SimpleNamespace(
        name="get_reservation",
        arguments=json.dumps({"reservation_code": "AB1", "surname": "Smith"}),
    ))
    client = _Client(
        _chunks(_chunk(tool_calls=[part]), _chunk(usage=_usage())),
        _chunks(_chunk(content=_reply("Room 101")), _chunk(usage=_usage())),
    )

    async def lookup(code, surname):
        return {"room_number": "101"}

    async def collect():
        return [item async for item in _assistant(client, lookup).stream("AB1 Smith", now=NOW)]

    items = asyncio.run(collect())

    assert items[:2] == [Status("reservation"), "Room 101"]


def test_a_complex_question_gets_a_second_call_that_thinks():
    call = SimpleNamespace(id="c1", type="function",
                           function=SimpleNamespace(name="escalate", arguments="{}"))
    client = _Client(_response(tool_calls=[call]), _response(_reply("A plan")))
    assistant = _assistant(client)
    assistant.complex_effort = "low"

    reply = asyncio.run(assistant.answer("plan my evening with two kids", now=NOW))

    assert (reply.answer, reply.llm_calls) == ("A plan", 2)
    first, second = client.requests
    assert (first["model"], second["model"]) == ("gpt-6-luna", "gpt-6-luna")
    assert (first["reasoning_effort"], second["reasoning_effort"]) == ("none", "low")
    # Chat Completions allows function tools only without reasoning.
    assert "tools" not in second
    assert second["messages"] == first["messages"]


def test_a_cut_off_answer_is_shown_instead_of_the_error_message():
    client = _Client(_response('{"answer": "- Soup\\n- Kebab\\n- Sal'))

    reply = asyncio.run(_assistant(client).answer("the full menu", now=NOW))

    assert reply.answer == "- Soup\n- Kebab"
    assert not reply.cacheable


def test_a_long_menu_fits_the_output_limit():
    client = _Client(_response(_reply("x")))

    asyncio.run(_assistant(client).answer("hi", now=NOW))

    assert client.requests[0]["max_completion_tokens"] >= 4000
