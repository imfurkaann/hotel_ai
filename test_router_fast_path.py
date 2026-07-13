from backend.agents.router_agent import RouterAgent


def test_restaurant_typo_uses_zero_cost_route():
    for message in (
        "ana restourant kacta aciliyo",
        "snack restraunt saatleri",
        "a la carte rezervasyon gerekli mi",
    ):
        result = RouterAgent._deterministic_route(message)
        assert result["intent"] == "restaurant_query"
        assert result["route_to"] == ["db"]
        assert result["tokens_saved"] is True


def test_ambiguous_text_still_uses_ai_router():
    assert RouterAgent._deterministic_route("bana yardim eder misin") is None

