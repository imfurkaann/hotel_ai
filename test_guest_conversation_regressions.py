from datetime import datetime
from zoneinfo import ZoneInfo

import backend.agents.db_agent as db_agent_module
from backend.agents.db_agent import DatabaseAgent
from backend.agents.router_agent import RouterAgent
from backend.services.chat_orchestrator import ChatOrchestrator
from backend.services.clarification_service import ClarificationService
from backend.services.evidence_response_formatter import EvidenceResponseFormatter
from backend.services.preprocess_service import PreprocessService
from backend.services.venue_resolver_service import VenueResolverService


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


def test_generic_restaurant_hours_use_verified_dynamic_plan():
    sql = DatabaseAgent._deterministic_sql(
        "restoran saatleri nedir", "restaurant_query"
    )

    assert "'restaurant' AS venue_type" in sql
    assert "FROM restaurants" in sql
    assert "description" not in sql
    assert " id" not in sql


def test_generic_bar_hours_use_verified_dynamic_plan():
    sql = DatabaseAgent._deterministic_sql("bar saatleri nedir", "bar_query")

    assert "'bar' AS venue_type" in sql
    assert "FROM bars" in sql
    assert "description" not in sql
    assert "highlights" not in sql


def test_venue_hours_are_rendered_as_a_guest_facing_schedule():
    answer = EvidenceResponseFormatter.format_database(
        {
            "data": [
                {
                    "venue_type": "bar",
                    "name": "Beach Bar",
                    "open_time": "09:00:00",
                    "close_time": "19:00:00",
                },
                {
                    "venue_type": "bar",
                    "name": "D Bar",
                    "open_time": "10:00:00",
                    "close_time": "23:30:00",
                },
            ]
        },
        "tr",
    )

    assert answer.startswith("Barlarımızın çalışma saatleri:")
    assert "**Beach Bar** — 09:00–19:00" in answer
    assert "venue_type" not in answer
    assert "Açılış:" not in answer


def test_drinking_verb_inflections_do_not_become_catalog_terms():
    assert DatabaseAgent._catalog_search_terms(
        "viski nerede içerim"
    ) == ("whisk",)


def test_compact_venue_with_turkish_location_suffix_is_normalized():
    assert VenueResolverService.normalize(
        "dbardaki viski çeşitleri nedir"
    ) == "d bar viski cesitleri nedir"


def test_variety_question_routes_to_dynamic_catalog_lookup():
    result = RouterAgent._deterministic_route(
        "dbardaki viski çeşitleri nedir"
    )

    assert result["intent"] == "catalog_query"
    assert result["route_to"] == ["db"]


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

def test_bare_compact_dbar_name_resolves_from_live_catalog_shape():
    from backend.services.venue_resolver_service import VenueMatch, VenueResolverService

    match = VenueResolverService.resolve_from_catalog(
        "dbar menüsü nedir",
        [VenueMatch("d-bar", "D Bar", "bar")],
    )

    assert match is not None
    assert match.id == "d-bar"


def test_alacarte_count_fetches_dynamic_child_venues_not_parent_hours():
    sql = DatabaseAgent._deterministic_sql(
        "KAÇ ADET ALAKART VAR",
        "restaurant_query",
        {"id": "a-la-carte", "name": "A-La-Carte Restaurant", "kind": "restaurant"},
    )

    assert "record_type" in sql
    assert "LIKE 'a-la-carte-%'" in sql
    assert "WHERE id::text = 'a-la-carte'" not in sql


def test_kac_word_does_not_false_match_opening_time_but_aciliyor_does():
    venue = {"id": "a-la-carte", "name": "A-La-Carte Restaurant", "kind": "restaurant"}

    count_sql = DatabaseAgent._deterministic_sql(
        "kaç adet alakart var", "restaurant_query", venue
    )
    hours_sql = DatabaseAgent._deterministic_sql(
        "alakart kaçta açılıyor", "restaurant_query", venue
    )

    assert "record_type" in count_sql
    assert "open_time" in hours_sql
    assert "WHERE id::text = 'a-la-carte'" in hours_sql


