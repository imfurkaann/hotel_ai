"""Deterministic, evidence-only formatting for simple database answers."""
from __future__ import annotations

import ast
import re
from typing import Any, Dict, List, Optional


class EvidenceResponseFormatter:
    """Render small verified row sets without another model call."""

    SUPPORTED_LANGUAGES = {"tr", "en"}
    _LABELS = {
        "tr": {
            "name": "Ad",
            "open_time": "A\u00e7\u0131l\u0131\u015f",
            "close_time": "Kapan\u0131\u015f",
            "reservation": "Rezervasyon gerekli",
            "requires_reservation": "Rezervasyon gerekli",
            "price": "Fiyat",
            "is_free": "\u00dccretsiz",
            "is_paid": "\u00dccretli",
            "location": "Konum",
            "category": "Kategori",
            "allergens": "Alerjenler",
            "description": "A\u00e7\u0131klama",
            "phone": "Telefon",
            "email": "E-posta",
            "check_in": "Giri\u015f",
            "check_out": "\u00c7\u0131k\u0131\u015f",
            "status": "Durum",
            "guest_name": "Misafir",
            "room_number": "Oda",
            "room_type": "Oda tipi",
            "board_type": "Pansiyon tipi",
            "adults": "Yeti\u015fkin",
            "children": "\u00c7ocuk",
            "time": "Saat",
            "event": "Etkinlik",
            "distance": "Mesafe",
            "eta": "S\u00fcre",
            "venue": "Mekan",
            "price_text": "Fiyat",
            "date": "Tarih",
            "start_time": "Ba\u015flang\u0131\u00e7",
            "end_time": "Biti\u015f",
        },
        "en": {
            "name": "Name", "open_time": "Opening time", "close_time": "Closing time",
            "reservation": "Reservation required", "requires_reservation": "Reservation required",
            "price": "Price", "is_free": "Free", "is_paid": "Paid",
            "location": "Location", "category": "Category", "allergens": "Allergens",
            "description": "Description", "phone": "Phone", "email": "Email",
            "check_in": "Check-in", "check_out": "Check-out", "status": "Status",
            "guest_name": "Guest", "room_number": "Room", "room_type": "Room type",
            "board_type": "Board type", "adults": "Adults", "children": "Children",
            "time": "Time", "event": "Event", "distance": "Distance", "eta": "Travel time",
            "venue": "Venue", "price_text": "Price", "date": "Date",
            "start_time": "Start", "end_time": "End",
        },
    }
    _YES_NO = {
        "tr": ("Evet", "Hay\u0131r"),
        "en": ("Yes", "No"),
    }
    _HELP = {
        "tr": "Ba\u015fka bir konuda yard\u0131mc\u0131 olabilir miyim?",
        "en": "Can I help with anything else?",
    }
    _NOT_FOUND = {
        "tr": (
            "Bu bilgiyi mevcut otel verilerinde do\u011frulayamad\u0131m. "
            "L\u00fctfen resepsiyondan teyit al\u0131n."
        ),
        "en": "I couldn't verify this in the available hotel data. Please confirm with reception.",
    }
    _INCLUDED = {
        "tr": "Konaklamaya dahil",
        "en": "Included in the stay",
    }
    # Shape produced by DatabaseAgent._deterministic_sql broad-menu queries.
    _MENU_SUMMARY_FIELDS = {"venue_name", "category", "item_count", "examples"}
    _MENU_HEADER = {
        "tr": "**{venue}** menüsünde şu kategoriler bulunuyor:",
        "en": "The **{venue}** menu offers the following categories:",
    }
    _MENU_ITEM_COUNT = {
        "tr": "{count} çeşit",
        "en": "{count} items",
    }
    _MENU_CATEGORIES_TR = {
        "appetizers": "Başlangıçlar",
        "starters": "Başlangıçlar",
        "salads": "Salatalar",
        "soups": "Çorbalar",
        "mains": "Ana Yemekler",
        "main courses": "Ana Yemekler",
        "main_courses": "Ana Yemekler",
        "desserts": "Tatlılar",
        "beverages": "İçecekler",
        "drinks": "İçecekler",
        "soft drinks": "Meşrubatlar",
        "hot drinks": "Sıcak İçecekler",
        "cocktails": "Kokteyller",
        "wines": "Şaraplar",
        "beers": "Biralar",
    }

    @classmethod
    def _value(cls, field: str, value: Any, language: str) -> str:
        if isinstance(value, bool):
            return cls._YES_NO[language][0 if value else 1]
        if value is None:
            return ""
        if isinstance(value, (list, tuple, set)):
            return ", ".join(str(item) for item in value)
        text = str(value)
        if re.fullmatch(r"\d{2}:\d{2}:\d{2}", text):
            text = text[:5]
        if field == "price" and text in {"0", "0.0", "0.00"}:
            return cls._INCLUDED[language]
        if field == "price_text":
            normalized = text.casefold()
            if normalized == "included":
                return cls._INCLUDED[language]
            if normalized == "paid":
                return {
                    "tr": "\u00dccretli",
                    "en": "Paid",
                }[language]
        return text

    @classmethod
    def format_database(cls, response: Dict[str, Any], language: str) -> Optional[str]:
        # Languages not explicitly verified here use the multilingual GRM.
        if language not in cls.SUPPORTED_LANGUAGES:
            return None
        if response.get("error"):
            return cls._NOT_FOUND[language]

        rows: List[Dict[str, Any]] = response.get("data") or []
        if not rows:
            return None

        # Broad menu summaries render with a dedicated markdown template so the
        # guest never sees raw column labels (still no model call involved).
        if all(isinstance(row, dict) and set(row) == cls._MENU_SUMMARY_FIELDS for row in rows):
            return cls._format_menu_summary(rows, language)

        if response.get("query_mode") == "locations":
            return cls._format_catalog_locations(rows, language)

        row_limit = 30 if response.get("query_intent") == "catalog_lookup" else 12
        if len(rows) > row_limit:
            return None

        labels = cls._LABELS[language]
        rendered = []
        for row in rows:
            if not isinstance(row, dict):
                return None
            name = row.get("name") or row.get("title") or row.get("event")
            details = []
            for field, value in row.items():
                if field in {"name", "title", "source_type"} or value is None or value == "":
                    continue
                label = labels.get(field, field.replace("_", " ").title())
                details.append(f"{label}: {cls._value(field, value, language)}")
            if name and details:
                rendered.append(f"{name} - " + "; ".join(details))
            elif name:
                rendered.append(str(name))
            elif details:
                rendered.append("; ".join(details))

        if not rendered:
            return None
        answer = rendered[0] if len(rendered) == 1 else "\n".join(f"- {item}" for item in rendered)
        if response.get("query_intent") == "catalog_lookup":
            intro = {
                "tr": "Evet, otel verilerinde \u015fu e\u015fle\u015fmeleri buldum:",
                "en": "Yes, I found these matches in the hotel data:",
            }[language]
            return f"{intro}\n{answer}\n{cls._HELP[language]}"
        return f"{answer}. {cls._HELP[language]}"

    @classmethod
    def _format_catalog_locations(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> Optional[str]:
        venues = []
        for row in rows:
            venue = str(row.get("venue") or "").strip()
            if venue and venue not in venues:
                venues.append(venue)
        if not venues:
            return None
        header = {
            "tr": "Aradığınız ürünün bulunduğu doğrulanmış yerler:",
            "en": "Verified locations where the requested item is available:",
        }[language]
        return "\n".join((header, *(f"- {venue}" for venue in venues)))

    @classmethod
    def _format_menu_summary(cls, rows: List[Dict[str, Any]], language: str) -> Optional[str]:
        venue = str(rows[0].get("venue_name") or "").strip()
        if not venue:
            return None

        lines = [cls._MENU_HEADER[language].format(venue=venue), ""]
        for row in rows:
            category = str(row.get("category") or "").strip()
            if not category:
                continue
            if language == "tr":
                label = cls._MENU_CATEGORIES_TR.get(category.casefold(), category.title())
            else:
                label = category.title()

            line = f"- **{label}**"
            count = row.get("item_count")
            if count is not None:
                line += f" ({cls._MENU_ITEM_COUNT[language].format(count=count)})"
            examples = cls._as_string_list(row.get("examples"))
            if examples:
                more = isinstance(count, int) and count > len(examples)
                line += ": " + ", ".join(examples) + ("…" if more else "")
            lines.append(line)

        if len(lines) <= 2:
            return None
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @staticmethod
    def _as_string_list(value: Any) -> List[str]:
        """Normalize a DB array that may arrive as a list or its string repr."""
        if isinstance(value, (list, tuple, set)):
            return [str(item) for item in value]
        text = str(value or "").strip()
        if text.startswith("[") and text.endswith("]"):
            try:
                parsed = ast.literal_eval(text)
                if isinstance(parsed, (list, tuple)):
                    return [str(item) for item in parsed]
            except (ValueError, SyntaxError):
                pass
        return [text] if text else []
