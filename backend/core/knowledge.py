"""Turns the hotel database into one compact, clean text for the model.

The whole guest-facing knowledge of a hotel is small enough to sit in the prompt,
where the provider caches it. Nothing is retrieved per question, so nothing can
be missed by a router or a generated query.

This module is the only place that knows this hotel's source tables; supporting
another hotel means writing another loader that produces the same text.
"""
from __future__ import annotations

import asyncio
import json
import re
import time as monotonic_clock
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text

from backend.config import logger

SOURCE_TABLES = (
    "hotel_info", "beach_pools_info", "restaurants", "menu_items", "bars",
    "bar_menu_items", "room_service_items", "spa_services", "wellness_services",
    "kids_services", "kids_service_items", "kids_activities", "nearby_guide_items",
    "events", "documents",
)
_JUNK_NAME = re.compile(r"^[\d\W_]*$")
_PLACEHOLDER = re.compile(r"hotelexample|XXX")
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _clean(value: Any) -> str:
    return " ".join(str(value or "").replace("�", "-").split())


def _fold(text: str) -> str:
    """Casefold without accents: Turkish "ETLİ" and "Etli" compare equal."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


def _clock(value: Any) -> str:
    return str(value or "")[:5]


def _hours(row: Dict[str, Any], prefix: str = "") -> str:
    start, end = _clock(row.get(f"{prefix}open_time")), _clock(row.get(f"{prefix}close_time"))
    return f"{start}-{end}" if start and end else ""


def _allergens(value: Any) -> str:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = [value]
    return ", ".join(_clean(item) for item in value or [] if _clean(item))


def _fields(*parts: str) -> str:
    return "- " + " | ".join(part for part in parts if part)


def _overlap(left: str, right: str) -> int:
    """Length of the longest end of `left` that is also the start of `right`."""
    for size in range(min(len(left), len(right)), 7, -1):
        if left.endswith(right[:size]):
            return size
    return 0


def merge_chunks(chunks: List[str]) -> str:
    """Rejoin document chunks in reading order, without the text they share.

    The table keeps no chunk position, so the order is recovered from the
    overlaps between neighbouring chunks.
    """
    remaining = list(dict.fromkeys(chunk.strip() for chunk in chunks if chunk.strip()))
    documents = []
    while remaining:
        # Start where no other chunk leads in.
        current = next(
            (c for c in remaining if not any(o != c and _overlap(o, c) for o in remaining)),
            remaining[0],
        )
        remaining.remove(current)
        while remaining:
            following = max(remaining, key=lambda chunk: _overlap(current, chunk))
            size = _overlap(current, following)
            if not size:
                break
            current += following[size:]
            remaining.remove(following)
        documents.append(current)
    return "\n".join(documents)


def _info_section(data: Dict[str, List[dict]]) -> List[str]:
    lines = ["## HOTEL INFORMATION"]
    for row in data.get("hotel_info", []):
        lines += [
            f"Reception phone: {row.get('phone')} | WhatsApp: {row.get('whatsapp')} | Email: {row.get('email')}",
            f"Wi-Fi network: {row.get('wifi_name')} | Wi-Fi password: {row.get('wifi_password')}",
            f"Check-in: {row.get('check_in_start')}-{row.get('check_in_end')} | Check-out: {row.get('check_out')}",
            f"Cancellation: {_clean(row.get('cancellation_policy'))}",
            f"About: {_clean(row.get('about_text'))}",
        ]
    for row in data.get("beach_pools_info", []):
        lines.append("## BEACH AND POOLS")
        for label, key in (
            ("Private beach", "beach"), ("Main pool", "main_pool"),
            ("Indoor pool", "indoor_pool"), ("Kids pool", "kids_pool"),
        ):
            lines.append(_fields(label, _hours(row, f"{key}_"), _clean(row.get(f"{key}_description"))))
        lines.append(f"Notes: {_clean(row.get('beach_notes'))} {_clean(row.get('general_notes'))}")
    return lines


def _is_meal_row(row: dict) -> bool:
    # "main-restaurant-lunch" is a meal period of the main restaurant, not a venue.
    return str(row.get("id")).startswith("main-restaurant-")


def _venue_section(data: Dict[str, List[dict]]) -> List[str]:
    lines = ["## RESTAURANTS"]
    restaurants = data.get("restaurants", [])
    meals = ", ".join(f"{_clean(row.get('name'))} {_hours(row)}"
                      for row in restaurants if _is_meal_row(row))
    # "a-la-carte-fish" is a room of "a-la-carte" and shares its booking rule.
    booked = [str(row.get("id")) for row in restaurants if row.get("reservation")]
    for row in restaurants:
        if _is_meal_row(row):
            continue
        venue = str(row.get("id"))
        needs_booking = any(venue == parent or venue.startswith(f"{parent}-") for parent in booked)
        lines.append(_fields(
            _clean(row.get("name")), _hours(row), _clean(row.get("cuisine")),
            "reservation required" if needs_booking else "no reservation needed",
            _clean(row.get("description")),
            f"meals: {meals}" if venue == "main-restaurant" and meals else "",
        ))
    lines.append("## BARS")
    for row in data.get("bars", []):
        lines.append(_fields(
            _clean(row.get("name")), _hours(row), _clean(row.get("description")),
            _clean(row.get("highlights")),
        ))
    return lines


def _menu_title(row: dict, main_name: str) -> str:
    name = _clean(row.get("name"))
    if not _is_meal_row(row):
        return name
    hours = _hours(row)
    return f"{main_name} — {name}" + (f" ({hours})" if hours else "")


def _menu_section(data: Dict[str, List[dict]]) -> List[str]:
    restaurants = data.get("restaurants", [])
    main_name = next((_clean(row.get("name")) for row in restaurants
                      if row.get("id") == "main-restaurant"), "Main Restaurant")
    names = {row["id"]: _menu_title(row, main_name) for row in restaurants}
    menus: Dict[str, Dict[str, Dict[str, str]]] = {}
    for row in data.get("menu_items", []):
        name = _clean(row.get("name"))
        if not name or _JUNK_NAME.match(name):
            continue
        flags = []
        if row.get("is_vegetarian"):
            flags.append("V")
        if allergens := _allergens(row.get("allergens")):
            flags.append(f"allergens: {allergens}")
        if price := float(row.get("price") or 0):
            flags.append(f"price {price:g}")
        entry = f"{name} ({'; '.join(flags)})" if flags else name
        # Most descriptions only repeat the name; keep the ones that add something.
        description = _clean(row.get("description"))
        if description and not _fold(description).startswith(_fold(name)[:6]):
            entry += f" [{description}]"
        menu = menus.setdefault(row.get("restaurant_id"), {})
        menu.setdefault(_clean(row.get("category")), {}).setdefault(name.casefold(), entry)

    lines = [
        "## FOOD MENUS",
        "(V) means vegetarian. Items without a price are included in the board. "
        "Allergen information exists only where stated; its absence does NOT mean allergen-free.",
    ]
    for venue, categories in menus.items():
        lines.append(f"### {names.get(venue, venue)}")
        for category, items in categories.items():
            lines.append(f"{category}: {'; '.join(items.values())}")
    return lines


def _bar_menu_section(data: Dict[str, List[dict]]) -> List[str]:
    bars = {row["id"]: _clean(row.get("name")) for row in data.get("bars", [])}
    served_at: Dict[Tuple[str, str, str], List[str]] = {}
    for row in data.get("bar_menu_items", []):
        name = _clean(row.get("name"))
        if not name or _JUNK_NAME.match(name):
            continue
        key = (_clean(row.get("category")), name, _clean(row.get("price_text")))
        bar = bars.get(row.get("bar_id"), str(row.get("bar_id")))
        if bar not in served_at.setdefault(key, []):
            served_at[key].append(bar)

    # One line per category and set of bars keeps each bar name out of every row.
    groups: Dict[Tuple[str, str], List[str]] = {}
    for (category, name, price), places in sorted(served_at.items()):
        groups.setdefault((category, ", ".join(sorted(places))), []).append(
            f"{name} {price}" if price else name
        )
    lines = ["## DRINK MENUS", "A drink without a price is included in the board."]
    lines += [f"- {category} (at {places}): {'; '.join(drinks)}"
              for (category, places), drinks in groups.items()]
    return lines


def _service_section(data: Dict[str, List[dict]]) -> List[str]:
    lines = ["## ROOM SERVICE (extra charge, prices in EUR)"]
    by_category: Dict[str, List[str]] = {}
    for row in data.get("room_service_items", []):
        if row.get("is_available") is False:
            continue
        price = float(row.get("price") or 0)
        name = _clean(row.get("name"))
        by_category.setdefault(_clean(row.get("category")), []).append(
            f"{name} {price:g}" if price else name
        )
    lines += [f"{category}: {'; '.join(items)}" for category, items in by_category.items()]

    lines.append("## SPA")
    for row in data.get("spa_services", []):
        lines.append(_fields(
            _clean(row.get("name")), _hours(row),
            "free" if row.get("is_free") else f"paid: {_clean(row.get('price'))}",
            "reservation required" if row.get("requires_reservation") else "",
            _clean(", ".join(row["tags"]) if isinstance(row.get("tags"), list) else row.get("tags")),
        ))
    lines.append("## SPORTS AND WELLNESS ACTIVITIES")
    for row in data.get("wellness_services", []):
        lines.append(_fields(
            _clean(row.get("name")), _hours(row), "paid" if row.get("is_paid") else "free",
            "reservation required" if row.get("requires_reservation") else "",
        ))

    lines.append("## KIDS")
    details: Dict[str, List[str]] = {}
    for row in data.get("kids_service_items", []):
        details.setdefault(row.get("service_id"), []).append(_clean(row.get("content")))
    weekly: Dict[str, Dict[str, List[str]]] = {}
    for row in data.get("kids_activities", []):
        weekly.setdefault(row.get("service_id"), {}).setdefault(row.get("day"), []).append(
            f"{_clock(row.get('time'))} {_clean(row.get('event'))}"
        )
    for row in data.get("kids_services", []):
        service = row.get("id")
        lines.append(_fields(
            _clean(row.get("title")), _clean(row.get("description")),
            " ".join(details.get(service, [])),
        ))
        for day, entries in sorted(
            weekly.get(service, {}).items(),
            key=lambda pair: _WEEKDAYS.index(pair[0]) if pair[0] in _WEEKDAYS else 7,
        ):
            lines.append(f"  {day}: {', '.join(sorted(entries))}")

    lines.append("## NEARBY")
    for row in data.get("nearby_guide_items", []):
        lines.append(_fields(
            _clean(row.get("name")), _clean(row.get("distance")), _clean(row.get("eta")),
            _clean(row.get("note")), _clean(row.get("phone")),
        ))
    return lines


def _event_section(data: Dict[str, List[dict]], today: str) -> List[str]:
    events = sorted(
        data.get("events", []),
        key=lambda row: (str(row.get("date")), str(row.get("start_time"))),
    )
    upcoming = [row for row in events if str(row.get("date"))[:10] >= today]
    lines = ["## EVENTS AND ENTERTAINMENT"]
    grouped: Dict[Tuple[str, str], List[str]] = {}
    for row in upcoming:
        when = f"{str(row.get('date'))[:10]} {_clock(row.get('start_time'))}"
        grouped.setdefault((_clean(row.get("title")), _clean(row.get("location"))), []).append(when)
    if grouped:
        lines += [_fields(title, place, ", ".join(times)) for (title, place), times in grouped.items()]
        return lines

    lines.append(
        "NO EVENTS ARE SCHEDULED from today on. Never state or guess a date or time for one. "
        "The hotel has held these kinds of events before; reception has the current programme:"
    )
    for title, place in sorted({
        (_clean(row.get("title")), _clean(row.get("location"))) for row in events
    }):
        lines.append(_fields(title, place))
    return lines


def _document_section(data: Dict[str, List[dict]]) -> List[str]:
    by_category: Dict[str, List[str]] = {}
    for row in data.get("documents", []):
        by_category.setdefault(_clean(row.get("category")), []).append(str(row.get("content") or ""))
    lines = [
        "## POLICY AND PACKAGE DETAILS (valid hotel facts: fees, deposits, what is included. "
        "Where a section above says otherwise, the section above wins)"
    ]
    for category, chunks in by_category.items():
        document = merge_chunks(chunks)
        lines.append(f"### {category}")
        lines.append("\n".join(
            # Demote the document's own headings below this section's level.
            f"##{line}" if line.startswith("#") else line
            for line in document.splitlines()
            if line.strip() and not _PLACEHOLDER.search(line) and not set(line) <= {"=", " "}
        ))
    return lines


def build_knowledge(data: Dict[str, List[dict]], today: str) -> str:
    """Render the hotel's guest-facing data as text. `today` is YYYY-MM-DD."""
    lines: List[str] = []
    for section in (_info_section, _venue_section, _menu_section, _bar_menu_section,
                    _service_section):
        lines += section(data)
    lines += _event_section(data, today)
    lines += _document_section(data)
    return "\n".join(lines)