def test_alacarte_collection_formatter_counts_current_database_rows():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [
            {
                "record_type": "a_la_carte_venue",
                "name": "Fish A-La-Carte",
                "cuisine": "Seafood",
                "reservation": True,
                "open_time": "18:30:00",
                "close_time": "21:30:00",
            },
            {
                "record_type": "a_la_carte_venue",
                "name": "Steak A-La-Carte",
                "cuisine": "Steakhouse",
                "reservation": True,
                "open_time": "18:30:00",
                "close_time": "21:30:00",
            },
        ]},
        "tr",
    )

    assert "2 a-la-carte restoran" in answer
    assert "Fish A-La-Carte" in answer
    assert "Steak A-La-Carte" in answer
    assert "Record Type" not in answer


def test_included_drink_family_formatter_is_not_whisky_specific():
    answer = EvidenceResponseFormatter.format_database(
        {
            "query_intent": "catalog_lookup",
            "data": [{
                "source_type": "bar_menu",
                "venue": "D Bar",
                "name": "Vodka",
                "description": "Smirnoff, Gilbeys",
                "category": "included-drinks",
                "price_text": None,
            }],
        },
        "tr",
    )

    assert "**Vodka** seçenekleri" in answer
    assert "Smirnoff ve Gilbeys" in answer
    assert "konaklamanıza dahil" in answer
    assert "Menu Category" not in answer


def test_catalog_location_formatter_groups_matching_drinks_by_bar():
    answer = EvidenceResponseFormatter.format_database(
        {
            "query_intent": "catalog_lookup",
            "query_mode": "locations",
            "query_terms": ["vodka"],
            "data": [
                {"venue": "D Bar", "name": "Vodka"},
                {"venue": "D Bar", "name": "Cosmopolitan"},
                {"venue": "Beach Bar", "name": "Bloody Mary"},
            ],
        },
        "tr",
    )

    assert "Aradığınız seçeneği şu yerlerde" in answer
    assert "**D Bar** — Vodka, Cosmopolitan" in answer
    assert "**Beach Bar** — Bloody Mary" in answer
    assert "Cocktail Name" not in answer


def test_nearby_formatter_hides_internal_ui_metadata():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [{
            "name": "Moonlight Park & Beach",
            "distance": "3.2 km",
            "eta": "10 min by taxi",
            "note": "Sea view and promenade",
            "section": "Tourist Attractions",
            "map_query": "Moonlight Park and Beach Kemer",
            "icon_key": "tree",
            "order_index": 0,
        }]},
        "tr",
    )

    assert "Otelimizin yakınında" in answer
    assert "taksiyle yaklaşık 10 dakika" in answer
    assert "Map Query" not in answer
    assert "Icon Key" not in answer
    assert "Order Index" not in answer

def test_complete_alacarte_and_drink_questions_do_not_absorb_old_context():
    for message in (
        "hangi alakartlar var",
        "alakart menüsü nedir",
        "nerede vodka içebilirim",
        "nerede gin içebilirim",
        "hangi romlar var",
    ):
        assert PreprocessService._is_standalone_query(message) is True

def test_catalog_location_sql_aggregates_each_dynamic_venue_before_row_limit():
    sql, _params = DatabaseAgent._catalog_search_sql(
        ("vodka",), source_types=("bar_menu",), query_mode="locations"
    )

    assert "GROUP BY venue" in sql
    assert "ARRAY_AGG(DISTINCT name ORDER BY name)" in sql
    assert "matched_items" in sql


def test_catalog_location_formatter_accepts_database_aggregated_items():
    answer = EvidenceResponseFormatter.format_database(
        {
            "query_intent": "catalog_lookup",
            "query_mode": "locations",
            "query_terms": ["vodka"],
            "data": [
                {
                    "source_type": "bar_menu",
                    "venue": "The Whippet Inn",
                    "matched_items": ["Absolut Elyx", "Cosmopolitan"],
                    "match_count": 2,
                }
            ],
        },
        "tr",
    )

    assert "**The Whippet Inn**" in answer
    assert "Absolut Elyx, Cosmopolitan" in answer
    assert "matched_items" not in answer

