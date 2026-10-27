import json
import logging
import time
from pathlib import Path
from typing import Dict, Any, Optional

import joblib

from app.core.config import settings, PROJECT_ROOT
from app.models.document import DocumentType
from app.services.classification.base import BaseClassifier
from app.services.classification.models import ClassificationResult
from app.services.classification.preprocessing import clean_document_text

logger = logging.getLogger(__name__)

CLASS_TO_DOCUMENT_TYPE = {
    "INVOICE": DocumentType.INVOICE,
    "CONTRACT": DocumentType.CONTRACT,
    "FORM": DocumentType.FORM,
    "UNKNOWN": DocumentType.UNKNOWN,
}


class MLClassifierEngine(BaseClassifier):
    """
    Production-grade ML inference engine utilizing trained TF-IDF Vectorizer
    and Multinomial Logistic Regression model with calibrated class probabilities.
    """
    _instance: Optional["MLClassifierEngine"] = None

    def __init__(self, model_dir: Optional[Path] = None):
        if model_dir:
            self.model_dir = Path(model_dir)
        else:
            active_dir = PROJECT_ROOT / "models" / "registry" / "classifier" / "active"
            v1_dir = PROJECT_ROOT / "models" / "registry" / "classifier" / "v1.0.0"
            configured_dir = Path(settings.CLASSIFIER_MODEL_PATH)

            if active_dir.exists() and (active_dir / "model.joblib").exists():
                self.model_dir = active_dir
            elif v1_dir.exists() and (v1_dir / "model.joblib").exists():
                self.model_dir = v1_dir
            elif configured_dir.exists() and (configured_dir / "model.joblib").exists():
                self.model_dir = configured_dir
            else:
                self.model_dir = v1_dir

        self.classifier = None
        self.vectorizer = None
        self.metadata = {}
        self._load_artifacts()

    def _load_artifacts(self):
        model_path = self.model_dir / "model.joblib"
        vec_path = self.model_dir / "vectorizer.joblib"
        meta_path = self.model_dir / "metadata.json"

        if not model_path.exists() or not vec_path.exists():
            logger.warning(f"Classifier artifacts missing in {self.model_dir}. Inference will run in fallback mode.")
            return

        try:
            logger.info(f"Loading classifier model artifacts from {self.model_dir}...")
            self.classifier = joblib.load(model_path)
            self.vectorizer = joblib.load(vec_path)

            if meta_path.exists():
                with open(meta_path, "r", encoding="utf-8") as f:
                    self.metadata = json.load(f)
            else:
                self.metadata = {
                    "model_name": "document-classifier-tfidf-lr",
                    "model_version": "v1.0.0",
                }
            logger.info(
                f"Successfully loaded classifier {self.metadata.get('model_name')} "
                f"version {self.metadata.get('model_version')} with {len(self.classifier.classes_)} classes."
            )
        except Exception as exc:
            logger.error(f"Failed to load classifier model artifacts: {exc}", exc_info=True)
            self.classifier = None
            self.vectorizer = None

    def reload(self, model_dir: Optional[Path] = None) -> bool:
        """Reloads the classifier artifacts dynamically after promotion or rollback."""
        if model_dir:
            self.model_dir = Path(model_dir)
        self._load_artifacts()
        return self.classifier is not None and self.vectorizer is not None

    @classmethod
    def get_instance(cls, model_dir: Optional[Path] = None) -> "MLClassifierEngine":
        if cls._instance is None:
            cls._instance = MLClassifierEngine(model_dir)
        return cls._instance

    def predict(
        self,
        text: str,
        confidence_threshold: float = 0.70,
    ) -> ClassificationResult:
        start_time = time.perf_counter()
        cleaned_text = clean_document_text(text)

        model_name = self.metadata.get("model_name", "document-classifier-tfidf-lr")
        model_version = self.metadata.get("model_version", "v1.0.0")

        # 1. Handle uninitialized or missing model
        if self.classifier is None or self.vectorizer is None:
            inference_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return ClassificationResult(
                predicted_class="UNKNOWN",
                predicted_type=DocumentType.UNKNOWN,
                confidence=0.0,
                probabilities={"INVOICE": 0.3333, "CONTRACT": 0.3333, "FORM": 0.3333},
                model_name=model_name,
                model_version=model_version,
                status="FAILED",
                inference_time_ms=inference_time_ms,
            )

        # 2. Handle empty or degenerate document text
        if not cleaned_text or len(cleaned_text.strip()) < 5:
            inference_time_ms = round((time.perf_counter() - start_time) * 1000, 2)
            classes = list(self.classifier.classes_)
            uniform_prob = round(1.0 / len(classes), 4) if classes else 0.0
            return ClassificationResult(
                predicted_class="UNKNOWN",
                predicted_type=DocumentType.UNKNOWN,
                confidence=0.0,
                probabilities={cls: uniform_prob for cls in classes},
                status="REVIEW_REQUIRED",
                model_name=model_name,
                model_version=model_version,
                inference_time_ms=inference_time_ms,
            )

        # 3. Vectorize and run inference
        vec = self.vectorizer.transform([cleaned_text])
        probabilities_array = self.classifier.predict_proba(vec)[0]
        classes = list(self.classifier.classes_)

        prob_dict = {
            cls: round(float(prob), 4)
            for cls, prob in zip(classes, probabilities_array)
        }

        best_class = str(self.classifier.predict(vec)[0])
        confidence = round(float(max(probabilities_array)), 4)
        inference_time_ms = round((time.perf_counter() - start_time) * 1000, 2)

        # 4. Apply threshold logic
        if confidence >= confidence_threshold:
            status = "CLASSIFIED"
            mapped_type = CLASS_TO_DOCUMENT_TYPE.get(best_class, DocumentType.UNKNOWN)
        else:
            status = "REVIEW_REQUIRED"
            mapped_type = CLASS_TO_DOCUMENT_TYPE.get(best_class, DocumentType.UNKNOWN)

        # 5. Record Prometheus model inference metrics
        try:
            from app.core.metrics import record_model_inference
            record_model_inference(model_name, model_version, status.lower(), (time.perf_counter() - start_time))
        except Exception:
            pass

        return ClassificationResult(
            predicted_class=best_class,
            predicted_type=mapped_type,
            confidence=confidence,
            probabilities=prob_dict,
            model_name=model_name,
            model_version=model_version,
            status=status,
            inference_time_ms=inference_time_ms,
        )

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "model_name": self.metadata.get("model_name", "document-classifier-tfidf-lr"),
            "model_version": self.metadata.get("model_version", "v1.0.0"),
            "algorithm": self.metadata.get("algorithm", "Multinomial Logistic Regression with TF-IDF Features"),
            "classes": self.metadata.get("classes", ["INVOICE", "CONTRACT", "FORM"]),
            "is_loaded": self.classifier is not None,
            "model_path": str(self.model_dir),
        }


classifier_engine = MLClassifierEngine.get_instance()
