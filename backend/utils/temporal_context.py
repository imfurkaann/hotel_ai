"""Hotel-local date and time."""
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.config import settings, logger

_HOTEL_TZ: Optional[tzinfo] = None

_TR_DAYS = {
    "Monday": "Pazartesi", "Tuesday": "Salı", "Wednesday": "Çarşamba",
    "Thursday": "Perşembe", "Friday": "Cuma", "Saturday": "Cumartesi",
    "Sunday": "Pazar",
}


def hotel_timezone() -> tzinfo:
    """Resolve the hotel zone without allowing missing tzdata to crash chat."""
    global _HOTEL_TZ
    if _HOTEL_TZ is not None:
        return _HOTEL_TZ

    try:
        _HOTEL_TZ = ZoneInfo(settings.HOTEL_TIMEZONE)
    except (ZoneInfoNotFoundError, ModuleNotFoundError):
        if settings.HOTEL_TIMEZONE == "Europe/Istanbul":
            # Turkey has used permanent UTC+03:00 since 2016.
            _HOTEL_TZ = timezone(timedelta(hours=3), name="Europe/Istanbul-fallback")
        else:
            _HOTEL_TZ = timezone.utc
        logger.warning(
            "Timezone data for {} is unavailable; using {}.",
            settings.HOTEL_TIMEZONE,
            _HOTEL_TZ,
        )
    return _HOTEL_TZ


def hotel_now() -> datetime:
    """Current datetime in the hotel's local timezone."""
    return datetime.now(hotel_timezone())


def hotel_now_line(now: Optional[datetime] = None) -> str:
    """Single compact line with hotel-local date, day name and time."""
    now = now or hotel_now()
    day_en = now.strftime("%A")
    day_tr = _TR_DAYS.get(day_en, day_en)
    return f"Şu an: {now.strftime('%Y-%m-%d')} {day_tr}/{day_en} {now.strftime('%H:%M')} (otel yerel saati)"

