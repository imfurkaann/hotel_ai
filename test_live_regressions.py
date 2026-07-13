from backend.agents.db_agent import DatabaseAgent
from backend.agents.grm_agent import GuestRelationshipManagerAgent
from backend.services.openai_service import openai_manager


def test_database_agent_adds_limit_before_security_validation():
    agent = DatabaseAgent(openai_manager)

    bounded = agent._ensure_bounded_sql(
        "SELECT open_time, close_time FROM restaurants WHERE id = 'main-restaurant';"
    )

    assert bounded.endswith("LIMIT 100;")
    safe, reason = agent._validate_sql(bounded)
    assert safe, reason


def test_database_agent_does_not_duplicate_existing_limit():
    agent = DatabaseAgent(openai_manager)
    sql = "SELECT name FROM restaurants LIMIT 10;"

    assert agent._ensure_bounded_sql(sql) == sql


def test_grm_marks_database_errors_as_unverified():
    agent = GuestRelationshipManagerAgent()

    context = agent._build_agent_context(
        {"database": {"error": "LIMIT is required", "data": []}},
        {"info": "INFO"},
    )

    assert "DATABASE LOOKUP FAILED" in context
    assert "LIMIT is required" not in context

def test_grm_uses_temporal_context_only_for_explicitly_current_questions():
    assert not GuestRelationshipManagerAgent._needs_temporal_context(
        "Ana restoran saat ka?ta a??l?yor?", "restaurant_query"
    )
    assert GuestRelationshipManagerAgent._needs_temporal_context(
        "Ana restoran ?u an a??k m??", "restaurant_query"
    )

def test_openai_parameters_match_model_family():
    gpt5 = openai_manager._completion_parameters(
        "gpt-5-nano", [{"role": "user", "content": "hi"}], 0.3, 220
    )
    legacy = openai_manager._completion_parameters(
        "gpt-4o-mini", [{"role": "user", "content": "hi"}], 0.3, 220
    )

    assert gpt5["max_completion_tokens"] == 220
    assert "max_tokens" not in gpt5
    assert "temperature" not in gpt5
    assert legacy["max_tokens"] == 220
    assert legacy["temperature"] == 0.3


def test_german_broad_menu_question_uses_deterministic_clarification():
    from backend.services.clarification_service import ClarificationService

    decision = ClarificationService().evaluate(
        "Was steht auf der Speisekarte?",
        "Was steht auf der Speisekarte?",
        "de",
    )

    assert decision is not None
    assert decision.intent == "restaurant_query"
    assert decision.missing_fields == ["venue", "meal"]