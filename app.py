
import os, json, joblib, gradio as gr, pandas as pd, numpy as np
from huggingface_hub import hf_hub_download

# Default to env var for HF model repo ID (useful in Spaces). Override with --repo_id in CLI.
DEFAULT_REPO_ID = os.environ.get("SPACE_REPO_ID", "your-username/crop-reco-v1")

def load_artifact(repo_id: str, filename: str, local_dir: str = "cache"):
    os.makedirs(local_dir, exist_ok=True)
    path = hf_hub_download(repo_id=repo_id, filename=filename, cache_dir=local_dir)
    return path

def load_model_bundle(repo_id: str):
    model_path = load_artifact(repo_id, "model.joblib")
    preproc_path = load_artifact(repo_id, "preproc.joblib")
    meta_path = load_artifact(repo_id, "meta.json")
    model = joblib.load(model_path)
    with open(meta_path) as f:
        meta = json.load(f)
    return model, meta

def predict_fn(model, meta, inp: dict):
    # Build a single-row DataFrame with correct columns; missing keys -> NaN
    features = meta["numeric_features"] + meta.get("categorical_features", [])
    row = {k: inp.get(k, np.nan) for k in features}
    X = pd.DataFrame([row])
    y = model.predict(X)[0]
    prob = None
    if hasattr(model.named_steps["clf"], "predict_proba"):
        prob = float(np.max(model.predict_proba(X)))
    return {"crop": str(y), "confidence": (None if prob is None else round(prob, 4))}

def build_demo(repo_id: str):
    model, meta = load_model_bundle(repo_id)

    with gr.Blocks(title="AI Crop Recommendation") as demo:
        gr.Markdown("# 🌾 AI Crop Recommendation")
        gr.Markdown("Enter soil & weather features to get a crop suggestion.")

        with gr.Row():
            N = gr.Number(label="N")
            P = gr.Number(label="P")
            K = gr.Number(label="K")
            ph = gr.Number(label="pH")
            ec = gr.Number(label="EC")
            oc = gr.Number(label="Organic Carbon")
        with gr.Row():
            rainfall = gr.Number(label="Rainfall")
            temperature = gr.Number(label="Temperature")
            humidity = gr.Number(label="Humidity")
            soil_type = gr.Textbox(label="Soil Type (optional)", value="")
            region = gr.Textbox(label="Region (optional)", value="")

        btn = gr.Button("Recommend Crop")
        out = gr.JSON(label="Prediction")

        def _on_click(N, P, K, ph, ec, oc, rainfall, temperature, humidity, soil_type, region):
            payload = {
                "N": N, "P": P, "K": K, "ph": ph, "ec": ec, "organic_carbon": oc,
                "rainfall": rainfall, "temperature": temperature, "humidity": humidity,
                "soil_type": soil_type, "region": region
            }
            return predict_fn(model, meta, payload)

        btn.click(_on_click, inputs=[N,P,K,ph,ec,oc,rainfall,temperature,humidity,soil_type,region], outputs=out)
    return demo

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--repo_id", type=str, default=DEFAULT_REPO_ID, help="Model repo on HF Hub, e.g., username/crop-reco-v1")
    p.add_argument("--server_name", type=str, default="0.0.0.0")
    p.add_argument("--port", type=int, default=7860)
    args = p.parse_args()
    demo = build_demo(args.repo_id)
    demo.launch(server_name=args.server_name, server_port=args.port, show_api=False)
