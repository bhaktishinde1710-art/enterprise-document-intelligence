import hashlib
import json
import logging
import os
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Any

# Ensure project root is in sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import yaml

from ml.classification.preprocessing import clean_document_text
from ml.classification.generate_dataset import generate_and_save_all

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Base project paths
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent


def load_params() -> Dict[str, Any]:
    params_file = PROJECT_ROOT / "params.yaml"
    if not params_file.exists():
        raise FileNotFoundError(f"params.yaml not found at {params_file}")
    with open(params_file, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def compute_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ensure_raw_data_exists(raw_dir: Path, target_samples_per_class: int = 120):
    """
    Ensures data/raw contains synthetic benchmark documents.
    Preserves existing Phase 7 files if present; generates baseline if missing.
    """
    invoices_dir = raw_dir / "invoices"
    contracts_dir = raw_dir / "contracts"
    forms_dir = raw_dir / "forms"

    inv_count = len(list(invoices_dir.glob("*.txt"))) if invoices_dir.exists() else 0
    cnt_count = len(list(contracts_dir.glob("*.txt"))) if contracts_dir.exists() else 0
    frm_count = len(list(forms_dir.glob("*.txt"))) if forms_dir.exists() else 0

    if inv_count < target_samples_per_class or cnt_count < target_samples_per_class or frm_count < target_samples_per_class:
        logger.info("Raw benchmark documents missing or incomplete. Generating synthetic baseline dataset...")
        generate_and_save_all(target_samples_per_class)
    else:
        logger.info(f"Verified raw data: {inv_count} invoices, {cnt_count} contracts, {frm_count} forms.")


def run_preprocessing_pipeline():
    logger.info("=" * 70)
    logger.info("STARTING REPRODUCIBLE DATASET PREPARATION PIPELINE")
    logger.info("=" * 70)

    params = load_params()
    base_params = params.get("base", {})
    data_params = params.get("data", {})
    prep_params = params.get("preprocessing", {})

    random_seed = base_params.get("random_seed", 42)
    random.seed(random_seed)

    raw_dir = PROJECT_ROOT / data_params.get("raw_dir", "data/raw")
    interim_dir = PROJECT_ROOT / data_params.get("interim_dir", "data/interim")
    processed_dir = PROJECT_ROOT / data_params.get("processed_dir", "data/processed") / "classification"
    cleaned_dir = interim_dir / "cleaned"

    cleaned_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    # 1. Verify / populate raw data
    ensure_raw_data_exists(raw_dir, target_samples_per_class=120)

    # 2. Ingest, clean, and store interim representations
    category_map = {
        "invoices": "INVOICE",
        "contracts": "CONTRACT",
        "forms": "FORM",
    }

    raw_samples: List[Dict[str, Any]] = []

    for folder_name, label in category_map.items():
        cat_dir = raw_dir / folder_name
        txt_files = sorted(list(cat_dir.glob("*.txt")), key=lambda p: p.stem)
        logger.info(f"Processing {len(txt_files)} raw documents for class '{label}' from {folder_name}...")

        for file_path in txt_files:
            raw_content = file_path.read_text(encoding="utf-8")
            cleaned_text = clean_document_text(
                raw_content,
                max_length=prep_params.get("max_sequence_length", 50000) if not prep_params.get("remove_extra_whitespace", True) else 50000
            )

            # Persist interim cleaned text
            interim_file = cleaned_dir / file_path.name
            interim_file.write_text(cleaned_text, encoding="utf-8")

            doc_id = file_path.stem
            sha256 = compute_sha256(cleaned_text)
            words = cleaned_text.split()

            raw_samples.append({
                "id": doc_id,
                "label": label,
                "text": cleaned_text,
                "source": f"data/raw/{folder_name}/{file_path.name}",
                "char_count": len(cleaned_text),
                "word_count": len(words),
                "sha256": sha256,
            })

    logger.info(f"Total processed samples: {len(raw_samples)}")

    # 3. Stratified Partitioning
    train_ratio = data_params.get("train_split", 0.70)
    val_ratio = data_params.get("val_split", 0.15)
    test_ratio = data_params.get("test_split", 0.15)

    train_data: List[Dict[str, Any]] = []
    val_data: List[Dict[str, Any]] = []
    test_data: List[Dict[str, Any]] = []

    for label in ["INVOICE", "CONTRACT", "FORM"]:
        class_samples = [s for s in raw_samples if s["label"] == label]
        # Sort stably by id before shuffling with fixed seed
        class_samples.sort(key=lambda x: x["id"])
        random.shuffle(class_samples)

        n_total = len(class_samples)
        n_train = int(n_total * train_ratio)
        n_val = int(n_total * val_ratio)

        train_split = class_samples[:n_train]
        val_split = class_samples[n_train:n_train + n_val]
        test_split = class_samples[n_train + n_val:]

        train_data.extend(train_split)
        val_data.extend(val_split)
        test_data.extend(test_split)

    # Deterministic final shuffle per split
    random.shuffle(train_data)
    random.shuffle(val_data)
    random.shuffle(test_data)

    # 4. Strict Cross-Split Data Leakage Verification
    train_hashes = set(s["sha256"] for s in train_data)
    val_hashes = set(s["sha256"] for s in val_data)
    test_hashes = set(s["sha256"] for s in test_data)

    train_val_overlap = train_hashes.intersection(val_hashes)
    train_test_overlap = train_hashes.intersection(test_hashes)
    val_test_overlap = val_hashes.intersection(test_hashes)

    if train_val_overlap or train_test_overlap or val_test_overlap:
        raise ValueError(
            f"CRITICAL DATA LEAKAGE DETECTED! "
            f"Train/Val overlap: {len(train_val_overlap)}, "
            f"Train/Test overlap: {len(train_test_overlap)}, "
            f"Val/Test overlap: {len(val_test_overlap)}"
        )
    logger.info("Data leakage check PASSED: 0 hash collisions across train, val, and test splits.")

    # 5. Persist JSONL split files
    def write_jsonl(file_path: Path, items: List[Dict[str, Any]]):
        with open(file_path, "w", encoding="utf-8") as f:
            for item in items:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    train_path = processed_dir / "train.jsonl"
    val_path = processed_dir / "val.jsonl"
    test_path = processed_dir / "test.jsonl"

    write_jsonl(train_path, train_data)
    write_jsonl(val_path, val_data)
    write_jsonl(test_path, test_data)

    logger.info(f"Saved {len(train_data)} samples to {train_path.relative_to(PROJECT_ROOT)}")
    logger.info(f"Saved {len(val_data)} samples to {val_path.relative_to(PROJECT_ROOT)}")
    logger.info(f"Saved {len(test_data)} samples to {test_path.relative_to(PROJECT_ROOT)}")

    # 6. Generate and save dataset manifest
    dataset_version = data_params.get("version", "v1.0.0-synthetic-base")
    classes = ["INVOICE", "CONTRACT", "FORM"]

    manifest = {
        "dataset_name": "enterprise-document-classification",
        "version": dataset_version,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "random_seed": random_seed,
        "schema": {
            "id": {"type": "string", "description": "Unique document identifier"},
            "label": {"type": "string", "enum": classes, "description": "Classified document type"},
            "text": {"type": "string", "description": "Cleaned and normalized text body"},
            "source": {"type": "string", "description": "Relative path to raw source file"},
            "char_count": {"type": "integer", "description": "Character count of cleaned text"},
            "word_count": {"type": "integer", "description": "Word count of cleaned text"},
            "sha256": {"type": "string", "description": "SHA-256 fingerprint of cleaned text"},
        },
        "classes": classes,
        "class_distribution": {lbl: sum(1 for s in raw_samples if s["label"] == lbl) for lbl in classes},
        "total_samples": len(raw_samples),
        "split_strategy": "stratified_random",
        "splits": {
            "train": {
                "count": len(train_data),
                "ratio": train_ratio,
                "by_class": {lbl: sum(1 for s in train_data if s["label"] == lbl) for lbl in classes},
                "file": "data/processed/classification/train.jsonl",
                "sha256": compute_sha256(train_path.read_text(encoding="utf-8")),
            },
            "validation": {
                "count": len(val_data),
                "ratio": val_ratio,
                "by_class": {lbl: sum(1 for s in val_data if s["label"] == lbl) for lbl in classes},
                "file": "data/processed/classification/val.jsonl",
                "sha256": compute_sha256(val_path.read_text(encoding="utf-8")),
            },
            "test": {
                "count": len(test_data),
                "ratio": test_ratio,
                "by_class": {lbl: sum(1 for s in test_data if s["label"] == lbl) for lbl in classes},
                "file": "data/processed/classification/test.jsonl",
                "sha256": compute_sha256(test_path.read_text(encoding="utf-8")),
            },
        },
        "leakage_verification": {
            "train_val_overlap": len(train_val_overlap),
            "train_test_overlap": len(train_test_overlap),
            "val_test_overlap": len(val_test_overlap),
            "status": "PASSED",
        },
    }

    manifest_path = processed_dir / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info(f"Generated dataset manifest at {manifest_path.relative_to(PROJECT_ROOT)}")

    # 7. Generate and save dataset provenance documentation
    prov_params = data_params.get("provenance", {})
    provenance = {
        "dataset_name": "enterprise-document-classification",
        "version": dataset_version,
        "source": prov_params.get("source", "Synthetic Enterprise Document Generator"),
        "license": prov_params.get("license", "MIT License / Internal Synthetic Enterprise Benchmark"),
        "is_production_data": prov_params.get("is_production_data", False),
        "preprocessing_pipeline_version": prov_params.get("preprocessing_version", "v1.2.0"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "author": "Enterprise Document Intelligence Platform Team",
        "known_limitations": prov_params.get("known_limitations", "Synthetic template generator."),
        "compliance_notes": [
            "No private customer or enterprise confidential documents are contained.",
            "Zero real-world PII (all names, addresses, and numbers are synthetically generated).",
            "Preserves the original Phase 7 baseline dataset of 360 documents.",
            "Not approved as a production dataset for real customer deployment."
        ],
    }

    provenance_path = processed_dir / "dataset_provenance.json"
    provenance_path.write_text(json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info(f"Generated dataset provenance at {provenance_path.relative_to(PROJECT_ROOT)}")

    logger.info("Reproducible dataset preparation pipeline completed successfully.")


if __name__ == "__main__":
    run_preprocessing_pipeline()
