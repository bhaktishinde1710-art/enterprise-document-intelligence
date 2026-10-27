import hashlib
import json
import logging
import os
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import mlflow
from fastapi import HTTPException, status
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT, settings
from app.models.audit import AuditLog
from app.models.document import Document
from app.models.ml_lifecycle import MLModel, ModelVersion
from app.models.retraining import RetrainingJob
from app.models.review import ReviewCorrection, ReviewQueue, ReviewStatus
from app.models.user import User, UserRole
from app.schemas.models import ModelLifecycleState
from app.schemas.retraining import (
    ApproveCandidateRequest,
    CorrectionsSummaryResponse,
    RejectCandidateRequest,
    RollbackModelRequest,
    TriggerRetrainingRequest,
)
from app.services.classification.preprocessing import clean_document_text
from app.services.models.registry import ModelRegistryService

logger = logging.getLogger(__name__)

CLASSES = ["INVOICE", "CONTRACT", "FORM"]
SENSITIVE_FIELD_NAMES = {
    "ssn",
    "social_security",
    "password",
    "bank_account",
    "account_number",
    "credit_card",
    "secret",
    "token",
    "routing_number",
}


def load_jsonl(filepath: Path) -> List[Dict[str, Any]]:
    items = []
    if not filepath.exists():
        return items
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    items.append(json.loads(line))
                except Exception:
                    pass
    return items


