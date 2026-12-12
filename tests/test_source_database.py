"""Hotel data is read through its own connection when one is configured."""

from backend.models import database


def test_without_a_read_only_url_the_application_connection_is_used():
    assert database.source_sessions("") is database.AsyncSessionLocal


def test_a_read_only_url_gets_its_own_engine():
    sessions = database.source_sessions("postgresql+asyncpg://reader:x@localhost/hotel")

    assert sessions is not database.AsyncSessionLocal
    assert sessions.kw["bind"].url.username == "reader"
