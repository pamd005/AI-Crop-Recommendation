from datetime import date, timedelta

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from krishimitra import api, engine, geocode, weather

PUNE_FARM = {
    "district": "pune", "farm_size_acres": 2, "soil_type": "black", "soil_ph": 7.2,
    "season": "kharif", "irrigation": "limited", "budget_inr": 30000,
}


def make_history(monsoon_rain=6.0, dry_rain=0.2, temperature=26.0):
    days = [date(2016, 1, 1) + timedelta(i) for i in range((date(2026, 1, 1) - date(2016, 1, 1)).days)]
    return weather.History({
        "time": [d.isoformat() for d in days],
        "precipitation_sum": [monsoon_rain if 6 <= d.month <= 9 else dry_rain for d in days],
        "temperature_2m_mean": [temperature] * len(days),
        "temperature_2m_max": [temperature + 5] * len(days),
        "temperature_2m_min": [temperature - 5] * len(days),
    })


def farm(**overrides):
    values = {"season": "kharif", "soil_type": "black", "irrigation": "limited",
              "region": "western_maharashtra", "soil_ph": 7.2, **overrides}
    return engine.Farm(**values)


def excluded(result):
    return {r["crop_id"]: " ".join(r["reasons"]) for r in result["excluded"]}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(weather, "fetch_history", lambda lat, lon: make_history())
    return TestClient(api.app)


def test_example_farmer_gets_ranked_provisional_top_five(client):
    body = client.post("/recommendations", json=PUNE_FARM).json()
    crops = body["recommendations"]
    assert [c["rank"] for c in crops] == [1, 2, 3, 4, 5]
    assert [c["score"] for c in crops] == sorted((c["score"] for c in crops), reverse=True)
    assert body["data_status"] == "provisional"
    assert all(c["components"]["market_suitability"] is None for c in crops)
    assert any("water tested" in a for a in body["testing_recommendations"])
    assert "wheat" in {r["crop_id"] for r in body["excluded"]}


def test_market_weight_is_redistributed():
    top = engine.recommend(farm(), make_history())["recommendations"][0]
    scored = {k: v for k, v in top["components"].items() if v is not None}
    expected = sum(engine.WEIGHTS[k] * v for k, v in scored.items()) / 95
    assert top["score"] == pytest.approx(expected, abs=0.1)


def test_short_season_excludes_long_crops():
    reasons = excluded(engine.recommend(farm(available_days=100), make_history()))
    assert "at least 150 days" in reasons["cotton"]
    assert "soybean" not in reasons


def test_water_shortfall_excludes_unless_irrigation_assured():
    dry = make_history(monsoon_rain=3.0, dry_rain=0)
    rainfed = excluded(engine.recommend(farm(irrigation="none"), dry))
    assert "below the minimum" in rainfed["soybean"]
    assert "pearl_millet" not in rainfed
    assert "soybean" not in excluded(engine.recommend(farm(irrigation="assured"), dry))


def test_rainfed_rabi_counts_stored_soil_moisture():
    history = make_history(monsoon_rain=8.5, dry_rain=0.5)
    black = farm(season="rabi", irrigation="none")
    sandy = farm(season="rabi", irrigation="none", soil_type="sandy")
    assert "chickpea" not in excluded(engine.recommend(black, history))
    assert "chickpea" in excluded(engine.recommend(sandy, history))


def test_ph_limit_and_late_sowing_exclude():
    history = make_history()
    assert "Soil pH" in excluded(engine.recommend(farm(soil_ph=9.0), history))["soybean"]
    late = excluded(engine.recommend(farm(sowing_date=date(2027, 9, 1)), history))
    assert "outside" in late["soybean"]


def test_sowing_window_wraps_over_new_year():
    window = {"start": "12-01", "end": "01-31"}
    assert engine.days_outside_window(date(2027, 1, 10), window) == 0
    assert engine.days_outside_window(date(2026, 11, 21), window) == 10
    assert engine.days_outside_window(date(2027, 2, 10), window) == 10


def test_missing_soil_test_is_recommended_not_invented(client):
    payload = {**PUNE_FARM}
    del payload["soil_ph"]
    body = client.post("/recommendations", json=payload).json()
    assert "get a soil test" in body["testing_recommendations"][0]