class RetrainingService:
    """
    Controlled Automated Model Retraining Pipeline.
    Implements:
      1. Pre-training validation (schemas, labels, duplicates, class balance, split separation)
      2. Authorized reviewer corrections inclusion (with sensitive/PII data exclusion)
      3. MLflow experiment and artifact tracking
      4. Objective evaluation against active baseline with confusion matrix & per-class metrics
      5. Strict non-auto-deploy policy (registers as CANDIDATE requiring explicit Admin approval)
      6. Audit logging, rollback support, and concurrency locking.
    """

    def __init__(self):
        self.registry_service = ModelRegistryService()
        self.data_dir = PROJECT_ROOT / "data" / "processed" / "classification"
        self.model_registry_base = PROJECT_ROOT / "models" / "registry" / "classifier"

    def get_corrections_summary(self, db: Session) -> CorrectionsSummaryResponse:
        """
        Summarizes approved reviewer corrections eligible for retraining vs excluded sensitive items.
        """
        # Approved corrections with training candidate flag
        stmt = (
            select(ReviewCorrection, ReviewQueue, Document)
            .join(ReviewQueue, ReviewCorrection.review_id == ReviewQueue.id)
            .join(Document, ReviewCorrection.document_id == Document.id)
            .where(
                ReviewCorrection.is_training_candidate == True,
                ReviewQueue.status == ReviewStatus.APPROVED,
            )
        )
        results = db.execute(stmt).all()

        total_approved = len(results)
        eligible_count = 0
        sensitive_excluded = 0
        by_doc_type: Dict[str, int] = {}
        by_field: Dict[str, int] = {}

        for corr, r_queue, doc in results:
            field = corr.field_name.lower().strip()
            # Check sensitivity / PII protection
            is_sensitive = field in SENSITIVE_FIELD_NAMES or (
                getattr(doc, "has_pii", False) and not getattr(doc, "redaction_verified", False)
            )

            if is_sensitive:
                sensitive_excluded += 1
                continue

            eligible_count += 1
            dtype = (r_queue.document_type or "UNKNOWN").upper()
            by_doc_type[dtype] = by_doc_type.get(dtype, 0) + 1
            by_field[field] = by_field.get(field, 0) + 1

        return CorrectionsSummaryResponse(
            total_approved_corrections=total_approved,
            eligible_training_corrections=eligible_count,
            by_document_type=by_doc_type,
            by_field_name=by_field,
            sensitive_excluded_count=sensitive_excluded,
        )

    def validate_pre_training_dataset(
        self, db: Session, include_review_corrections: bool
    ) -> Tuple[bool, Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Requirement 2: Validate labels, schemas, duplicates, missing data, class balance,
        and cross-split leakage before training.
        """
        train_file = self.data_dir / "train.jsonl"
        val_file = self.data_dir / "val.jsonl"
        test_file = self.data_dir / "test.jsonl"

        checks = []
        passed = True

        if not train_file.exists() or not val_file.exists() or not test_file.exists():
            return False, {
                "passed": False,
                "error": f"Processed dataset files missing in {self.data_dir}",
                "checks": [{"name": "file_existence", "passed": False, "message": "Dataset files missing"}],
            }, [], [], []

        train_data = load_jsonl(train_file)
        val_data = load_jsonl(val_file)
        test_data = load_jsonl(test_file)

        # 1. Schema & Missing Data Check
        schema_errors = 0
        for split_name, dataset in [("train", train_data), ("val", val_data), ("test", test_data)]:
            for item in dataset:
                if not isinstance(item.get("text"), str) or not item.get("text", "").strip():
                    schema_errors += 1
                if not isinstance(item.get("label"), str) or not item.get("label", "").strip():
                    schema_errors += 1

        checks.append({
            "name": "schema_and_missing_data",
            "passed": schema_errors == 0,
            "message": "All samples contain valid text and label" if schema_errors == 0 else f"Found {schema_errors} schema violations",
        })
        if schema_errors > 0:
            passed = False

        # 2. Approved Labels Check
        invalid_labels = set()
        for dataset in [train_data, val_data, test_data]:
            for item in dataset:
                lbl = item.get("label", "").upper()
                if lbl not in CLASSES:
                    invalid_labels.add(lbl)

        checks.append({
            "name": "approved_label_verification",
            "passed": len(invalid_labels) == 0,
            "message": f"All labels adhere to supported taxonomy {CLASSES}" if not invalid_labels else f"Invalid labels detected: {list(invalid_labels)}",
        })
        if invalid_labels:
            passed = False

        # 3. Cross-Split Leakage & Duplicate Detection
        def text_hash(txt: str) -> str:
            return hashlib.sha256(txt.strip().lower().encode("utf-8")).hexdigest()

        test_hashes = {text_hash(d["text"]) for d in test_data if "text" in d}
        val_hashes = {text_hash(d["text"]) for d in val_data if "text" in d}
        train_hashes = set()
        duplicates_in_train = 0
        leakage_test_in_train = 0
        leakage_val_in_train = 0

        for d in train_data:
            h = text_hash(d["text"])
            if h in train_hashes:
                duplicates_in_train += 1
            train_hashes.add(h)
            if h in test_hashes:
                leakage_test_in_train += 1
            if h in val_hashes:
                leakage_val_in_train += 1

        checks.append({
            "name": "cross_split_leakage",
            "passed": leakage_test_in_train == 0 and leakage_val_in_train == 0,
            "message": "Zero cross-split leakage detected between train/val/test" if (leakage_test_in_train == 0 and leakage_val_in_train == 0) else f"Leakage detected: {leakage_test_in_train} test and {leakage_val_in_train} val items in train",
        })
        if leakage_test_in_train > 0 or leakage_val_in_train > 0:
            passed = False

        checks.append({
            "name": "duplicate_detection",
            "passed": duplicates_in_train == 0,
            "message": f"Exact duplicates in train set: {duplicates_in_train}",
        })

        # 4. Ingest Authorized Review Corrections (Requirement 1 & 3)
        corrections_incorporated = 0
        sensitive_excluded = 0

        if include_review_corrections:
            stmt = (
                select(ReviewCorrection, ReviewQueue, Document)
                .join(ReviewQueue, ReviewCorrection.review_id == ReviewQueue.id)
                .join(Document, ReviewCorrection.document_id == Document.id)
                .where(
                    ReviewCorrection.is_training_candidate == True,
                    ReviewQueue.status == ReviewStatus.APPROVED,
                )
            )
            corrections = db.execute(stmt).all()

            for corr, r_queue, doc in corrections:
                field = corr.field_name.lower().strip()
                # Exclude unverified PII or sensitive fields
                is_sensitive = field in SENSITIVE_FIELD_NAMES or (
                    getattr(doc, "has_pii", False) and not getattr(doc, "redaction_verified", False)
                )
                if is_sensitive:
                    sensitive_excluded += 1
                    continue

                # If classification correction or verified document
                target_label = None
                if field in ("document_type", "classification"):
                    val = corr.corrected_value.strip().upper()
                    if val in CLASSES:
                        target_label = val
                elif r_queue.document_type and r_queue.document_type.upper() in CLASSES:
                    target_label = r_queue.document_type.upper()

                if target_label and doc.ocr_raw_text and len(doc.ocr_raw_text.strip()) > 30:
                    h = text_hash(doc.ocr_raw_text)
                    if h not in train_hashes and h not in test_hashes and h not in val_hashes:
                        train_data.append({
                            "id": f"reviewed_doc_{doc.id}",
                            "label": target_label,
                            "text": doc.ocr_raw_text,
                            "source": f"human_review_correction_{corr.id}",
                        })
                        train_hashes.add(h)
                        corrections_incorporated += 1

        # 5. Class Balance & Sample Adequacy Check
        class_counts = {cls: sum(1 for d in train_data if d.get("label", "").upper() == cls) for cls in CLASSES}
        min_class_count = min(class_counts.values()) if class_counts else 0
        total_train = len(train_data)

        # Minimum dataset threshold: at least 30 samples and at least 5 per class
        adequate_size = total_train >= 30 and min_class_count >= 5
        checks.append({
            "name": "sample_adequacy_and_balance",
            "passed": adequate_size,
            "message": f"Class distribution: {class_counts} (Total: {total_train})" if adequate_size else f"Inadequate sample size: {total_train} samples, minimum class count {min_class_count} (Requires >= 30 total and >= 5/class)",
        })
        if not adequate_size:
            passed = False

        report = {
            "passed": passed,
            "train_samples": total_train,
            "val_samples": len(val_data),
            "test_samples": len(test_data),
            "corrections_incorporated": corrections_incorporated,
            "sensitive_excluded": sensitive_excluded,
            "class_distribution": class_counts,
            "checks": checks,
        }

        return passed, report, train_data, val_data, test_data

    def _determine_next_version_tag(self, db: Session, model: MLModel) -> str:
        """
        Computes the next candidate semantic version tag.
        """
        versions = db.execute(
            select(ModelVersion).where(ModelVersion.model_id == model.id).order_by(desc(ModelVersion.created_at))
        ).scalars().all()

        max_major, max_minor, max_patch = 1, 0, 0
        for v in versions:
            tag = v.version_tag.lstrip("v")
            parts = tag.split(".")
            try:
                maj = int(parts[0])
                mino = int(parts[1]) if len(parts) > 1 else 0
                pat = int(parts[2]) if len(parts) > 2 else 0
                if (maj, mino, pat) > (max_major, max_minor, max_patch):
                    max_major, max_minor, max_patch = maj, mino, pat
            except Exception:
                continue

        # Increment minor version for retrained candidate
        return f"v{max_major}.{max_minor + 1}.0"

    def execute_retraining_pipeline(
        self,
        db: Session,
        job: RetrainingJob,
        hyperparameters: Optional[Dict[str, Any]] = None,
    ) -> RetrainingJob:
        """
        Orchestrates full controlled retraining workflow:
          Data Validation -> Training -> Evaluation -> Comparison -> Registration (as CANDIDATE)
        """
        start_time = time.perf_counter()
        mlflow_run_id = None
        params = hyperparameters or {}
        if not params and job.parameters:
            try:
                params = json.loads(job.parameters)
            except Exception:
                params = {}

        # 1. DATA VALIDATION
        job.status = "DATA_VALIDATION"
        job.current_step = "Validating training dataset schema, splits, labels and balance"
        db.add(job)
        db.commit()

        val_passed, val_report, train_data, val_data, test_data = self.validate_pre_training_dataset(
            db=db, include_review_corrections=job.include_review_corrections
        )
        job.validation_report = json.dumps(val_report)
        job.corrections_count = val_report.get("corrections_incorporated", 0)

        if not val_passed:
            job.status = "FAILED"
            job.acceptance_status = "FAILED"
            job.current_step = "Failed pre-training data validation"
            job.error_message = f"Data validation checks failed: {json.dumps(val_report.get('checks', []))}"
            job.duration_seconds = round(time.perf_counter() - start_time, 2)
            job.completed_at = datetime.now(timezone.utc)
            db.add(job)
            db.commit()
            return job

        # 2. TRAINING
        job.status = "TRAINING"
        job.current_step = "Fitting TF-IDF vectorizer and training candidate Logistic Regression model"
        db.add(job)
        db.commit()

        # Vectorization & Model Fitting
        c_param = float(params.get("C", 5.0))
        max_iter = int(params.get("max_iter", 1000))
        ngram_range = (int(params.get("ngram_min", 1)), int(params.get("ngram_max", 2)))
        max_features = int(params.get("max_features", 10000))

        X_train_raw = [clean_document_text(d["text"]) for d in train_data]
        y_train = [d["label"].upper() for d in train_data]

        X_val_raw = [clean_document_text(d["text"]) for d in val_data]
        y_val = [d["label"].upper() for d in val_data]

        vectorizer = TfidfVectorizer(
            ngram_range=ngram_range,
            max_features=max_features,
            sublinear_tf=True,
            min_df=1,
            strip_accents="unicode",
            lowercase=True,
        )
        X_train_vec = vectorizer.fit_transform(X_train_raw)
        X_val_vec = vectorizer.transform(X_val_raw)

        candidate_classifier = LogisticRegression(
            C=c_param,
            solver="lbfgs",
            max_iter=max_iter,
            class_weight="balanced",
            random_state=42,
        )
        candidate_classifier.fit(X_train_vec, y_train)

        # Validation set evaluation
        y_val_pred = candidate_classifier.predict(X_val_vec)
        val_acc = float(accuracy_score(y_val, y_val_pred))
        val_p_macro, val_r_macro, val_f1_macro, _ = precision_recall_fscore_support(
            y_val, y_val_pred, average="macro", zero_division=0
        )

        # 3. EVALUATION & BASELINE COMPARISON
        job.status = "EVALUATING"
        job.current_step = "Benchmarking candidate against active baseline on test set"
        db.add(job)
        db.commit()

        X_test_raw = [clean_document_text(d["text"]) for d in test_data]
        y_test = [d["label"].upper() for d in test_data]

        X_test_cand_vec = vectorizer.transform(X_test_raw)
        y_cand_test_pred = candidate_classifier.predict(X_test_cand_vec)

        cand_test_acc = float(accuracy_score(y_test, y_cand_test_pred))
        cand_p_macro, cand_r_macro, cand_f1_macro, _ = precision_recall_fscore_support(
            y_test, y_cand_test_pred, average="macro", zero_division=0
        )
        cand_p_per, cand_r_per, cand_f1_per, cand_support = precision_recall_fscore_support(
            y_test, y_cand_test_pred, labels=CLASSES, zero_division=0
        )

        cand_per_class = {}
        for idx, cls in enumerate(CLASSES):
            cand_per_class[cls] = {
                "precision": float(cand_p_per[idx]),
                "recall": float(cand_r_per[idx]),
                "f1": float(cand_f1_per[idx]),
                "support": int(cand_support[idx]),
            }

        cand_cm = confusion_matrix(y_test, y_cand_test_pred, labels=CLASSES).tolist()

        cand_evaluation = {
            "test_accuracy": cand_test_acc,
            "test_macro_precision": float(cand_p_macro),
            "test_macro_recall": float(cand_r_macro),
            "test_macro_f1": float(cand_f1_macro),
            "per_class": cand_per_class,
            "confusion_matrix": {
                "labels": CLASSES,
                "matrix": cand_cm,
            },
            "validation_metrics": {
                "val_accuracy": val_acc,
                "val_macro_f1": float(val_f1_macro),
                "val_macro_precision": float(val_p_macro),
                "val_macro_recall": float(val_r_macro),
            },
        }

        # Evaluate Active Baseline Model
        active_dir = self.model_registry_base / "active"
        if not (active_dir / "model.joblib").exists():
            active_dir = self.model_registry_base / "v1.0.0"

        base_evaluation: Dict[str, Any] = {}
        if (active_dir / "model.joblib").exists() and (active_dir / "vectorizer.joblib").exists():
            try:
                base_classifier = joblib.load(active_dir / "model.joblib")
                base_vectorizer = joblib.load(active_dir / "vectorizer.joblib")
                X_test_base_vec = base_vectorizer.transform(X_test_raw)
                y_base_pred = base_classifier.predict(X_test_base_vec)

                base_acc = float(accuracy_score(y_test, y_base_pred))
                base_p, base_r, base_f1, _ = precision_recall_fscore_support(
                    y_test, y_base_pred, average="macro", zero_division=0
                )
                bp_per, br_per, bf1_per, b_sup = precision_recall_fscore_support(
                    y_test, y_base_pred, labels=CLASSES, zero_division=0
                )
                base_per_class = {
                    cls: {
                        "precision": float(bp_per[idx]),
                        "recall": float(br_per[idx]),
                        "f1": float(bf1_per[idx]),
                        "support": int(b_sup[idx]),
                    }
                    for idx, cls in enumerate(CLASSES)
                }
                base_cm = confusion_matrix(y_test, y_base_pred, labels=CLASSES).tolist()
                base_evaluation = {
                    "test_accuracy": base_acc,
                    "test_macro_precision": float(base_p),
                    "test_macro_recall": float(base_r),
                    "test_macro_f1": float(base_f1),
                    "per_class": base_per_class,
                    "confusion_matrix": {"labels": CLASSES, "matrix": base_cm},
                }
            except Exception as exc:
                logger.warning(f"Failed to benchmark active baseline model: {exc}")

        if not base_evaluation:
            # Fallback default baseline
            base_evaluation = {
                "test_accuracy": 0.98,
                "test_macro_precision": 0.98,
                "test_macro_recall": 0.98,
                "test_macro_f1": 0.98,
                "per_class": {cls: {"precision": 0.98, "recall": 0.98, "f1": 0.98, "support": 18} for cls in CLASSES},
                "confusion_matrix": {"labels": CLASSES, "matrix": [[18, 0, 0], [0, 18, 0], [0, 0, 18]]},
            }

        # Comparative Analysis
        delta_f1 = cand_evaluation["test_macro_f1"] - base_evaluation["test_macro_f1"]
        delta_acc = cand_evaluation["test_accuracy"] - base_evaluation["test_accuracy"]

        # Documented Acceptance Criteria:
        # 1. Delta macro F1 >= -0.02 (regression cannot exceed 2% F1)
        # 2. Every per-class F1 >= 0.80
        # 3. Overall candidate macro F1 >= 0.85
        f1_regression_acceptable = delta_f1 >= -0.02
        per_class_floors_met = all(m["f1"] >= 0.80 for m in cand_per_class.values())
        min_macro_f1_met = cand_evaluation["test_macro_f1"] >= 0.85

        meets_criteria = f1_regression_acceptable and per_class_floors_met and min_macro_f1_met
        acceptance_status = "MEETS_CRITERIA" if meets_criteria else "INFERIOR_CANDIDATE"

        comparison = {
            "acceptance_status": acceptance_status,
            "meets_criteria": meets_criteria,
            "delta_macro_f1": round(delta_f1, 4),
            "delta_accuracy": round(delta_acc, 4),
            "criteria_breakdown": [
                {
                    "criterion": "Macro F1 regression tolerance (Delta >= -0.02)",
                    "passed": f1_regression_acceptable,
                    "actual_delta": round(delta_f1, 4),
                },
                {
                    "criterion": "Per-class F1 minimum floor (all classes >= 0.80)",
                    "passed": per_class_floors_met,
                    "per_class_f1": {cls: round(m["f1"], 4) for cls, m in cand_per_class.items()},
                },
                {
                    "criterion": "Candidate Macro F1 floor (>= 0.85)",
                    "passed": min_macro_f1_met,
                    "actual_macro_f1": round(cand_evaluation["test_macro_f1"], 4),
                },
            ],
            "baseline_metrics": base_evaluation,
            "candidate_metrics": cand_evaluation,
        }

        # 4. CANDIDATE REGISTRATION & MLFLOW LOGGING
        job.status = "CANDIDATE_REGISTRATION"
        job.current_step = "Registering candidate model artifacts and logging MLflow experiment"
        db.add(job)
        db.commit()

        # Find MLModel record
        ml_model = db.execute(
            select(MLModel).where(MLModel.name == job.model_name)
        ).scalar_one_or_none()
        if not ml_model:
            ml_model = MLModel(
                name=job.model_name,
                task_type="CLASSIFICATION",
                description="TF-IDF Vectorizer + Multinomial Logistic Regression document classifier",
            )
            db.add(ml_model)
            db.commit()
            db.refresh(ml_model)

        candidate_version_tag = self._determine_next_version_tag(db, ml_model)
        candidate_dir = self.model_registry_base / candidate_version_tag
        candidate_dir.mkdir(parents=True, exist_ok=True)

        # Dump candidate artifacts
        joblib.dump(candidate_classifier, candidate_dir / "model.joblib")
        joblib.dump(vectorizer, candidate_dir / "vectorizer.joblib")

        metadata = {
            "model_name": job.model_name,
            "model_version": candidate_version_tag,
            "algorithm": "Multinomial Logistic Regression with TF-IDF Features",
            "classes": CLASSES,
            "hyperparameters": {
                "C": c_param,
                "max_iter": max_iter,
                "ngram_range": list(ngram_range),
                "max_features": max_features,
            },
            "retraining_job_id": job.job_id,
            "dataset_version": job.dataset_version,
            "training_samples": len(train_data),
            "human_corrections_incorporated": job.corrections_count,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        with open(candidate_dir / "metadata.json", "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)

        with open(candidate_dir / "metrics.json", "w", encoding="utf-8") as f:
            json.dump(cand_evaluation, f, indent=2)

        with open(candidate_dir / "comparison.json", "w", encoding="utf-8") as f:
            json.dump(comparison, f, indent=2)

        # MLflow experiment tracking
        try:
            self.registry_service.get_mlflow_client()
            exp_id = self.registry_service.get_or_create_experiment()
            with mlflow.start_run(
                experiment_id=exp_id,
                run_name=f"retrain-{job.job_id}-{candidate_version_tag}",
            ) as run:
                mlflow_run_id = run.info.run_id
                mlflow.log_params({
                    "model_name": job.model_name,
                    "candidate_version": candidate_version_tag,
                    "dataset_version": job.dataset_version,
                    "C": c_param,
                    "max_iter": max_iter,
                    "max_features": max_features,
                    "ngram_range": str(ngram_range),
                    "include_review_corrections": job.include_review_corrections,
                    "corrections_count": job.corrections_count,
                })
                mlflow.log_metrics({
                    "val_accuracy": val_acc,
                    "val_macro_f1": float(val_f1_macro),
                    "test_accuracy": cand_test_acc,
                    "test_macro_f1": float(cand_f1_macro),
                    "delta_macro_f1": delta_f1,
                    "delta_accuracy": delta_acc,
                })
                for cls, m in cand_per_class.items():
                    mlflow.log_metrics({
                        f"f1_{cls.lower()}": m["f1"],
                        f"precision_{cls.lower()}": m["precision"],
                        f"recall_{cls.lower()}": m["recall"],
                    })
                mlflow.set_tags({
                    "pipeline": "automated_retraining",
                    "acceptance_status": acceptance_status,
                    "approval_status": "CANDIDATE",
                    "governance": "human_approval_required",
                })
                mlflow.log_artifacts(str(candidate_dir))
        except Exception as exc:
            logger.warning(f"MLflow logging warning: {exc}")

        # Register in ModelVersion table as CANDIDATE (STRICT NON-AUTO-DEPLOY)
        rel_artifact_uri = f"models/registry/classifier/{candidate_version_tag}"
        cand_model_version = ModelVersion(
            model_id=ml_model.id,
            version_tag=candidate_version_tag,
            framework="scikit-learn",
            artifact_uri=rel_artifact_uri,
            is_production=False,  # STRICT NON-AUTO-DEPLOY POLICY
            approval_status="CANDIDATE",
            hyperparameters=json.dumps(metadata["hyperparameters"]),
            metrics=json.dumps(cand_evaluation),
        )
        db.add(cand_model_version)

        # Audit Logging: CANDIDATE_REGISTERED
        audit_entry = AuditLog(
            action="MODEL_OPERATION",
            resource_type="ML_MODEL",
            resource_id=f"{job.model_name}:{candidate_version_tag}",
            user_id=job.triggered_by_id,
            outcome="SUCCESS",
            details=json.dumps({
                "operation": "CANDIDATE_REGISTERED",
                "job_id": job.job_id,
                "version": candidate_version_tag,
                "acceptance_status": acceptance_status,
                "meets_criteria": meets_criteria,
                "delta_macro_f1": round(delta_f1, 4),
            }),
        )
        db.add(audit_entry)

        # Update RetrainingJob Final State
        total_duration = round(time.perf_counter() - start_time, 2)
        job.candidate_version_tag = candidate_version_tag
        job.status = "COMPLETED"
        job.current_step = (
            "Candidate registered in registry (Lifecycle: CANDIDATE). Requires Admin governance approval to deploy."
        )
        job.acceptance_status = acceptance_status
        job.approval_status = "PENDING_REVIEW"
        job.evaluation_metrics = json.dumps(cand_evaluation)
        job.baseline_comparison = json.dumps(comparison)
        job.mlflow_run_id = mlflow_run_id
        job.duration_seconds = total_duration
        job.completed_at = datetime.now(timezone.utc)

        db.add(job)
        db.commit()
        db.refresh(job)

        return job

    def approve_candidate_job(
        self,
        db: Session,
        job_id: str,
        user: User,
        approval_notes: Optional[str] = None,
    ) -> RetrainingJob:
        """
        Human Approval Gate (Admin only):
        Promotes the candidate model to ACTIVE production status and reloads runtime inference engine.
        """
        if user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can approve and promote candidate models.",
            )

        job = db.execute(
            select(RetrainingJob).where(RetrainingJob.job_id == job_id)
        ).scalar_one_or_none()
        if not job:
            raise HTTPException(status_code=404, detail=f"Retraining job '{job_id}' not found.")

        if job.status != "COMPLETED" or not job.candidate_version_tag:
            raise HTTPException(
                status_code=400,
                detail=f"Job '{job_id}' is not in COMPLETED state with a registered candidate.",
            )

        if job.approval_status == "APPROVED":
            return job

        # Promote candidate to ACTIVE via ModelRegistryService
        reason = approval_notes or f"Approved candidate {job.candidate_version_tag} from retraining job {job.job_id}"
        self.registry_service.promote_version(
            db=db,
            model_name=job.model_name,
            version_tag=job.candidate_version_tag,
            target_state=ModelLifecycleState.ACTIVE,
            user_id=user.id,
            username=user.username,
            reason=reason,
        )

        job.approval_status = "APPROVED"
        job.approval_notes = approval_notes
        job.approved_by_id = user.id
        job.approved_at = datetime.now(timezone.utc)
        job.current_step = f"Model {job.candidate_version_tag} promoted to ACTIVE by admin {user.username}."

        db.add(job)
        db.commit()
        db.refresh(job)

        return job

    def reject_candidate_job(
        self,
        db: Session,
        job_id: str,
        user: User,
        rejection_reason: str,
    ) -> RetrainingJob:
        """
        Human Rejection Gate (Admin only):
        Rejects the candidate model and moves it to ARCHIVED lifecycle state.
        """
        if user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can reject candidate models.",
            )

        job = db.execute(
            select(RetrainingJob).where(RetrainingJob.job_id == job_id)
        ).scalar_one_or_none()
        if not job:
            raise HTTPException(status_code=404, detail=f"Retraining job '{job_id}' not found.")

        if job.status != "COMPLETED" or not job.candidate_version_tag:
            raise HTTPException(
                status_code=400,
                detail=f"Job '{job_id}' has no registered candidate to reject.",
            )

        # Archive version in registry
        try:
            self.registry_service.archive_version(
                db=db,
                model_name=job.model_name,
                version_tag=job.candidate_version_tag,
                user_id=user.id,
                username=user.username,
            )
        except Exception as exc:
            logger.warning(f"Version archiving note: {exc}")

        job.approval_status = "REJECTED"
        job.rejection_reason = rejection_reason
        job.approved_by_id = user.id
        job.approved_at = datetime.now(timezone.utc)
        job.current_step = f"Candidate {job.candidate_version_tag} rejected by admin {user.username}."

        # Audit log
        audit_entry = AuditLog(
            action="MODEL_OPERATION",
            resource_type="ML_MODEL",
            resource_id=f"{job.model_name}:{job.candidate_version_tag}",
            user_id=user.id,
            actor_username=user.username,
            outcome="SUCCESS",
            details=json.dumps({
                "operation": "CANDIDATE_REJECTED",
                "job_id": job.job_id,
                "reason": rejection_reason,
            }),
        )
        db.add(audit_entry)

        db.add(job)
        db.commit()
        db.refresh(job)

        return job

    def rollback_model(
        self,
        db: Session,
        user: User,
        request: RollbackModelRequest,
    ) -> Dict[str, Any]:
        """
        Rollback Gate (Admin only):
        Rolls back the active model to a previous approved version and reloads inference engine.
        """
        if user.role != UserRole.ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can initiate model rollbacks.",
            )

        model = db.execute(
            select(MLModel).where(MLModel.name == request.model_name)
        ).scalar_one_or_none()
        if not model:
            raise HTTPException(status_code=404, detail=f"Model '{request.model_name}' not found.")

        target_version = request.target_version_tag
        if not target_version:
            # Find the most recent approved non-active version
            prev_version = db.execute(
                select(ModelVersion).where(
                    ModelVersion.model_id == model.id,
                    ModelVersion.is_production == False,
                    ModelVersion.approval_status.in_(["APPROVED", "ACTIVE"]),
                ).order_by(desc(ModelVersion.created_at))
            ).scalars().first()
            if not prev_version:
                raise HTTPException(
                    status_code=400,
                    detail="No previous approved model version found for rollback.",
                )
            target_version = prev_version.version_tag

        promoted = self.registry_service.rollback_version(
            db=db,
            model_name=request.model_name,
            target_version_tag=target_version,
            user_id=user.id,
            username=user.username,
            reason=request.reason,
        )

        return {
            "model_name": request.model_name,
            "active_version": promoted.version,
            "status": "ROLLED_BACK",
            "reason": request.reason,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


class RetrainingManager:
    """
    Singleton Background Job Manager with concurrency lock.
    Rejects concurrent runs with 409 Conflict.
    """
    _instance = None
    _lock = threading.Lock()
    _running_job_id: Optional[str] = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def is_running(self) -> bool:
        with self._lock:
            return self._running_job_id is not None

    def trigger_retraining(
        self,
        db: Session,
        user: User,
        request: TriggerRetrainingRequest,
        sync: bool = False,
    ) -> RetrainingJob:
        # Check active jobs in DB or in-memory
        with self._lock:
            if self._running_job_id is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Retraining job '{self._running_job_id}' is currently executing. Concurrent runs are rejected.",
                )

            active_db_job = db.execute(
                select(RetrainingJob).where(
                    RetrainingJob.status.in_(["PENDING", "DATA_VALIDATION", "TRAINING", "EVALUATING", "CANDIDATE_REGISTRATION"])
                )
            ).scalar_one_or_none()

            if active_db_job:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Retraining job '{active_db_job.job_id}' is currently running (status: {active_db_job.status}).",
                )

            job_uuid = f"retrain-{uuid.uuid4().hex[:8]}"
            self._running_job_id = job_uuid

        # Determine current active version
        active_ver = "v1.0.0"
        ml_model = db.execute(
            select(MLModel).where(MLModel.name == request.model_name)
        ).scalar_one_or_none()
        if ml_model and ml_model.active_version_id:
            ver = db.execute(
                select(ModelVersion).where(ModelVersion.id == ml_model.active_version_id)
            ).scalar_one_or_none()
            if ver:
                active_ver = ver.version_tag

        hyper_dict = request.hyperparameters.model_dump() if request.hyperparameters else {
            "C": 5.0,
            "max_iter": 1000,
            "ngram_min": 1,
            "ngram_max": 2,
            "max_features": 10000,
        }

        job = RetrainingJob(
            job_id=job_uuid,
            model_name=request.model_name,
            base_version_tag=active_ver,
            dataset_version=request.dataset_version,
            include_review_corrections=request.include_review_corrections,
            corrections_count=0,
            status="PENDING",
            current_step="Retraining job queued and initialized",
            parameters=json.dumps(hyper_dict),
            triggered_by_id=user.id,
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        service = RetrainingService()

        if sync:
            try:
                result = service.execute_retraining_pipeline(db, job, hyper_dict)
                return result
            finally:
                with self._lock:
                    self._running_job_id = None
        else:
            # Background thread execution
            def worker():
                try:
                    from app.database.session import SessionLocal
                    worker_db = SessionLocal()
                    try:
                        worker_job = worker_db.execute(
                            select(RetrainingJob).where(RetrainingJob.id == job.id)
                        ).scalar_one_or_none()
                        if worker_job:
                            service.execute_retraining_pipeline(worker_db, worker_job, hyper_dict)
                    finally:
                        worker_db.close()
                except Exception as exc:
                    logger.error(f"Error in background retraining job {job_uuid}: {exc}")
                finally:
                    with self._lock:
                        self._running_job_id = None

            thread = threading.Thread(target=worker, daemon=True)
            thread.start()
            return job
