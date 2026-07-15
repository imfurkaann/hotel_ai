"""Offline regression tests for the one-call router and RAG cost path."""
import asyncio
import json
import os

import pytest

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./hotel_ai.db")
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("DEBUG", "False")

from backend.agents.document_agent import DocumentAgent
from backend.agents.router_agent import RouterAgent
from backend.agents.base_agent import BaseAgent
from backend.utils.cost_tracker import calculate_cost


@pytest.mark.asyncio
async def test_router_does_not_block_discovery_on_optional_preferences(monkeypatch):
    router = RouterAgent()

    async def fake_llm(**kwargs):
        assert kwargs["response_format"] == {"type": "json_object"}
        return {
            "content": json.dumps({
                "intent": "recommendation_query",
                "confidence": 0.98,
                "reasoning": "preferences missing",
                "needs_clarification": True,
                "clarification_question": "Who are you with, when are you free, and what interests you?",
                "missing_information": ["party", "time", "interests"],
            }),
            "total_tokens": 30,
            "cost": 0.00001,
        }

    monkeypatch.setattr(router, "_call_llm", fake_llm)
    result = await router.execute({"message": "Recommend an activity", "has_image": False})

    assert result["needs_clarification"] is False
    assert result["clarification_question"] == ""
    assert result["route_to"] == ["db"]
    assert result["intent"] == "recommendation_query"


class FakeDocumentOpenAI:
    def __init__(self):
        self.answer_calls = 0

    async def generate_embeddings(self, texts):
        return {"embeddings": [[1.0, 0.0]], "tokens": 3, "cost": 0.000001}

    async def chat_completion(self, **kwargs):
        self.answer_calls += 1
        raise AssertionError("DocumentAgent must not generate a duplicate answer")


@pytest.mark.asyncio
async def test_document_agent_returns_sources_without_second_answer_call(monkeypatch):
    manager = FakeDocumentOpenAI()
    agent = DocumentAgent(manager)

    async def fake_search(query_embedding, top_k=3):
        return [{
            "id": "policy-1",
            "content": "Check-out is at 12:00.",
            "category": "policy",
            "metadata": {"source": "checkout"},
            "similarity": 0.93,
        }]

    monkeypatch.setattr(agent, "_semantic_search", fake_search)
    result = await agent.execute("What time is check-out?")

    assert manager.answer_calls == 0
    assert result["tokens_used"] == 0
    assert result["documents"][0]["category"] == "checkin_policy"
    assert "12:00" in result["documents"][0]["content"]

class CounterAgent(BaseAgent):
    def __init__(self):
        super().__init__(name="CounterAgent", model="test-model")

    async def execute(self, input_data):
        await asyncio.sleep(input_data["delay"])
        self.tokens_used += input_data["tokens"]
        self.cost += input_data["tokens"] / 1000
        return {"ok": True}


@pytest.mark.asyncio
async def test_agent_usage_counters_are_request_local_and_reset():
    agent = CounterAgent()
    first, second = await asyncio.gather(
        agent.run({"tokens": 3, "delay": 0.02}),
        agent.run({"tokens": 7, "delay": 0.01}),
    )

    assert {first["metadata"]["tokens_used"], second["metadata"]["tokens_used"]} == {3, 7}
    third = await agent.run({"tokens": 2, "delay": 0})
    assert third["metadata"]["tokens_used"] == 2
    assert third["metadata"]["cost"] == 0.002

def test_candidate_model_pricing_is_not_silently_zero():
    assert calculate_cost("gpt-5-nano", 1_000_000, 1_000_000) == 0.45
    assert calculate_cost("gpt-5.4-nano", 1_000_000, 1_000_000) == 1.45
    assert calculate_cost("gpt-5.6-luna", 1_000_000, 1_000_000) == 7.0
