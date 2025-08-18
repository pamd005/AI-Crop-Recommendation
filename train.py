
import argparse, os, json, joblib, numpy as np, pandas as pd
from dataclasses import dataclass
from typing import List, Tuple, Dict, Any
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split, StratifiedKFold, RandomizedSearchCV
from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
from sklearn.ensemble import RandomForestClassifier
import matplotlib.pyplot as plt
from huggingface_hub import HfApi, HfFolder, create_repo, upload_folder, whoami

@dataclass
class Schema:
    numeric_features: List[str]
    categorical_features: List[str]
    target: str

DEFAULT_SCHEMA = Schema(
    numeric_features=["N","P","K","ph","ec","organic_carbon","rainfall","temperature","humidity"],
    categorical_features=["soil_type","region"],
    target="crop"
)

def load_data(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        raise FileNotFoundError(f"CSV not found: {path}")
    return pd.read_csv(path)

def apply_feature_mapping(df: pd.DataFrame, mapping: Dict[str,str]) -> pd.DataFrame:
    # Rename columns according to mapping if provided.
    if mapping:
        df = df.rename(columns=mapping)
    return df

def build_pipeline(schema: Schema, use_categoricals: bool) -> Pipeline:
    numeric = Pipeline([("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler())])
    transformers = [("num", numeric, schema.numeric_features)]
    if use_categoricals and len(schema.categorical_features) > 0:
        cat = Pipeline([("imputer", SimpleImputer(strategy="most_frequent")),
                        ("oh", OneHotEncoder(handle_unknown="ignore"))])
        transformers.append(("cat", cat, schema.categorical_features))
    preproc = ColumnTransformer(transformers=transformers)
    clf = RandomForestClassifier(
        n_estimators=400,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1
    )
    return Pipeline([("preproc", preproc), ("clf", clf)])

def evaluate(model: Pipeline, X_test: pd.DataFrame, y_test: pd.Series, out_dir: str):
    y_pred = model.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred, average="macro")
    print(f"Accuracy: {acc:.4f}  |  Macro F1: {f1:.4f}")
    print("\nPer-class report:\n", classification_report(y_test, y_pred))
    labels = sorted(y_test.unique())
    cm = confusion_matrix(y_test, y_pred, labels=labels)
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(8,8))
    plt.imshow(cm, interpolation="nearest")
    plt.title("Confusion Matrix")
    plt.xlabel("Predicted"); plt.ylabel("True")
    plt.xticks(ticks=np.arange(len(labels)), labels=labels, rotation=90)
    plt.yticks(ticks=np.arange(len(labels)), labels=labels)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            plt.text(j, i, cm[i, j], ha="center", va="center")
    os.makedirs(out_dir, exist_ok=True)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "confusion_matrix.png"), dpi=150)

def save_artifacts(model: Pipeline, schema: Schema, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    joblib.dump(model, os.path.join(out_dir, "model.joblib"))
    joblib.dump(model.named_steps["preproc"], os.path.join(out_dir, "preproc.joblib"))
    meta = {
        "numeric_features": schema.numeric_features,
        "categorical_features": schema.categorical_features,
        "target": schema.target,
        "model_type": type(model.named_steps["clf"]).__name__
    }
    with open(os.path.join(out_dir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=2)

def tune(pipe: Pipeline, X, y) -> Pipeline:
    param_dist = {
        "clf__n_estimators": [200, 400, 800],
        "clf__max_depth": [None, 10, 20, 40],
        "clf__min_samples_split": [2, 5, 10],
        "clf__min_samples_leaf": [1, 2, 4],
        "clf__max_features": ["sqrt", "log2", None],
    }
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    search = RandomizedSearchCV(pipe, param_dist, n_iter=25, scoring="f1_macro",
                                cv=cv, n_jobs=-1, random_state=42, verbose=1)
    search.fit(X, y)
    print("Best params:", search.best_params_)
    return search.best_estimator_

def push_to_hub(artifacts_dir: str, repo_id: str, token: str | None):
    if token is None:
        token = HfFolder.get_token()
    if token is None:
        raise RuntimeError("No HF token found. Run `huggingface-cli login` or set HF_TOKEN.")
    # Create repo if needed
    try:
        create_repo(repo_id, exist_ok=True, token=token, repo_type="model")
    except Exception as e:
        print("Repo create info:", e)
    # Prepare a simple model card
    model_card = f"""---
license: mit
library_name: scikit-learn
tags:
- agriculture
- recommender
- tabular
- random-forest
task_categories:
- tabular-classification
---

# AI Crop Recommendation

A scikit-learn RandomForest that recommends crop type based on soil and weather features.
"""
    with open(os.path.join(artifacts_dir, "README.md"), "w") as f:
        f.write(model_card)
    upload_folder(repo_id=repo_id, folder_path=artifacts_dir, token=token)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data_path", required=True, help="Path to CSV with training data")
    p.add_argument("--out_dir", default="artifacts", help="Where to save artifacts")
    p.add_argument("--test_size", type=float, default=0.2)
    p.add_argument("--use_categoricals", action="store_true", help="Use soil_type and region if present")
    p.add_argument("--features_map", type=str, default="", help='JSON mapping of column renames, e.g. {"N":"nitrogen"}')
    p.add_argument("--tune", action="store_true", help="Run hyperparam tuning")
    p.add_argument("--push", action="store_true", help="Push artifacts to Hugging Face Hub")
    p.add_argument("--repo_id", type=str, default="", help="e.g., username/crop-reco-v1")
    args = p.parse_args()

    df = load_data(args.data_path)

    mapping = json.loads(args.features_map) if args.features_map else {}
    df = apply_feature_mapping(df, mapping)

    # Ensure target exists
    if DEFAULT_SCHEMA.target not in df.columns:
        raise KeyError(f"Target column '{DEFAULT_SCHEMA.target}' not found after mapping. Columns={list(df.columns)}")

    # Subset schema to available columns
    numeric = [c for c in DEFAULT_SCHEMA.numeric_features if c in df.columns]
    categoricals = [c for c in DEFAULT_SCHEMA.categorical_features if c in df.columns]
    schema = Schema(numeric, categoricals, DEFAULT_SCHEMA.target)

    X = df[numeric + (categoricals if args.use_categoricals else [])]
    y = df[schema.target].astype(str)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=args.test_size, stratify=y, random_state=42
    )

    pipe = build_pipeline(schema, use_categoricals=args.use_categoricals)
    if args.tune:
        model = tune(pipe, X_train, y_train)
    else:
        model = pipe.fit(X_train, y_train)

    evaluate(model, X_test, y_test, args.out_dir)
    save_artifacts(model, schema, args.out_dir)

    if args.push:
        if not args.repo_id:
            raise ValueError("--repo_id is required when using --push")
        token = os.environ.get("HF_TOKEN")
        push_to_hub(args.out_dir, args.repo_id, token)

if __name__ == "__main__":
    main()
