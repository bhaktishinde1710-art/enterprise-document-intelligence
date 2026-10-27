import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Dict, Any

import pytest
import yaml

from ml.preprocessing.validate_dataset import (
    validate_jsonl_file,
    run_dataset_validation,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def test_data_directory_structure_and_readmes():
    """Verify raw, interim, processed, and evaluation data layers exist with documentation."""
    data_dir = PROJECT_ROOT / "data"
    assert data_dir.exists(), "data directory must exist"

    layers = ["raw", "interim", "processed", "evaluation"]
    for layer in layers:
        layer_path = data_dir / layer
        assert layer_path.exists(), f"data/{layer} directory must exist"
        readme_path = layer_path / "README.md"
        assert readme_path.exists(), f"data/{layer}/README.md documentation must exist"
        content = readme_path.read_text(encoding="utf-8")
        assert len(content) > 100, f"data/{layer}/README.md content is too short"


def test_dataset_manifest_and_provenance():
    """Verify manifest schema, sample counts, split strategy, and provenance limitations."""
    processed_dir = PROJECT_ROOT / "data" / "processed" / "classification"
    manifest_path = processed_dir / "dataset_manifest.json"
    provenance_path = processed_dir / "dataset_provenance.json"

    assert manifest_path.exists(), "dataset_manifest.json must exist"
    assert provenance_path.exists(), "dataset_provenance.json must exist"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))

    # Manifest checks
    assert manifest["dataset_name"] == "enterprise-document-classification"
    assert "version" in manifest
    assert manifest["classes"] == ["INVOICE", "CONTRACT", "FORM"]
    assert manifest["total_samples"] == 360
    assert manifest["splits"]["train"]["count"] == 252
    assert manifest["splits"]["validation"]["count"] == 54
    assert manifest["splits"]["test"]["count"] == 54
    assert manifest["leakage_verification"]["status"] == "PASSED"

    # Provenance checks
    assert provenance["is_production_data"] is False, "Must NOT be labeled as production data"
    assert "synthetic" in provenance["source"].lower()
    assert len(provenance["known_limitations"]) > 20
    assert "license" in provenance


def test_cross_split_leakage_and_deduplication():
    """Ensure zero sample leakage and zero duplicate hashes across train, val, and test splits."""
    processed_dir = PROJECT_ROOT / "data" / "processed" / "classification"
    splits = {}

    for split_name in ["train", "val", "test"]:
        file_path = processed_dir / f"{split_name}.jsonl"
        assert file_path.exists()
        lines = [json.loads(line) for line in file_path.read_text(encoding="utf-8").strip().splitlines()]
        splits[split_name] = lines

    # Intra-split duplicate checks
    for split_name, records in splits.items():
        ids = [r["id"] for r in records]
        hashes = [r.get("sha256") for r in records if r.get("sha256")]
        assert len(ids) == len(set(ids)), f"Duplicate IDs detected within {split_name}"
        assert len(hashes) == len(set(hashes)), f"Duplicate text hashes detected within {split_name}"

    # Cross-split leakage checks
    train_hashes = set(r["sha256"] for r in splits["train"])
    val_hashes = set(r["sha256"] for r in splits["val"])
    test_hashes = set(r["sha256"] for r in splits["test"])

    assert len(train_hashes.intersection(val_hashes)) == 0, "Data leakage between train and val!"
    assert len(train_hashes.intersection(test_hashes)) == 0, "Data leakage between train and test!"
    assert len(val_hashes.intersection(test_hashes)) == 0, "Data leakage between val and test!"


def test_dataset_validator_engine_on_clean_data():
    """Verify automated dataset validator returns PASSED on the current dataset."""
    report = run_dataset_validation(save_report=False)
    assert report["overall_status"] == "PASSED"
    assert report["error_count"] == 0
    assert report["checks"]["empty_dataset_check"] == "PASSED"
    assert report["checks"]["schema_integrity_check"] == "PASSED"
    assert report["checks"]["label_validity_check"] == "PASSED"
    assert report["checks"]["duplicate_samples_check"] == "PASSED"
    assert report["checks"]["cross_split_leakage_check"] == "PASSED"
    assert report["checks"]["class_balance_check"] == "PASSED"


