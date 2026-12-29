"""Open-Meteo clients and climate summaries (no API key needed)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

import httpx

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HISTORY_YEARS = 10
TIMEZONE = "Asia/Kolkata"


class WeatherError(RuntimeError):
    pass


def _get(url: str, params: dict) -> dict:
    # Open-Meteo occasionally times out or returns a 5xx, so try twice.
    for attempt in (1, 2):
        try:
            response = httpx.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            client_error = isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500
            if attempt == 2 or client_error:
                raise WeatherError(f"Open-Meteo request failed: {exc}") from exc


def search_locations(query: str) -> list[dict]:
    # The geocoder only knows the renamed city.
    if query.strip().lower() == "ahmednagar":
        query = "Ahilyanagar"
    data = _get(GEOCODING_URL, {"name": query, "count": 20, "countryCode": "IN"})
    return [
        {
            "name": r["name"],
            "district": r.get("admin2"),
            "latitude": r["latitude"],
            "longitude": r["longitude"],
        }
        for r in data.get("results", [])
        if r.get("admin1") == "Maharashtra"
    ]


@dataclass(frozen=True)
class PeriodClimate:
    years: int
    mean_temperature_c: float
    mean_rainfall_mm: float
    season_rainfall_mm: tuple[float, ...]
    # Per-year fraction of days beyond the crop's temperature limits.
    hot_days: tuple[float, ...]
    cold_days: tuple[float, ...]


class History:
    """Daily observations keyed by date."""

    def __init__(self, daily: dict):
        self.days: dict[date, tuple[float, float, float, float]] = {}
        rows = zip(
            daily["time"],
            daily["precipitation_sum"],
            daily["temperature_2m_mean"],
            daily["temperature_2m_max"],
            daily["temperature_2m_min"],
        )
        for day, rain, mean, high, low in rows:
            if None not in (rain, mean, high, low):
                self.days[date.fromisoformat(day)] = (rain, mean, high, low)
        if not self.days:
            raise WeatherError("Open-Meteo returned no usable historical data")

    def periods(self, month: int, day: int, length: int) -> list[list[tuple]]:
        """The same calendar period in every year that is completely covered."""
        if (month, day) == (2, 29):
            day = 28
        result = []
        for year in sorted({d.year for d in self.days}):
            start = date(year, month, day)
            values = [self.days.get(start + timedelta(i)) for i in range(length)]
            if all(v is not None for v in values):
                result.append(values)
        return result

    def climate(self, month: int, day: int, length: int, t_min: float, t_max: float) -> PeriodClimate:
        periods = self.periods(month, day, length)
        if not periods:
            raise WeatherError("Not enough historical data for the growing period")
        rain = tuple(sum(v[0] for v in p) for p in periods)
        return PeriodClimate(
            years=len(periods),
            mean_temperature_c=sum(v[1] for p in periods for v in p) / (len(periods) * length),
            mean_rainfall_mm=sum(rain) / len(rain),
            season_rainfall_mm=rain,
            hot_days=tuple(sum(v[2] > t_max for v in p) / length for p in periods),
            cold_days=tuple(sum(v[3] < t_min for v in p) / length for p in periods),
        )

    def monsoon_rainfall_mm(self) -> float:
        """Mean June-September rainfall."""
        periods = self.periods(6, 1, 122)
        if not periods:
            raise WeatherError("Not enough historical data for monsoon rainfall")
        return sum(v[0] for p in periods for v in p) / len(periods)


@lru_cache(maxsize=64)
def _fetch_history(latitude: float, longitude: float, end_year: int) -> History:
    data = _get(ARCHIVE_URL, {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": f"{end_year - HISTORY_YEARS + 1}-01-01",
        "end_date": f"{end_year}-12-31",
        "daily": "precipitation_sum,temperature_2m_mean,temperature_2m_max,temperature_2m_min",
        "timezone": TIMEZONE,
    })
    return History(data["daily"])


def fetch_history(latitude: float, longitude: float) -> History:
    """The last HISTORY_YEARS complete calendar years."""
    return _fetch_history(round(latitude, 2), round(longitude, 2), date.today().year - 1)


def fetch_forecast(latitude: float, longitude: float) -> list[dict]:
    daily = _get(FORECAST_URL, {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "precipitation_sum,temperature_2m_max,temperature_2m_min",
        "forecast_days": 16,
        "timezone": TIMEZONE,
    })["daily"]
    return [
        {"date": d, "rainfall_mm": r, "temperature_max_c": hi, "temperature_min_c": lo}
        for d, r, hi, lo in zip(
            daily["time"],
            daily["precipitation_sum"],
            daily["temperature_2m_max"],
            daily["temperature_2m_min"],
        )
    ]
