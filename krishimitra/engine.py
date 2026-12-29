"""Transparent eligibility rules and weighted scoring.

Every constant here is an initial design assumption, not a validated agronomic value.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .weather import History

DATA_DIR = Path(__file__).parent / "data"
CROP_DATA = json.loads((DATA_DIR / "crops.json").read_text(encoding="utf-8"))
DISTRICT_DATA = json.loads((DATA_DIR / "districts.json").read_text(encoding="utf-8"))

WEIGHTS = {
    "soil_suitability": 25,
    "seasonal_climate": 25,
    "water_availability": 20,
    "duration_and_sowing_window": 15,
    "weather_risk": 10,
    "market_suitability": 5,
}

SOIL_TEXTURE = {
    "black": "heavy",
    "clay": "heavy",
    "red": "medium",
    "loam": "medium",
    "alluvial": "medium",
    "laterite": "medium",
    "sandy": "light",
}
TEXTURE_ORDER = ["light", "medium", "heavy"]
# Soil moisture left after the monsoon that a rabi crop can use: a fraction of
# June-September rainfall, capped by soil type.
RESIDUAL_FRACTION = 0.25
RESIDUAL_CAP_MM = {"black": 250, "clay": 200, "loam": 150, "alluvial": 150, "red": 100, "laterite": 100, "sandy": 60}
LIMITED_IRRIGATION_MM = 150
MAX_DAYS_OUTSIDE_WINDOW = 21
UNVERIFIED_SOURCES = ("unverified", "secondary_onion")

ASSUMPTIONS = [
    "Scoring weights and every scoring formula are unvalidated design assumptions.",
    f"Limited irrigation is treated as about {LIMITED_IRRIGATION_MM} mm of extra water per season; "
    "assured irrigation as meeting the crop's full need. This is not an irrigation schedule.",
    f"Rabi crops get stored soil moisture of {RESIDUAL_FRACTION:.0%} of average June-September rainfall, "
    "capped by soil type (not applied to onion).",
    "Rainfall and temperature are 10-year Open-Meteo historical averages for the location, "
    "not a forecast of this season.",
    "Water supply counts all rainfall in the growing period; runoff and drainage losses are ignored.",
]


def _message(code: str, text: str, **params) -> dict:
    """A machine-readable message (for translation) with its English text."""
    return {"code": code, "params": params, "text": text}


def _split(messages: list[dict], text_key: str, code_key: str) -> dict:
    return {
        text_key: [m["text"] for m in messages],
        code_key: [{"code": m["code"], "params": m["params"]} for m in messages],
    }


def risk_level(weather_score: float, has_warnings: bool) -> str:
    """Water and temperature risk only; market and pest risk are not assessed."""
    if weather_score < 50:
        return "high"
    return "medium" if weather_score < 80 or has_warnings else "low"


@dataclass
class Farm:
    season: str
    soil_type: str | None
    irrigation: str
    region: str
    soil_ph: float | None = None
    sowing_date: date | None = None
    available_days: int | None = None


def _trapezoid(value: float, lo: float, opt_lo: float, opt_hi: float, hi: float) -> float:
    """100 inside the optimum, falling linearly to 0 at the absolute limits."""
    if opt_lo <= value <= opt_hi:
        return 100.0
    if value <= lo or value >= hi:
        return 0.0
    if value < opt_lo:
        return 100 * (value - lo) / (opt_lo - lo)
    return 100 * (hi - value) / (hi - opt_hi)


def select_window(crop: dict, farm: Farm) -> dict | None:
    """The most specific sowing window for the season, region and water regime."""
    regime = "rainfed" if farm.irrigation == "none" else "irrigated"
    matches = [
        w for w in crop["sowing_windows"]
        if w["season"] == farm.season
        and w.get("region") in (None, farm.region)
        and w.get("water") in (None, regime)
    ]
    return max(matches, key=lambda w: ("region" in w) + ("water" in w), default=None)


def _day_of_year(month: int, day: int) -> int:
    if (month, day) == (2, 29):
        day = 28
    return date(2001, month, day).timetuple().tm_yday


def days_outside_window(sowing: date, window: dict) -> int:
    day = _day_of_year(sowing.month, sowing.day)
    start = _day_of_year(*map(int, window["start"].split("-")))
    end = _day_of_year(*map(int, window["end"].split("-")))
    if (day - start) % 365 <= (end - start) % 365:
        return 0
    return min((start - day) % 365, (day - end) % 365)


def evaluate_crop(crop: dict, farm: Farm, history: History) -> dict:
    """Return either an ineligible result with reasons or a scored one."""
    base = {"crop_id": crop["id"], "crop": crop["name"]}
    window = select_window(crop, farm)
    if window is None:
        reason = _message("no_window", f"No {farm.season} sowing window for this crop.", season=farm.season)
        return {**base, "eligible": False, **_split([reason], "reasons", "reason_codes")}

    reasons = []
    outside = days_outside_window(farm.sowing_date, window) if farm.sowing_date else 0
    if outside > MAX_DAYS_OUTSIDE_WINDOW:
        reasons.append(_message(
            "outside_window",
            f"Sowing date is {outside} days outside the {window['start']} to {window['end']} window (MM-DD).",
            days=outside, start=window["start"], end=window["end"],
        ))
    min_days = crop["min_duration_days"]["value"]
    typical_days = crop["typical_duration_days"]["value"]
    if farm.available_days is not None and farm.available_days < min_days:
        reasons.append(_message(
            "too_short", f"Needs at least {min_days} days; only {farm.available_days} available.",
            min=min_days, have=farm.available_days,
        ))

    ph = crop["ph"]
    if farm.soil_ph is not None and not ph["min"] <= farm.soil_ph <= ph["max"]:
        reasons.append(_message(
            "ph", f"Soil pH {farm.soil_ph} is outside the tolerated {ph['min']}-{ph['max']}.",
            ph=farm.soil_ph, min=ph["min"], max=ph["max"],
        ))

    if farm.sowing_date:
        month, day = farm.sowing_date.month, farm.sowing_date.day
    else:
        month, day = map(int, window["start"].split("-"))
    temp = crop["temperature_c"]
    climate = history.climate(month, day, typical_days, temp["min"], temp["max"])

    residual = 0.0
    # Without a soil type, do not count any stored moisture.
    if farm.season == "rabi" and farm.soil_type and crop.get("uses_residual_moisture", True):
        residual = min(RESIDUAL_FRACTION * history.monsoon_rainfall_mm(), RESIDUAL_CAP_MM[farm.soil_type])
    extra = residual + (LIMITED_IRRIGATION_MM if farm.irrigation == "limited" else 0)
    supply = climate.mean_rainfall_mm + extra
    assured = farm.irrigation == "assured"
    min_water = crop["min_rainfall_mm"]["value"]
    if not assured and supply < min_water:
        reasons.append(_message(
            "water_low", f"Estimated water {supply:.0f} mm is below the minimum {min_water} mm.",
            supply=round(supply), min=min_water,
        ))

    if not temp["min"] < climate.mean_temperature_c < temp["max"]:
        reasons.append(_message(
            "temperature",
            f"Average temperature {climate.mean_temperature_c:.1f} C is outside {temp['min']}-{temp['max']} C.",
            mean=round(climate.mean_temperature_c, 1), min=temp["min"], max=temp["max"],
        ))

    if reasons:
        return {**base, "eligible": False, **_split(reasons, "reasons", "reason_codes")}

    need = crop["water_need_mm"]["value"]
    ph_score = None if farm.soil_ph is None else _trapezoid(
        farm.soil_ph, ph["min"], ph["opt_min"], ph["opt_max"], ph["max"]
    )
    if farm.soil_type is None:
        # Score only what is known; None means the soil was not checked at all.
        soil_score = ph_score
    else:
        texture = TEXTURE_ORDER.index(SOIL_TEXTURE[farm.soil_type])
        distance = min(abs(texture - TEXTURE_ORDER.index(t)) for t in crop["textures"]["values"])
        soil_score = ([100, 60, 20][distance] + (50.0 if ph_score is None else ph_score)) / 2

    window_score = max(0.0, 100 * (1 - outside / (MAX_DAYS_OUTSIDE_WINDOW + 1)))
    if farm.available_days is not None and farm.available_days < typical_days:
        window_score *= 0.5

    dry_risk = 0.0 if assured else sum(r + extra < need for r in climate.season_rainfall_mm) / climate.years
    extreme_days = sum(climate.hot_days + climate.cold_days) / climate.years

    components = {
        "soil_suitability": soil_score,
        "seasonal_climate": _trapezoid(
            climate.mean_temperature_c, temp["min"], temp["opt_min"], temp["opt_max"], temp["max"]
        ),
        "water_availability": 100.0 if assured else min(100.0, 100 * supply / need),
        "duration_and_sowing_window": window_score,
        "weather_risk": 100 * (1 - max(dry_risk, min(1.0, extreme_days * 5))),
        "market_suitability": None,
    }
    scored = {k: v for k, v in components.items() if v is not None}
    total = sum(WEIGHTS[k] * v for k, v in scored.items()) / sum(WEIGHTS[k] for k in scored)

    used = ["temperature_c", "ph", "textures", "min_rainfall_mm", "water_need_mm",
            "min_duration_days", "typical_duration_days"]
    unverified = [f for f in used if crop[f]["source"] in UNVERIFIED_SOURCES]
    if window["source"] in UNVERIFIED_SOURCES:
        unverified.append("sowing_window")

    warnings = []
    if not assured and supply < need:
        warnings.append(_message(
            "water_short", f"Estimated water {supply:.0f} mm is short of the {need} mm seasonal need.",
            supply=round(supply), need=need,
        ))
    if dry_risk > 0:
        warnings.append(_message(
            "dry_seasons", f"Water fell short of the need in {dry_risk:.0%} of past seasons.",
            percent=round(dry_risk * 100),
        ))
    if farm.available_days is not None and farm.available_days < typical_days:
        warnings.append(_message(
            "short_variety", f"Usually takes about {typical_days} days; choose a short-duration variety.",
            days=typical_days,
        ))
    if outside:
        warnings.append(_message(
            "sowing_late", f"Sowing date is {outside} days outside the recommended window.", days=outside,
        ))

    return {
        **base,
        "eligible": True,
        "score": round(total, 1),
        "components": {k: None if v is None else round(v, 1) for k, v in components.items()},
        "climate": {
            "period_days": typical_days,
            "years_averaged": climate.years,
            "mean_temperature_c": round(climate.mean_temperature_c, 1),
            "rainfall_mm": round(climate.mean_rainfall_mm),
            "estimated_water_supply_mm": None if assured else round(supply),
        },
        "sowing_window": {k: window[k] for k in ("start", "end", "source", "note") if k in window},
        **_split(warnings, "warnings", "warning_codes"),
        "water_need_mm": need,
        "duration_days": typical_days,
        "risk_level": risk_level(components["weather_risk"], bool(warnings)),
        # No verified cost or price data exists, so these are never estimated.
        "estimated_cost_inr": None,
        "estimated_profit_inr": None,
        "data_status": "provisional",
        "unverified_fields": unverified,
        "sources": sorted({crop[f]["source"] for f in used} | {window["source"]}),
    }


def recommend(farm: Farm, history: History, top_n: int = 5) -> dict:
    results = [evaluate_crop(crop, farm, history) for crop in CROP_DATA["crops"]]
    ranked = sorted((r for r in results if r["eligible"]), key=lambda r: (-r["score"], r["crop"]))
    return {
        "recommendations": [{"rank": i, **r} for i, r in enumerate(ranked[:top_n], 1)],
        "excluded": [
            {k: r[k] for k in ("crop_id", "crop", "reasons", "reason_codes")}
            for r in results if not r["eligible"]
        ],
    }