def test_validator_detects_corrupt_and_invalid_data():
    """Verify validator catches empty files, corrupt JSON, invalid labels, and short text."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # 1. Test empty file
        empty_file = tmp_path / "empty.jsonl"
        empty_file.touch()
        records, errs, warns = validate_jsonl_file(empty_file, allowed_labels=["INVOICE", "CONTRACT", "FORM"])
        assert any("empty" in e.lower() for e in errs)

        # 2. Test corrupt JSON line
        corrupt_file = tmp_path / "corrupt.jsonl"
        corrupt_file.write_text('{"id": "inv_1", "label": "INVOICE"}\nNOT_VALID_JSON\n', encoding="utf-8")
        records, errs, warns = validate_jsonl_file(corrupt_file, allowed_labels=["INVOICE", "CONTRACT", "FORM"], min_samples=1)
        assert any("corrupt json" in e.lower() for e in errs)

        # 3. Test invalid label
        invalid_label_file = tmp_path / "invalid_label.jsonl"
        invalid_label_file.write_text(
            '{"id": "inv_1", "label": "MEDICAL_RECORD", "text": "This is a long valid test document text content that exceeds minimum length threshold.", "source": "test.txt"}\n',
            encoding="utf-8"
        )
        records, errs, warns = validate_jsonl_file(invalid_label_file, allowed_labels=["INVOICE", "CONTRACT", "FORM"], min_samples=1)
        assert any("invalid label" in e.lower() for e in errs)

        # 4. Test abnormally short text
        short_text_file = tmp_path / "short.jsonl"
        short_text_file.write_text(
            '{"id": "inv_1", "label": "INVOICE", "text": "Too short", "source": "test.txt"}\n',
            encoding="utf-8"
        )
        records, errs, warns = validate_jsonl_file(short_text_file, allowed_labels=["INVOICE", "CONTRACT", "FORM"], min_samples=1, min_char_length=50)
        assert any("below threshold" in e.lower() for e in errs)


def test_dvc_configuration_and_lockfile():
    """Verify DVC configuration, remote setup, and lockfile synchronization."""
    dvc_dir = PROJECT_ROOT / ".dvc"
    assert dvc_dir.exists(), ".dvc directory must exist"

    config_path = dvc_dir / "config"
    assert config_path.exists(), ".dvc/config must exist"
    config_text = config_path.read_text(encoding="utf-8")
    assert "remote" in config_text
    assert "local_storage" in config_text

    dvc_yaml_path = PROJECT_ROOT / "dvc.yaml"
    assert dvc_yaml_path.exists(), "dvc.yaml pipeline definition must exist"

    dvc_lock_path = PROJECT_ROOT / "dvc.lock"
    assert dvc_lock_path.exists(), "dvc.lock must exist"

    # Verify dvc.yaml stages
    with open(dvc_yaml_path, "r", encoding="utf-8") as f:
        pipeline = yaml.safe_load(f)
    stages = pipeline.get("stages", {})
    assert "preprocess" in stages
    assert "validate" in stages
    assert "train_classifier" in stages
    assert "evaluate" in stages


def test_evaluation_benchmark_integrity():
    """Verify gold standard evaluation benchmark integrity and ensure zero contamination."""
    eval_dir = PROJECT_ROOT / "data" / "evaluation" / "benchmarks"
    benchmark_file = eval_dir / "gold_standard_benchmark.jsonl"
    manifest_file = eval_dir / "benchmark_manifest.json"

    assert benchmark_file.exists(), "gold_standard_benchmark.jsonl must exist"
    assert manifest_file.exists(), "benchmark_manifest.json must exist"

    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest["benchmark_name"] == "gold_standard_enterprise_benchmark"

    records = [json.loads(line) for line in benchmark_file.read_text(encoding="utf-8").strip().splitlines()]
    assert len(records) == manifest["sample_count"]

    # Check zero contamination with training set
    train_file = PROJECT_ROOT / "data" / "processed" / "classification" / "train.jsonl"
    train_records = [json.loads(line) for line in train_file.read_text(encoding="utf-8").strip().splitlines()]
    train_texts = set(r["text"] for r in train_records)

    for bench_rec in records:
        assert bench_rec["text"] not in train_texts, f"Contamination detected for {bench_rec['id']}"
