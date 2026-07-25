from backend.agents.db_agent import DatabaseAgent
from backend.services.clarification_service import ClarificationService
from backend.services.venue_resolver_service import VenueMatch, VenueResolverService


CATALOG = [
    VenueMatch("a-la-carte", "A-La-Carte Restaurant", "restaurant"),
    VenueMatch("a-la-carte-fish-a-la-carte", "Fish A-La-Carte", "restaurant"),
    VenueMatch("a-la-carte-steak-a-la-carte", "Steak A-La-Carte", "restaurant"),
    VenueMatch("irish-pub", "Irish Pub", "bar"),
    VenueMatch("d-bar", "D Bar", "bar"),
]


def test_live_catalog_resolves_turkish_alakart_spelling_to_steak():
    match = VenueResolverService.resolve_from_catalog(
        "Steak alakart menünüzde neler var?", CATALOG
    )

    assert match is not None
    assert match.id == "a-la-carte-steak-a-la-carte"


def test_named_venue_prevents_redundant_menu_clarification():
    decision = ClarificationService().evaluate(
        "Steak alakart menünüzde neler var?",
        "Steak alakart menünüzde neler var?",
        "tr",
        has_resolved_venue=True,
    )

    assert decision is None


def test_resolved_steak_menu_uses_exact_database_id_and_category_summary():
    sql = DatabaseAgent._deterministic_sql(
        "Steak alakart menünüzde neler var?",
        "restaurant_query",
        {
            "id": "a-la-carte-steak-a-la-carte",
            "name": "Steak A-La-Carte",
            "kind": "restaurant",
        },
    )

    assert sql is not None
    assert "restaurant_id = 'a-la-carte-steak-a-la-carte'" in sql
    assert "FROM menu_items" in sql
    assert "GROUP BY category" in sql


def test_generic_menu_question_still_requires_clarification():
    decision = ClarificationService().evaluate(
        "Menüde neler var?", "Menüde neler var?", "tr"
    )

    assert decision is not None
    assert decision.missing_fields == ["venue", "meal"]

def test_d_bar_turkish_suffix_and_compact_spellings_resolve_to_same_venue():
    for question in (
        "dbarda hangi viskiler var?",
        "D barda hangi viskiler var?",
        "D Bar'da hangi viskiler var?",
    ):
        match = VenueResolverService.resolve_from_catalog(question, CATALOG)
        assert match is not None
        assert match.id == "d-bar"
