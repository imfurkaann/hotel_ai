"""Every reasoning-model call states its reasoning effort explicitly."""

import pytest

from backend.config import settings
from backend.services.openai_service import OpenAIManager


def _params(model, extra=None):
    return OpenAIManager._completion_parameters(
        model, [{"role": "user", "content": "hi"}], 0.2, 100, extra=extra
    )


@pytest.mark.parametrize("model, configured, sent", [
    ("gpt-5.4-nano", "none", "none"),
    ("gpt-5.4-nano", "low", "low"),
    # The original gpt-5 family rejects "none"; its floor is "minimal".
    ("gpt-5-nano", "none", "minimal"),
])
def test_configured_effort_is_sent_to_reasoning_models(monkeypatch, model, configured, sent):
    monkeypatch.setattr(settings, "OPENAI_REASONING_EFFORT", configured)

    assert _params(model)["reasoning_effort"] == sent


def test_non_reasoning_model_gets_no_effort():
    assert "reasoning_effort" not in _params("gpt-4o-mini")


def test_caller_can_override_the_effort():
    assert _params("gpt-5.4-nano", {"reasoning_effort": "high"})["reasoning_effort"] == "high"