def data_issues(data: Dict[str, List[dict]], today: str) -> List[str]:
    """What the hotel should fix in its source data; the assistant works around these."""
    issues = []
    if not any(str(row.get("date"))[:10] >= today for row in data.get("events", [])):
        issues.append("events: no upcoming events; guests are told to ask reception")
    for table, owner_table, owner_key in (
        ("menu_items", "restaurants", "restaurant_id"),
        ("bar_menu_items", "bars", "bar_id"),
    ):
        owners = {row.get("id") for row in data.get(owner_table, [])}
        for row in data.get(table, []):
            name = _clean(row.get("name"))
            if not name or _JUNK_NAME.match(name):
                issues.append(f"{table}: junk name '{name}' (skipped)")
            elif row.get(owner_key) not in owners:
                issues.append(f"{table}: '{name}' belongs to unknown {owner_key} '{row.get(owner_key)}'")
    return issues


def open_now(data: Dict[str, List[dict]], now: datetime) -> str:
    """Which restaurants and bars are open at this moment, computed, not guessed."""
    clock = now.strftime("%H:%M")
    venues = []
    for row in [*data.get("restaurants", []), *data.get("bars", [])]:
        if _is_meal_row(row):
            continue
        start, end = _clock(row.get("open_time")), _clock(row.get("close_time"))
        if not start or not end:
            continue
        is_open = start <= clock < end if start < end else clock >= start or clock < end
        if is_open:
            venues.append(f"{_clean(row.get('name'))} (until {end})")
    status = "Open right now: " + (", ".join(venues) or "no restaurant or bar")
    return status + _activity_status(data, clock)


