"""One weather line for the hotel, from MET Norway (CC BY 4.0, free for commercial use).

Their terms ask for an identifying User-Agent, at most four coordinate decimals
and caching; without a contact address the line is simply left out.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, Optional

import httpx

from backend.config import logger

_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
_TTL_SECONDS = 1800
_RETRY_SECONDS = 300

Fetch = Callable[[str, Dict[str, str]], Awaitable[Dict[str, Any]]]


async def _fetch(url: str, headers: Dict[str, str]) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=2.0) as client:
        response = await client.get(url, headers=headers)
        response.raise_for_status()
        return response.json()


def _sky(entry: Dict[str, Any]) -> str:
    data = entry["data"]
    period = data.get("next_1_hours") or data.get("next_6_hours") or {}
    code = str(period.get("summary", {}).get("symbol_code", "")).split("_")[0]
    for plain, words in (("partlycloudy", "partly cloudy"), ("clearsky", "clear"),
                         ("fair", "mostly sunny"), ("cloudy", "cloudy"), ("fog", "fog")):
        if code == plain:
            return words
    for part in ("thunder", "snow", "sleet", "rain"):
        if part in code:
            return "thunderstorms" if part == "thunder" else part
    return code


def describe(forecast: Dict[str, Any], now: datetime) -> str:
    """'Weather at the hotel: 17°C, partly cloudy; tomorrow about 19°C, rain (MET Norway).'"""
    series = forecast["properties"]["timeseries"]
    now = now.astimezone(timezone.utc)

    def closest(moment: datetime) -> Dict[str, Any]:
        return min(series, key=lambda entry: abs(
            datetime.fromisoformat(entry["time"].replace("Z", "+00:00")) - moment))

    def words(entry: Dict[str, Any]) -> str:
        temperature = round(entry["data"]["instant"]["details"]["air_temperature"])
        return f"{temperature}°C, {_sky(entry)}".rstrip(", ")

    today, tomorrow = closest(now), closest(now + timedelta(days=1))
    return (f"Weather at the hotel: {words(today)}; tomorrow about {words(tomorrow)} "
            "(source: MET Norway).")


class Weather:
    def __init__(self, contact: str, latitude: float, longitude: float,
                 fetch: Fetch = _fetch):
        self.contact = contact.strip()
        self.url = f"{_URL}?lat={latitude:.4f}&lon={longitude:.4f}"
        self.fetch = fetch
        self._forecast: Optional[Dict[str, Any]] = None
        self._next_try = 0.0

    async def __call__(self, now: datetime) -> str:
        if not self.contact:
            return ""
        if time.monotonic() >= self._next_try:
            self._next_try = time.monotonic() + _RETRY_SECONDS
            try:
                self._forecast = await self.fetch(
                    self.url, {"User-Agent": f"hotel-guest-assistant {self.contact}"})
                self._next_try = time.monotonic() + _TTL_SECONDS
            except Exception as error:
                logger.warning("Weather unavailable: {}", error)
        try:
            return describe(self._forecast, now) if self._forecast else ""
        except (KeyError, IndexError, ValueError, TypeError) as error:
            logger.warning("Weather forecast unreadable: {}", error)
            return ""
