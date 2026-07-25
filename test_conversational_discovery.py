import json

import pytest

from backend.agents.router_agent import RouterAgent
from backend.agents.db_agent import DatabaseAgent
from backend.services.chat_orchestrator import ChatOrchestrator
from backend.services.clarification_service import ClarificationService
from backend.services.preprocess_service import PreprocessService

from backend.services.session_service import SessionService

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

class _NoModelCalls:
    def get_model(self, _purpose):
        return "test-model"

    async def chat_completion(self, **_kwargs):
        raise AssertionError("complete everyday query must not call a model")


@pytest.mark.asyncio
async def test_complete_followup_skips_condensation_model():
    service = PreprocessService(_NoModelCalls())
    result = await service.preprocess(
        "hamburger nerede var",
        [{"role": "user", "content": "ana restoran kahvalt\u0131"}],
    )

    assert result["standalone_query"] == "hamburger nerede var"
    assert result["language"] == "tr"
    assert result["tokens_used"] == 0


@pytest.mark.asyncio
async def test_dart_fast_sql_skips_schema_and_sql_model(monkeypatch):
    agent = DatabaseAgent(_NoModelCalls())

    async def schema_must_not_run(*_args, **_kwargs):
        raise AssertionError("verified fast SQL must not introspect schema")

    async def fake_execute(sql):
        assert "wellness_services" in sql
        return ([{"name": "Dart Games", "open_time": "19:00:00"}], None)

    monkeypatch.setattr(agent, "_get_schema_string", schema_must_not_run)
    monkeypatch.setattr(agent, "_execute_sql", fake_execute)

    result = await agent.execute("dart var m\u0131", intent="facility_query")

    assert result["records_found"] == 1
    assert result["tokens_used"] == 0


class _DeferredLogDb:
    def __init__(self):
        self.added = []
        self.commits = 0

    def add(self, item):
        self.added.append(item)

    async def commit(self):
        self.commits += 1

    async def refresh(self, _item):
        raise AssertionError("deferred log must not refresh")


@pytest.mark.asyncio
async def test_agent_log_can_join_next_message_commit():
    db = _DeferredLogDb()

    await SessionService.log_agent_execution(
        db=db,
        message_id="00000000-0000-0000-0000-000000000001",
        agent_name="RouterAgent",
        commit=False,
    )

    assert len(db.added) == 1
    assert db.commits == 0
