import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# Ensure project root is in sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.classification.evaluate import evaluate_model

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def main():
    logger.info("Executing DVC stage: evaluate")
    results = evaluate_model()

    metrics_dir = PROJECT_ROOT / "metrics"
    metrics_dir.mkdir(parents=True, exist_ok=True)

    dvc_metrics = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model_name": results.get("model_name", "document-classifier-tfidf-lr"),
        "model_version": results.get("model_version", "v1.0.0"),
        "test_accuracy": results.get("test_accuracy", 0.0),
        "test_macro_precision": results.get("test_macro_precision", 0.0),
        "test_macro_recall": results.get("test_macro_recall", 0.0),
        "test_macro_f1": results.get("test_macro_f1", 0.0),
        "test_samples": results.get("test_samples", 0),
        "avg_inference_latency_ms": results.get("avg_inference_latency_ms", 0.0),
        "per_class": results.get("per_class", {}),
    }

    metrics_path = metrics_dir / "evaluation_metrics.json"
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(dvc_metrics, f, indent=2)

    logger.info(f"Saved DVC evaluation metrics to {metrics_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
