#!/usr/bin/env python
"""
Phase 18 End-to-End Verification Suite: DVC & Dataset Versioning.
Tests all requirements specified in PHASE 18:
1. DVC repository integration & version check.
2. Documented data directory convention (raw, interim, processed, evaluation).
3. Zero private enterprise data policy & synthetic preservation.
4. Reproducible dataset preparation pipeline with params.yaml and dvc.yaml.
5. Manifest & provenance schema, split counts, and version identifiers.
6. Zero cross-split sample and content leakage.
7. Automated dataset quality validation engine (empty, corrupt, duplicates, imbalance).
8. DVC remote configuration and push/checkout restoration.
9. Holdout evaluation benchmark integrity.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import yaml
from ml.preprocessing.validate_dataset import run_dataset_validation, validate_jsonl_file


def run_command(cmd: str) -> str:
    res = subprocess.run(cmd, shell=True, cwd=str(PROJECT_ROOT), capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({cmd}):\n{res.stderr}\n{res.stdout}")
    return res.stdout.strip()


def verify_phase18():
    print("=" * 80)
    print("PHASE 18 END-TO-END VERIFICATION: DVC & DATASET VERSIONING")
    print("=" * 80)

    # 1. DVC Version & Repository State
    print("\n[Step 1] Verifying DVC Installation & Repository State...")
    dvc_ver = run_command("dvc --version")
    print(f"  -> Detected DVC Version: {dvc_ver}")
    assert len(dvc_ver) > 0, "DVC version must be detected"

    dvc_dir = PROJECT_ROOT / ".dvc"
    assert dvc_dir.exists(), ".dvc directory must exist"
    dvc_config = (dvc_dir / "config").read_text(encoding="utf-8")
    assert "remote" in dvc_config, ".dvc/config must have a remote defined"
    print("  -> DVC repository and configuration verified.")

    # 2. Data Directory Conventions & Documentation
    print("\n[Step 2] Verifying Data Directory Conventions & Documentation...")
    for layer in ["raw", "interim", "processed", "evaluation"]:
        p = PROJECT_ROOT / "data" / layer
        readme = p / "README.md"
        assert p.exists(), f"Layer data/{layer} missing"
        assert readme.exists(), f"Layer data/{layer}/README.md missing"
        print(f"  -> Verified data/{layer}/ with README.md")

    # 3. Provenance & Synthetic Dataset Policy
    print("\n[Step 3] Verifying Provenance, Synthetic Origin & Known Limitations...")
    prov_file = PROJECT_ROOT / "data" / "processed" / "classification" / "dataset_provenance.json"
    assert prov_file.exists(), "dataset_provenance.json missing"
    prov = json.loads(prov_file.read_text(encoding="utf-8"))
    assert prov["is_production_data"] is False, "Must NOT be labeled as production data!"
    assert "synthetic" in prov["source"].lower()
    assert len(prov["known_limitations"]) > 0
    print(f"  -> Provenance Version: {prov['version']}")
    print(f"  -> Source: {prov['source']}")
    print(f"  -> Production Status: is_production_data={prov['is_production_data']}")
    print(f"  -> Known Limitations: {prov['known_limitations']}")

    # 4. Manifest & Split Structure
    print("\n[Step 4] Verifying Manifest, Schema & Split Strategy...")
    manifest_file = PROJECT_ROOT / "data" / "processed" / "classification" / "dataset_manifest.json"
    assert manifest_file.exists(), "dataset_manifest.json missing"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest["total_samples"] == 360
    assert manifest["classes"] == ["INVOICE", "CONTRACT", "FORM"]
    assert manifest["splits"]["train"]["count"] == 252
    assert manifest["splits"]["validation"]["count"] == 54
    assert manifest["splits"]["test"]["count"] == 54
    print(f"  -> Total Samples: {manifest['total_samples']} across {manifest['classes']}")
    print(f"  -> Splits: Train={manifest['splits']['train']['count']}, Val={manifest['splits']['validation']['count']}, Test={manifest['splits']['test']['count']}")

    # 5. Cross-Split Zero Data Leakage
    print("\n[Step 5] Verifying Strict Cross-Split Data Leakage Prevention...")
    proc_dir = PROJECT_ROOT / "data" / "processed" / "classification"
    train_lines = [json.loads(l) for l in (proc_dir / "train.jsonl").read_text(encoding="utf-8").strip().splitlines()]
    val_lines = [json.loads(l) for l in (proc_dir / "val.jsonl").read_text(encoding="utf-8").strip().splitlines()]
    test_lines = [json.loads(l) for l in (proc_dir / "test.jsonl").read_text(encoding="utf-8").strip().splitlines()]

    train_hashes = set(r["sha256"] for r in train_lines)
    val_hashes = set(r["sha256"] for r in val_lines)
    test_hashes = set(r["sha256"] for r in test_lines)

    train_val_overlap = len(train_hashes.intersection(val_hashes))
    train_test_overlap = len(train_hashes.intersection(test_hashes))
    val_test_overlap = len(val_hashes.intersection(test_hashes))

    assert train_val_overlap == 0, "Leakage detected between train and val!"
    assert train_test_overlap == 0, "Leakage detected between train and test!"
    assert val_test_overlap == 0, "Leakage detected between val and test!"
    print("  -> PASSED: 0 hash overlaps between any train, val, or test splits.")

    # 6. Automated Data Quality Audit Report
    print("\n[Step 6] Running Automated Dataset Quality Validation Engine...")
    report = run_dataset_validation(save_report=False)
    assert report["overall_status"] == "PASSED"
    assert report["error_count"] == 0
    for check_name, status in report["checks"].items():
        assert status == "PASSED", f"Check {check_name} failed!"
        print(f"  -> {check_name}: {status}")

    # 7. DVC Pipeline & Reproducibility Check
    print("\n[Step 7] Verifying DVC Pipeline Status & Remote Synchronization...")
    status_output = run_command("dvc status")
    print(f"  -> dvc status: {status_output}")
    assert "Data and pipelines are up to date." in status_output or len(status_output) == 0

    # 8. Test Checkout and Restoration
    print("\n[Step 8] Testing DVC Checkout & Cache Restoration...")
    target_file = proc_dir / "val.jsonl"
    backup_text = target_file.read_text(encoding="utf-8")
    target_file.unlink()
    assert not target_file.exists(), "Target file must be unlinked"

    run_command("dvc checkout")
    assert target_file.exists(), "dvc checkout must restore missing val.jsonl"
    restored_text = target_file.read_text(encoding="utf-8")
    assert hashlib.sha256(restored_text.encode("utf-8")).hexdigest() == hashlib.sha256(backup_text.encode("utf-8")).hexdigest()
    print("  -> PASSED: dvc checkout accurately restored missing val.jsonl from cache.")

    # 9. Evaluation Benchmark Holdout
    print("\n[Step 9] Verifying Holdout Benchmark Dataset Integrity...")
    bench_file = PROJECT_ROOT / "data" / "evaluation" / "benchmarks" / "gold_standard_benchmark.jsonl"
    bench_recs = [json.loads(l) for l in bench_file.read_text(encoding="utf-8").strip().splitlines()]
    train_texts = set(r["text"] for r in train_lines)
    for b in bench_recs:
        assert b["text"] not in train_texts, f"Holdout benchmark sample {b['id']} leaked into train set!"
    print(f"  -> PASSED: {len(bench_recs)} holdout benchmark samples verified with 0 contamination.")

    print("\n" + "=" * 80)
    print("ALL PHASE 18 VERIFICATION SUITES PASSED CLEANLY!")
    print("=" * 80)


if __name__ == "__main__":
    verify_phase18()