def test_dynamic_drink_plural_terms_are_normalized_without_whisky_special_case():
    assert DatabaseAgent._catalog_search_terms("hangi vodkalar var") == ("vodka",)
    assert DatabaseAgent._catalog_search_terms("hangi cinler var") == ("gin",)
    assert DatabaseAgent._catalog_search_terms("hangi romlar var") == ("rum",)

def test_explicit_restaurant_item_question_keeps_restaurant_scope():
    result = RouterAgent._deterministic_route(
        "ana restoran akşam yemeği menüsünde paçanga böreği var mı"
    )

    assert result["intent"] == "restaurant_query"
    assert result["route_to"] == ["db"]


def test_empty_menu_answers_preserve_dynamic_scope_and_requested_item():
    empty = {"database": {"data": []}}

    dinner = ChatOrchestrator._empty_database_answer(
        "restaurant_query",
        "tr",
        empty,
        "ana restoran akşam yemeği menüsünde paçanga böreği var mı",
    )
    room_service = ChatOrchestrator._empty_database_answer(
        "service_query",
        "tr",
        empty,
        "oda servisinde paçanga böreği var mı",
    )

    assert "ana restoran akşam yemeği menüsünde" in dinner
    assert "**paçanga böreği** bulunmuyor" in dinner
    assert "oda servisi menüsünde" in room_service
    assert "**paçanga böreği** bulunmuyor" in room_service
    assert "doğrulayamadım" not in room_service


def test_empty_answers_use_the_question_entity_for_other_dynamic_domains():
    empty = {"database": {"data": []}}

    drink = ChatOrchestrator._empty_database_answer(
        "bar_query", "tr", empty, "D barda mezcal var mı"
    )
    event = ChatOrchestrator._empty_database_answer(
        "event_query", "tr", empty, "yarın yoga etkinliği var mı"
    )
    facility = ChatOrchestrator._empty_database_answer(
        "facility_query", "tr", empty, "otelde buz pateni pisti var mı"
    )
    service = ChatOrchestrator._empty_database_answer(
        "service_query", "tr", empty, "kuru temizleme hizmeti var mı"
    )

    assert "bar menülerinde **mezcal** bulunmuyor" in drink
    assert "Yarının etkinlik programında **yoga etkinliği** bulunmuyor" in event
    assert "tesis kayıtlarımızda **buz pateni pisti** bulunmuyor" in facility
    assert "hizmet kayıtlarımızda **kuru temizleme hizmeti** bulunmuyor" in service


def test_empty_broad_event_question_uses_event_noun_not_generic_information():
    answer = ChatOrchestrator._empty_database_answer(
        "event_query",
        "tr",
        {"database": {"data": []}},
        "yarının etkinlikleri nedir",
    )

    assert answer == "Yarının etkinlik programında kayıtlı bir etkinlik bulunmuyor."

def test_complete_service_existence_question_does_not_absorb_old_context():
    unrelated_history = [
        {"role": "user", "content": "Bu akşam hangi etkinlikler var?"},
        {"role": "assistant", "content": "Canlı müzik ve yoga etkinlikleri var."},
    ]

    assert PreprocessService._is_new_existence_topic(
        "çamaşırhane var mı", unrelated_history
    ) is True
    assert PreprocessService._is_new_existence_topic(
        "kuru temizleme mevcut mu", unrelated_history
    ) is True


def test_unknown_service_name_uses_dynamic_catalog_route():
    result = RouterAgent._deterministic_route("çamaşırhane var mı")

    assert result["intent"] == "catalog_query"
    assert result["route_to"] == ["db"]