def test_invalid_input_is_rejected(client):
    assert client.post("/recommendations", json={**PUNE_FARM, "district": "mumbai"}).status_code == 422
    assert client.post("/recommendations", json={**PUNE_FARM, "latitude": 18.5}).status_code == 422


def test_weather_outage_returns_502(monkeypatch):
    def fail(lat, lon):
        raise weather.WeatherError("down")

    monkeypatch.setattr(weather, "fetch_history", fail)
    assert TestClient(api.app).post("/recommendations", json=PUNE_FARM).status_code == 502


def test_unknown_soil_and_irrigation_are_stated_not_guessed(client):
    payload = {"district": "pune", "season": "kharif"}
    body = client.post("/recommendations", json=payload).json()
    assert {"soil_unknown", "irrigation_unknown"} <= {n["code"] for n in body["note_codes"]}
    assert all(c["components"]["soil_suitability"] is None for c in body["recommendations"])
    assert body["testing_codes"][0]["code"] == "soil_test"
    assert all(c["estimated_cost_inr"] is None and c["estimated_profit_inr"] is None
               for c in body["recommendations"])


def test_reason_codes_match_reasons():
    result = engine.recommend(farm(available_days=100), make_history())
    cotton = next(r for r in result["excluded"] if r["crop_id"] == "cotton")
    assert cotton["reason_codes"] == [{"code": "too_short", "params": {"min": 150, "have": 100}}]


@pytest.mark.parametrize("score,warned,level", [
    (100, False, "low"), (100, True, "medium"), (79, False, "medium"), (49, False, "high"),
])
def test_risk_level(score, warned, level):
    assert engine.risk_level(score, warned) == level


@pytest.fixture
def nominatim(monkeypatch):
    calls, sleeps = [], []
    address = {"ISO3166-2-lvl4": "IN-MH", "state_district": "Ahmednagar District", "village": "Vadgaon"}

    def fake_get(url, **kwargs):
        calls.append(kwargs)
        body = [{"lat": "19.1", "lon": "74.7", "address": address}]
        return httpx.Response(200, json=body if url.endswith("/search") else body[0],
                              request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(geocode.time, "sleep", sleeps.append)
    monkeypatch.setattr(geocode, "_cache", {})
    monkeypatch.setattr(geocode, "_last_request", 0.0)
    return calls, sleeps


def test_location_lookup_is_cached_identified_and_rate_limited(client, nominatim):
    calls, sleeps = nominatim
    for _ in range(2):
        body = client.get("/locations/pincode/414001").json()
    assert body["place"]["district_key"] == "ahilyanagar"
    assert "OpenStreetMap" in body["attribution"]
    assert len(calls) == 1
    assert "KrishiMitra" in calls[0]["headers"]["User-Agent"]
    client.get("/locations/reverse?latitude=19.1&longitude=74.7")
    assert len(calls) == 2 and sleeps[-1] > 0.5


def test_location_outside_maharashtra_is_not_a_pilot_district():
    assert geocode.pilot_district({"ISO3166-2-lvl4": "IN-GJ", "state_district": "Pune"}) is None
    assert client_status("/locations/pincode/12") == 422


def client_status(path):
    return TestClient(api.app).get(path).status_code


def test_built_web_app_is_served(tmp_path):
    (tmp_path / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    application = FastAPI()
    api.mount_web(application, tmp_path)
    assert "root" in TestClient(application).get("/").text


def test_weather_request_retries_once(monkeypatch):
    calls = []

    def flaky(url, **kwargs):
        calls.append(url)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow")
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", flaky)
    assert weather._get("https://example.test", {}) == {"ok": True}
    assert len(calls) == 2


def test_location_search_is_limited_to_maharashtra(monkeypatch):
    place = {"name": "X", "latitude": 19.0, "longitude": 74.0}
    monkeypatch.setattr(weather, "_get", lambda url, params: {"results": [
        {**place, "admin1": "Gujarat"}, {**place, "admin1": "Maharashtra", "admin2": "Pune"},
    ]})
    assert [r["district"] for r in weather.search_locations("X")] == ["Pune"]
