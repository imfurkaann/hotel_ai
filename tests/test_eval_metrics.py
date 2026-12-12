"""Per-turn LLM usage and suite-level numbers for the baseline report."""

import asyncio
from types import SimpleNamespace

from evals.metrics import collect_usage, install_meter, suite_metrics


def _fake_client():
    async def chat(**kwargs):
        await asyncio.sleep(0)
        return SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=1_000_000, completion_tokens=0)
        )

    async def embed(**kwargs):
        return SimpleNamespace(usage=SimpleNamespace(total_tokens=10, prompt_tokens=10))

    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=chat)),
        embeddings=SimpleNamespace(create=embed),
    )


def test_calls_are_counted_per_concurrent_turn():
    client = _fake_client()
    install_meter(client)
    install_meter(client)  # installing twice must not double count

    async def turn(chat_calls):
        with collect_usage() as usage:
            for _ in range(chat_calls):
                await client.chat.completions.create(model="gpt-5.4-nano")
            await client.embeddings.create(model="text-embedding-3-small")
        return usage

    async def run():
        return await asyncio.gather(turn(1), turn(3))

    one, three = asyncio.run(run())

    assert (one["llm_calls"], three["llm_calls"]) == (1, 3)
    assert one["embedding_calls"] == 1
    assert round(three["cost_usd"], 4) == 0.6  # 3 x 1M input tokens at $0.20


def _result(suite, passed, turns, checks=None):
    return {"suite": suite, "passed": passed, "turns": turns, "checks": checks or {}}


def test_suite_numbers_are_per_turn():
    turn = {"latency_ms": 100, "llm_calls": 1, "cost_usd": 0.001}
    slow = {"latency_ms": 900, "llm_calls": 3, "cost_usd": 0.003}
    results = [
        _result("factual", True, [turn]),
        _result("factual", False, [slow], {"intent": True, "judge_grounded": False}),
        _result("multi_turn", False, [turn, slow]),
        {"skipped": True},
    ]

    report = suite_metrics(results)

    factual = report["factual"]
    assert factual["cases"] == 2
    assert factual["pass_rate"] == 0.5
    assert factual["pass_rate_without_judge"] == 1.0
    assert factual["llm_calls_per_turn"] == 2.0
    assert factual["cost_per_turn_usd"] == 0.002
    assert factual["latency_ms"] == {"p50": 100.0, "p95": 900.0}
    assert report["overall"]["turns"] == 4
