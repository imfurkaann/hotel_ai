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


def test_unverified_language_falls_back_to_multilingual_grm():
    answer = EvidenceResponseFormatter.format_database(
        {"data": [{"open_time": "07:00:00"}], "records_found": 1},
        "de",
    )

    assert answer is None
