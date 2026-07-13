from backend.agents.db_agent import DatabaseAgent


def test_deterministic_restaurant_sql_covers_common_facts():
    cases = {
        "ana restourant kacta aciliyo": (
            "main-restaurant", "open_time"
        ),
        "snak restorani saat kacta kapaniyoo": (
            "snack-restaurant", "close_time"
        ),
        "a la carte rezerwasyon gereklimi ve kacta acilio": (
            "a-la-carte", "reservation", "open_time"
        ),
    }

    for question, expected in cases.items():
        sql = DatabaseAgent._deterministic_sql(question, "restaurant_query")
        assert sql is not None
        assert sql.endswith("LIMIT 1;")
        for fragment in expected:
            assert fragment in sql


def test_deterministic_sql_falls_back_for_unknown_scope():
    assert DatabaseAgent._deterministic_sql(
        "menude ne var", "restaurant_query"
    ) is None
    assert DatabaseAgent._deterministic_sql(
        "ana restoran saatleri", "bar_query"
    ) is None

