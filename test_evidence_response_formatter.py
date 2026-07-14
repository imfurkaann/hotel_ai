from backend.services.evidence_response_formatter import EvidenceResponseFormatter


def test_formatter_uses_verified_time_without_model_call():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [{"open_time": "07:00:00"}], "records_found": 1},
        "tr",
    )

    assert "07:00" in answer
    assert "A\u00e7\u0131l\u0131\u015f" in answer
    assert "12:30" not in answer


def test_formatter_localizes_boolean_and_help_text():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [{"name": "A-La-Carte", "reservation": True}], "records_found": 1},
        "en",
    )

    assert "Reservation required: Yes" in answer
    assert "Can I help with anything else?" in answer


def test_formatter_does_not_expose_database_error_details():
    answer = EvidenceResponseFormatter.format_database(
        {"error": "SELECT failed: private detail", "data": []},
        "en",
    )

    assert "private detail" not in answer
    assert "couldn't verify" in answer


def test_menu_summary_renders_markdown_without_raw_labels():
    rows = [
        {
            "venue_name": "A-La-Carte Restaurant",
            "category": "appetizers",
            "item_count": 13,
            "examples": ["Ahtapot Izgara / Grilled Octopus", "Ahtapot Salatası / Octopus Salad"],
        },
        {
            "venue_name": "A-La-Carte Restaurant",
            "category": "desserts",
            "item_count": 2,
            "examples": ["Baklava", "Künefe"],
        },
    ]

    answer = EvidenceResponseFormatter.format_database({"data": rows}, "tr")

    assert "Venue Name" not in answer
    assert "Item Count" not in answer
    assert "['" not in answer
    assert "**Başlangıçlar** (13 çeşit)" in answer
    assert "Ahtapot Izgara / Grilled Octopus" in answer


def test_menu_summary_handles_stringified_examples_array():
    rows = [
        {
            "venue_name": "Beach Bar",
            "category": "cocktails",
            "item_count": 2,
            "examples": "['Mojito', 'Aperol Spritz']",
        },
    ]

    answer = EvidenceResponseFormatter.format_database({"data": rows}, "en")

    assert "**Cocktails** (2 items): Mojito, Aperol Spritz" in answer
    assert "['" not in answer


def test_unverified_language_falls_back_to_multilingual_grm():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [{"open_time": "07:00:00"}], "records_found": 1},
        "de",
    )

    assert answer is None