def _activity_status(data: Dict[str, List[dict]], clock: str) -> str:
    """Computed here because the model compares clock times unreliably."""
    running, later, over = [], [], []
    for row in data.get("wellness_services", []):
        start, end = _clock(row.get("open_time")), _clock(row.get("close_time"))
        if not start or not end or start >= end:
            continue
        name = _clean(row.get("name"))
        if clock < start:
            later.append(f"{name} (from {start})")
        elif clock < end:
            running.append(f"{name} (until {end})")
        else:
            over.append(name)
    parts = [("Activities running now", running), ("later today", later),
             ("already over today", over)]
    return "".join(f". {label}: {', '.join(names)}" for label, names in parts if names)


class KnowledgeBase:
    """Loads the source tables and re-reads them after `ttl_seconds`.

    Once loaded, a guest never waits for a reload: an expired copy is served
    while one background task reads the tables again.
    """

    def __init__(self, session_factory, ttl_seconds: int = 300):
        self._session_factory = session_factory
        self._ttl = ttl_seconds
        self._data: Optional[Dict[str, List[dict]]] = None
        self._loaded_at = 0.0
        self._text: Dict[str, str] = {}
        self._refresh: Optional[asyncio.Task] = None

    async def _load(self) -> Dict[str, List[dict]]:
        data = {}
        async with self._session_factory() as db:
            for table in SOURCE_TABLES:
                # Fixed table names only; never built from user input.
                columns = "content, category" if table == "documents" else "*"
                order = "id" if table != "documents" else "category, id"
                result = await db.execute(text(f"SELECT {columns} FROM {table} ORDER BY {order}"))
                data[table] = [dict(row._mapping) for row in result]
        return data

    async def _reload(self, today: str) -> None:
        try:
            data = await self._load()
        except Exception:
            if self._data is None:
                raise
            logger.opt(exception=True).warning("Hotel data reload failed; serving the previous copy")
            return
        self._data, self._loaded_at, self._text = data, monotonic_clock.monotonic(), {}
        for issue in data_issues(data, today):
            logger.warning("Hotel data: {}", issue)

    async def __call__(self, now: datetime) -> Tuple[str, str]:
        """Return (stable knowledge text, what is open now)."""
        today = now.date().isoformat()
        expired = monotonic_clock.monotonic() - self._loaded_at > self._ttl
        if (self._data is None or expired) and (self._refresh is None or self._refresh.done()):
            self._refresh = asyncio.create_task(self._reload(today))
        if self._data is None:
            await self._refresh
        if today not in self._text:
            self._text = {today: build_knowledge(self._data, today)}
        return self._text[today], open_now(self._data, now)
