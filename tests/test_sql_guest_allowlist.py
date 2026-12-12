"""The NL-to-SQL path may only read allowlisted guest tables."""

import pytest

import backend.agents.db_agent as db_module
from backend.agents.db_agent import DatabaseAgent


class _NoLLM:
    pass


@pytest.fixture
def agent(monkeypatch):
    monkeypatch.setattr(
        db_module, "_SCHEMA_TABLES", frozenset({"restaurants", "menu_items", "hotel_info"})
    )
    monkeypatch.setattr(
        db_module,
        "_RESTRICTED_NAMES",
        frozenset({
            "documents", "admin_notifications", "account", "jwks",
            "neon_auth", "services",
        }),
    )
    return DatabaseAgent(_NoLLM())


def test_live_schema_exposes_only_guest_tables():
    live = {"restaurants", "documents", "admin_notifications", "parking_services", "admin_users"}

    accessible, restricted = db_module._partition_tables(live)

    assert accessible == ["restaurants"]
    assert restricted == {"documents", "admin_notifications", "parking_services", "admin_users"}


@pytest.mark.parametrize("sql", [
    "SELECT content FROM documents LIMIT 10",
    "SELECT title FROM admin_notifications LIMIT 10",
    "SELECT r.name, d.content FROM restaurants r, documents d LIMIT 10",
    "SELECT content FROM (documents) LIMIT 10",
    'SELECT content FROM"documents" LIMIT 10',
    "SELECT password FROM restaurants, neon_auth.account LIMIT 10",
    "SELECT name FROM restaurants UNION TABLE jwks LIMIT 10",
    'SELECT name AS "\'" FROM restaurants, documents WHERE name = \'x\' LIMIT 10',
    "SELECT query_to_xml('select content from docu' || 'ments', true, true, '') FROM restaurants LIMIT 10",
    "SELECT usename FROM restaurants, pg_user LIMIT 10",
    'SELECT name FROM restaurants, U&"d\\006Fcuments" LIMIT 10',
])
def test_non_guest_tables_cannot_be_reached(agent, sql):
    safe, _reason = agent._validate_sql(sql)

    assert safe is False


@pytest.mark.parametrize("sql", [
    "SELECT name FROM restaurants LIMIT 10",
    "SELECT r.name, m.name FROM restaurants r JOIN menu_items m ON m.restaurant_id = r.id LIMIT 10",
    "SELECT name FROM menu_items WHERE name ILIKE '%services%' LIMIT 10",
    "SELECT name FROM menu_items WHERE name ILIKE '%chef''s documents%' LIMIT 10",
])
def test_ordinary_guest_queries_stay_valid(agent, sql):
    assert agent._validate_sql(sql) == (True, "ok")
