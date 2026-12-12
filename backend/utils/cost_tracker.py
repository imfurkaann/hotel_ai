"""
Cost tracking utilities for monitoring API usage.
"""
from typing import Dict, Optional
from backend.config import logger


# OpenAI pricing (per 1M tokens) - verified 2026-07-13
PRICING = {
    "gpt-6-sol": {
        "input": 2.00,
        "cached_input": 0.20,
        "cache_write": 2.50,
        "output": 10.00,
    },
    "gpt-6-luna": {
        "input": 0.10,
        "cached_input": 0.01,
        "cache_write": 0.125,
        "output": 0.50,
    },
    "gpt-5-nano": {
        "input": 0.05,
        "output": 0.40,
    },
    "gpt-5.4-nano": {
        "input": 0.20,
        "cached_input": 0.02,
        "output": 1.25,
    },
    "gpt-5.4-nano-2026-03-17": {
        "input": 0.20,
        "output": 1.25,
    },
    "gpt-5.6-luna": {
        "input": 0.20,
        "cached_input": 0.02,
        "cache_write": 0.25,
        "output": 1.20,
    },
    "gpt-4o-mini": {
        "input": 0.15,
        "output": 0.60,
    },
    "gpt-4o": {
        "input": 2.50,
        "output": 10.00,
    },
    "gpt-4o-2024-08-06": {
        "input": 2.50,
        "output": 10.00,
    },
    "text-embedding-3-small": {
        "input": 0.02,
        "output": 0.0,
    },
    "text-embedding-3-large": {
        "input": 0.13,
        "output": 0.0,
    },
    "whisper-1": {
        "per_minute": 0.006,
    },
    "tts-1": {
        "per_1m_chars": 15.00,
    },
    "tts-1-hd": {
        "per_1m_chars": 30.00,
    },
}


def calculate_cost(
    model: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    audio_minutes: float = 0.0,
    characters: int = 0,
    cached_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    """
    Calculate API cost based on usage.
    
    Args:
        model: Model name
        input_tokens: Number of input tokens
        output_tokens: Number of output tokens
        audio_minutes: Audio duration in minutes (for Whisper)
        characters: Number of characters (for TTS)
        cached_tokens: Part of input_tokens served from the prompt cache
        cache_write_tokens: Part of input_tokens written to the prompt cache
    
    Returns:
        Cost in USD
    """
    if model not in PRICING:
        logger.warning(f"Unknown model for pricing: {model}")
        return 0.0
    
    pricing = PRICING[model]
    
    # Text models
    if "input" in pricing:
        plain_tokens = input_tokens - cached_tokens - cache_write_tokens
        input_cost = (
            plain_tokens * pricing["input"]
            + cached_tokens * pricing.get("cached_input", pricing["input"])
            + cache_write_tokens * pricing.get("cache_write", pricing["input"])
        ) / 1_000_000
        output_cost = (output_tokens / 1_000_000) * pricing["output"]
        return round(input_cost + output_cost, 6)
    
    # Whisper
    if "per_minute" in pricing:
        return round(audio_minutes * pricing["per_minute"], 6)
    
    # TTS
    if "per_1m_chars" in pricing:
        return round((characters / 1_000_000) * pricing["per_1m_chars"], 6)
    
    return 0.0


def format_cost(cost: float) -> str:
    """Format cost for display."""
    if cost < 0.01:
        return f"${cost:.6f}"
    return f"${cost:.4f}"


class CostTracker:
    """Track cumulative costs during a session."""
    
    def __init__(self):
        self.total_cost: float = 0.0
        self.costs_by_model: Dict[str, float] = {}
        self.token_usage: Dict[str, Dict[str, int]] = {}
    
    def add_cost(
        self,
        model: str,
        cost: float,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ):
        """Add cost to tracker."""
        self.total_cost += cost
        
        if model not in self.costs_by_model:
            self.costs_by_model[model] = 0.0
            self.token_usage[model] = {"input": 0, "output": 0}
        
        self.costs_by_model[model] += cost
        self.token_usage[model]["input"] += input_tokens
        self.token_usage[model]["output"] += output_tokens
    
    def get_summary(self) -> Dict:
        """Get cost summary."""
        return {
            "total_cost": self.total_cost,
            "formatted_cost": format_cost(self.total_cost),
            "by_model": {
                model: {
                    "cost": cost,
                    "formatted": format_cost(cost),
                    "tokens": self.token_usage.get(model, {}),
                }
                for model, cost in self.costs_by_model.items()
            },
        }
    
    def reset(self):
        """Reset tracker."""
        self.total_cost = 0.0
        self.costs_by_model.clear()
        self.token_usage.clear()
