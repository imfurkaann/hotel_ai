"""A live table stays unreadable until it is added to the guest allowlist."""

import backend.agents.db_agent as db_module
from backend.agents.db_agent import DatabaseAgent


class _NoLLM:
    pass


def test_unlisted_business_table_is_not_exposed(monkeypatch):
    monkeypatch.setattr(
        db_module,
        "_SCHEMA_TABLES",
        frozenset({"restaurants", "parking_services", "admin_users"}),
    )
    agent = DatabaseAgent(_NoLLM())

    safe, reason = agent._validate_sql(
        "SELECT name, parking_fee FROM parking_services LIMIT 10"
    )
    assert safe is False
    assert "not guest-accessible" in reason

    safe, reason = agent._validate_sql("SELECT id, password_hash FROM admin_users LIMIT 10")
    assert safe is False
    assert "Private table" in reason
