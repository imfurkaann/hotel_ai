import json

import pytest

from backend.agents.db_agent import DatabaseAgent
from backend.agents.router_agent import RouterAgent
from backend.services.evidence_response_formatter import EvidenceResponseFormatter
from backend.services.hotel_data_catalog import CATALOG_TABLES
from backend.services.preprocess_service import PreprocessService


class _NoModelCalls:
    def get_model(self, _purpose):
        return "test-model"

    async def chat_completion(self, **_kwargs):
        raise AssertionError("literal catalog matches must not call a model")


class _ContextResolver:
    def __init__(self):
        self.calls = 0

    def get_model(self, _purpose):
        return "test-model"

    async def chat_completion(self, **_kwargs):
        self.calls += 1
        return {
            "content": json.dumps({
                "standalone_query": "D Bar'da JW Red Label whisky var m\u0131?",
                "language": "tr",
            }),
            "total_tokens": 1,
            "cost": 0.0,
        }


@pytest.mark.parametrize("brand", [
    "Ballentine's", "J&B Rare", "JW Red Label", "Long John", "Passport",
])
def test_unknown_product_names_use_cross_domain_catalog_route(brand):
    result = RouterAgent._deterministic_route(f"{brand} var mi?")

    assert result["intent"] == "catalog_query"
    assert result["route_to"] == ["db"]


def test_explicit_venue_product_lookup_uses_catalog_but_reservation_stays_specialized():
    assert RouterAgent._deterministic_route("D barda whisky var mi?")["intent"] == "catalog_query"
    assert RouterAgent._deterministic_route("rezervasyonum var mi?") is None


@pytest.mark.asyncio
async def test_named_followup_keeps_conversation_context():
    model = _ContextResolver()
    service = PreprocessService(model)
    result = await service.preprocess(
        "JW Red Label var m\u0131?",
        [
            {"role": "user", "content": "D barda whisky var m\u0131?"},
            {"role": "assistant", "content": "Whisky: JW Red Label, Passport"},
        ],
    )

    assert model.calls == 1
    assert "D Bar" in result["standalone_query"]
    assert "JW Red Label" in result["standalone_query"]


def test_catalog_sql_is_fixed_and_user_terms_are_parameterized():
    terms = DatabaseAgent._catalog_search_terms("J&B Rare var m\u0131?")
    sql, params = DatabaseAgent._catalog_search_sql(terms)

    assert terms == ("j&b", "rare")
    assert "J&B Rare" not in sql
    assert ":catalog_term_0" in sql
    assert params["catalog_term_0"] == "%j&b%"
    assert params["catalog_term_1"] == "%rare%"
    assert params["catalog_compact_0"] == "%j&b%"
    for table in ("menu_items", "bar_menu_items", "room_service_items",
                  "spa_services", "wellness_services"):
        assert table in sql


@pytest.mark.asyncio
async def test_literal_catalog_hit_skips_schema_and_sql_model(monkeypatch):
    agent = DatabaseAgent(_NoModelCalls())

    async def fake_execute(sql, parameters=None):
        assert "WITH catalog AS" in sql
        assert parameters["catalog_term_0"] == "%jw%"
        return ([{
            "source_type": "bar_menu",
            "venue": "D Bar",
            "name": "Whisky",
            "description": "JW Red Label, Passport",
            "category": "included-drinks",
            "price_text": None,
        }], None)

    monkeypatch.setattr(agent, "_execute_sql", fake_execute)
    result = await agent.execute("JW Red Label var m\u0131?", intent="catalog_query")

    assert result["query_intent"] == "catalog_lookup"
    assert result["records_found"] == 1
    assert result["tokens_used"] == 0


def test_catalog_intent_has_every_content_table():
    selected = DatabaseAgent(_NoModelCalls())._select_relevant_tables(
        "unfamiliar product var mi", "catalog_query"
    )
    assert selected == set(CATALOG_TABLES)


def test_catalog_evidence_is_rendered_as_verified_positive_answer():
    answer = EvidenceResponseFormatter.format_database({
        "query_intent": "catalog_lookup",
        "data": [{
            "source_type": "room_service",
            "venue": "Room Service",
            "name": "Pina Colada",
            "description": "White rum and coconut cream",
            "category": "cocktails",
            "price_text": "",
        }],
    }, "tr")

    assert answer.startswith("Evet")
    assert "Room Service" in answer
    assert "source_type" not in answer