def test_descriptive_service_rows_are_synthesized_instead_of_exposing_columns():
    answer = EvidenceResponseFormatter.format_database(
        {
            "query_intent": "dynamic_sql",
            "request_intent": "catalog_query",
            "request_text": "çamaşırhane var mı",
            "data": [{
                "name": "Laundry Service",
                "price": 25.0,
                "category": "other-services",
                "description": "Same-day laundry service.",
            }],
        },
        "tr",
    )

    assert "otelimizde **çamaşırhane hizmeti** sunuluyor" in answer
    assert "Ücreti **$25**" in answer
    assert "Kategori:" not in answer
    assert "Açıklama:" not in answer


def test_room_problem_routes_without_repeated_clarification():
    for message in (
        "odamda ses var ne yapmam lazım",
        "yan odadan gürültü geliyor",
        "klima çalışmıyor",
        "banyoda su sızıyor",
    ):
        result = RouterAgent._deterministic_route(message)
        assert result["intent"] == "complaint"
        assert result["needs_clarification"] is False


def test_noise_guidance_is_honest_and_reception_focused():
    answer = ChatOrchestrator._support_guidance(
        "Yan odadan yüksek ses geliyor ve şu an oluyor.", "tr"
    )

    assert "resepsiyonu arayın" in answer
    assert "doğrudan bildirim oluşturamıyorum" in answer
    assert "bilgilendiriyorum" not in answer
    assert "hangi saat" not in answer


def test_bare_main_restaurant_menu_questions_ask_for_meal():
    service = ClarificationService()
    for question in (
        "ana restoran menüsü nedir",
        "ana restoran menüsü",
        "ana restoran menüsünü görebilir miyim",
        "ana restoran menüsü nedir\n\n(Lütfen Türkçe yanıt ver.)",
    ):
        decision = service.evaluate(question, question, "tr")
        assert decision is not None, question
        assert decision.missing_fields == ["meal"]

    for question in ("main restaurant menu", "what is the main restaurant menu?"):
        decision = service.evaluate(question, question, "en")
        assert decision is not None, question
        assert decision.missing_fields == ["meal"]


def test_main_restaurant_specific_item_or_meal_does_not_ask_for_meal():
    service = ClarificationService()
    for question in (
        "ana restoran menüsünde çorba var mı",
        "ana restoran menüsünde paçanga böreği var mı",
        "ana restoran akşam yemeği menüsü nedir",
        "ana restoran çalışma saatleri nedir",
    ):
        assert service.evaluate(question, question, "tr") is None


def test_main_restaurant_broad_menu_queries_child_meal_ids():
    sql = DatabaseAgent._deterministic_sql(
        "main restaurant menu",
        "restaurant_query",
        {"id": "main-restaurant", "name": "Main Restaurant", "kind": "restaurant"},
    )

    assert sql is not None
    assert "FROM menu_items" in sql
    assert "restaurant_id LIKE 'main-restaurant%'" in sql
    assert "GROUP BY r.name, mi.category" in sql
    assert "restaurant_id = 'main-restaurant'" not in sql


def test_room_service_hours_do_not_search_menu_item_text():
    sql = DatabaseAgent._deterministic_sql(
        "Oda servisi (Room Service) 24 saat açık mı?", "service_query"
    )

    assert "room_service_availability" in sql
    assert "COUNT(*) FILTER" in sql
    assert "description ILIKE" not in sql


def test_room_service_unknown_hours_are_answered_without_claiming_no_service():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [{"record_type": "room_service_availability", "available_item_count": 42}]},
        "tr",
    )

    assert "Oda servisi hizmetimiz bulunuyor" in answer
    assert "24 saat açık olduğunu" in answer
    assert "doğrulayamıyorum" in answer
    assert "ürün bulunmuyor" not in answer


def test_dietary_criteria_are_queried_separately_and_not_gluten_allergens():
    sql = DatabaseAgent._deterministic_sql(
        "Vejetaryen / Glütensiz / Helal yemek seçenekleriniz var mı?",
        "catalog_query",
    )

    assert sql.count("'dietary_option' AS record_type") == 3
    assert "UNION ALL" in sql
    assert "is_vegetarian IS TRUE" in sql
    assert "allergens ILIKE '%gluten%'" not in sql


