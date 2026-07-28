from datetime import datetime
from zoneinfo import ZoneInfo

import backend.agents.db_agent as db_agent_module
from backend.agents.db_agent import DatabaseAgent
from backend.agents.router_agent import RouterAgent
from backend.services.chat_orchestrator import ChatOrchestrator
from backend.services.clarification_service import ClarificationService
from backend.services.evidence_response_formatter import EvidenceResponseFormatter
from backend.services.preprocess_service import PreprocessService


def test_bare_menu_question_asks_which_menu():
    decision = ClarificationService().evaluate(
        "menüde ne var", "menüde ne var", "tr"
    )

    assert decision is not None
    assert "Hangi menüyü" in decision.question
    assert decision.missing_fields == ["venue", "meal"]


def test_room_service_drink_recommendation_keeps_scope():
    query = PreprocessService._room_service_followup_query(
        "4 kişiyiz alkollü ne önerirsin",
        [
            {"role": "user", "content": "odama hangi içecekleri sipariş edebilirim"},
            {"role": "assistant", "content": "İsterseniz size bir kombinasyon önerebilirim."},
        ],
    )

    assert "Oda servisi kapsamında" in query
    assert "4 kişiyiz" in query
    assert "odama hangi içecekleri" in query


def test_room_service_budget_constraints_accumulate_across_short_turns():
    query = PreprocessService._room_service_followup_query(
        "akşam",
        [
            {"role": "user", "content": "odama 40 dolarlık akşam yemeği söyleyeceğim bana 40 dolarlık menü yap"},
            {"role": "assistant", "content": "Et, vegan veya hafif?"},
            {"role": "user", "content": "et"},
            {"role": "assistant", "content": "Kaç kişi?"},
            {"role": "user", "content": "2"},
            {"role": "assistant", "content": "Hangi öğün?"},
        ],
    )

    assert "40 dolarlık" in query
    assert " / et / 2 / akşam" in query
    assert "Oda servisi" in query


def test_room_service_routes_to_service_not_bars():
    result = RouterAgent._deterministic_route(
        "Oda servisi kapsamında 4 kişilik alkollü içecek öner"
    )

    assert result["intent"] == "service_query"
    assert result["route_to"] == ["db"]


def test_personalized_or_budget_requests_require_grm_synthesis():
    assert ChatOrchestrator._requires_grm_synthesis(
        "service_query", "Oda servisi için 4 kişilik içecek öner"
    )
    assert ChatOrchestrator._requires_grm_synthesis(
        "service_query", "40 dolar bütçeyle menü yap"
    )


def test_alacarte_menu_uses_broad_verified_menu_plan():
    sql = DatabaseAgent._deterministic_sql(
        "alacarte menünüz nedir",
        "restaurant_query",
        {"id": "a-la-carte", "name": "A-La-Carte Restaurant", "kind": "restaurant"},
    )

    assert "FROM menu_items" in sql
    assert "restaurant_id LIKE 'a-la-carte%'" in sql
    assert "GROUP BY r.name, mi.category" in sql


def test_room_service_alcohol_recommendation_never_queries_bars():
    sql = DatabaseAgent._deterministic_sql(
        "Oda servisi kapsamında 4 kişiyiz, alkollü içecek öner",
        "service_query",
    )

    assert "FROM room_service_items" in sql
    assert "'alcohols'" in sql
    assert "bar_menu_items" not in sql


def test_tomorrow_events_use_exact_next_date(monkeypatch):
    monkeypatch.setattr(
        db_agent_module,
        "hotel_now",
        lambda: datetime(2026, 7, 28, 12, 0, tzinfo=ZoneInfo("Europe/Istanbul")),
    )

    sql = DatabaseAgent._deterministic_sql("yarının etkinlikleri nedir", "event_query")

    assert "date = '2026-07-29'" in sql
    assert "ORDER BY start_time" in sql


