import os
import json
import time
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    classification_report,
)

from ml.classification.config import (
    DATA_PROCESSED_DIR,
    MODEL_OUTPUT_DIR,
    MODEL_REGISTRY_BASE,
    MODEL_NAME,
    MODEL_VERSION,
    CLASSES,
    RANDOM_SEED,
    MAX_FEATURES,
    NGRAM_RANGE,
    SUBLINEAR_TF,
    MIN_DF,
    C,
    MAX_ITER,
    SOLVER,
    CLASS_WEIGHT,
)
from ml.classification.preprocessing import clean_document_text


def load_jsonl(filepath: Path) -> List[Dict[str, Any]]:
    items = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def train_model() -> Dict[str, Any]:
    print("=" * 65)
    print(f"STARTING DOCUMENT CLASSIFIER TRAINING ({MODEL_NAME} {MODEL_VERSION})")
    print("=" * 65)

    start_time = time.perf_counter()

    train_file = DATA_PROCESSED_DIR / "train.jsonl"
    val_file = DATA_PROCESSED_DIR / "val.jsonl"

    if not train_file.exists() or not val_file.exists():
        raise FileNotFoundError(f"Processed training datasets not found in {DATA_PROCESSED_DIR}")

    train_data = load_jsonl(train_file)
    val_data = load_jsonl(val_file)

    print(f"Loaded {len(train_data)} training samples and {len(val_data)} validation samples.")

    # Preprocess texts
    X_train_raw = [clean_document_text(d["text"]) for d in train_data]
    y_train = [d["label"] for d in train_data]

    X_val_raw = [clean_document_text(d["text"]) for d in val_data]
    y_val = [d["label"] for d in val_data]

    print(f"\nTraining Class Distribution:")
    for cls in CLASSES:
        count = sum(1 for y in y_train if y == cls)
        print(f"  - {cls}: {count} samples ({(count / len(y_train) * 100):.1f}%)")

    # 1. Feature Extraction (TF-IDF Vectorizer)
    print(f"\nFitting TF-IDF Vectorizer (max_features={MAX_FEATURES}, ngram_range={NGRAM_RANGE})...")
    vectorizer = TfidfVectorizer(
        ngram_range=NGRAM_RANGE,
        max_features=MAX_FEATURES,
        sublinear_tf=SUBLINEAR_TF,
        min_df=MIN_DF,
        strip_accents="unicode",
        lowercase=True,
    )
    X_train_vec = vectorizer.fit_transform(X_train_raw)
    X_val_vec = vectorizer.transform(X_val_raw)

    print(f"TF-IDF Vocabulary size: {len(vectorizer.vocabulary_)} features")

    # 2. Train Logistic Regression Classifier
    print(f"Fitting Logistic Regression (C={C}, solver={SOLVER}, class_weight={CLASS_WEIGHT})...")
    classifier = LogisticRegression(
        C=C,
        solver=SOLVER,
        multi_class="multinomial",
        max_iter=MAX_ITER,
        class_weight=CLASS_WEIGHT,
        random_state=RANDOM_SEED,
    )
    classifier.fit(X_train_vec, y_train)

    # 3. Evaluate on Validation Set
    y_val_pred = classifier.predict(X_val_vec)
    y_val_prob = classifier.predict_proba(X_val_vec)

    val_accuracy = float(accuracy_score(y_val, y_val_pred))
    p_macro, r_macro, f1_macro, _ = precision_recall_fscore_support(
        y_val, y_val_pred, average="macro", zero_division=0
    )
    p_per, r_per, f1_per, support = precision_recall_fscore_support(
        y_val, y_val_pred, labels=CLASSES, zero_division=0
    )

    per_class_metrics = {}
    for idx, cls in enumerate(CLASSES):
        per_class_metrics[cls] = {
            "precision": float(p_per[idx]),
            "recall": float(r_per[idx]),
            "f1": float(f1_per[idx]),
            "support": int(support[idx]),
        }

    total_training_time_s = round(time.perf_counter() - start_time, 3)

    metrics = {
        "val_accuracy": val_accuracy,
        "val_macro_precision": float(p_macro),
        "val_macro_recall": float(r_macro),
        "val_macro_f1": float(f1_macro),
        "per_class": per_class_metrics,
        "training_time_seconds": total_training_time_s,
    }

    print("\n" + "-" * 50)
    print("VALIDATION RESULTS:")
    print(f"  Accuracy:  {(val_accuracy * 100):.2f}%")
    print(f"  Macro F1:  {(f1_macro * 100):.2f}%")
    for cls, cm in per_class_metrics.items():
        print(f"  - {cls:10s} P: {cm['precision']:.3f} | R: {cm['recall']:.3f} | F1: {cm['f1']:.3f}")
    print(f"  Training Latency: {total_training_time_s}s")
    print("-" * 50)

    # 4. Save Model Artifacts
    MODEL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    model_path = MODEL_OUTPUT_DIR / "model.joblib"
    vectorizer_path = MODEL_OUTPUT_DIR / "vectorizer.joblib"
    metrics_path = MODEL_OUTPUT_DIR / "metrics.json"
    metadata_path = MODEL_OUTPUT_DIR / "metadata.json"

    joblib.dump(classifier, model_path)
    joblib.dump(vectorizer, vectorizer_path)

    metadata = {
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "algorithm": "Multinomial Logistic Regression with TF-IDF Features",
        "classes": CLASSES,
        "class_mapping": list(classifier.classes_),
        "hyperparameters": {
            "max_features": MAX_FEATURES,
            "ngram_range": list(NGRAM_RANGE),
            "sublinear_tf": SUBLINEAR_TF,
            "min_df": MIN_DF,
            "C": C,
            "solver": SOLVER,
            "max_iter": MAX_ITER,
            "class_weight": CLASS_WEIGHT,
            "random_seed": RANDOM_SEED,
        },
        "dataset": {
            "name": "enterprise-document-classification",
            "version": "1.0.0",
            "train_samples": len(train_data),
            "val_samples": len(val_data),
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
        "training_time_seconds": total_training_time_s,
    }

    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    # Copy to 'active' symlink directory for immediate service inference
    active_dir = MODEL_REGISTRY_BASE / "active"
    active_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(model_path, active_dir / "model.joblib")
    shutil.copy2(vectorizer_path, active_dir / "vectorizer.joblib")
    shutil.copy2(metadata_path, active_dir / "metadata.json")
    shutil.copy2(metrics_path, active_dir / "metrics.json")

    # 5. MLflow Experiment Tracking
    try:
        import mlflow
        tracking_uri = os.getenv("MLFLOW_TRACKING_URI")
        if not tracking_uri:
            db_path = (PROJECT_ROOT / "storage" / "mlflow" / "mlflow.db").as_posix()
            Path(PROJECT_ROOT / "storage" / "mlflow").mkdir(parents=True, exist_ok=True)
            tracking_uri = f"sqlite:///{db_path}"

        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment("enterprise-document-intelligence")

        with mlflow.start_run(run_name=f"{MODEL_NAME}-{MODEL_VERSION}") as run:
            mlflow.log_params(metadata["hyperparameters"])
            mlflow.log_param("dataset_version", "v1.0.0-synthetic-base")
            mlflow.log_param("model_name", MODEL_NAME)
            mlflow.log_param("model_version", MODEL_VERSION)

            mlflow.log_metrics({
                "val_accuracy": val_accuracy,
                "val_macro_precision": float(p_macro),
                "val_macro_recall": float(r_macro),
                "val_macro_f1": float(f1_macro),
                "training_time_seconds": total_training_time_s,
            })
            for cls, cm in per_class_metrics.items():
                mlflow.log_metric(f"{cls.lower()}_f1", cm["f1"])

            mlflow.set_tags({
                "model_version": MODEL_VERSION,
                "dataset_version": "v1.0.0-synthetic-base",
                "lifecycle_state": "ACTIVE",
                "disclaimer": "Evaluated on small synthetic dataset (360 samples); not a production dataset.",
            })

            mlflow.log_artifact(str(metadata_path))
            mlflow.log_artifact(str(metrics_path))
            print(f"MLflow Run logged: {run.info.run_id} to {tracking_uri}")
    except Exception as exc:
        print(f"[Notice] MLflow tracking skipped or exception: {exc}")

    print(f"\nArtifacts saved successfully to:")
    print(f"  Versioned: {MODEL_OUTPUT_DIR}")
    print(f"  Active:    {active_dir}")
    print("=" * 65)

    return metrics


if __name__ == "__main__":
    train_model()
