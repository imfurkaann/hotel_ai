"""LLM usage metering and suite-level aggregation for evaluation runs.

The orchestrator's own cost_usd covers only what each agent reports, so usage is
measured at the OpenAI client, where every call passes.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Dict, Iterator, List, Optional

from backend.utils.cost_tracker import calculate_cost
from evals.scoring import percentile


_usage: ContextVar[Optional[Dict[str, Any]]] = ContextVar("eval_usage", default=None)


def _metered(create, counter: str):
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        response = await create(*args, **kwargs)
        usage = _usage.get()
        if usage is not None:
            usage[counter] += 1
            tokens = getattr(response, "usage", None)
            if tokens is not None:
                details = getattr(tokens, "prompt_tokens_details", None)
                usage["cost_usd"] += calculate_cost(
                    model=kwargs.get("model", ""),
                    cached_tokens=getattr(details, "cached_tokens", 0) or 0,
                    cache_write_tokens=getattr(details, "cache_write_tokens", 0) or 0,
                    input_tokens=tokens.prompt_tokens,
                    output_tokens=getattr(tokens, "completion_tokens", 0),
                )
        return response

    wrapper._eval_metered = True
    return wrapper


def install_meter(client: Any) -> None:
    """Count every chat and embedding call made through this OpenAI client."""
    for resource, counter in (
        (client.chat.completions, "llm_calls"),
        (client.embeddings, "embedding_calls"),
    ):
        if not getattr(resource.create, "_eval_metered", False):
            resource.create = _metered(resource.create, counter)


@contextmanager
def collect_usage() -> Iterator[Dict[str, Any]]:
    """Collect the usage of the calls made by the current task."""
    usage = {"llm_calls": 0, "embedding_calls": 0, "cost_usd": 0.0}
    token = _usage.set(usage)
    try:
        yield usage
    finally:
        _usage.reset(token)


def _group_metrics(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    turns = [turn for item in results for turn in item.get("turns", [])]
    latencies = [float(turn["latency_ms"]) for turn in turns]
    passed = sum(bool(item["passed"]) for item in results)
    passed_without_judge = sum(
        all(
            value for name, value in item.get("checks", {}).items()
            if not name.startswith("judge_")
        ) if item.get("checks") else bool(item["passed"])
        for item in results
    )
    return {
        "cases": len(results),
        "turns": len(turns),
        "passed": passed,
        "pass_rate": round(passed / len(results), 4),
        "pass_rate_without_judge": round(passed_without_judge / len(results), 4),
        "llm_calls_per_turn": round(
            sum(turn["llm_calls"] for turn in turns) / max(1, len(turns)), 2
        ),
        "cost_per_turn_usd": round(
            sum(turn["cost_usd"] for turn in turns) / max(1, len(turns)), 6
        ),
        "latency_ms": {
            "p50": percentile(latencies, 0.50),
            "p95": percentile(latencies, 0.95),
        },
    }


def suite_metrics(results: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Accuracy, calls, cost and latency per suite and overall."""
    scored = [item for item in results if not item.get("skipped")]
    report = {
        suite: _group_metrics([item for item in scored if item["suite"] == suite])
        for suite in sorted({item["suite"] for item in scored})
    }
    if scored:
        report["overall"] = _group_metrics(scored)
    return report
