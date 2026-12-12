"""The read-only role grants exactly what the assistant reads, no more."""
import re
from pathlib import Path

from backend.core.knowledge import SOURCE_TABLES

SCRIPT = Path(__file__).parent.parent / "scripts" / "create_source_readonly_role.sql"


def test_role_can_read_every_knowledge_table_and_nothing_else():
    sql = SCRIPT.read_text(encoding="utf-8")
    start = sql.index("GRANT SELECT ON\n")
    block = sql[start:sql.index("TO hotel_source_reader;", start)]

    assert set(re.findall(r"public\.(\w+)", block)) == set(SOURCE_TABLES)


def test_reservations_are_readable_only_through_the_lookup_columns():
    sql = SCRIPT.read_text(encoding="utf-8")

    assert "GRANT SELECT (reservation_code, surname" in sql
    assert "public.reservations\n" not in sql
