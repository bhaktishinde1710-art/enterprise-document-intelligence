import json
import time
from pathlib import Path
from typing import Dict, Any, Optional

import joblib

from ml.classification.config import (
    MODEL_OUTPUT_DIR,
    MODEL_REGISTRY_BASE,
    CLASSES,
    CONFIDENCE_THRESHOLD,
    MODEL_NAME,
    MODEL_VERSION,
)
from ml.classification.preprocessing import clean_document_text


class DocumentPredictor:
    """
    Lightweight inference wrapper for the trained document classifier.
    """
    _instance: Optional["DocumentPredictor"] = None

    def __init__(self, model_dir: Optional[Path] = None):
        self.model_dir = model_dir or (MODEL_REGISTRY_BASE / "active")
        if not self.model_dir.exists():
            self.model_dir = MODEL_OUTPUT_DIR

        model_path = self.model_dir / "model.joblib"
        vec_path = self.model_dir / "vectorizer.joblib"
        metadata_path = self.model_dir / "metadata.json"

        if not model_path.exists() or not vec_path.exists():
            raise FileNotFoundError(
                f"Model artifacts not found in {self.model_dir}. Please run train.py first."
            )

        self.classifier = joblib.load(model_path)
        self.vectorizer = joblib.load(vec_path)

        if metadata_path.exists():
            with open(metadata_path, "r", encoding="utf-8") as f:
                self.metadata = json.load(f)
        else:
            self.metadata = {
                "model_name": MODEL_NAME,
                "model_version": MODEL_VERSION,
            }

        self.classes = list(self.classifier.classes_)

    @classmethod
    def get_instance(cls, model_dir: Optional[Path] = None) -> "DocumentPredictor":
        if cls._instance is None:
            cls._instance = DocumentPredictor(model_dir)
        return cls._instance

    def predict(
        self,
        text: str,
        confidence_threshold: float = CONFIDENCE_THRESHOLD,
    ) -> Dict[str, Any]:
        start_time = time.perf_counter()

        cleaned_text = clean_document_text(text)

        # Handle empty/unintelligible text safely
        if not cleaned_text or len(cleaned_text.strip()) < 5:
            inference_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
            # Uniform fallback distribution
            uniform_prob = round(1.0 / len(CLASSES), 4)
            return {
                "predicted_class": "UNKNOWN",
                "confidence": 0.0,
                "probabilities": {cls: uniform_prob for cls in CLASSES},
                "status": "REVIEW_REQUIRED",
                "model_name": self.metadata.get("model_name", MODEL_NAME),
                "model_version": self.metadata.get("model_version", MODEL_VERSION),
                "inference_time_ms": inference_time_ms,
            }

        # Vectorize and predict
        vec = self.vectorizer.transform([cleaned_text])
        probabilities = self.classifier.predict_proba(vec)[0]

        prob_dict = {
            cls: round(float(prob), 4)
            for cls, prob in zip(self.classes, probabilities)
        }

        # Find best class and confidence
        best_class = self.classifier.predict(vec)[0]
        confidence = round(float(max(probabilities)), 4)

        inference_time_ms = round((time.perf_counter() - start_time) * 1000, 2)

        # Confidence gating
        status = "CLASSIFIED" if confidence >= confidence_threshold else "REVIEW_REQUIRED"

        return {
            "predicted_class": best_class,
            "confidence": confidence,
            "probabilities": prob_dict,
            "status": status,
            "model_name": self.metadata.get("model_name", MODEL_NAME),
            "model_version": self.metadata.get("model_version", MODEL_VERSION),
            "inference_time_ms": inference_time_ms,
        }


def predict_text(text: str, confidence_threshold: float = CONFIDENCE_THRESHOLD) -> Dict[str, Any]:
    predictor = DocumentPredictor.get_instance()
    return predictor.predict(text, confidence_threshold=confidence_threshold)


if __name__ == "__main__":
    sample_invoice = "COMMERCIAL INVOICE #INV-2026-991 Billed To: Global Systems Total Amount Due: $14,200.00 Net 30"
    result = predict_text(sample_invoice)
    print(json.dumps(result, indent=2))
