"""Fast, offline checks for clarification and database safety policy."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./hotel_ai.db")
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("DEBUG", "False")

from backend.services.clarification_service import ClarificationService
from backend.services.hotel_data_catalog import INTENT_TABLES, PRIVATE_TABLES
from backend.agents.db_agent import DatabaseAgent


class DummyOpenAI:
    pass


def test_broad_menu_questions_are_clarified_in_guest_language():
    service = ClarificationService()

    tr = service.evaluate("Menüde ne var?", "Menüde ne var?", "tr")
    en = service.evaluate("What's on the menu?", "What's on the menu?", "en")
    de = service.evaluate("Was gibt es auf der Speisekarte?", "Was gibt es auf der Speisekarte?", "de")

    assert tr and tr.intent == "restaurant_query" and "Hangi" in tr.question
    assert en and "Which menu" in en.question
    assert de and "Welche Speisekarte" in de.question


def test_specific_menu_question_is_not_blocked():
    service = ClarificationService()
    assert service.evaluate(
        "Akşam yemeği menüsünde hangi çorbalar var?",
        "Akşam yemeği menüsünde hangi çorbalar var?",
        "tr",
    ) is None


def test_generic_recommendation_collects_preferences():
    decision = ClarificationService().evaluate(
        "Bana etkinlik öner", "Bana etkinlik öner", "tr"
    )
    assert decision and decision.intent == "recommendation_query"
    assert decision.missing_fields == ["party", "time", "interests"]


def test_detailed_recommendation_can_continue_to_router():
    decision = ClarificationService().evaluate(
        "Bu akşam 5 yaşındaki çocuğumla müzik etkinliği öner",
        "Bu akşam 5 yaşındaki çocuğumla müzik etkinliği öner",
        "tr",
    )
    assert decision is None


def test_restaurant_reservation_policy_is_not_mistaken_for_booking_lookup():
    decision = ClarificationService().evaluate(
        "A-la-carte restoran için rezervasyon gerekli mi?",
        "A-la-carte restoran için rezervasyon gerekli mi?",
        "tr",
    )
    assert decision is None


def test_personal_booking_lookup_requires_code_and_surname():
    decision = ClarificationService().evaluate(
        "Rezervasyonumu kontrol eder misiniz?",
        "Rezervasyonumu kontrol eder misiniz?",
        "tr",
    )
    assert decision and set(decision.missing_fields) == {"reservation_code", "surname"}


def test_recommendation_catalog_routes_to_relevant_live_domains():
    tables = INTENT_TABLES["recommendation_query"]
    assert {"events", "wellness_services", "restaurants"}.issubset(tables)
    assert not (tables & PRIVATE_TABLES)


def test_sql_validator_allows_only_bounded_guest_queries():
    agent = DatabaseAgent(DummyOpenAI())

    assert agent._validate_sql(
        "SELECT name, open_time FROM restaurants LIMIT 20"
    ) == (True, "ok")
    assert not agent._validate_sql("SELECT * FROM restaurants LIMIT 20")[0]
    assert not agent._validate_sql("SELECT content FROM messages LIMIT 20")[0]
    assert not agent._validate_sql("SELECT pg_sleep(10) FROM restaurants LIMIT 20")[0]
    assert not agent._validate_sql("SELECT current_user FROM restaurants LIMIT 20")[0]
    assert not agent._validate_sql("SELECT name FROM restaurants")[0]
    assert not agent._validate_sql("SELECT name FROM restaurants LIMIT 200")[0]


def test_reservation_sql_requires_identity_and_blocks_private_columns():
    agent = DatabaseAgent(DummyOpenAI())

    assert not agent._validate_sql(
        "SELECT guest_name, status FROM reservations LIMIT 10"
    )[0]
    assert not agent._validate_sql(
        "SELECT email FROM reservations WHERE reservation_code='ABC123' "
        "AND surname='Smith' LIMIT 10"
    )[0]
    assert agent._validate_sql(
        "SELECT guest_name, status, check_in, check_out FROM reservations "
        "WHERE reservation_code='ABC123' AND surname='Smith' LIMIT 10"
    ) == (True, "ok")

