"""
Temporal context builder.

Provides hotel-local date/time plus meal & restaurant service windows so that
agents can resolve time-relative questions ("what's on the menu?" asked at
11:00 means the upcoming lunch menu).

Restaurant/meal hours are loaded from the `restaurants` table ONCE per process
(same pattern as the DB agent's schema cache) and reused afterwards, so this
adds zero LLM cost and only a single DB query for the process lifetime.
"""
from datetime import datetime, time, timedelta, timezone, tzinfo
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text

from backend.config import settings, logger

# Cached service windows: [{"name": str, "open": time, "close": time}, ...]
_HOURS_CACHE: Optional[List[Dict]] = None
_HOTEL_TZ: Optional[tzinfo] = None

# Fallback if the restaurants table is empty or unreachable at startup
_FALLBACK_HOURS: List[Dict] = [
    {"name": "Breakfast (Main Restaurant)", "open": time(7, 0), "close": time(11, 0)},
    {"name": "Lunch (Main Restaurant)", "open": time(12, 30), "close": time(14, 30)},
    {"name": "Dinner (Main Restaurant)", "open": time(19, 0), "close": time(21, 30)},
]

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


async def _load_hours() -> List[Dict]:
    """Load restaurant/meal service windows from DB once and cache them."""
    global _HOURS_CACHE
    if _HOURS_CACHE is not None:
        return _HOURS_CACHE

    try:
        # Imported lazily to avoid circular imports at module load time
        from backend.models.database import AsyncSessionLocal

        async with AsyncSessionLocal() as db:
            result = await db.execute(text(
                "SELECT name, open_time, close_time FROM restaurants "
                "WHERE open_time IS NOT NULL AND close_time IS NOT NULL "
                "UNION ALL "
                "SELECT name || ' (Bar)', open_time, close_time FROM bars "
                "WHERE open_time IS NOT NULL AND close_time IS NOT NULL "
                "ORDER BY 2"
            ))
            rows = result.fetchall()

        hours = [
            {"name": str(name).strip(), "open": open_t, "close": close_t}
            for name, open_t, close_t in rows
        ]
        _HOURS_CACHE = hours or _FALLBACK_HOURS
        logger.info(f"Temporal context: {len(_HOURS_CACHE)} service windows cached")
    except Exception as e:
        logger.warning(f"Temporal context: failed to load hours from DB, using fallback: {e}")
        _HOURS_CACHE = _FALLBACK_HOURS

    return _HOURS_CACHE


def _window_status(now_t: time, open_t: time, close_t: time) -> str:
    """Human-readable status of a service window relative to now."""
    def minutes(t: time) -> int:
        return t.hour * 60 + t.minute

    now_m, open_m, close_m = minutes(now_t), minutes(open_t), minutes(close_t)

    # Overnight window (e.g. Irish Pub 21:00-05:00): open if after opening OR before closing
    if close_m < open_m:
        if now_m >= open_m or now_m < close_m:
            remaining = (close_m - now_m) % (24 * 60)
            if remaining <= 60:
                return f"şu an açık, kapanışa {remaining} dk"
            return "şu an açık"
        delta = open_m - now_m
        if 0 < delta <= 90:
            return f"{delta} dk sonra açılıyor"
        return "henüz açılmadı"

    if now_m < open_m:
        delta = open_m - now_m
        if delta <= 90:
            return f"{delta} dk sonra açılıyor"
        return "henüz açılmadı"
    if now_m >= close_m:
        return "kapandı"
    remaining = close_m - now_m
    if remaining <= 60:
        return f"şu an açık, kapanışa {remaining} dk"
    return "şu an açık"


async def build_temporal_context(now: Optional[datetime] = None) -> str:
    """
    Full temporal context block for LLM prompts: current local time plus each
    restaurant/meal window with open-close hours and live status.
    """
    now = now or hotel_now()
    hours = await _load_hours()
    now_t = now.time()

    lines = [hotel_now_line(now), "Restoran/öğün/bar saatleri (HH:MM) ve durumu:"]
    for entry in hours:
        open_t, close_t = entry["open"], entry["close"]
        status = _window_status(now_t, open_t, close_t)
        lines.append(
            f"- {entry['name']}: {open_t.strftime('%H:%M')}-{close_t.strftime('%H:%M')} ({status})"
        )
    return "\n".join(lines)


def reset_hours_cache() -> None:
    """Clear the cached service windows (used by tests / admin refresh)."""
    global _HOURS_CACHE
    _HOURS_CACHE = None
