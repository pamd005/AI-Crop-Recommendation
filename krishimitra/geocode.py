"""OpenStreetMap Nominatim lookups, following its usage policy.

https://operations.osmfoundation.org/policies/nominatim/ : at most one request per
second, an identifying User-Agent, cached results, attribution, and no autocomplete.
The limit and cache are per process; run a single worker against the public server.
"""
from __future__ import annotations

import os
import threading
import time

import httpx

from .engine import DISTRICT_DATA

BASE_URL = "https://nominatim.openstreetmap.org"
ATTRIBUTION = "© OpenStreetMap contributors"
MIN_INTERVAL_SECONDS = 1.1
CACHE_SIZE = 512
USER_AGENT = "KrishiMitraAI/0.2 ({})".format(
    os.getenv("KRISHIMITRA_CONTACT", "https://github.com/pamd005/AI-Crop-Recommendation")
)
# Spellings Nominatim may use for each pilot district, in the supported languages.
DISTRICT_NAMES = {
    "pune": ("pune", "पुणे"),
    "nashik": ("nashik", "नाशिक", "नासिक"),
    "ahilyanagar": ("ahilyanagar", "ahmednagar", "अहिल्यानगर", "अहमदनगर"),
    "solapur": ("solapur", "सोलापूर", "सोलापुर", "शोलापुर"),
    "nagpur": ("nagpur", "नागपूर", "नागपुर"),
}

_lock = threading.Lock()
_cache: dict[tuple, object] = {}
_last_request = 0.0


class GeocodeError(RuntimeError):
    pass


def _get(path: str, params: dict):
    global _last_request
    key = (path, *sorted(params.items()))
    with _lock:
        if key in _cache:
            return _cache[key]
        time.sleep(max(0.0, _last_request + MIN_INTERVAL_SECONDS - time.monotonic()))
        try:
            response = httpx.get(BASE_URL + path, params=params, timeout=20,
                                 headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GeocodeError("Location lookup failed") from exc
        finally:
            _last_request = time.monotonic()
        if len(_cache) >= CACHE_SIZE:
            _cache.pop(next(iter(_cache)))
        _cache[key] = data
        return data


def pilot_district(address: dict) -> str | None:
    # ISO code is language independent, unlike the state name.
    if address.get("ISO3166-2-lvl4") != "IN-MH":
        return None
    district = (address.get("state_district") or address.get("county") or "").lower()
    return next(
        (key for key, names in DISTRICT_NAMES.items() if any(district.startswith(n) for n in names)),
        None,
    )


def _place(result: dict) -> dict:
    address = result.get("address", {})
    key = pilot_district(address)
    name = next(
        (address[k] for k in ("village", "town", "suburb", "city", "county", "postcode") if address.get(k)),
        None,
    )
    return {
        "name": name,
        "district_key": key,
        "district": DISTRICT_DATA["districts"][key]["name"] if key else address.get("state_district"),
        "state": address.get("state"),
        "postcode": address.get("postcode"),
        "latitude": float(result["lat"]),
        "longitude": float(result["lon"]),
    }


def reverse(latitude: float, longitude: float, language: str = "en") -> dict | None:
    # Three decimals is about 100 m: enough for a district, and caches well.
    result = _get("/reverse", {
        "lat": round(latitude, 3), "lon": round(longitude, 3), "format": "jsonv2",
        "zoom": 14, "accept-language": language,
    })
    return _place(result) if "address" in result else None


def search_pincode(pincode: str, language: str = "en") -> dict | None:
    results = _get("/search", {
        "postalcode": pincode, "countrycodes": "in", "format": "jsonv2",
        "addressdetails": 1, "limit": 1, "accept-language": language,
    })
    return _place(results[0]) if results else None