def test_whisky_catalog_is_rendered_as_guest_relations_language():
    answer = EvidenceResponseFormatter.format_database(
        {
            "query_intent": "catalog_lookup",
            "data": [{
                "source_type": "bar_menu",
                "venue": "Beach Bar",
                "name": "Whisky",
                "description": "Passport, Long John",
                "category": "included-drinks",
                "price_text": None,
            }],
        },
        "tr",
    )

    assert "Beach Bar" in answer
    assert "Passport ve Long John" in answer
    assert "konaklamanıza dahil" in answer
    assert "Whiskey Name" not in answer
    assert "Kategori:" not in answer


def test_event_schedule_hides_internal_fields_and_descriptions():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [{
            "id": "2026-07-29-pilates-0",
            "title": "Sabah Pilatesi / Morning Pilates",
            "description": "Long internal description",
            "location": "Çim Alan / Garden Area",
            "date": "2026-07-29",
            "start_time": "08:30:00",
            "end_time": "09:30:00",
            "category": "wellness",
            "color": "bg-green-500",
        }]},
        "tr",
    )

    assert "29.07.2026 etkinlik programı" in answer
    assert "08:30–09:30" in answer
    assert "Çim Alan" in answer
    assert "bg-green-500" not in answer
    assert "Long internal description" not in answer
    assert "Id:" not in answer


def test_salt_room_fact_is_a_natural_sentence():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [{
            "name": "Salt Room Therapy",
            "price": "Starting from $40",
            "requires_reservation": True,
            "open_time": "08:00:00",
            "close_time": "19:30:00",
        }]},
        "tr",
    )

    assert "Tuz Odası Terapisi" in answer
    assert "08:00–19:30" in answer
    assert "$40'dan" in answer
    assert "rezervasyon gerekiyor" in answer
    assert "Fiyat:" not in answer
class _NoModelCalls:
    def get_model(self, _purpose):
        return "test-model"

    async def chat_completion(self, **_kwargs):
        raise AssertionError("catalog venue lookup must stay deterministic")


def test_inflected_whisky_word_is_normalized_for_catalog_search():
    assert DatabaseAgent._catalog_search_terms(
        "beach barda hangi viskilerden var"
    ) == ("beach", "whisk")


async def _resolved_beach_lookup(agent):
    return await agent.execute(
        "beach barda hangi viskilerden var",
        intent="catalog_query",
        resolved_venue={"id": "beach-bar", "name": "Beach Bar", "kind": "bar"},
    )


def test_resolved_venue_name_is_not_treated_as_product_term(monkeypatch):
    import asyncio

    agent = DatabaseAgent(_NoModelCalls())

    async def fake_execute(sql, parameters=None):
        assert parameters["catalog_term_0"] == "%whisk%"
        assert "catalog_term_1" not in parameters
        return ([{
            "source_type": "bar_menu",
            "venue": "Beach Bar",
            "name": "Whisky",
            "description": "Passport, Long John",
            "category": "included-drinks",
            "price_text": None,
        }], None)

    monkeypatch.setattr(agent, "_execute_sql", fake_execute)
    result = asyncio.run(_resolved_beach_lookup(agent))

    assert result["records_found"] == 1
    assert result["tokens_used"] == 0

def test_unrelated_short_topic_does_not_inherit_old_room_service_scope():
    query = PreprocessService._room_service_followup_query(
        "sauna",
        [
            {"role": "user", "content": "odama hangi içecekleri sipariş edebilirim"},
            {"role": "assistant", "content": "Başka bir konuda yardımcı olabilir miyim?"},
        ],
    )

    assert query is None

def test_generic_alacarte_summary_keeps_fish_and_steak_menus_separate():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [
            {
                "venue_name": "Fish A-La-Carte",
                "category": "main-courses",
                "item_count": 4,
                "examples": ["Sea Bass", "Salmon"],
            },
            {
                "venue_name": "Steak A-La-Carte",
                "category": "main-courses",
                "item_count": 5,
                "examples": ["Rib Eye", "Tenderloin"],
            },
        ]},
        "tr",
    )

    assert "**Fish A-La-Carte**" in answer
    assert "**Steak A-La-Carte**" in answer
    assert answer.count("**Ana Yemekler**") == 2