def test_dietary_formatter_distinguishes_available_from_unverified():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [
            {"record_type": "dietary_option", "criterion": "vegetarian", "item_count": 362, "examples": ["Vegan Menemen"]},
            {"record_type": "dietary_option", "criterion": "gluten_free", "item_count": 0, "examples": None},
            {"record_type": "dietary_option", "criterion": "halal", "item_count": 0, "examples": None},
        ]},
        "tr",
    )

    assert "seçenekler bulunuyor" in answer
    assert "**362 seçenek**" not in answer
    assert "Glütensiz" in answer and "doğrulayamıyorum" in answer
    assert "Helal" in answer
    assert "bulunmuyor" not in answer.split("**Vejetaryen:**", 1)[1].splitlines()[0]


def test_pool_and_beach_hours_use_structured_natural_output():
    sql = DatabaseAgent._deterministic_sql(
        "Havuz / Plaj saat kaçta açılıyor ve kapanıyor?", "facility_query"
    )
    assert "facility_hours" in sql
    assert "beach_pools_info" in sql

    answer = EvidenceResponseFormatter.format_database(
        {"data": [
            {"record_type": "facility_hours", "facility_code": "beach", "open_time": "07:00:00", "close_time": "19:00:00"},
            {"record_type": "facility_hours", "facility_code": "main_pool", "open_time": "07:00:00", "close_time": "20:00:00"},
        ]},
        "tr",
    )
    assert answer.startswith("Plaj ve havuz kullanım saatlerimiz:")
    assert "**Plaj** — 07:00–19:00" in answer
    assert "Beach Open Time" not in answer


def test_kids_club_is_routed_and_answered_without_unrelated_kids_facilities():
    route = RouterAgent._deterministic_route(
        "Çocuk kulübü (Kids Club) var mı? Kaç yaş arası kabul ediyor?"
    )
    assert route["intent"] == "kids_club_query"

    sql = DatabaseAgent._deterministic_sql(
        "Çocuk kulübü var mı? Kaç yaş arası kabul ediyor?", "kids_club_query"
    )
    assert "kids_club_fact" in sql
    assert "Gaming Room" not in sql

    answer = EvidenceResponseFormatter.format_database(
        {"data": [{
            "record_type": "kids_club_fact",
            "title": "The Kids Club",
            "hours_text": "Our kids' club is open between 10:30 to 23:30.",
            "age_text": "Our kids' club is open to children aged 3 to 16.",
        }]},
        "tr",
    )
    assert "3–16 yaş" in answer
    assert "10:30–23:30" in answer
    assert "Gaming Room" not in answer


def test_multi_spa_service_rows_are_naturalized():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [
            {"name": "Turkish Bath", "is_free": True, "requires_reservation": False, "open_time": "08:00:00", "close_time": "20:00:00"},
            {"name": "Sauna & Steam Room", "is_free": True, "requires_reservation": False, "open_time": "09:00:00", "close_time": "18:00:00"},
        ]},
        "tr",
    )
    assert "kullanımı ücretsiz" in answer
    assert "Türk Hamamı" in answer
    assert "Sauna ve Buhar Odası" in answer
    assert "Ücretsiz:" not in answer
    assert "Rezervasyon gerekli:" not in answer


def test_nearby_compound_question_only_requests_named_target_types():
    sql = DatabaseAgent._deterministic_sql(
        "Merkeze / En yakın plaja / AVM'ye nasıl gidebilirim?", "facility_query"
    )
    assert "nearby_target" in sql
    assert "'center' AS target_type" in sql
    assert "'beach' AS target_type" in sql
    assert "'mall' AS target_type" in sql
    assert "LATERAL" not in sql
    assert "Pharmacy" not in sql

    answer = EvidenceResponseFormatter.format_database(
        {"data": [
            {"record_type": "nearby_target", "target_type": "center", "name": None, "distance": None, "eta": None},
            {"record_type": "nearby_target", "target_type": "beach", "name": "Moonlight Park & Beach", "distance": "3.2 km", "eta": "10 min by taxi"},
            {"record_type": "nearby_target", "target_type": "mall", "name": None, "distance": None, "eta": None},
        ]},
        "tr",
    )
    assert "Moonlight Park & Beach" in answer
    assert "Merkez" in answer and "AVM" in answer
    assert "Pharmacy" not in answer and "ATM" not in answer


