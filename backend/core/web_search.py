"""One web search for something outside the hotel, cheap by default.

A search costs about forty guest messages, so results are cached for an hour and
each conversation has a daily limit.
"""
from __future__ import annotations

import hashlib
import time
from typing import Any, Dict, List, Tuple

from backend.config import logger
from backend.utils.cost_tracker import calculate_cost

_PRICE_PER_SEARCH = 0.01  # USD, on top of tokens
_CACHE_SECONDS = 3600


class WebSearch:
    def __init__(self, client: Any, model: str, city: str, domains: List[str],
                 daily_limit: int, cache: Any):
        self.client = client
        self.model = model
        self.city = city
        self.domains = domains
        self.daily_limit = daily_limit
        self.cache = cache
        self._used: Dict[str, int] = {}

    async def __call__(self, query: str, session_id: str) -> Tuple[Dict[str, str], float]:
        """Return (tool result, cost in USD)."""
        normalized = " ".join(query.casefold().split())
        key = f"websearch:{hashlib.sha256(normalized.encode()).hexdigest()}"
        if cached := await self.cache.get(key):
            return cached, 0.0

        # shortcut: counted per process; move to Redis when more than one instance runs
        used = f"{time.strftime('%Y%m%d')}:{session_id}"
        if self._used.get(used, 0) >= self.daily_limit:
            return {"error": "daily web search limit reached for this conversation"}, 0.0
        self._used[used] = self._used.get(used, 0) + 1

        tool: Dict[str, Any] = {
            "type": "web_search", "search_context_size": "low",
            "user_location": {"type": "approximate", "country": "TR", "city": self.city},
        }
        if self.domains:
            tool["filters"] = {"allowed_domains": self.domains}
        try:
            response = await self.client.responses.create(
                model=self.model, tools=[tool], reasoning={"effort": "low"},
                max_output_tokens=900,
                input=f"Hotel guest near {self.city}, Turkey asks: {query}\n"
                      "Answer with current facts in at most 5 short lines and name the source site.",
            )
        except Exception as error:
            logger.warning("Web search failed: {}", error)
            return {"error": "web search is unavailable right now"}, 0.0

        usage = response.usage
        details = usage.input_tokens_details
        cost = _PRICE_PER_SEARCH + calculate_cost(
            self.model, usage.input_tokens, usage.output_tokens,
            cached_tokens=getattr(details, "cached_tokens", 0) or 0,
            cache_write_tokens=getattr(details, "cache_write_tokens", 0) or 0,
        )
        result = {"result": response.output_text}
        await self.cache.set(key, result, ttl=_CACHE_SECONDS)
        return result, cost
