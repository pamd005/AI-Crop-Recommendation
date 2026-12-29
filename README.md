# AI Crop Recommendation (KrishiMitra AI - https://ai-crop-recommendation-s262.onrender.com/ ) 

This repository contains two parts:

1. **KrishiMitra AI** (`krishimitra/`, `frontend/`): A mobile-first React PWA (English, Hindi, Marathi) and FastAPI backend that ranks up to five crops for farms in five Maharashtra pilot districts using [Open-Meteo](https://open-meteo.com/) weather data (no API key required).
2. **ML Training & Gradio Demo** (`train.py`, `app.py`): A standalone scikit-learn `RandomForestClassifier` training pipeline and Gradio web demo that publishes and loads model artifacts via the Hugging Face Hub.

---

## Project Structure

```text
├── krishimitra/               # FastAPI backend & crop scoring engine
│   ├── api.py                 # REST endpoints + static frontend serving
│   ├── engine.py              # Eligibility rules & weighted crop scoring
│   ├── geocode.py             # Nominatim reverse/PIN code geocoding
│   ├── weather.py             # Open-Meteo historical climate & 16-day forecast
│   └── data/
│       ├── crops.json         # 8 crops (Soybean, Cotton, Wheat, Chickpea, Pigeon pea, Onion, Maize, Pearl millet)
│       └── districts.json     # 5 Maharashtra pilot districts (Pune, Nashik, Ahilyanagar, Solapur, Nagpur)
├── frontend/                  # Mobile-first React + Vite PWA (en, hi, mr)
│   ├── public/                # PWA manifest, icon, service worker
│   ├── src/                   # Components, i18n translations, speech, offline storage
│   └── test/                  # Node translation & logic tests
├── tests/                     # Pytest suite for backend & engine
├── train.py                   # RandomForest training & HF Hub upload script
├── app.py                     # Gradio demo loading artifacts from HF Hub
├── requirements-api.txt       # Backend & test dependencies
└── requirements.txt           # ML training & Gradio demo dependencies
```

---

## 1) KrishiMitra AI (PWA + FastAPI)

### Run locally

```bash
pip install -r requirements-api.txt
cd frontend
npm ci
npm run build
cd ..
uvicorn krishimitra.api:app
```

Open http://127.0.0.1:8000/. For frontend development, keep the API running and use `npm run dev` in `frontend/`.

### Tests

```bash
python -m pytest
cd frontend && npm test
```

### App notes

- **Languages:** English, Hindi, and Marathi. The language is asked on first launch and can be changed at any time. **Hindi and Marathi text (`frontend/src/i18n/`) still needs review by native speakers.** Village names from the weather geocoder and source titles stay in English.
- **Accessibility & Offline:** Includes large text, high-contrast mode, and device-voice read-aloud (notifies if a voice is missing for the chosen language). Previously viewed results (up to five) are saved on the device and can be opened offline.
- **GPS:** Requires `localhost` or HTTPS; a phone opening the app over plain HTTP cannot use browser geolocation.
- **Cost & Profit:** Shown as "not available" because there is no verified cost/price data yet.

### Location lookup

GPS and PIN code lookups go through the backend to [Nominatim](https://nominatim.org/) (data © OpenStreetMap contributors). Requests are rate-limited (~1 req/s) and cached per server process to follow the [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/). Set `KRISHIMITRA_CONTACT` to an email or URL so the operator can be identified. A larger deployment needs its own geocoding service.

### API

Interactive API docs are available at `/docs`. Example `POST /recommendations` payload:

```json
{
  "district": "pune",
  "farm_size_acres": 2,
  "soil_type": "black",
  "soil_ph": 7.2,
  "season": "kharif",
  "irrigation": "limited",
  "budget_inr": 30000
}
```

`farm_size_acres`, `soil_type`, `soil_ph`, `irrigation`, `budget_inr`, `sowing_date`, `available_days`, `latitude`, and `longitude` may be omitted if unknown.

Other endpoints:
- `GET /health`
- `GET /districts`
- `GET /crops`
- `GET /locations/search?q=`
- `GET /locations/reverse?latitude=&longitude=&language=`
- `GET /locations/pincode/{pincode}?language=`
- `GET /weather/{district}` (16-day forecast)

### Provisional Data Disclaimer

**Treat results as provisional, not farming advice.**

- Crop values live in `krishimitra/data/crops.json` with a source for each; some are `unverified` placeholders, and none has been checked by an agronomist.
- The scoring weights and formulas are in `krishimitra/engine.py` and have not been validated against regional data.
- Market suitability, budget, and farm size are not scored.
- Excess rain and waterlogging are not penalised.
- The 16-day forecast does not affect rankings; rankings use 10-year historical averages.
- Onion windows are for transplanting and come from a non-official source. Rabi maize is not included.
- No fertilizer doses or irrigation quantities are given.

---

## 2) ML Training & Gradio Demo (Hugging Face Hub)

End-to-end pipeline to **train from scratch**, **evaluate**, and **publish to the Hugging Face Hub**, plus a **Gradio app** that loads the model from the Hub.

### Prepare your data

Place your dataset (CSV) on disk. Expected columns (remap via `--features_map` or `DEFAULT_SCHEMA` in `train.py`):

- **Numerical:** `N, P, K, ph, ec, organic_carbon, rainfall, temperature, humidity`
- **Categorical (optional):** `soil_type, region`
- **Target:** `crop`

Example custom column remapping:
```bash
python train.py --data_path data.csv --features_map '{"N":"nitrogen","P":"phosphorus"}'
```

### Install requirements & train locally

```bash
pip install -r requirements.txt
python train.py --data_path /path/to/your.csv --out_dir artifacts
```

Optional flags:
- `--tune`: Run `RandomizedSearchCV` for hyperparameter tuning (slower).
- `--test_size 0.2`: Change train/test split ratio.
- `--use_categoricals`: Include `soil_type` and `region` if present.

### Push to Hugging Face Hub

1. Create a token at https://huggingface.co/settings/tokens and log in:
   ```bash
   huggingface-cli login
   # or set HF_TOKEN=hf_xxx
   ```
2. Train and push artifacts + Model Card:
   ```bash
   python train.py --data_path /path/to/your.csv --out_dir artifacts --push --repo_id your-username/crop-reco-v1
   ```

### Run the Gradio app locally or on Hugging Face Spaces

```bash
python app.py --repo_id your-username/crop-reco-v1 --port 7860
```

To deploy as a **Hugging Face Space** (Gradio template), upload `app.py` and `requirements.txt`, set `SPACE_REPO_ID` in Space environment variables, and add `HF_TOKEN` in Space secrets if your model repo is private.

Good luck and happy farming! 🌾