def test_turkish_meal_scope_resolves_against_live_style_venue_catalog():
    from backend.services.venue_resolver_service import VenueMatch, VenueResolverService

    catalog = [
        VenueMatch("main-restaurant", "Main Restaurant", "restaurant"),
        VenueMatch("main-restaurant-breakfast", "Breakfast Menu", "restaurant"),
        VenueMatch("main-restaurant-dinner", "Dinner Menu", "restaurant"),
    ]

    breakfast = VenueResolverService.resolve_from_catalog(
        "ana restoran kahvaltı menüsünde vegan yemek neler var", catalog
    )
    dinner = VenueResolverService.resolve_from_catalog(
        "ana restoran akşam yemeği menüsünde paçanga böreği var mı", catalog
    )

    assert breakfast.id == "main-restaurant-breakfast"
    assert dinner.id == "main-restaurant-dinner"


def test_scoped_catalog_terms_keep_filter_but_remove_venue_and_meal_words():
    venue = {
        "id": "main-restaurant-breakfast",
        "name": "Breakfast Menu",
        "kind": "restaurant",
    }
    terms = DatabaseAgent._scoped_catalog_terms(
        "ana restoran kahvaltı menüsünde vegan yemek neler var", venue
    )

    assert terms == ("vegan",)
    assert DatabaseAgent._deterministic_sql(
        "ana restoran kahvaltı menüsünde vegan yemek neler var",
        "catalog_query",
        venue,
    ) is None


def test_vegan_is_not_inferred_from_the_vegetarian_flag():
    sql = DatabaseAgent._deterministic_sql(
        "Otelde vegan yemek var mı?", "catalog_query"
    )

    assert "'vegan' AS criterion" in sql
    assert "is_vegetarian IS TRUE" not in sql
    assert "name ILIKE '%vegan%'" in sql


def test_scoped_restaurant_catalog_search_is_dynamic_and_list_oriented():
    venue = {
        "id": "main-restaurant-breakfast",
        "name": "Breakfast Menu",
        "kind": "restaurant",
    }
    sql, params = DatabaseAgent._catalog_search_sql(
        ("vegan",), venue, ("restaurant_menu",), "list"
    )

    assert "LOWER(venue) = LOWER(:catalog_venue)" in sql
    assert "source_type = :catalog_source_0" in sql
    assert "COUNT(" not in sql.split("SELECT source_type, venue, name", 1)[1]
    assert params["catalog_venue"] == "Breakfast Menu"


def test_scoped_catalog_list_shows_current_items_without_record_count():
    answer = EvidenceResponseFormatter.format_database(
        {
            "query_intent": "catalog_lookup",
            "query_mode": "list",
            "request_text": "ana restoran kahvaltı menüsünde vegan yemek neler var",
            "data": [
                {
                    "source_type": "restaurant_menu",
                    "venue": "Breakfast Menu",
                    "name": "Vegan Menemen",
                    "description": "",
                    "category": "vegan-sicak vegetarian vejetaryen",
                    "price_text": "Included",
                },
                {
                    "source_type": "restaurant_menu",
                    "venue": "Breakfast Menu",
                    "name": "Vegan Simit",
                    "description": "",
                    "category": "vegan-ekmekler vegetarian vejetaryen",
                    "price_text": "Included",
                },
            ],
        },
        "tr",
    )

    assert "Ana restoran kahvaltı menüsü" in answer
    assert "Vegan Menemen" in answer and "Vegan Simit" in answer
    assert "2 seçenek" not in answer
    assert "Item Count" not in answer
