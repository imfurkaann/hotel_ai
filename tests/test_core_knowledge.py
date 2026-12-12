"""The hotel knowledge text is complete, clean and honest about stale data."""

import asyncio
from datetime import datetime

from backend.core.knowledge import (
    KnowledgeBase, build_knowledge, data_issues, merge_chunks, open_now,
)


def _data(**overrides):
    data = {
        "hotel_info": [{
            "phone": "+90 1", "email": "a@hotel.test", "whatsapp": "+90 2",
            "wifi_name": "Guest", "wifi_password": "secret1", "check_in_start": "12:00",
            "check_in_end": "18:00", "check_out": "12:00",
            "cancellation_policy": "Free up to 24h.", "about_text": "Nice.",
        }],
        "restaurants": [{
            "id": "main-restaurant-lunch", "name": "Lunch Menu", "cuisine": "Buffet",
            "open_time": "12:30:00", "close_time": "14:30:00", "description": "",
            "reservation": False,
        }],
        "menu_items": [
            {"restaurant_id": "main-restaurant-lunch", "category": "soups", "name": "Yayla Soup",
             "description": "YAYLA SOUP - Hot buffet", "price": 0.0, "is_vegetarian": True,
             "allergens": "[\"milk\"]"},
            {"restaurant_id": "main-restaurant-lunch", "category": "soups", "name": "Yayla Soup",
             "description": "", "price": 0.0, "is_vegetarian": True, "allergens": "[]"},
            {"restaurant_id": "main-restaurant-lunch", "category": "soups", "name": "6.0",
             "description": "", "price": 0.0, "is_vegetarian": False, "allergens": "[]"},
        ],
        "bars": [
            {"id": "irish-pub", "name": "Irish Pub", "description": "Pub.",
             "open_time": "21:00:00", "close_time": "05:00:00", "highlights": ""},
            {"id": "d-bar", "name": "D Bar", "description": "Open air.",
             "open_time": "10:00:00", "close_time": "23:30:00", "highlights": ""},
        ],
        "bar_menu_items": [
            {"bar_id": "irish-pub", "category": "beer", "name": "Duvel", "price_text": "8€",
             "description": "Beer"},
            {"bar_id": "d-bar", "category": "beer", "name": "Duvel", "price_text": "8€",
             "description": "Beer"},
        ],
        "events": [
            {"title": "Water Polo", "location": "Pool", "date": "2026-07-16",
             "start_time": "16:00", "end_time": "17:00", "category": "sports"},
        ],
        "documents": [
            {"category": "policy", "content": "Deposit is 500 TL. Visitors 09:00-22:00."},
            {"category": "policy",
             "content": "Visitors 09:00-22:00.\nMail: info@hotelexample.com\nTowel loss 50 TL."},
        ],
    }
    data.update(overrides)
    return data


def test_menu_is_grouped_cleaned_and_keeps_diet_flags():
    text = build_knowledge(_data(), today="2026-07-10")

    assert text.count("Yayla Soup") == 1
    assert "(V; allergens: milk)" in text
    assert "6.0" not in text


def test_bar_item_is_listed_once_with_every_bar_and_price():
    text = build_knowledge(_data(), today="2026-07-10")

    assert text.count("Duvel") == 1
    line = next(line for line in text.splitlines() if "Duvel" in line)
    assert "8€" in line and "Irish Pub" in line and "D Bar" in line


def test_upcoming_events_are_listed_with_dates():
    text = build_knowledge(_data(), today="2026-07-10")

    assert "2026-07-16 16:00" in text


def test_past_events_are_never_presented_as_scheduled():
    text = build_knowledge(_data(), today="2026-12-12")

    assert "2026-07-16" not in text
    assert "NO EVENTS ARE SCHEDULED" in text
    assert "Water Polo" in text  # still known as a kind of activity


def test_documents_are_merged_once_without_placeholder_contacts():
    text = build_knowledge(_data(), today="2026-07-10")

    assert text.count("Visitors 09:00-22:00.") == 1
    assert "Towel loss 50 TL." in text
    assert "hotelexample" not in text


def test_overlapping_chunks_are_joined_without_repetition():
    assert merge_chunks(["alpha beta gamma delta", "gamma delta epsilon"]) == (
        "alpha beta gamma delta epsilon"
    )


def test_open_now_handles_hours_past_midnight():
    status = open_now(_data(), datetime(2026, 7, 10, 1, 30))

    assert "Irish Pub" in status
    assert "D Bar" not in status


def test_chunks_stored_out_of_order_are_put_back_in_order():
    chunks = [
        "epsilon zeta eta theta iota",
        "alpha beta gamma delta",
        "gamma delta epsilon zeta eta theta",
        "gamma delta epsilon zeta eta theta",
    ]

    assert merge_chunks(chunks) == "alpha beta gamma delta epsilon zeta eta theta iota"


def test_a_la_carte_sub_venues_share_the_reservation_rule():
    venues = [
        {"id": "a-la-carte", "name": "A-La-Carte Restaurant", "reservation": True},
        {"id": "a-la-carte-fish", "name": "Fish A-La-Carte", "reservation": False},
    ]
    text = build_knowledge(_data(restaurants=venues), today="2026-07-10")

    line = next(line for line in text.splitlines() if "Fish A-La-Carte" in line)
    assert "reservation required" in line and "no reservation" not in line


