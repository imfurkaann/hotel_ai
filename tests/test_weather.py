"""The weather line comes from MET Norway and never blocks or breaks a turn."""

import asyncio
from datetime import datetime, timedelta, timezone

from backend.core.weather import Weather, describe

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def _series(hours, temperature, symbol):
    return {
        "time": (NOW + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data": {"instant": {"details": {"air_temperature": temperature}},
                 "next_1_hours": {"summary": {"symbol_code": symbol}}},
    }


FORECAST = {"properties": {"timeseries": [
    _series(0, 17.4, "partlycloudy_day"), _series(24, 19.0, "rain"),
]}}


def test_line_has_current_and_tomorrow_with_the_source():
    line = describe(FORECAST, NOW)

    assert "17°C, partly cloudy" in line and "tomorrow about 19°C, rain" in line
    assert "MET Norway" in line


def test_without_a_contact_nothing_is_fetched():
    async def fetch(url, headers):
        raise AssertionError("must not call the service")

    assert asyncio.run(Weather("", 36.6, 30.5, fetch=fetch)(NOW)) == ""


def test_result_is_reused_and_a_failure_gives_an_empty_line():
    calls = []

    async def fetch(url, headers):
        calls.append((url, headers))
        return FORECAST

    async def twice():
        weather = Weather("info@example.com", 36.60123456, 30.56, fetch=fetch)
        return await weather(NOW), await weather(NOW)

    first, second = asyncio.run(twice())
    assert first == second and len(calls) == 1
    assert "lat=36.6012&lon=30.5600" in calls[0][0]
    assert "info@example.com" in calls[0][1]["User-Agent"]

    async def broken(url, headers):
        raise OSError("down")

    assert asyncio.run(Weather("x@example.com", 36.6, 30.5, fetch=broken)(NOW)) == ""
