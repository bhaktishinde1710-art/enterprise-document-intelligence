import hashlib
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Any, Tuple

import yaml

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def load_params() -> Dict[str, Any]:
    params_file = PROJECT_ROOT / "params.yaml"
    if not params_file.exists():
        raise FileNotFoundError(f"params.yaml not found at {params_file}")
    with open(params_file, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def validate_jsonl_file(
    file_path: Path,
    allowed_labels: List[str],
    min_samples: int = 10,
    min_char_length: int = 50,
) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
    """
    Validates a single split JSONL file for schema integrity, formatting, corrupt lines,
    minimum text length, and invalid labels.
    Returns: (parsed_records, errors, warnings)
    """
    errors: List[str] = []
    warnings: List[str] = []
    records: List[Dict[str, Any]] = []

    if not file_path.exists():
        errors.append(f"File missing: {file_path}")
        return records, errors, warnings

    if file_path.stat().st_size == 0:
        errors.append(f"File is empty (0 bytes): {file_path}")
        return records, errors, warnings

    with open(file_path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, start=1):
            line_str = line.strip()
            if not line_str:
                warnings.append(f"{file_path.name}:{line_num}: Empty line ignored")
                continue

            try:
                record = json.loads(line_str)
            except json.JSONDecodeError as exc:
                errors.append(f"{file_path.name}:{line_num}: Corrupt JSON line - {exc}")
                continue

            # Schema validation
            for required_key in ["id", "label", "text", "source"]:
                if required_key not in record or record[required_key] is None:
                    errors.append(f"{file_path.name}:{line_num}: Missing required field '{required_key}'")

            doc_id = record.get("id", "")
            label = record.get("label", "")
            text = record.get("text", "")

            # Label validation
            if label not in allowed_labels:
                errors.append(
                    f"{file_path.name}:{line_num}: Invalid label '{label}' for sample '{doc_id}'. "
                    f"Must be one of {allowed_labels}"
                )

            # Text content validation
            if len(text) < min_char_length:
                errors.append(
                    f"{file_path.name}:{line_num}: Text length ({len(text)} chars) "
                    f"is below threshold ({min_char_length} chars) for sample '{doc_id}'"
                )

            # Ensure sha256 is present or compute it
            if "sha256" not in record:
                record["sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()

            records.append(record)

    if len(records) < min_samples:
        errors.append(f"{file_path.name}: Sample count ({len(records)}) is below required minimum ({min_samples})")

    return records, errors, warnings


def run_dataset_validation(save_report: bool = True, output_path: Any = None) -> Dict[str, Any]:
    logger.info("=" * 70)
    logger.info("STARTING AUTOMATED DATASET QUALITY & INTEGRITY VALIDATION")
    logger.info("=" * 70)

    params = load_params()
    data_params = params.get("data", {})
    val_params = data_params.get("validation", {})

    processed_dir = PROJECT_ROOT / data_params.get("processed_dir", "data/processed") / "classification"
    allowed_labels = [c.upper() for c in data_params.get("supported_types", ["invoice", "contract", "form"])]
    min_samples = val_params.get("min_samples_per_split", 10)
    max_imbalance_ratio = val_params.get("max_imbalance_ratio", 1.25)
    min_char_length = val_params.get("min_char_length", 50)

    all_errors: List[str] = []
    all_warnings: List[str] = []

    splits_data: Dict[str, List[Dict[str, Any]]] = {}

    for split_name in ["train", "val", "test"]:
        file_path = processed_dir / f"{split_name}.jsonl"
        records, errs, warns = validate_jsonl_file(
            file_path,
            allowed_labels=allowed_labels,
            min_samples=min_samples,
            min_char_length=min_char_length,
        )
        splits_data[split_name] = records
        all_errors.extend(errs)
        all_warnings.extend(warns)

    # Intra-split Duplicate Checks
    duplicate_report: Dict[str, Dict[str, int]] = {}
    for split_name, records in splits_data.items():
        id_counts: Dict[str, int] = {}
        hash_counts: Dict[str, int] = {}

        for rec in records:
            doc_id = rec.get("id", "")
            sha256 = rec.get("sha256", "")
            id_counts[doc_id] = id_counts.get(doc_id, 0) + 1
            hash_counts[sha256] = hash_counts.get(sha256, 0) + 1

        dup_ids = [doc_id for doc_id, cnt in id_counts.items() if cnt > 1]
        dup_hashes = [h for h, cnt in hash_counts.items() if cnt > 1]

        if dup_ids:
            all_errors.append(f"{split_name} split contains {len(dup_ids)} duplicate document IDs: {dup_ids[:5]}")
        if dup_hashes:
            all_errors.append(f"{split_name} split contains {len(dup_hashes)} duplicate text hashes")

        duplicate_report[split_name] = {
            "total_samples": len(records),
            "duplicate_ids": len(dup_ids),
            "duplicate_hashes": len(dup_hashes),
        }

    # Cross-Split Data Leakage Check
    train_ids = set(r["id"] for r in splits_data.get("train", []))
    val_ids = set(r["id"] for r in splits_data.get("val", []))
    test_ids = set(r["id"] for r in splits_data.get("test", []))

    train_hashes = set(r["sha256"] for r in splits_data.get("train", []))
    val_hashes = set(r["sha256"] for r in splits_data.get("val", []))
    test_hashes = set(r["sha256"] for r in splits_data.get("test", []))

    leakage_report = {
        "id_leakage": {
            "train_val_overlap": len(train_ids.intersection(val_ids)),
            "train_test_overlap": len(train_ids.intersection(test_ids)),
            "val_test_overlap": len(val_ids.intersection(test_ids)),
        },
        "content_leakage": {
            "train_val_overlap": len(train_hashes.intersection(val_hashes)),
            "train_test_overlap": len(train_hashes.intersection(test_hashes)),
            "val_test_overlap": len(val_hashes.intersection(test_hashes)),
        },
    }

    if any(count > 0 for count in leakage_report["id_leakage"].values()):
        all_errors.append(f"Cross-split ID leakage detected: {leakage_report['id_leakage']}")
    if any(count > 0 for count in leakage_report["content_leakage"].values()):
        all_errors.append(f"Cross-split content leakage detected: {leakage_report['content_leakage']}")

    # Class Imbalance Check
    imbalance_report: Dict[str, Dict[str, Any]] = {}
    for split_name, records in splits_data.items():
        counts = {lbl: sum(1 for r in records if r.get("label") == lbl) for lbl in allowed_labels}
        non_zero_counts = [c for c in counts.values() if c > 0]
        if not non_zero_counts:
            ratio = float("inf")
        else:
            ratio = max(non_zero_counts) / min(non_zero_counts)

        imbalance_report[split_name] = {
            "class_counts": counts,
            "max_to_min_ratio": round(ratio, 4),
            "balanced": ratio <= max_imbalance_ratio,
        }

        if ratio > 2.0:
            all_errors.append(f"Severe class imbalance in {split_name} split: ratio={ratio:.2f} (counts={counts})")
        elif ratio > max_imbalance_ratio:
            all_warnings.append(f"Moderate class imbalance in {split_name} split: ratio={ratio:.2f} (counts={counts})")

    # Manifest and Provenance Verification
    manifest_path = processed_dir / "dataset_manifest.json"
    provenance_path = processed_dir / "dataset_provenance.json"

    manifest_status = "MISSING"
    provenance_status = "MISSING"

    if manifest_path.exists():
        try:
            manifest_json = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest_json.get("total_samples") == sum(len(r) for r in splits_data.values()):
                manifest_status = "VALID"
            else:
                all_warnings.append("dataset_manifest.json total_samples does not match current split counts")
                manifest_status = "COUNT_MISMATCH"
        except Exception as exc:
            all_errors.append(f"Failed to parse dataset_manifest.json: {exc}")
            manifest_status = "CORRUPT"
    else:
        all_warnings.append("dataset_manifest.json does not exist")

    if provenance_path.exists():
        try:
            prov_json = json.loads(provenance_path.read_text(encoding="utf-8"))
            if prov_json.get("is_production_data") is False:
                provenance_status = "VALID_NON_PRODUCTION"
            else:
                all_warnings.append("dataset_provenance.json incorrectly marks dataset as production data")
                provenance_status = "INVALID_STATUS"
        except Exception as exc:
            all_errors.append(f"Failed to parse dataset_provenance.json: {exc}")
            provenance_status = "CORRUPT"
    else:
        all_warnings.append("dataset_provenance.json does not exist")

    overall_passed = len(all_errors) == 0

    validation_report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "overall_status": "PASSED" if overall_passed else "FAILED",
        "error_count": len(all_errors),
        "warning_count": len(all_warnings),
        "errors": all_errors,
        "warnings": all_warnings,
        "checks": {
            "empty_dataset_check": "PASSED" if not any("empty" in e.lower() for e in all_errors) else "FAILED",
            "schema_integrity_check": "PASSED" if not any("corrupt" in e.lower() or "missing" in e.lower() for e in all_errors) else "FAILED",
            "label_validity_check": "PASSED" if not any("invalid label" in e.lower() for e in all_errors) else "FAILED",
            "duplicate_samples_check": "PASSED" if not any("duplicate" in e.lower() for e in all_errors) else "FAILED",
            "cross_split_leakage_check": "PASSED" if not any("leakage" in e.lower() for e in all_errors) else "FAILED",
            "class_balance_check": "PASSED" if not any("imbalance" in e.lower() for e in all_errors) else "FAILED",
        },
        "splits_summary": {
            split: {
                "count": len(recs),
                "classes": imbalance_report.get(split, {}).get("class_counts", {}),
                "imbalance_ratio": imbalance_report.get(split, {}).get("max_to_min_ratio", 1.0),
            }
            for split, recs in splits_data.items()
        },
        "duplicate_report": duplicate_report,
        "leakage_report": leakage_report,
        "metadata_files": {
            "manifest_status": manifest_status,
            "provenance_status": provenance_status,
        },
    }

    if save_report:
        report_path = Path(output_path) if output_path else (processed_dir / "validation_report.json")
        report_path.write_text(json.dumps(validation_report, indent=2), encoding="utf-8")
        logger.info(f"Saved validation audit report to {report_path.relative_to(PROJECT_ROOT) if report_path.is_relative_to(PROJECT_ROOT) else report_path}")

    if overall_passed:
        logger.info("ALL DATASET QUALITY & INTEGRITY CHECKS PASSED (0 errors).")
    else:
        logger.error(f"DATASET VALIDATION FAILED with {len(all_errors)} errors:")
        for err in all_errors:
            logger.error(f"  - {err}")

    return validation_report


if __name__ == "__main__":
    report = run_dataset_validation()
    if report["overall_status"] != "PASSED":
        sys.exit(1)
    sys.exit(0)
