import json
import time
from pathlib import Path
from typing import Dict, Any

import joblib
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    confusion_matrix,
    classification_report,
)

from ml.classification.config import (
    DATA_PROCESSED_DIR,
    MODEL_OUTPUT_DIR,
    CLASSES,
)
from ml.classification.preprocessing import clean_document_text
from ml.classification.train import load_jsonl


def evaluate_model() -> Dict[str, Any]:
    print("=" * 65)
    print("EVALUATING DOCUMENT CLASSIFIER ON INDEPENDENT TEST DATA")
    print("=" * 65)

    test_file = DATA_PROCESSED_DIR / "test.jsonl"
    model_path = MODEL_OUTPUT_DIR / "model.joblib"
    vectorizer_path = MODEL_OUTPUT_DIR / "vectorizer.joblib"

    if not test_file.exists():
        raise FileNotFoundError(f"Test dataset not found at {test_file}")
    if not model_path.exists() or not vectorizer_path.exists():
        raise FileNotFoundError("Model artifacts not found. Please run train.py first.")

    # Load artifacts
    classifier = joblib.load(model_path)
    vectorizer = joblib.load(vectorizer_path)
    test_data = load_jsonl(test_file)

    print(f"Loaded {len(test_data)} independent test samples.")

    X_test_raw = [clean_document_text(d["text"]) for d in test_data]
    y_test = [d["label"] for d in test_data]

    # Measure inference timing
    t0 = time.perf_counter()
    X_test_vec = vectorizer.transform(X_test_raw)
    y_pred = classifier.predict(X_test_vec)
    y_prob = classifier.predict_proba(X_test_vec)
    total_eval_time_s = time.perf_counter() - t0
    avg_inference_latency_ms = (total_eval_time_s / len(test_data)) * 1000

    # Compute Metrics
    acc = float(accuracy_score(y_test, y_pred))
    p_macro, r_macro, f1_macro, _ = precision_recall_fscore_support(
        y_test, y_pred, average="macro", zero_division=0
    )
    p_weighted, r_weighted, f1_weighted, _ = precision_recall_fscore_support(
        y_test, y_pred, average="weighted", zero_division=0
    )
    p_per, r_per, f1_per, support = precision_recall_fscore_support(
        y_test, y_pred, labels=CLASSES, zero_division=0
    )

    cm = confusion_matrix(y_test, y_pred, labels=CLASSES)

    per_class_metrics = {}
    for idx, cls in enumerate(CLASSES):
        per_class_metrics[cls] = {
            "precision": round(float(p_per[idx]), 4),
            "recall": round(float(r_per[idx]), 4),
            "f1": round(float(f1_per[idx]), 4),
            "support": int(support[idx]),
        }

    eval_results = {
        "test_samples": len(test_data),
        "accuracy": round(acc, 4),
        "macro_precision": round(float(p_macro), 4),
        "macro_recall": round(float(r_macro), 4),
        "macro_f1": round(float(f1_macro), 4),
        "weighted_f1": round(float(f1_weighted), 4),
        "per_class": per_class_metrics,
        "confusion_matrix": {
            "labels": CLASSES,
            "matrix": cm.tolist(),
        },
        "avg_inference_latency_ms": round(avg_inference_latency_ms, 3),
        "total_test_eval_time_s": round(total_eval_time_s, 4),
    }

    # Print Report
    print("\n" + "-" * 55)
    print("TEST SET EVALUATION REPORT:")
    print("-" * 55)
    print(f"  Test Accuracy:     {(acc * 100):.2f}%")
    print(f"  Macro F1:          {(f1_macro * 100):.2f}%")
    print(f"  Weighted F1:       {(f1_weighted * 100):.2f}%")
    print(f"  Avg Inference Latency: {avg_inference_latency_ms:.3f} ms / document")
    print("\nPer-Class Breakdown:")
    for cls in CLASSES:
        m = per_class_metrics[cls]
        print(f"  [{cls:8s}] Precision: {m['precision']:.4f} | Recall: {m['recall']:.4f} | F1: {m['f1']:.4f} (Support: {m['support']})")

    print("\nConfusion Matrix:")
    print(f"  Predicted ->  {'  '.join([f'{c:>8s}' for c in CLASSES])}")
    for idx, row in enumerate(cm):
        row_str = "  ".join([f"{val:8d}" for val in row])
        print(f"  Actual {CLASSES[idx]:8s} [{row_str}]")
    print("-" * 55)

    # Save to disk
    eval_file = MODEL_OUTPUT_DIR / "test_evaluation.json"
    with open(eval_file, "w", encoding="utf-8") as f:
        json.dump(eval_results, f, indent=2)

    print(f"\nSaved evaluation metrics to: {eval_file}")
    print("=" * 65)

    return eval_results


if __name__ == "__main__":
    evaluate_model()
