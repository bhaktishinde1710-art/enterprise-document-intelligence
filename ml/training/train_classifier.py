import sys
import logging
from pathlib import Path

# Ensure project root is in sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.classification.train import train_model

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def main():
    logger.info("Executing DVC stage: train_classifier")
    metrics = train_model()
    logger.info(f"Model training complete. Validation accuracy: {metrics.get('val_accuracy', 0.0):.4f}")


if __name__ == "__main__":
    main()
