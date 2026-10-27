from pathlib import Path

# Resolve base directories
ML_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = ML_DIR.parent

DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed" / "classification"
MODEL_REGISTRY_BASE = PROJECT_ROOT / "models" / "registry" / "classifier"

MODEL_NAME = "document-classifier-tfidf-lr"
MODEL_VERSION = "v1.0.0"
MODEL_OUTPUT_DIR = MODEL_REGISTRY_BASE / MODEL_VERSION

CLASSES = ["INVOICE", "CONTRACT", "FORM"]
CLASS_TO_TYPE = {
    "INVOICE": "invoice",
    "CONTRACT": "contract",
    "FORM": "form",
}
TYPE_TO_CLASS = {
    "invoice": "INVOICE",
    "contract": "CONTRACT",
    "form": "FORM",
}

# Hyperparameters & Split Config
RANDOM_SEED = 42
TRAIN_RATIO = 0.70
VAL_RATIO = 0.15
TEST_RATIO = 0.15

# Vectorizer & Model Hyperparameters
MAX_FEATURES = 10000
NGRAM_RANGE = (1, 2)
SUBLINEAR_TF = True
MIN_DF = 1
C = 5.0
MAX_ITER = 1000
SOLVER = "lbfgs"
CLASS_WEIGHT = "balanced"

# Confidence Threshold
CONFIDENCE_THRESHOLD = 0.70