def test_meal_periods_belong_to_their_restaurant_and_are_not_venues():
    venues = [
        {"id": "main-restaurant", "name": "Main Restaurant",
         "open_time": "07:00:00", "close_time": "21:00:00"},
        {"id": "main-restaurant-lunch", "name": "Lunch Menu",
         "open_time": "12:30:00", "close_time": "14:30:00"},
    ]
    data = _data(restaurants=venues)

    text = build_knowledge(data, today="2026-07-10")
    status = open_now(data, datetime(2026, 7, 10, 13, 0))

    main = next(line for line in text.splitlines() if line.startswith("- Main Restaurant |"))
    assert "meals: Lunch Menu 12:30-14:30" in main
    assert "- Lunch Menu |" not in text
    assert "Main Restaurant (until 21:00)" in status and "Lunch Menu" not in status


def test_meal_menus_are_titled_with_their_restaurant_and_hours():
    venues = [
        {"id": "main-restaurant", "name": "Main Restaurant"},
        {"id": "main-restaurant-lunch", "name": "Lunch Menu",
         "open_time": "12:30:00", "close_time": "14:30:00"},
    ]
    text = build_knowledge(_data(restaurants=venues), today="2026-07-10")

    assert "### Main Restaurant — Lunch Menu (12:30-14:30)" in text


def test_document_headings_sit_below_the_knowledge_sections():
    docs = [{"category": "package_info",
             "content": "## Bars\n### Hours\n- Lobby Bar: 10:00 - 02:00"}]
    text = build_knowledge(_data(documents=docs), today="2026-07-10")
    policy = text[text.index("## POLICY AND PACKAGE DETAILS"):]

    assert "- Lobby Bar: 10:00 - 02:00" in policy
    assert not [line for line in policy.splitlines()[1:] if line.startswith(("## ", "### "))
                and line != "### package_info"]


def test_description_repeating_the_name_in_turkish_capitals_is_dropped():
    items = [{"restaurant_id": "main-restaurant-lunch", "category": "hot", "name": "Etli Pirasa Dolmasi",
              "description": "ETLİ PIRASA DOLMASI - İtalyan / Sıcak Büfe", "price": 0.0,
              "is_vegetarian": False, "allergens": "[]"}]
    text = build_knowledge(_data(menu_items=items), today="2026-07-10")

    assert "Etli Pirasa Dolmasi" in text and "ETLİ" not in text


def test_drinks_served_at_the_same_bars_share_one_line():
    drinks = [
        {"bar_id": bar, "category": "beer", "name": name, "price_text": "8€", "description": ""}
        for bar in ("irish-pub", "d-bar") for name in ("Duvel", "Efes")
    ]
    text = build_knowledge(_data(bar_menu_items=drinks), today="2026-07-10")

    lines = [line for line in text.splitlines() if "Duvel" in line or "Efes" in line]
    assert len(lines) == 1
    assert all(part in lines[0] for part in ("beer", "D Bar", "Irish Pub", "Duvel 8€", "Efes 8€"))


def test_data_issues_name_what_the_hotel_should_fix():
    data = _data(menu_items=[
        {"restaurant_id": "main-restaurant-lunch", "category": "soups", "name": "6.0", "price": 0},
        {"restaurant_id": "gone", "category": "soups", "name": "Soup", "price": 0},
    ], bar_menu_items=[{"bar_id": "gone-bar", "category": "beer", "name": "Efes", "price_text": ""}])

    issues = data_issues(data, today="2026-12-12")

    assert any("no upcoming events" in issue for issue in issues)
    assert any("'6.0'" in issue for issue in issues)
    assert any("'Soup'" in issue and "gone" in issue for issue in issues)
    assert any("'Efes'" in issue and "gone-bar" in issue for issue in issues)


def test_clean_data_has_no_issues():
    clean = _data(menu_items=[
        {"restaurant_id": "main-restaurant-lunch", "category": "soups", "name": "Soup", "price": 0},
    ])

    assert data_issues(clean, today="2026-07-10") == []


class _SlowSource(KnowledgeBase):
    """Counts loads; each load returns a different Wi-Fi password."""

    def __init__(self):
        super().__init__(session_factory=None, ttl_seconds=0)
        self.loads = 0

    async def _load(self):
        self.loads += 1
        await asyncio.sleep(0.01)
        info = dict(_data()["hotel_info"][0], wifi_password=f"v{self.loads}")
        return _data(hotel_info=[info])


def test_expired_knowledge_is_served_at_once_and_refreshed_once_in_the_background():
    async def scenario():
        source = _SlowSource()
        now = datetime(2026, 7, 10, 12, 0)
        first, _ = await source(now)                  # nothing cached: must wait
        stale = await asyncio.gather(*(source(now) for _ in range(5)))
        await asyncio.sleep(0.05)                     # let the refresh finish
        fresh, _ = await source(now)
        return source.loads, first, [text for text, _ in stale], fresh

    loads, first, stale, fresh = asyncio.run(scenario())

    assert "v1" in first
    assert all("v1" in text for text in stale)
    assert "v2" in fresh
    assert loads in (2, 3)  # one background refresh, plus the one the last call may start


def test_status_says_which_activities_are_running_later_or_over():
    data = {"wellness_services": [
        {"name": "Dart Games", "open_time": "19:00", "close_time": "22:30"},
        {"name": "Table Tennis", "open_time": "09:00", "close_time": "23:59"},
        {"name": "Morning Yoga", "open_time": "23:45", "close_time": "23:59"},
    ]}

    status = open_now(data, datetime(2026, 12, 12, 23, 29))

    assert "Activities running now: Table Tennis (until 23:59)" in status
    assert "later today: Morning Yoga (from 23:45)" in status
    assert "already over today: Dart Games" in status
