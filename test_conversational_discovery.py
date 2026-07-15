import json

import pytest

from backend.agents.router_agent import RouterAgent
from backend.services.chat_orchestrator import ChatOrchestrator
from backend.services.clarification_service import ClarificationService
from backend.services.preprocess_service import PreprocessService


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("dart nasik oynanir", "general_question"),
        ("dart nas\u0131k oynan\u0131r", "general_question"),
        ("nerede hamburger yiyeiblirim", "restaurant_query"),
        ("bana kokteyl oner", "bar_query"),
        ("herhangi bi etkilbik isritorum su anda olan", "event_query"),
        ("dart oyunu var mi", "facility_query"),
    ],
)
def test_imperfect_everyday_queries_route_without_clarification(message, intent):
    result = RouterAgent._deterministic_route(message)

    assert result["intent"] == intent
    assert result["needs_clarification"] is False


def test_discovery_suppression_does_not_weaken_reservation_identity_check():
    assert RouterAgent._is_answerable_discovery("bana bir etkinlik oner") is True
    assert RouterAgent._is_answerable_discovery("rezervasyonum var mi") is False


def test_recommendation_is_not_blocked_by_preference_questions():
    decision = ClarificationService().evaluate(
        "bana etkinlik \u00f6ner",
        "bana etkinlik \u00f6ner",
        "tr",
    )
    assert decision is None


class _QuestionLeakingModel:
    def get_model(self, _purpose):
        return "test-model"

    async def chat_completion(self, **_kwargs):
        return {
            "content": json.dumps(
                {
                    "standalone_query": "Meyveli kokteyli alkoll\u00fc m\u00fc istersiniz?",
                    "language": "tr",
                }
            ),
            "total_tokens": 10,
            "cost": 0.0,
        }


@pytest.mark.asyncio
async def test_short_choice_cannot_turn_back_into_assistant_question():
    service = PreprocessService(_QuestionLeakingModel())
    context = [
        {"role": "user", "content": "bana kokteyl \u00f6ner"},
        {"role": "assistant", "content": "Hangi tarz?"},
        {"role": "user", "content": "meyveli"},
        {"role": "assistant", "content": "Alkoll\u00fc m\u00fc?"},
    ]

    result = await service._condense_with_llm("alkoll\u00fc", context)

    assert "kokteyl" in result["standalone_query"]
    assert "meyveli" in result["standalone_query"]
    assert "alkoll\u00fc" in result["standalone_query"]
    assert not result["standalone_query"].endswith("?")
    assert "ister misiniz" not in result["standalone_query"].casefold()


def test_empty_event_results_cannot_be_replaced_with_bars_or_restaurants():
    answer = ChatOrchestrator._empty_database_answer(
        "event_query",
        "tr",
        {"database": {"data": [], "sql_query": "SELECT ..."}},
    )

    assert "etkinlik" in answer


def test_database_errors_are_not_reported_as_empty_results():
    answer = ChatOrchestrator._empty_database_answer(
        "event_query",
        "tr",
        {"database": {"data": [], "error": "database unavailable"}},
    )

    assert answer is None
