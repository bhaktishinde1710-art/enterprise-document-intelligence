import json
import logging
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

import joblib
import mlflow
from mlflow.tracking import MlflowClient
from sqlalchemy import select, desc
from sqlalchemy.orm import Session

from app.core.config import settings, PROJECT_ROOT
from app.models.ml_lifecycle import MLModel, ModelVersion, Experiment
from app.models.audit import AuditLog
from app.schemas.models import (
    ModelLifecycleState,
    ModelMetrics,
    ModelValidationCheck,
    ModelValidationResult,
    ModelVersionResponse,
    ModelSummaryResponse,
    ModelListResponse,
    ModelVersionListResponse,
)
from app.services.classification.preprocessing import clean_document_text
from app.services.classification.inference import MLClassifierEngine

logger = logging.getLogger(__name__)

SYNTHETIC_DATASET_DISCLAIMER = (
    "Evaluated on small synthetic dataset (360 samples, v1.0.0-synthetic-base). "
    "Lacks real-world scanned noise and handwriting. Not approved as a production dataset."
)


class ModelRegistryService:
    """
    Enterprise Model Registry Service integrating MLflow Experiment Tracking,
    artifact validation, lifecycle state transitions, and audit-logged deployment gates.
    """

    def __init__(self):
        self._mlflow_client: Optional[MlflowClient] = None
        self._experiment_id: Optional[str] = None

    def get_mlflow_client(self) -> MlflowClient:
        tracking_uri = settings.effective_mlflow_tracking_uri
        if self._mlflow_client is None:
            logger.info(f"Connecting to MLflow Tracking Server at: {tracking_uri}")
            mlflow.set_tracking_uri(tracking_uri)
            self._mlflow_client = MlflowClient(tracking_uri=tracking_uri)
        return self._mlflow_client

    def get_or_create_experiment(self) -> str:
        client = self.get_mlflow_client()
        exp_name = settings.MLFLOW_EXPERIMENT_NAME
        try:
            exp = client.get_experiment_by_name(exp_name)
            if exp:
                self._experiment_id = exp.experiment_id
            else:
                self._experiment_id = client.create_experiment(
                    name=exp_name,
                    tags={
                        "project": "enterprise-document-intelligence",
                        "framework": "scikit-learn",
                        "governance": "dvc-mlflow-integrated",
                    },
                )
        except Exception as exc:
            logger.warning(f"Could not access/create MLflow experiment '{exp_name}': {exc}")
            self._experiment_id = "0"
        return self._experiment_id

    def ensure_default_models_registered(self, db: Session):
        """
        Ensures the baseline models and version v1.0.0 are seeded in the database
        and synchronized with active storage.
        """
        # 1. Classification Model
        classifier_model = db.execute(
            select(MLModel).where(MLModel.name == "document-classifier-tfidf-lr")
        ).scalar_one_or_none()

        if not classifier_model:
            logger.info("Seeding baseline MLModel 'document-classifier-tfidf-lr' in database...")
            classifier_model = MLModel(
                name="document-classifier-tfidf-lr",
                task_type="CLASSIFICATION",
                description="TF-IDF Vectorizer + Multinomial Logistic Regression document classifier",
            )
            db.add(classifier_model)
            db.commit()
            db.refresh(classifier_model)

        # 2. Baseline Version v1.0.0
        v1_version = db.execute(
            select(ModelVersion).where(
                ModelVersion.model_id == classifier_model.id,
                ModelVersion.version_tag == "v1.0.0",
            )
        ).scalar_one_or_none()

        v1_dir = PROJECT_ROOT / "models" / "registry" / "classifier" / "v1.0.0"
        metrics_file = v1_dir / "metrics.json"
        eval_file = v1_dir / "test_evaluation.json"
        meta_file = v1_dir / "metadata.json"

        metrics_data = {}
        if eval_file.exists():
            try:
                metrics_data = json.loads(eval_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        elif metrics_file.exists():
            try:
                metrics_data = json.loads(metrics_file.read_text(encoding="utf-8"))
            except Exception:
                pass

        params_data = {
            "model_architecture": "tfidf_logreg",
            "max_features": 10000,
            "ngram_range": [1, 2],
            "C": 5.0,
            "solver": "lbfgs",
            "class_weight": "balanced",
            "random_seed": 42,
            "dataset_version": "v1.0.0-synthetic-base",
        }
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                params_data.update(meta.get("hyperparameters", {}))
            except Exception:
                pass

        if not v1_version:
            logger.info("Registering baseline ModelVersion v1.0.0 in database...")
            v1_version = ModelVersion(
                model_id=classifier_model.id,
                version_tag="v1.0.0",
                artifact_uri="models/registry/classifier/v1.0.0",
                framework="scikit-learn",
                hyperparameters=json.dumps(params_data),
                metrics=json.dumps(metrics_data) if metrics_data else None,
                is_production=True,
                approval_status="ACTIVE",
                created_at=datetime.now(timezone.utc),
            )
            db.add(v1_version)
            db.commit()
            db.refresh(v1_version)

            classifier_model.active_version_id = v1_version.id
            db.add(classifier_model)
            db.commit()

        # 3. Ensure other catalog models are visible
        extractor_model = db.execute(
            select(MLModel).where(MLModel.name == "invoice-entity-extractor")
        ).scalar_one_or_none()
        if not extractor_model:
            extractor_model = MLModel(
                name="invoice-entity-extractor",
                task_type="EXTRACTION",
                description="Spatial heuristic and pattern entity extraction engine for invoices",
            )
            db.add(extractor_model)
            db.commit()

        pii_model = db.execute(
            select(MLModel).where(MLModel.name == "pii-safeguard-detector")
        ).scalar_one_or_none()
        if not pii_model:
            pii_model = MLModel(
                name="pii-safeguard-detector",
                task_type="PII_DETECTION",
                description="Regex and spatial bounding token tokenizer for enterprise PII sanitization",
            )
            db.add(pii_model)
            db.commit()

    def validate_model_artifacts(self, model_dir: Path) -> ModelValidationResult:
        """
        Validates artifact loading, compatibility, required metadata,
        and executes an inference smoke test.
        """
        checks: List[ModelValidationCheck] = []
        errors: List[str] = []
        t0 = time.perf_counter()

        model_path = model_dir / "model.joblib"
        vec_path = model_dir / "vectorizer.joblib"
        meta_path = model_dir / "metadata.json"

        # Check 1: Artifact Existence
        if model_path.exists() and vec_path.exists():
            checks.append(ModelValidationCheck(
                check_name="artifact_files_exist",
                status="PASSED",
                detail=f"model.joblib ({model_path.stat().st_size} bytes), vectorizer.joblib ({vec_path.stat().st_size} bytes)",
            ))
        else:
            checks.append(ModelValidationCheck(
                check_name="artifact_files_exist",
                status="FAILED",
                detail=f"Missing required artifact files in {model_dir}",
            ))
            errors.append(f"Missing model.joblib or vectorizer.joblib in {model_dir}")

        # Check 2: Metadata File
        metadata = {}
        if meta_path.exists():
            try:
                metadata = json.loads(meta_path.read_text(encoding="utf-8"))
                checks.append(ModelValidationCheck(
                    check_name="metadata_json_valid",
                    status="PASSED",
                    detail=f"Model: {metadata.get('model_name')}, Version: {metadata.get('model_version')}",
                ))
            except Exception as exc:
                checks.append(ModelValidationCheck(
                    check_name="metadata_json_valid",
                    status="FAILED",
                    detail=f"Unparseable metadata.json: {exc}",
                ))
                errors.append(f"Corrupt metadata.json: {exc}")
        else:
            checks.append(ModelValidationCheck(
                check_name="metadata_json_valid",
                status="FAILED",
                detail="metadata.json not found",
            ))
            errors.append("metadata.json missing")

        # Check 3: Deserialization
        classifier = None
        vectorizer = None
        if not errors:
            try:
                classifier = joblib.load(model_path)
                vectorizer = joblib.load(vec_path)
                checks.append(ModelValidationCheck(
                    check_name="joblib_deserialization",
                    status="PASSED",
                    detail="Model and vectorizer deserialized successfully with joblib",
                ))
            except Exception as exc:
                checks.append(ModelValidationCheck(
                    check_name="joblib_deserialization",
                    status="FAILED",
                    detail=f"Deserialization failed: {exc}",
                ))
                errors.append(f"Joblib deserialization error: {exc}")

        # Check 4: Architecture & Method Signatures
        if classifier is not None and vectorizer is not None:
            if hasattr(classifier, "predict") and hasattr(classifier, "predict_proba"):
                checks.append(ModelValidationCheck(
                    check_name="interface_compatibility",
                    status="PASSED",
                    detail="Classifier exposes .predict() and .predict_proba() methods",
                ))
            else:
                checks.append(ModelValidationCheck(
                    check_name="interface_compatibility",
                    status="FAILED",
                    detail="Classifier missing required .predict() or .predict_proba() method",
                ))
                errors.append("Model does not implement required prediction interface")

            # Check 5: Classes Output
            expected_classes = {"INVOICE", "CONTRACT", "FORM"}
            actual_classes = set(getattr(classifier, "classes_", []))
            if expected_classes.issubset(actual_classes):
                checks.append(ModelValidationCheck(
                    check_name="classes_compatibility",
                    status="PASSED",
                    detail=f"Classes match required enterprise document types: {sorted(list(actual_classes))}",
                ))
            else:
                checks.append(ModelValidationCheck(
                    check_name="classes_compatibility",
                    status="FAILED",
                    detail=f"Actual classes {actual_classes} do not match expected {expected_classes}",
                ))
                errors.append(f"Class mismatch: expected {expected_classes}, found {actual_classes}")

            # Check 6: Smoke Test Prediction
            try:
                sample_text = clean_document_text(
                    "INVOICE # INV-2026-001\nTotal: $1,250.00\nVendor: Acme Industrial Systems\nDue: 2026-04-01"
                )
                vec_sample = vectorizer.transform([sample_text])
                probs = classifier.predict_proba(vec_sample)[0]
                pred_label = classifier.predict(vec_sample)[0]
                prob_sum = float(sum(probs))

                if abs(prob_sum - 1.0) < 0.01:
                    checks.append(ModelValidationCheck(
                        check_name="inference_smoke_test",
                        status="PASSED",
                        detail=f"Prediction: '{pred_label}', Probability Sum: {prob_sum:.4f}",
                    ))
                else:
                    checks.append(ModelValidationCheck(
                        check_name="inference_smoke_test",
                        status="FAILED",
                        detail=f"Probabilities do not sum to 1.0 (sum={prob_sum})",
                    ))
                    errors.append(f"Invalid probability distribution sum: {prob_sum}")
            except Exception as exc:
                checks.append(ModelValidationCheck(
                    check_name="inference_smoke_test",
                    status="FAILED",
                    detail=f"Smoke test failed: {exc}",
                ))
                errors.append(f"Inference execution error: {exc}")

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        passed = len(errors) == 0

        model_name = metadata.get("model_name", "document-classifier-tfidf-lr")
        version = metadata.get("model_version", model_dir.name)

        return ModelValidationResult(
            model_name=model_name,
            version=version,
            passed=passed,
            checks=checks,
            errors=errors,
            latency_ms=latency_ms,
        )

    def list_models(self, db: Session) -> List[ModelSummaryResponse]:
        self.ensure_default_models_registered(db)
        models = db.execute(select(MLModel).order_by(MLModel.id)).scalars().all()

        summaries: List[ModelSummaryResponse] = []
        for m in models:
            versions = db.execute(
                select(ModelVersion).where(ModelVersion.model_id == m.id).order_by(desc(ModelVersion.created_at))
            ).scalars().all()

            active_ver = next((v for v in versions if v.is_production or v.approval_status == "ACTIVE"), None)
            cand_ver = next((v for v in versions if v.approval_status == "CANDIDATE"), None)

            active_metrics = None
            dataset_version = None

            if active_ver and active_ver.metrics:
                try:
                    m_dict = json.loads(active_ver.metrics)
                    active_metrics = ModelMetrics(
                        accuracy=m_dict.get("val_accuracy") or m_dict.get("test_accuracy"),
                        macro_precision=m_dict.get("val_macro_precision") or m_dict.get("test_macro_precision"),
                        macro_recall=m_dict.get("val_macro_recall") or m_dict.get("test_macro_recall"),
                        macro_f1=m_dict.get("val_macro_f1") or m_dict.get("test_macro_f1"),
                        inference_latency_ms=m_dict.get("avg_inference_latency_ms") or m_dict.get("training_time_seconds"),
                        per_class=m_dict.get("per_class"),
                    )
                except Exception:
                    active_metrics = None

            if active_ver and active_ver.hyperparameters:
                try:
                    p_dict = json.loads(active_ver.hyperparameters)
                    dataset_version = p_dict.get("dataset_version")
                except Exception:
                    pass

            summaries.append(ModelSummaryResponse(
                model_name=m.name,
                task_type=m.task_type,
                description=m.description or f"Platform model for {m.task_type}",
                active_version=active_ver.version_tag if active_ver else None,
                candidate_version=cand_ver.version_tag if cand_ver else None,
                total_versions=len(versions),
                framework=active_ver.framework if active_ver else "scikit-learn",
                active_metrics=active_metrics,
                dataset_version=dataset_version or "v1.0.0-synthetic-base",
                evaluation_disclaimer=SYNTHETIC_DATASET_DISCLAIMER,
            ))

        return summaries

    def list_model_versions(self, db: Session, model_name: str) -> List[ModelVersionResponse]:
        self.ensure_default_models_registered(db)
        model = db.execute(select(MLModel).where(MLModel.name == model_name)).scalar_one_or_none()
        if not model:
            raise ValueError(f"Model '{model_name}' not found")

        versions = db.execute(
            select(ModelVersion).where(ModelVersion.model_id == model.id).order_by(desc(ModelVersion.created_at))
        ).scalars().all()

        results: List[ModelVersionResponse] = []
        for v in versions:
            metrics_obj = None
            metrics_available = False
            if v.metrics:
                try:
                    m_dict = json.loads(v.metrics)
                    if m_dict:
                        metrics_obj = ModelMetrics(
                            accuracy=m_dict.get("val_accuracy") or m_dict.get("test_accuracy"),
                            macro_precision=m_dict.get("val_macro_precision") or m_dict.get("test_macro_precision"),
                            macro_recall=m_dict.get("val_macro_recall") or m_dict.get("test_macro_recall"),
                            macro_f1=m_dict.get("val_macro_f1") or m_dict.get("test_macro_f1"),
                            inference_latency_ms=m_dict.get("avg_inference_latency_ms") or m_dict.get("training_time_seconds"),
                            per_class=m_dict.get("per_class"),
                        )
                        metrics_available = True
                except Exception:
                    metrics_available = False

            params_dict = {}
            dataset_version = None
            if v.hyperparameters:
                try:
                    params_dict = json.loads(v.hyperparameters)
                    dataset_version = params_dict.get("dataset_version")
                except Exception:
                    pass

            lifecycle_state = ModelLifecycleState(v.approval_status)

            # Check if artifact validation passes
            val_status = "UNKNOWN"
            art_dir = PROJECT_ROOT / v.artifact_uri
            if art_dir.exists():
                val_status = "VALIDATED" if (art_dir / "model.joblib").exists() else "CORRUPT"

            results.append(ModelVersionResponse(
                model_name=model_name,
                version=v.version_tag,
                lifecycle_state=lifecycle_state,
                is_active=v.is_production or v.approval_status == "ACTIVE",
                created_at=v.created_at.isoformat(),
                run_id=None,
                parameters=params_dict,
                metrics=metrics_obj,
                metrics_available=metrics_available,
                dataset_version=dataset_version or "v1.0.0-synthetic-base",
                dataset_note=SYNTHETIC_DATASET_DISCLAIMER,
                tags={
                    "framework": v.framework,
                    "approval_status": v.approval_status,
                    "dvc_version": "3.67.1",
                },
                artifact_uri=v.artifact_uri,
                validation_status=val_status,
            ))

        return results

    def get_model_version(self, db: Session, model_name: str, version_tag: str) -> ModelVersionResponse:
        versions = self.list_model_versions(db, model_name)
        for v in versions:
            if v.version == version_tag:
                return v
        raise ValueError(f"Version '{version_tag}' not found for model '{model_name}'")

    def promote_version(
        self,
        db: Session,
        model_name: str,
        version_tag: str,
        target_state: ModelLifecycleState,
        user_id: int,
        username: str,
        reason: Optional[str] = "Model verified and authorized for promotion",
    ) -> ModelVersionResponse:
        """
        Promotes a model version to APPROVED or ACTIVE after running strict validation checks.
        Prevents promotion of incompatible, corrupt, or unvalidated models.
        """
        model = db.execute(select(MLModel).where(MLModel.name == model_name)).scalar_one_or_none()
        if not model:
            raise ValueError(f"Model '{model_name}' not found")

        version = db.execute(
            select(ModelVersion).where(
                ModelVersion.model_id == model.id,
                ModelVersion.version_tag == version_tag,
            )
        ).scalar_one_or_none()

        if not version:
            raise ValueError(f"Version '{version_tag}' not found for model '{model_name}'")

        # 1. Validation Gate (Requirement 8 & 9)
        version_dir = PROJECT_ROOT / version.artifact_uri
        val_result = self.validate_model_artifacts(version_dir)
        if not val_result.passed:
            raise ValueError(
                f"Model validation failed before promotion: {'; '.join(val_result.errors)}"
            )

        now = datetime.now(timezone.utc)
        previous_active = db.execute(
            select(ModelVersion).where(
                ModelVersion.model_id == model.id,
                ModelVersion.is_production == True,
            )
        ).scalar_one_or_none()

        if target_state == ModelLifecycleState.ACTIVE:
            # Demote currently active version
            if previous_active and previous_active.id != version.id:
                previous_active.is_production = False
                previous_active.approval_status = "APPROVED"
                db.add(previous_active)

            version.is_production = True
            version.approval_status = "ACTIVE"
            version.approved_by_id = user_id
            version.approved_at = now
            db.add(version)

            model.active_version_id = version.id
            model.updated_at = now
            db.add(model)

            # Sync active storage directory
            active_dir = PROJECT_ROOT / "models" / "registry" / "classifier" / "active"
            active_dir.mkdir(parents=True, exist_ok=True)
            for fname in ["model.joblib", "vectorizer.joblib", "metadata.json", "metrics.json"]:
                src = version_dir / fname
                if src.exists():
                    shutil.copy2(src, active_dir / fname)

            # Reload runtime inference engine
            MLClassifierEngine.get_instance().reload(active_dir)

            is_rollback = bool(reason and "[ROLLBACK]" in reason)
            operation_name = "MODEL_ROLLBACK" if is_rollback else "MODEL_PROMOTED"

            # Log audit record
            self._log_audit_event(
                db=db,
                actor_id=user_id,
                actor_username=username,
                action="MODEL_OPERATION",
                resource_type="ML_MODEL",
                resource_id=f"{model_name}:{version_tag}",
                metadata={
                    "operation": operation_name,
                    "model_name": model_name,
                    "promoted_version": version_tag,
                    "previous_active_version": previous_active.version_tag if previous_active else None,
                    "target_state": target_state.value,
                    "reason": reason,
                    "validation_latency_ms": val_result.latency_ms,
                },
            )

        elif target_state == ModelLifecycleState.APPROVED:
            version.approval_status = "APPROVED"
            version.approved_by_id = user_id
            version.approved_at = now
            db.add(version)

            self._log_audit_event(
                db=db,
                actor_id=user_id,
                actor_username=username,
                action="MODEL_OPERATION",
                resource_type="ML_MODEL",
                resource_id=f"{model_name}:{version_tag}",
                metadata={
                    "operation": "MODEL_APPROVED",
                    "model_name": model_name,
                    "version": version_tag,
                    "reason": reason,
                },
            )

        db.commit()
        db.refresh(version)

        # Update MLflow client tags if available
        try:
            client = self.get_mlflow_client()
            # MLflow tags
            client.set_registered_model_tag(model_name, "active_version", version_tag)
        except Exception as exc:
            logger.debug(f"MLflow tag update skipped: {exc}")

        return self.get_model_version(db, model_name, version_tag)

    def rollback_version(
        self,
        db: Session,
        model_name: str,
        target_version_tag: str,
        user_id: int,
        username: str,
        reason: Optional[str] = "Rollback to previous stable model version",
    ) -> ModelVersionResponse:
        """
        Rolls back the active model to a previously approved version.
        """
        return self.promote_version(
            db=db,
            model_name=model_name,
            version_tag=target_version_tag,
            target_state=ModelLifecycleState.ACTIVE,
            user_id=user_id,
            username=username,
            reason=f"[ROLLBACK] {reason}",
        )

    def archive_version(
        self,
        db: Session,
        model_name: str,
        version_tag: str,
        user_id: int,
        username: str,
    ) -> ModelVersionResponse:
        model = db.execute(select(MLModel).where(MLModel.name == model_name)).scalar_one_or_none()
        if not model:
            raise ValueError(f"Model '{model_name}' not found")

        version = db.execute(
            select(ModelVersion).where(
                ModelVersion.model_id == model.id,
                ModelVersion.version_tag == version_tag,
            )
        ).scalar_one_or_none()

        if not version:
            raise ValueError(f"Version '{version_tag}' not found for model '{model_name}'")

        if version.is_production or version.approval_status == "ACTIVE":
            raise ValueError("Cannot archive the active production model version. Promote another version first.")

        version.approval_status = "ARCHIVED"
        db.add(version)
        db.commit()

        self._log_audit_event(
            db=db,
            actor_id=user_id,
            actor_username=username,
            action="MODEL_OPERATION",
            resource_type="ML_MODEL",
            resource_id=f"{model_name}:{version_tag}",
            metadata={"operation": "MODEL_ARCHIVED", "model_name": model_name, "version": version_tag},
        )

        return self.get_model_version(db, model_name, version_tag)

    def train_and_register_candidate(
        self,
        db: Session,
        user_id: int,
        username: str,
        params_override: Optional[Dict[str, Any]] = None,
    ) -> ModelVersionResponse:
        """
        Executes a reproducible training run, tracks metrics/parameters in MLflow,
        and registers the newly trained bundle as a CANDIDATE version (does NOT deploy).
        """
        from ml.classification.train import load_jsonl
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import accuracy_score, precision_recall_fscore_support

        t0 = time.perf_counter()
        override = params_override or {}

        # 1. Hyperparameters
        c_param = float(override.get("c_parameter", 5.0))
        max_feat = int(override.get("max_features", 10000))
        dataset_ver = str(override.get("dataset_version", "v1.0.0-synthetic-base"))

        processed_dir = PROJECT_ROOT / "data" / "processed" / "classification"
        train_file = processed_dir / "train.jsonl"
        val_file = processed_dir / "val.jsonl"

        if not train_file.exists() or not val_file.exists():
            raise FileNotFoundError("Processed datasets missing. Run DVC preprocessing pipeline first.")

        train_data = load_jsonl(train_file)
        val_data = load_jsonl(val_file)

        X_train_raw = [clean_document_text(d["text"]) for d in train_data]
        y_train = [d["label"] for d in train_data]
        X_val_raw = [clean_document_text(d["text"]) for d in val_data]
        y_val = [d["label"] for d in val_data]

        classes = ["INVOICE", "CONTRACT", "FORM"]

        # 2. Fit TF-IDF Vectorizer
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=max_feat,
            sublinear_tf=True,
            min_df=1,
            strip_accents="unicode",
            lowercase=True,
        )
        X_train_vec = vectorizer.fit_transform(X_train_raw)
        X_val_vec = vectorizer.transform(X_val_raw)

        # 3. Fit Logistic Regression
        classifier = LogisticRegression(
            C=c_param,
            solver="lbfgs",
            max_iter=1000,
            class_weight="balanced",
            random_state=42,
        )
        classifier.fit(X_train_vec, y_train)

        # 4. Evaluate Validation Set
        y_val_pred = classifier.predict(X_val_vec)
        val_acc = float(accuracy_score(y_val, y_val_pred))
        p_macro, r_macro, f1_macro, _ = precision_recall_fscore_support(
            y_val, y_val_pred, average="macro", zero_division=0
        )
        p_per, r_per, f1_per, support = precision_recall_fscore_support(
            y_val, y_val_pred, labels=classes, zero_division=0
        )

        per_class_metrics = {}
        for idx, cls in enumerate(classes):
            per_class_metrics[cls] = {
                "precision": float(p_per[idx]),
                "recall": float(r_per[idx]),
                "f1": float(f1_per[idx]),
                "support": int(support[idx]),
            }

        training_time_s = round(time.perf_counter() - t0, 3)

        # 5. Determine version tag
        model_name = "document-classifier-tfidf-lr"
        existing_versions = self.list_model_versions(db, model_name)
        new_version_num = len(existing_versions) + 1
        version_tag = f"v1.{new_version_num}.0-candidate"

        candidate_dir = PROJECT_ROOT / "models" / "registry" / "classifier" / version_tag
        candidate_dir.mkdir(parents=True, exist_ok=True)

        metadata = {
            "model_name": model_name,
            "model_version": version_tag,
            "lifecycle_state": "CANDIDATE",
            "framework": "scikit-learn",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "trained_by": username,
            "hyperparameters": {
                "C": c_param,
                "max_features": max_feat,
                "ngram_range": [1, 2],
                "solver": "lbfgs",
                "class_weight": "balanced",
                "random_seed": 42,
                "dataset_version": dataset_ver,
            },
            "disclaimer": SYNTHETIC_DATASET_DISCLAIMER,
        }

        metrics = {
            "val_accuracy": val_acc,
            "val_macro_precision": float(p_macro),
            "val_macro_recall": float(r_macro),
            "val_macro_f1": float(f1_macro),
            "per_class": per_class_metrics,
            "training_time_seconds": training_time_s,
        }

        # Save artifacts locally
        joblib.dump(classifier, candidate_dir / "model.joblib")
        joblib.dump(vectorizer, candidate_dir / "vectorizer.joblib")
        (candidate_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        (candidate_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

        # 6. MLflow Tracking
        run_id = None
        try:
            self.get_or_create_experiment()
            with mlflow.start_run(
                experiment_id=self._experiment_id,
                run_name=f"{model_name}-{version_tag}",
            ) as run:
                run_id = run.info.run_id
                mlflow.log_params({
                    "C": c_param,
                    "max_features": max_feat,
                    "dataset_version": dataset_ver,
                    "model_version": version_tag,
                })
                mlflow.log_metrics({
                    "val_accuracy": val_acc,
                    "val_macro_f1": float(f1_macro),
                    "training_time_seconds": training_time_s,
                })
                mlflow.set_tags({
                    "lifecycle_state": "CANDIDATE",
                    "trained_by": username,
                    "disclaimer": SYNTHETIC_DATASET_DISCLAIMER,
                })
                mlflow.log_artifact(str(candidate_dir / "metadata.json"))
                mlflow.log_artifact(str(candidate_dir / "metrics.json"))
        except Exception as exc:
            logger.warning(f"MLflow experiment logging exception: {exc}")

        # 7. Register in Database as CANDIDATE
        model = db.execute(select(MLModel).where(MLModel.name == model_name)).scalar_one()
        model_version = ModelVersion(
            model_id=model.id,
            version_tag=version_tag,
            artifact_uri=f"models/registry/classifier/{version_tag}",
            framework="scikit-learn",
            hyperparameters=json.dumps(metadata["hyperparameters"]),
            metrics=json.dumps(metrics),
            is_production=False,
            approval_status="CANDIDATE",
            created_at=datetime.now(timezone.utc),
        )
        db.add(model_version)

        # 8. Record in experiments table
        exp_record = Experiment(
            experiment_name=settings.MLFLOW_EXPERIMENT_NAME,
            run_id=run_id or f"local-run-{int(time.time())}",
            model_id=model.id,
            dataset_version=dataset_ver,
            parameters=json.dumps(metadata["hyperparameters"]),
            metrics=json.dumps(metrics),
            status="FINISHED",
            duration_seconds=training_time_s,
        )
        db.add(exp_record)
        db.commit()
        db.refresh(model_version)

        self._log_audit_event(
            db=db,
            actor_id=user_id,
            actor_username=username,
            action="MODEL_OPERATION",
            resource_type="ML_MODEL",
            resource_id=f"{model_name}:{version_tag}",
            metadata={
                "operation": "MODEL_TRAINED",
                "model_name": model_name,
                "candidate_version": version_tag,
                "accuracy": val_acc,
                "f1": float(f1_macro),
                "is_production": False,
                "status": "CANDIDATE",
            },
        )

        return self.get_model_version(db, model_name, version_tag)

    def _log_audit_event(
        self,
        db: Session,
        actor_id: Optional[int],
        actor_username: Optional[str],
        action: str,
        resource_type: str,
        resource_id: str,
        metadata: Dict[str, Any],
    ):
        try:
            audit_log = AuditLog(
                user_id=actor_id,
                actor_username=actor_username or "system",
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                outcome="SUCCESS",
                details=json.dumps(metadata) if metadata else None,
                timestamp=datetime.now(timezone.utc),
            )
            db.add(audit_log)
            db.commit()
        except Exception as exc:
            logger.error(f"Failed to record model audit log: {exc}")


model_registry_service = ModelRegistryService()