@pytest.mark.parametrize("question", [
    "Pina Colada icinde ne var?",
    "Aqua Spinning hakkinda bilgi",
    "What does Pina Colada contain?",
])
def test_product_detail_questions_also_use_catalog_route(question):
    result = RouterAgent._deterministic_route(question)

    assert result["intent"] == "catalog_query"
    assert result["route_to"] == ["db"]

def test_brand_location_question_keeps_brand_and_normalizes_product_type():
    result = RouterAgent._deterministic_route(
        "Ballentines viski nerede içebilirim?"
    )
    terms = DatabaseAgent._catalog_search_terms(
        "Ballentines viski nerede içebilirim?"
    )

    assert result["intent"] == "catalog_query"
    assert terms == ("ballentines", "whisk")


def test_catalog_sql_can_scope_results_to_any_resolved_venue():
    venue = {"id": "d-bar", "name": "D Bar", "kind": "bar"}
    source_types = DatabaseAgent._catalog_source_types(
        "D barda hangi viskiler var?", venue
    )
    sql, params = DatabaseAgent._catalog_search_sql(
        ("whisk",), venue, source_types
    )

    assert source_types == ("bar_menu",)
    assert "LOWER(venue) = LOWER(:catalog_venue)" in sql
    assert "source_type = :catalog_source_0" in sql
    assert params["catalog_venue"] == "D Bar"
    assert params["catalog_source_0"] == "bar_menu"
    assert "compact_search_text" in sql


def test_drink_location_question_is_limited_to_bar_menu_sources():
    source_types = DatabaseAgent._catalog_source_types(
        "Ballentines viski nerede içebilirim?"
    )

    assert source_types == ("bar_menu",)


def test_explicit_which_bars_question_needs_no_beverage_category_word():
    question = "Ballentines hangi barlarda var?"

    assert RouterAgent._deterministic_route(question)["intent"] == "catalog_query"
    assert DatabaseAgent._catalog_search_terms(question) == ("ballentines",)
    assert DatabaseAgent._catalog_source_types(question) == ("bar_menu",)


def test_catalog_compact_search_is_accent_and_punctuation_tolerant():
    _sql, params = DatabaseAgent._catalog_search_sql(("Piña", "Ballentine's"))

    assert params["catalog_compact_0"] == "%pina%"
    assert params["catalog_compact_1"] == "%ballentines%"


@pytest.mark.asyncio
async def test_enumeration_followup_reuses_previous_scope_without_model_call():
    service = PreprocessService(_NoModelCalls())
    result = await service.preprocess(
        "bu 5 cesit viski nedir",
        [
            {"role": "user", "content": "dbarda hangi viski markalari var"},
            {
                "role": "assistant",
                "content": "D Bar'da 5 farkli viski cesidi bulunuyor.",
            },
        ],
    )

    assert result["tokens_used"] == 0
    assert "dbarda hangi viski markalari var" in result["standalone_query"]
    assert "tüm adlarını" in result["standalone_query"]
    assert DatabaseAgent._catalog_search_terms(result["standalone_query"]) == ("whisk",)


def test_multiple_matching_venues_are_all_rendered_for_location_answers():
    answer = EvidenceResponseFormatter.format_database({
        "query_intent": "catalog_lookup",
        "query_mode": "locations",
        "data": [
            {
                "source_type": "bar_menu",
                "venue": "D Bar",
                "name": "Whisky",
                "description": "Ballentine's, J&B Rare",
                "category": "included-drinks",
                "price_text": "",
            },
            {
                "source_type": "bar_menu",
                "venue": "Marin Bar",
                "name": "Whisky",
                "description": "Ballentine's, Long John",
                "category": "included-drinks",
                "price_text": "",
            },
        ],
    }, "tr")

    assert answer.startswith("Aradığınız ürünün")
    assert "- D Bar" in answer
    assert "- Marin Bar" in answer
    assert "Ballentine's, J&B Rare" not in answer
