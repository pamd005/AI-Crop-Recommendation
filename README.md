<<<<<<< HEAD
# AI-Crop-Recommendation
=======

# AI Crop Recommendation — Hugging Face Ready

End-to-end project to **train from scratch**, **evaluate**, and **publish to the Hugging Face Hub**, plus a **Gradio app** that loads the model from the Hub.

## What you get
- `train.py`: trains a RandomForest on your CSV, saves artifacts, (optionally) pushes to the Hub.
- `app.py`: Gradio demo that loads artifacts from the Hub by `repo_id` and serves predictions.
- `requirements.txt`: libs for local run or HF Space.
- `README.md`: this file.
- `.gitignore`: to keep your repo clean.

## 1) Prepare your data

Place your dataset (CSV) somewhere on disk and note the path. Expected columns (rename in `train.py` if needed):

- **Numerical:** `N, P, K, ph, ec, organic_carbon, rainfall, temperature, humidity`
- **Categorical (optional):** `soil_type, region`
- **Target:** `crop`

> If you don't have `soil_type` or `region`, it's fine. Set them to empty in the CLI or remove from `--use_categoricals`.

## 2) Install requirements

```bash
pip install -r requirements.txt
```

## 3) Train locally

```bash
python train.py --data_path /path/to/your.csv --out_dir artifacts
```

Optional flags:

- `--tune` : Run RandomizedSearchCV for stronger performance (slower).
- `--test_size 0.2` : Change split ratio.
- `--use_categoricals` : Include `soil_type` and `region` if present.

## 4) (Optional) Push to Hugging Face Hub

1. Create a token at https://huggingface.co/settings/tokens
2. Login once locally:

```bash
huggingface-cli login
# or set env var:
# export HF_TOKEN=hf_xxx
```

3. Create a new repo name (e.g., `your-username/crop-reco-v1`) and push:

```bash
python train.py --data_path /path/to/your.csv --out_dir artifacts \  --push --repo_id your-username/crop-reco-v1
```

This uploads the contents of `artifacts/` and a Model Card.

## 5) Run the Gradio app locally (loads from Hub)

```bash
python app.py --repo_id your-username/crop-reco-v1 --port 7860
```

Open the printed URL in your browser.

## 6) Deploy as a Hugging Face Space

- Create a new **Space** (Gradio template).
- Upload `app.py` and `requirements.txt` to the Space repo.
- In the Space UI secrets, add `HF_TOKEN` if your model is private.
- Set `--repo_id` (edit in `app.py` default or pass via Space env like `SPACE_REPO_ID`).

---

### Data schema notes

If your data has different column names, update `SCHEMA` in `train.py` or pass `--features_map` with a JSON mapping:
```bash
python train.py --data_path data.csv --features_map '{"N":"nitrogen","P":"phosphorus"}'
```

Only provided keys are remapped; others keep defaults.

Good luck and happy farming! 🌾
>>>>>>> 3370ce8 (Initial commit: AI Crop Recommendation (HF + Gradio))
