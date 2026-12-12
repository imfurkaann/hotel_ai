"""Deterministic, evidence-only formatting for simple database answers."""
from __future__ import annotations

import ast
import re
import unicodedata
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
        "main-courses": "Ana Yemekler",
        "soups-salads": "Çorbalar ve Salatalar",
        "side-dishes": "Yan Lezzetler",
        "kids-menu": "Çocuk Menüsü",
        "hot-appetizers": "Sıcak Başlangıçlar",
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

        record_types = {
            str(row.get("record_type") or "")
            for row in rows if isinstance(row, dict)
        }
        if record_types == {"room_service_availability"}:
            return cls._format_room_service_availability(rows[0], language)
        if record_types == {"dietary_option"}:
            return cls._format_dietary_options(rows, language)
        if record_types == {"facility_hours"}:
            return cls._format_facility_hours(rows, language)
        if record_types == {"kids_club_fact"}:
            return cls._format_kids_club(rows[0], language)
        if record_types == {"nearby_target"}:
            return cls._format_nearby_targets(rows, language)

        if cls._is_venue_hours(rows):
            return cls._format_venue_hours(rows, language)

        if all(
            isinstance(row, dict) and row.get("record_type") == "a_la_carte_venue"
            for row in rows
        ):
            return cls._format_alacarte_collection(rows, language)

        if cls._is_nearby_guide(rows):
            return cls._format_nearby_guide(rows, language)

        # Broad menu summaries render with a dedicated markdown template so the
        # guest never sees raw column labels (still no model call involved).
        if all(isinstance(row, dict) and set(row) == cls._MENU_SUMMARY_FIELDS for row in rows):
            return cls._format_menu_summary(rows, language)

        if cls._is_event_schedule(rows):
            return cls._format_event_schedule(rows, language)

        if response.get("query_intent") == "catalog_lookup":
            if response.get("query_mode") == "locations":
                return cls._format_catalog_locations(
                    rows, language, response.get("query_terms") or []
                )
            return cls._format_catalog_results(rows, language, response)

        service_result = cls._format_descriptive_services(response, rows, language)
        if service_result:
            return service_result

        service_collection = cls._format_service_collection(rows, language)
        if service_collection:
            return service_collection

        if len(rows) == 1:
            service_fact = cls._format_service_fact(rows[0], language)
            if service_fact:
                return service_fact

        row_limit = 12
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
    def _format_room_service_availability(
        cls, row: Dict[str, Any], language: str
    ) -> str:
        count = int(row.get("available_item_count") or 0)
        if language == "tr":
            if count:
                return (
                    "Oda servisi hizmetimiz bulunuyor. Ancak güncel otel kayıtlarında "
                    "çalışma saatleri belirtilmediği için **24 saat açık olduğunu "
                    "doğrulayamıyorum**. Sipariş saati için resepsiyondan teyit "
                    f"alabilirsiniz. {cls._HELP[language]}"
                )
            return (
                "Güncel kayıtlarda oda servisinden sipariş edilebilecek bir ürün "
                "görünmüyor; çalışma saatleri de belirtilmemiş. Güncel durum için "
                f"resepsiyondan bilgi alabilirsiniz. {cls._HELP[language]}"
            )
        if count:
            return (
                "Room service is available, but its operating hours are not recorded "
                "in the current hotel data, so I cannot verify that it operates "
                f"24 hours. Please confirm the ordering hours with reception. {cls._HELP[language]}"
            )
        return (
            "No orderable room-service items or operating hours are shown in the "
            f"current records. Please check with reception. {cls._HELP[language]}"
        )

    @classmethod
    def _format_dietary_options(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> str:
        labels = {
            "tr": {"vegetarian": "Vejetaryen", "vegan": "Vegan", "gluten_free": "Glütensiz", "halal": "Helal"},
            "en": {"vegetarian": "Vegetarian", "vegan": "Vegan", "gluten_free": "Gluten-free", "halal": "Halal"},
        }[language]
        if language == "tr":
            lines = ["Güncel menü kayıtlarımızda:", ""]
        else:
            lines = ["According to the current menu records:", ""]
        unverified = False
        for row in rows:
            criterion = str(row.get("criterion") or "").strip()
            label = labels.get(criterion, criterion.replace("_", " ").title())
            count = int(row.get("item_count") or 0)
            examples = row.get("examples") or []
            if isinstance(examples, str):
                examples = [part.strip() for part in examples.split(",") if part.strip()]
            if count:
                example_text = cls._join_naturally(
                    [str(item) for item in examples[:5]], language
                )
                if language == "tr":
                    detail = "seçenekler bulunuyor"
                    if example_text:
                        detail += f"; örneğin {example_text}"
                else:
                    detail = "options are listed"
                    if example_text:
                        detail += f", including {example_text}"
                lines.append(f"- **{label}:** {detail}.")
            else:
                unverified = True
                if language == "tr":
                    lines.append(
                        f"- **{label}:** Bu şekilde açıkça etiketlenmiş bir ürün "
                        "bulunmuyor; bu nedenle mevcut olup olmadığını kesin olarak "
                        "doğrulayamıyorum."
                    )
                else:
                    lines.append(
                        f"- **{label}:** No item is explicitly labelled this way, "
                        "so availability cannot be confirmed from the records."
                    )
        if unverified:
            lines.extend((
                "",
                "Alerji, çölyak veya dini hassasiyetler için restoran ekibinden içerik ve hazırlama koşullarını teyit etmenizi öneririm."
                if language == "tr" else
                "For allergies, coeliac disease, or religious dietary requirements, please confirm ingredients and preparation with the restaurant team.",
            ))
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @classmethod
    def _format_facility_hours(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> Optional[str]:
        labels = {
            "tr": {
                "beach": "Plaj", "main_pool": "Ana havuz",
                "indoor_pool": "Kapalı havuz", "kids_pool": "Çocuk havuzu",
            },
            "en": {
                "beach": "Beach", "main_pool": "Main pool",
                "indoor_pool": "Indoor pool", "kids_pool": "Kids' pool",
            },
        }[language]
        header = (
            "Plaj ve havuz kullanım saatlerimiz:"
            if language == "tr" else "Beach and pool opening hours:"
        )
        lines = [header, ""]
        for row in rows:
            label = labels.get(
                str(row.get("facility_code") or ""),
                str(row.get("facility_code") or "").replace("_", " ").title(),
            )
            open_time = cls._value("open_time", row.get("open_time"), language)
            close_time = cls._value("close_time", row.get("close_time"), language)
            if label and (open_time or close_time):
                hours = f"{open_time}–{close_time}" if open_time and close_time else open_time or close_time
                lines.append(f"- **{label}** — {hours}")
        if len(lines) <= 2:
            return None
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @classmethod
    def _format_kids_club(
        cls, row: Dict[str, Any], language: str
    ) -> str:
        hours_text = str(row.get("hours_text") or "")
        age_text = str(row.get("age_text") or "")
        hours = re.search(r"(\d{1,2}:\d{2}).*?(\d{1,2}:\d{2})", hours_text)
        ages = re.search(r"(?:aged?\s*)?(\d+)\s*(?:to|–|-|ile)\s*(\d+)", age_text, re.IGNORECASE)
        if language == "tr":
            answer = "Evet, otelimizde **Çocuk Kulübü** bulunuyor."
            details = []
            if ages:
                details.append(f"**{ages.group(1)}–{ages.group(2)} yaş** arası çocukları kabul ediyor")
            if hours:
                details.append(f"her gün **{hours.group(1)}–{hours.group(2)}** saatleri arasında açık")
            if details:
                answer += " " + "; ".join(details).capitalize() + "."
        else:
            answer = "Yes, the hotel has a **Kids' Club**."
            details = []
            if ages:
                details.append(f"it welcomes children aged **{ages.group(1)}–{ages.group(2)}**")
            if hours:
                details.append(f"it is open daily from **{hours.group(1)}–{hours.group(2)}**")
            if details:
                answer += " " + "; ".join(details).capitalize() + "."
        return f"{answer} {cls._HELP[language]}"

    @classmethod
    def _format_nearby_targets(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> str:
        labels = {
            "tr": {"center": "Merkez", "beach": "En yakın plaj", "mall": "AVM"},
            "en": {"center": "Town centre", "beach": "Nearest beach", "mall": "Shopping mall"},
        }[language]
        header = (
            "İstediğiniz noktalar için güncel yakın çevre bilgisi:"
            if language == "tr" else "Current nearby information for the requested destinations:"
        )
        lines = [header, ""]
        has_missing = False
        for row in rows:
            target = str(row.get("target_type") or "")
            label = labels.get(target, target.replace("_", " ").title())
            name = str(row.get("name") or "").strip()
            if not name:
                has_missing = True
                text = (
                    "güncel rehberimizde doğrulanmış rota veya mesafe kaydı bulunmuyor"
                    if language == "tr" else
                    "no verified route or distance is recorded in the current guide"
                )
                lines.append(f"- **{label}:** {text}.")
                continue
            distance = str(row.get("distance") or "").strip()
            eta = cls._natural_eta(str(row.get("eta") or "").strip(), language)
            details = ", ".join(part for part in (distance, eta) if part)
            lines.append(f"- **{label}:** {name}" + (f" — {details}" if details else ""))
        if has_missing:
            lines.extend((
                "",
                "Kayıt bulunmayan güzergâhlar için resepsiyondan güncel ulaşım bilgisi alabilirsiniz."
                if language == "tr" else
                "Reception can provide current directions for destinations missing from the guide.",
            ))
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @classmethod
    def _format_service_collection(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> Optional[str]:
        if len(rows) < 2 or not all(isinstance(row, dict) for row in rows):
            return None
        operational_fields = {
            "open_time", "close_time", "requires_reservation", "is_paid", "is_free",
        }
        if not all(row.get("name") and operational_fields.intersection(row) for row in rows):
            return None
        all_free = all(row.get("is_free") is True for row in rows)
        if language == "tr":
            header = (
                "Evet, sorduğunuz spa olanaklarının kullanımı ücretsiz:"
                if all_free else "Sorduğunuz hizmetlerin güncel bilgileri:"
            )
        else:
            header = (
                "Yes, the requested spa facilities are complimentary:"
                if all_free else "Current details for the requested services:"
            )
        translations = {
            "tr": {"turkish bath": "Türk Hamamı", "sauna & steam room": "Sauna ve Buhar Odası"},
            "en": {},
        }[language]
        lines = [header, ""]
        for row in rows:
            raw_name = str(row.get("name") or "").strip()
            name = translations.get(raw_name.casefold(), raw_name)
            open_time = cls._value("open_time", row.get("open_time"), language)
            close_time = cls._value("close_time", row.get("close_time"), language)
            details = []
            if open_time and close_time:
                details.append(f"{open_time}–{close_time}")
            if row.get("is_free") is not None and not all_free:
                details.append(
                    "ücretsiz" if language == "tr" and row.get("is_free")
                    else "ücretli" if language == "tr"
                    else "complimentary" if row.get("is_free") else "paid"
                )
            if row.get("requires_reservation") is not None:
                details.append(
                    "rezervasyon gerekli" if language == "tr" and row.get("requires_reservation")
                    else "rezervasyon gerekmiyor" if language == "tr"
                    else "reservation required" if row.get("requires_reservation")
                    else "no reservation required"
                )
            lines.append(f"- **{name}**" + (f" — {'; '.join(details)}" if details else ""))
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @classmethod
    def _format_descriptive_services(
        cls,
        response: Dict[str, Any],
        rows: List[Dict[str, Any]],
        language: str,
    ) -> Optional[str]:
        """Render descriptive service records without exposing database labels."""
        if response.get("request_intent") not in {"service_query", "catalog_query"}:
            return None

        services = []
        for row in rows:
            if not isinstance(row, dict):
                return None
            category = str(row.get("category") or "").casefold()
            name = str(row.get("name") or "").strip()
            operational = any(
                field in row for field in (
                    "open_time", "close_time", "requires_reservation", "is_paid", "is_free",
                )
            )
            if operational or not name:
                return None
            is_service = (
                response.get("request_intent") == "service_query"
                or any(
                    marker in category or marker in name.casefold()
                    for marker in ("service", "hizmet", "dienst", "услуг")
                )
            )
            services.append((row, is_service))
        if not services:
            return None

        requested_label = cls._requested_service_label(
            str(response.get("request_text") or ""), language
        )
        if len(services) == 1:
            row, is_service = services[0]
            name = requested_label or str(row.get("name") or "").strip()
            price = cls._service_price(row.get("price_text", row.get("price")), language)
            if language == "tr":
                label = (
                    name
                    if not is_service or re.search(r"hizmet(?:i)?$", name, re.IGNORECASE)
                    else f"{name} hizmeti"
                )
                verb = "sunuluyor" if is_service else "bulunuyor"
                answer = f"Evet, otelimizde **{label}** {verb}."
                if price:
                    answer += f" Ücreti **{price}**."
            else:
                answer = f"Yes, **{name}** is available at the hotel."
                if price:
                    answer += f" The price is **{price}**."
            return f"{answer} {cls._HELP[language]}"

        all_services = all(is_service for _row, is_service in services)
        if language == "tr":
            header = (
                "Otelimizde şu hizmetler sunuluyor:"
                if all_services else "Aramanızla eşleşen seçenekler:"
            )
        else:
            header = (
                "The following services are available at the hotel:"
                if all_services else "Options matching your request:"
            )
        lines = [header, ""]
        for row, _is_service in services:
            name = str(row.get("name") or "").strip()
            price = cls._service_price(row.get("price_text", row.get("price")), language)
            suffix = f" — {price}" if price else ""
            lines.append(f"- **{name}**{suffix}")
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @staticmethod
    def _requested_service_label(request_text: str, language: str) -> str:
        label = re.sub(r"[?!.]+$", "", (request_text or "").strip()).strip()
        if not label:
            return ""
        if language == "tr":
            existence = re.search(
                r"\s+(?:var\s*m[ıi]|mevcut\s*mu|bulunuyor\s*mu)$",
                label,
                flags=re.IGNORECASE,
            )
            if not existence:
                return ""
            label = label[:existence.start()].strip()
            label = re.sub(
                r"^(?:otelde|otelimizde|sizde)\s+", "", label, flags=re.IGNORECASE
            )
            label = re.sub(
                r"hizmet(?:iniz|imiz|leri|i)?$", "hizmeti", label, flags=re.IGNORECASE
            )
        else:
            label = re.sub(
                r"^(?:do you have|is there|are there)\s+", "", label, flags=re.IGNORECASE
            ).strip()
            label = re.sub(r"\s+available$", "", label, flags=re.IGNORECASE).strip()
        return label

    @classmethod
    def _service_price(cls, value: Any, language: str) -> str:
        if value is None or value == "":
            return ""
        if isinstance(value, (int, float)):
            if float(value) == 0:
                return cls._INCLUDED[language]
            amount = f"{float(value):g}"
            return f"${amount}"
        text = str(value).strip()
        if re.fullmatch(r"\d+(?:\.\d+)?", text):
            return f"${float(text):g}"
        return cls._value("price_text", text, language)

    @classmethod
    def _is_venue_hours(cls, rows: List[Dict[str, Any]]) -> bool:
        if not rows or not all(isinstance(row, dict) for row in rows):
            return False
        venue_types = {
            str(row.get("venue_type") or "").strip().casefold() for row in rows
        }
        return (
            venue_types <= {"restaurant", "bar"}
            and bool(venue_types - {""})
            and all(
                row.get("name")
                and ("open_time" in row or "close_time" in row)
                for row in rows
            )
        )

    @classmethod
    def _format_venue_hours(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> Optional[str]:
        venue_type = str(rows[0].get("venue_type") or "").strip().casefold()
        if language == "tr":
            header = (
                "Restoran ve öğün hizmet saatlerimiz:"
                if venue_type == "restaurant"
                else "Barlarımızın çalışma saatleri:"
            )
        else:
            header = (
                "Restaurant and meal service hours:"
                if venue_type == "restaurant"
                else "Bar opening hours:"
            )
        lines = [header, ""]
        for row in rows:
            name = str(row.get("name") or "").strip()
            if not name:
                continue
            open_time = cls._value("open_time", row.get("open_time"), language)
            close_time = cls._value("close_time", row.get("close_time"), language)
            if open_time and close_time:
                hours = f"{open_time}–{close_time}"
            elif open_time:
                hours = (
                    f"{open_time}'da açılıyor"
                    if language == "tr"
                    else f"opens at {open_time}"
                )
            elif close_time:
                hours = (
                    f"{close_time}'da kapanıyor"
                    if language == "tr"
                    else f"closes at {close_time}"
                )
            else:
                continue
            lines.append(f"- **{name}** — {hours}")
        if len(lines) <= 2:
            return None
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @classmethod
    def _format_alacarte_collection(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> Optional[str]:
        venues = [row for row in rows if str(row.get("name") or "").strip()]
        if not venues:
            return None
        if language == "tr":
            lines = [f"Otelimizde **{len(venues)} a-la-carte restoran** bulunuyor:", ""]
        else:
            lines = [f"The hotel has **{len(venues)} à-la-carte restaurants**:", ""]
        for row in venues:
            name = str(row.get("name") or "").strip()
            cuisine = str(row.get("cuisine") or "").strip()
            open_time = cls._value("open_time", row.get("open_time"), language)
            close_time = cls._value("close_time", row.get("close_time"), language)
            details = []
            if cuisine:
                details.append(cuisine)
            if open_time and close_time:
                details.append(f"{open_time}–{close_time}")
            elif open_time:
                details.append(f"{open_time}'da açılıyor" if language == "tr" else f"opens at {open_time}")
            reservation = row.get("reservation")
            if reservation is not None:
                details.append(
                    "rezervasyon gerekli" if language == "tr" and reservation
                    else "rezervasyon gerekmiyor" if language == "tr"
                    else "reservation required" if reservation
                    else "no reservation required"
                )
            suffix = " — " + "; ".join(details) if details else ""
            lines.append(f"- **{name}**{suffix}")
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @classmethod
    def _is_nearby_guide(cls, rows: List[Dict[str, Any]]) -> bool:
        return bool(rows) and all(
            isinstance(row, dict)
            and "name" in row
            and "distance" in row
            and "eta" in row
            for row in rows
        )

    @classmethod
    def _format_nearby_guide(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> Optional[str]:
        header = (
            "Otelimizin yakınında gezebileceğiniz yerler:"
            if language == "tr" else
            "Places you can visit near the hotel:"
        )
        lines = [header, ""]
        for row in rows:
            name = str(row.get("name") or "").strip()
            if not name:
                continue
            distance = str(row.get("distance") or "").strip()
            eta = cls._natural_eta(str(row.get("eta") or "").strip(), language)
            details = ", ".join(part for part in (distance, eta) if part)
            suffix = f" — {details}" if details else ""
            lines.append(f"- **{name}**{suffix}")
        if len(lines) <= 2:
            return None
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @staticmethod
    def _natural_eta(value: str, language: str) -> str:
        if language != "tr":
            return value
        taxi = re.fullmatch(r"(\d+)\s*min(?:ute)?s?\s+by\s+taxi", value, re.IGNORECASE)
        if taxi:
            return f"taksiyle yaklaşık {taxi.group(1)} dakika"
        walk = re.fullmatch(r"(\d+)\s*min(?:ute)?s?\s+walk", value, re.IGNORECASE)
        if walk:
            return f"yürüyerek yaklaşık {walk.group(1)} dakika"
        return value

    @classmethod
    def _is_event_schedule(cls, rows: List[Dict[str, Any]]) -> bool:
        return bool(rows) and all(
            isinstance(row, dict)
            and ("title" in row or "event" in row)
            and ("start_time" in row or "time" in row)
            for row in rows
        )

    @classmethod
    def _format_event_schedule(
        cls, rows: List[Dict[str, Any]], language: str
    ) -> Optional[str]:
        first_date = str(rows[0].get("date") or "").strip()
        if language == "tr":
            header = f"**{cls._display_date(first_date)} etkinlik programı:**" if first_date else "**Etkinlik programı:**"
        else:
            header = f"**Events for {cls._display_date(first_date)}:**" if first_date else "**Event schedule:**"

        lines = [header, ""]
        for row in rows:
            title = str(row.get("title") or row.get("event") or "").strip()
            if not title:
                continue
            start = cls._value("start_time", row.get("start_time") or row.get("time"), language)
            end = cls._value("end_time", row.get("end_time"), language)
            time_range = f"{start}–{end}" if start and end else start
            location = str(row.get("location") or "").strip()
            suffix = f" · {location}" if location else ""
            prefix = f"**{time_range}** — " if time_range else ""
            lines.append(f"- {prefix}{title}{suffix}")
        if len(lines) <= 2:
            return None
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @staticmethod
    def _display_date(value: str) -> str:
        match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
        return f"{match.group(3)}.{match.group(2)}.{match.group(1)}" if match else value

    @staticmethod
    def _join_naturally(items: List[str], language: str) -> str:
        cleaned = [item.strip() for item in items if item and item.strip()]
        if len(cleaned) < 2:
            return cleaned[0] if cleaned else ""
        conjunction = "ve" if language == "tr" else "and"
        return ", ".join(cleaned[:-1]) + f" {conjunction} " + cleaned[-1]

    @classmethod
    def _format_catalog_item_list(
        cls,
        rows: List[Dict[str, Any]],
        language: str,
        response: Dict[str, Any],
    ) -> Optional[str]:
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for row in rows:
            name = str(row.get("name") or "").strip()
            if not name:
                continue
            venue = str(row.get("venue") or "").strip()
            grouped.setdefault(venue, []).append(row)
        if not grouped:
            return None

        request_text = str(response.get("request_text") or "")
        lines: List[str] = []
        for venue, items in grouped.items():
            display_venue = cls._natural_menu_scope(venue, request_text, language)
            if language == "tr":
                lines.append(f"**{display_venue}** şu seçenekleri içeriyor:")
            else:
                lines.append(f"The following options are available in **{display_venue}**:")
            lines.append("")
            seen = set()
            for row in items:
                name = str(row.get("name") or "").strip()
                key = name.casefold()
                if not name or key in seen:
                    continue
                seen.add(key)
                description = str(row.get("description") or "").strip()
                price = str(row.get("price_text") or "").strip()
                details = []
                if description and description.casefold() != name.casefold():
                    details.append(description)
                if price and price.casefold() not in {"included", "konaklamaya dahil"}:
                    details.append(cls._value("price_text", price, language))
                suffix = f" — {'; '.join(details)}" if details else ""
                lines.append(f"- **{name}**{suffix}")
            lines.append("")
        lines.append(cls._HELP[language])
        return "\n".join(lines)

    @classmethod
    def _natural_menu_scope(
        cls, venue: str, request_text: str, language: str
    ) -> str:
        if language != "tr":
            return venue or "the requested menu"
        folded = unicodedata.normalize("NFKD", request_text.casefold())
        folded = "".join(
            char for char in folded if not unicodedata.combining(char)
        ).replace("ı", "i")
        main = "ana restoran" in folded or "main restaurant" in folded
        if "kahvalti" in folded or "breakfast" in folded:
            return "Ana restoran kahvaltı menüsü" if main else "Kahvaltı menüsü"
        if "ogle" in folded or "lunch" in folded:
            return "Ana restoran öğle yemeği menüsü" if main else "Öğle yemeği menüsü"
        if "aksam" in folded or "dinner" in folded:
            return "Ana restoran akşam yemeği menüsü" if main else "Akşam yemeği menüsü"
        return venue or "İstenen menü"

    @classmethod
    def _format_catalog_results(
        cls,
        rows: List[Dict[str, Any]],
        language: str,
        response: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        response = response or {}
        if (
            response.get("query_mode") == "list"
            and not any(
                str(row.get("category") or "").strip().casefold() == "included-drinks"
                for row in rows
            )
        ):
            return cls._format_catalog_item_list(rows, language, response)
        rendered = []
        for row in rows:
            category = str(row.get("category") or "").strip().casefold()
            description = str(row.get("description") or "").strip()
            name = str(row.get("name") or "").strip()
            venue = str(row.get("venue") or "").strip()
            # Included-drinks rows are data-driven drink-family containers:
            # name = family, description = current brands. This works for any
            # family added to the DB (vodka, whisky, gin, rum, etc.).
            if category == "included-drinks" and name and venue and description:
                options = [
                    item.strip() for item in re.split(r"[,;]", description)
                    if item.strip()
                ]
                if options:
                    option_text = cls._join_naturally(options, language)
                    if language == "tr":
                        rendered.append(
                            f"**{venue}** menüsündeki **{name}** seçenekleri: "
                            f"{option_text}. Bu seçenekler konaklamanıza dahil."
                        )
                    else:
                        rendered.append(
                            f"The **{name}** options at **{venue}** are: "
                            f"{option_text}. These options are included in your stay."
                        )

        rendered_keys = {
            (str(row.get("venue") or ""), str(row.get("name") or ""))
            for row in rows
            if str(row.get("category") or "").strip().casefold() == "included-drinks"
            and str(row.get("description") or "").strip()
        }
        for row in rows:
            name = str(row.get("name") or "").strip()
            venue = str(row.get("venue") or "").strip()
            if not name or (venue, name) in rendered_keys:
                continue
            if language == "tr":
                sentence = f"**{venue}** menüsünde **{name}** bulunuyor" if venue else f"**{name}** otelimizde mevcut"
            else:
                sentence = f"**{name}** is available at **{venue}**" if venue else f"**{name}** is available"
            price = str(row.get("price_text") or "").strip()
            if price:
                sentence += f" ({cls._value('price_text', price, language)})"
            description = str(row.get("description") or "").strip()
            if description and description.casefold() != name.casefold():
                sentence += f": {description}"
            rendered.append(sentence + ".")
        if not rendered:
            return None
        if len(rendered) == 1:
            intro = "Evet, " if language == "tr" else "Yes, "
            rendered[0] = intro + rendered[0][0].lower() + rendered[0][1:]
        return "\n".join([*rendered, cls._HELP[language]])

    @classmethod
    def _format_service_fact(
        cls, row: Dict[str, Any], language: str
    ) -> Optional[str]:
        if not isinstance(row, dict):
            return None
        name = str(row.get("name") or "").strip()
        has_service_fields = name and any(
            field in row for field in (
                "open_time", "close_time", "requires_reservation", "is_paid", "is_free",
            )
        )
        if not has_service_fields:
            return None

        open_time = cls._value("open_time", row.get("open_time"), language)
        close_time = cls._value("close_time", row.get("close_time"), language)
        time_text = f"{open_time}–{close_time}" if open_time and close_time else (open_time or close_time)
        price = str(row.get("price") or "").strip()
        requires_reservation = row.get("requires_reservation")
        is_paid = row.get("is_paid")
        is_free = row.get("is_free")

        if language == "tr":
            display_name = "Tuz Odası Terapisi" if "salt room" in name.casefold() else name
            first = f"Evet, otelimizde **{display_name}** hizmeti var."
            details = []
            if time_text:
                details.append(f"Her gün **{time_text}** saatleri arasında hizmet veriyor")
            if price:
                starting = re.fullmatch(r"starting from\s+(.+)", price, flags=re.IGNORECASE)
                details.append(
                    f"ücreti **{starting.group(1)}'dan** başlıyor"
                    if starting else f"ücreti **{price}**"
                )
            elif is_paid is not None:
                details.append("ücretli" if is_paid else "konaklamanıza dahil")
            elif is_free is not None:
                details.append("konaklamanıza dahil" if is_free else "ücretli")
            if requires_reservation is not None:
                details.append("rezervasyon gerekiyor" if requires_reservation else "rezervasyon gerekmiyor")
            second = "; ".join(details) + "." if details else ""
        else:
            first = f"Yes, **{name}** is available at the hotel."
            details = []
            if time_text:
                details.append(f"It is available daily from **{time_text}**")
            if price:
                details.append(f"the price is **{price}**")
            elif is_paid is not None:
                details.append("it is paid" if is_paid else "it is included in your stay")
            elif is_free is not None:
                details.append("it is included in your stay" if is_free else "it is paid")
            if requires_reservation is not None:
                details.append("a reservation is required" if requires_reservation else "no reservation is required")
            second = "; ".join(details) + "." if details else ""

        return " ".join(part for part in (first, second, cls._HELP[language]) if part)

    @classmethod
    def _format_catalog_locations(
        cls,
        rows: List[Dict[str, Any]],
        language: str,
        query_terms: List[str],
    ) -> Optional[str]:
        grouped: Dict[str, List[str]] = {}
        for row in rows:
            venue = str(row.get("venue") or "").strip()
            matched_items = row.get("matched_items")
            if isinstance(matched_items, (list, tuple)):
                names = [str(item).strip() for item in matched_items if str(item).strip()]
            elif matched_items:
                names = [part.strip() for part in str(matched_items).split(",") if part.strip()]
            else:
                name = str(row.get("name") or "").strip()
                names = [name] if name else []
            if venue:
                items = grouped.setdefault(venue, [])
                for name in names:
                    if name not in items:
                        items.append(name)
        if not grouped:
            return None
        if not query_terms:
            header = {
                "tr": "Aradığınız ürünün bulunduğu doğrulanmış yerler:",
                "en": "Verified locations where the requested item is available:",
            }[language]
            return "\n".join((header, *(f"- {venue}" for venue in grouped)))
        source_types = {
            str(row.get("source_type") or "").strip().casefold()
            for row in rows
            if str(row.get("source_type") or "").strip()
        }
        if language == "tr":
            if source_types and source_types <= {"bar_menu"}:
                header = (
                    "Aradığınız içeceği veya bu içeceği içeren seçenekleri "
                    "şu barlarda bulabilirsiniz:"
                )
            elif source_types and source_types <= {"restaurant_menu", "room_service"}:
                header = "Aradığınız yiyecek veya içecek seçeneklerini şu menülerde bulabilirsiniz:"
            else:
                header = "Aradığınız seçeneği şu yerlerde bulabilirsiniz:"
        else:
            if source_types and source_types <= {"bar_menu"}:
                header = "You can find the requested drink or drinks containing it at these bars:"
            elif source_types and source_types <= {"restaurant_menu", "room_service"}:
                header = "You can find the requested food or drink options on these menus:"
            else:
                header = "You can find the requested option at:"
        lines = [header, ""]
        for venue, items in grouped.items():
            examples = ", ".join(items[:8])
            more = "…" if len(items) > 8 else ""
            detail = f" — {examples}{more}" if examples else ""
            lines.append(f"- **{venue}**{detail}")
        lines.extend(("", cls._HELP[language]))
        return "\n".join(lines)

    @classmethod
    def _format_menu_summary(cls, rows: List[Dict[str, Any]], language: str) -> Optional[str]:
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for row in rows:
            venue = str(row.get("venue_name") or "").strip()
            if venue:
                grouped.setdefault(venue, []).append(row)
        if not grouped:
            return None

        lines: List[str] = []
        for venue, venue_rows in grouped.items():
            if lines:
                lines.append("")
            lines.extend((cls._MENU_HEADER[language].format(venue=venue), ""))
            for row in venue_rows:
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

        if not any(line.startswith("- ") for line in lines):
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
