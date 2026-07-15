"""Regression tests for automatic live database schema access."""

import backend.agents.db_agent as db_module
from backend.agents.db_agent import DatabaseAgent


class _NoLLM:
    pass


def _install_schema(monkeypatch):
    monkeypatch.setattr(
        db_module,
        "_SCHEMA_TABLES",
        frozenset({"restaurants", "parking_services", "admin_users"}),
    )
    monkeypatch.setattr(
        db_module,
        "_SCHEMA_COLUMNS",
        {
            "restaurants": frozenset({"id", "name"}),
            "parking_services": frozenset({"id", "name", "parking_fee", "open_time"}),
            "admin_users": frozenset({"id", "password_hash"}),
        },
    )
    monkeypatch.setattr(
        db_module,
        "_SCHEMA_NEIGHBORS",
        {"restaurants": frozenset(), "parking_services": frozenset(), "admin_users": frozenset()},
    )


def test_new_business_table_is_selected_without_catalog_change(monkeypatch):
    _install_schema(monkeypatch)
    agent = DatabaseAgent(_NoLLM())

    selected = agent._select_relevant_tables(
        "Otopark ucretli mi?", "facility_query"
    )
    assert agent._validate_sql(
        "SELECT name, parking_fee FROM parking_services LIMIT 10"
    ) == (True, "ok")
    safe, reason = agent._validate_sql("SELECT id, password_hash FROM admin_users LIMIT 10")
    assert safe is False
    assert "Private table" in reason

    assert "parking_services" in selected


def test_runtime_schema_table_is_readable_but_private_table_stays_blocked(monkeypatch):
    _install_schema(monkeypatch)
    agent = DatabaseAgent(_NoLLM())

