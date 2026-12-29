"""FastAPI app: location lookup, weather and crop recommendations."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Path as PathParam, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import engine, geocode, weather

app = FastAPI(title="KrishiMitra AI", version="0.2.0",
              description="Provisional crop recommendations for five Maharashtra pilot districts.")

District = Literal["pune", "nashik", "ahilyanagar", "solapur", "nagpur"]
Language = Literal["en", "hi", "mr"]


WEB_DIST = Path(__file__).parent.parent / "frontend" / "dist"


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    district: District
    # Optional exact farm position (within Maharashtra); defaults to the district headquarters.
    latitude: float | None = Field(None, ge=15.5, le=22.1)
    longitude: float | None = Field(None, ge=72.6, le=80.9)
    # Farmers may skip anything they do not know; null means unknown.
    farm_size_acres: float | None = Field(None, gt=0)
    soil_type: Literal["black", "clay", "red", "loam", "alluvial", "laterite", "sandy"] | None = None
    soil_ph: float | None = Field(None, ge=3, le=11)
    season: Literal["kharif", "rabi"]
    irrigation: Literal["none", "limited", "assured"] | None = None
    budget_inr: float | None = Field(None, ge=0)
    sowing_date: date | None = None
    available_days: int | None = Field(None, gt=0, description="Days the field is free for this crop")
    water_tested: bool = False

    @model_validator(mode="after")
    def coordinates_together(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude, or neither")
        return self


def _district(key: str) -> dict:
    return engine.DISTRICT_DATA["districts"][key]


def _testing_advice(req: RecommendationRequest) -> dict:
    advice = []
    if req.soil_ph is None:
        advice.append(engine._message(
            "soil_test", "No soil pH given: get a soil test (pH, EC, organic carbon, N, P, K) "
                         "before choosing a crop or any fertilizer."))
    else:
        advice.append(engine._message(
            "soil_confirm",
            "Confirm with a recent soil health card; only pH was used here, not nutrients or salinity."))
    if req.irrigation != "none" and not req.water_tested:
        advice.append(engine._message(
            "water_test", "Get your irrigation water tested (EC, pH, SAR) before relying on it."))
    return engine._split(advice, "testing_recommendations", "testing_codes")


def _notes(req: RecommendationRequest) -> dict:
    notes = [engine._message(
        "market", "Market suitability is not scored (no data source yet); its 5% weight is "
                  "redistributed across the other factors.")]
    if req.soil_type is None:
        notes.append(engine._message(
            "soil_unknown", "Soil type unknown: soil texture was not checked and no stored soil "
                            "moisture was counted."))
    if req.irrigation is None:
        notes.append(engine._message(
            "irrigation_unknown", "Irrigation unknown: assumed rainfed (no irrigation)."))
    if req.budget_inr is not None:
        notes.append(engine._message(
            "budget", "Budget and farm size are recorded but not used: there is no cost data yet."))
    if req.sowing_date is None:
        notes.append(engine._message(
            "assumed_sowing", "No sowing date given: assumes you sow at the start of each crop's window."))
    return engine._split(notes, "notes", "note_codes")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/districts")
def districts():
    return engine.DISTRICT_DATA


@app.get("/crops")
def crops():
    return engine.CROP_DATA


@app.get("/locations/search")
def locations(q: str = Query(min_length=2, max_length=80)):
    try:
        return {"results": weather.search_locations(q), "source": "Open-Meteo geocoding API"}
    except weather.WeatherError as exc:
        raise HTTPException(502, str(exc)) from exc


def _place_response(lookup) -> dict:
    try:
        place = lookup()
    except geocode.GeocodeError as exc:
        raise HTTPException(502, str(exc)) from exc
    if place is None:
        raise HTTPException(404, "Location not found")
    return {"place": place, "attribution": geocode.ATTRIBUTION}


@app.get("/locations/reverse")
def reverse_location(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    language: Language = "en",
):
    return _place_response(lambda: geocode.reverse(latitude, longitude, language))


@app.get("/locations/pincode/{pincode}")
def pincode_location(pincode: str = PathParam(pattern=r"^[1-9][0-9]{5}$"), language: Language = "en"):
    return _place_response(lambda: geocode.search_pincode(pincode, language))


@app.get("/weather/{district}")
def forecast(district: District):
    d = _district(district)
    try:
        days = weather.fetch_forecast(d["latitude"], d["longitude"])
    except weather.WeatherError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"district": d["name"], "source": "Open-Meteo forecast API", "daily": days}


@app.post("/recommendations")
def recommendations(req: RecommendationRequest):
    d = _district(req.district)
    latitude = d["latitude"] if req.latitude is None else req.latitude
    longitude = d["longitude"] if req.longitude is None else req.longitude
    farm = engine.Farm(
        season=req.season, soil_type=req.soil_type, irrigation=req.irrigation or "none",
        region=d["region"], soil_ph=req.soil_ph, sowing_date=req.sowing_date,
        available_days=req.available_days,
    )
    try:
        result = engine.recommend(farm, weather.fetch_history(latitude, longitude))
    except weather.WeatherError as exc:
        raise HTTPException(502, str(exc)) from exc

    return {
        "data_status": "provisional",
        "disclaimer": "Not agronomist-verified. Check with your Krishi Vigyan Kendra before acting.",
        "location": {"district": d["name"], "latitude": latitude, "longitude": longitude},
        **result,
        **_testing_advice(req),
        **_notes(req),
        "weights": engine.WEIGHTS,
        "assumptions": engine.ASSUMPTIONS,
        "sources": engine.CROP_DATA["sources"],
    }


def mount_web(application: FastAPI, dist: Path = WEB_DIST) -> None:
    """Serve the built React app at /. Call after the API routes are registered."""
    if (dist / "index.html").is_file():
        application.mount("/", StaticFiles(directory=dist, html=True), name="web")
        return

    @application.get("/", include_in_schema=False)
    def not_built():
        return HTMLResponse("Web app not built: run <code>npm ci &amp;&amp; npm run build</code> "
                            "in <code>frontend/</code>, then restart. API docs: /docs", status_code=503)


mount_web(app)
