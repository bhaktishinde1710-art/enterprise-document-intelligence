import json
import logging
import math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import numpy as np
import scipy.stats as stats
from sqlalchemy import select, func, desc, and_
from sqlalchemy.orm import Session

from app.core.config import settings, PROJECT_ROOT
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.extraction import ExtractedField
from app.models.validation import ValidationRun, ValidationResult
from app.models.review import ReviewQueue, ReviewCorrection, ReviewStatus
from app.models.monitoring import DriftMetric
from app.models.notification import Notification, NotificationType
from app.models.user import User, UserRole
from app.schemas.monitoring import (
    DriftStatus,
    DriftCategory,
    MetricDistributionPoint,
    DriftMetricResult,
    OperationalMetricsSummary,
    PerformanceDegradationSummary,
    DriftReportResponse,
    DriftHistoryResponse,
    DriftMetricItemResponse,
)

logger = logging.getLogger(__name__)


# Default reference baseline values if reference_distributions.json is absent
DEFAULT_BASELINE_DISTRIBUTIONS: Dict[str, Any] = {
    "dataset_version": "v1.0.0-synthetic-base",
    "model_version": "v1.0.0",
    "model_name": "document-classifier-tfidf-lr",
    "baseline_sample_size": 360,
    "document_type_distribution": {
        "INVOICE": 0.33333,
        "CONTRACT": 0.33333,
        "FORM": 0.33333,
        "UNKNOWN": 0.0,
    },
    "classification_confidence": {
        "mean": 0.945,
        "sample_points": [0.85, 0.88, 0.90, 0.92, 0.93, 0.94, 0.95, 0.96, 0.96, 0.97, 0.97, 0.98, 0.98, 0.99, 0.99, 0.99],
        "bins": [
            {"range": [0.0, 0.5], "proportion": 0.0},
            {"range": [0.5, 0.7], "proportion": 0.02},
            {"range": [0.7, 0.8], "proportion": 0.05},
            {"range": [0.8, 0.9], "proportion": 0.18},
            {"range": [0.9, 1.0], "proportion": 0.75},
        ],
    },
    "ocr_quality": {
        "mean": 0.955,
        "sample_points": [0.88, 0.91, 0.93, 0.94, 0.95, 0.95, 0.96, 0.96, 0.97, 0.97, 0.98, 0.98, 0.99, 0.99, 1.0, 1.0],
    },
    "field_confidence": {
        "mean": 0.92,
        "sample_points": [0.82, 0.85, 0.88, 0.90, 0.91, 0.92, 0.93, 0.94, 0.95, 0.96, 0.97, 0.98],
    },
    "processing_latency_ms": {
        "mean": 12.5,
        "p95": 28.0,
    },
    "operational_baselines": {
        "validation_failure_rate": 0.08,
        "review_queue_rate": 0.12,
        "extraction_failure_rate": 0.02,
        "ocr_failure_rate": 0.01,
    },
    "baseline_performance": {
        "accuracy": 1.0,
        "macro_f1": 1.0,
    },
}


class MonitoringService:
    """
    Enterprise Model & Data Drift Monitoring Service.
    Tracks production distributions, calculates Population Stability Index (PSI),
    runs two-sample Kolmogorov-Smirnov (KS) tests and Chi-Square tests, and enforces
    minimum sample size policies with zero metric fabrication.
    """

    def __init__(self):
        self._reference_data: Optional[Dict[str, Any]] = None

    def get_reference_distributions(self) -> Dict[str, Any]:
        """Loads and returns stored baseline reference distributions with version metadata."""
        if self._reference_data is not None:
            return self._reference_data

        ref_file = PROJECT_ROOT / "data" / "evaluation" / "reference_distributions.json"
        if ref_file.exists():
            try:
                self._reference_data = json.loads(ref_file.read_text(encoding="utf-8"))
                logger.info(
                    f"Loaded baseline reference distributions for {self._reference_data.get('dataset_version')} "
                    f"and model {self._reference_data.get('model_version')}."
                )
                return self._reference_data
            except Exception as exc:
                logger.warning(f"Failed to read reference distributions from {ref_file}: {exc}")

        self._reference_data = DEFAULT_BASELINE_DISTRIBUTIONS
        return self._reference_data

    @staticmethod
    def calculate_psi(
        reference_props: Dict[str, float],
        target_counts: Dict[str, int],
        epsilon: float = 1e-4,
    ) -> float:
        """
        Calculates Population Stability Index (PSI) between reference and target distributions:
        PSI = sum((target_prop - ref_prop) * ln((target_prop + eps) / (ref_prop + eps)))
        """
        total_target = sum(target_counts.values())
        if total_target == 0:
            return 0.0

        all_keys = set(reference_props.keys()).union(set(target_counts.keys()))
        psi_total = 0.0

        for key in sorted(all_keys):
            ref_p = float(reference_props.get(key, 0.0))
            tgt_count = float(target_counts.get(key, 0))
            tgt_p = tgt_count / total_target

            # Smoothed proportions to prevent log(0) or division by zero
            ref_smooth = ref_p + epsilon
            tgt_smooth = tgt_p + epsilon

            term = (tgt_p - ref_p) * math.log(tgt_smooth / ref_smooth)
            psi_total += term

        return round(float(max(0.0, psi_total)), 4)

    @staticmethod
    def calculate_ks_test(
        reference_samples: List[float],
        target_samples: List[float],
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Calculates Two-Sample Kolmogorov-Smirnov Test (D statistic, p-value).
        """
        if not reference_samples or not target_samples:
            return None, None
        if len(reference_samples) < 5 or len(target_samples) < 5:
            return None, None

        try:
            res = stats.ks_2samp(reference_samples, target_samples)
            return round(float(res.statistic), 4), round(float(res.pvalue), 6)
        except Exception as exc:
            logger.warning(f"KS-test calculation error: {exc}")
            return None, None

    @staticmethod
    def calculate_chi_square(
        reference_props: Dict[str, float],
        target_counts: Dict[str, int],
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Calculates Chi-Square Goodness-of-Fit test for categorical frequencies.
        """
        total_target = sum(target_counts.values())
        if total_target < 20:
            return None, None

        keys = sorted(reference_props.keys())
        observed = []
        expected = []

        for k in keys:
            ref_p = reference_props.get(k, 0.0)
            obs = target_counts.get(k, 0)
            exp = total_target * ref_p
            if exp > 0:
                observed.append(obs)
                expected.append(exp)

        if len(observed) < 2 or sum(observed) == 0 or sum(expected) == 0:
            return None, None

        # Normalize expected to match observed sum exactly
        exp_normalized = [e * (sum(observed) / sum(expected)) for e in expected]

        try:
            chi2_stat, p_val = stats.chisquare(f_obs=observed, f_exp=exp_normalized)
            return round(float(chi2_stat), 4), round(float(p_val), 6)
        except Exception as exc:
            logger.warning(f"Chi-Square calculation error: {exc}")
            return None, None

    def generate_drift_report(
        self,
        db: Session,
        window_days: int = 7,
        model_version: Optional[str] = None,
        save_to_db: bool = True,
    ) -> DriftReportResponse:
        """
        Generates full drift monitoring report for the specified production window.
        Distinguishes input-data drift, prediction drift, operational failures, and model performance.
        Never fabricates metrics; respects sample size threshold (min 30).
        """
        now = datetime.now(timezone.utc)
        start_date = now - timedelta(days=window_days)
        ref = self.get_reference_distributions()
        min_sample_size = settings.DRIFT_MIN_SAMPLE_SIZE
        psi_threshold = settings.DRIFT_PSI_THRESHOLD
        psi_warn_threshold = settings.DRIFT_PSI_WARNING_THRESHOLD
        ks_alpha = settings.DRIFT_KS_ALPHA
        ks_stat_threshold = settings.DRIFT_KS_STATISTIC_THRESHOLD

        # Query actual database records
        # 1. Classifications
        classif_query = select(Classification).where(Classification.created_at >= start_date)
        if model_version:
            classif_query = classif_query.where(Classification.model_version == model_version)
        classifications: List[Classification] = list(db.execute(classif_query).scalars().all())

        # 2. Documents
        doc_query = select(Document).where(Document.created_at >= start_date)
        documents: List[Document] = list(db.execute(doc_query).scalars().all())

        # 3. Extracted fields
        field_query = select(ExtractedField).where(ExtractedField.created_at >= start_date)
        fields: List[ExtractedField] = list(db.execute(field_query).scalars().all())

        # 4. Validation runs
        val_query = select(ValidationRun).where(ValidationRun.created_at >= start_date)
        val_runs: List[ValidationRun] = list(db.execute(val_query).scalars().all())

        # 5. Review queue items
        review_query = select(ReviewQueue).where(ReviewQueue.created_at >= start_date)
        review_items: List[ReviewQueue] = list(db.execute(review_query).scalars().all())

        total_samples = len(classifications) if classifications else len(documents)

        # -------------------------------------------------------------
        # Operational Metrics Calculation
        # -------------------------------------------------------------
        doc_count = len(documents)
        ocr_success_count = sum(1 for d in documents if d.status != DocumentStatus.FAILED)
        ocr_success_rate = round(ocr_success_count / doc_count, 4) if doc_count > 0 else 1.0

        ext_failed_count = sum(1 for d in documents if d.status == DocumentStatus.EXTRACTION_FAILED)
        ext_success_rate = round((doc_count - ext_failed_count) / doc_count, 4) if doc_count > 0 else 1.0

        val_count = len(val_runs)
        val_pass_count = sum(1 for v in val_runs if v.overall_status == "PASS")
        val_pass_rate = round(val_pass_count / val_count, 4) if val_count > 0 else 1.0

        review_rate = round(len(review_items) / doc_count, 4) if doc_count > 0 else 0.0

        ocr_confs = [d.ocr_confidence for d in documents if d.ocr_confidence is not None]
        avg_ocr_conf = round(float(np.mean(ocr_confs)), 4) if ocr_confs else None

        cls_confs = [c.confidence for c in classifications if c.confidence is not None]
        avg_cls_conf = round(float(np.mean(cls_confs)), 4) if cls_confs else None

        latencies = [c.inference_time_ms for c in classifications if c.inference_time_ms is not None]
        avg_lat = round(float(np.mean(latencies)), 2) if latencies else None
        p95_lat = round(float(np.percentile(latencies, 95)), 2) if latencies else None

        ocr_latencies = [d.ocr_processing_time_ms for d in documents if d.ocr_processing_time_ms is not None]
        avg_ocr_lat = round(float(np.mean(ocr_latencies)), 2) if ocr_latencies else None

        op_summary = OperationalMetricsSummary(
            total_documents_processed=doc_count,
            ocr_success_rate=ocr_success_rate,
            extraction_success_rate=ext_success_rate,
            validation_pass_rate=val_pass_rate,
            review_queue_rate=review_rate,
            avg_ocr_confidence=avg_ocr_conf,
            avg_classification_confidence=avg_cls_conf,
            avg_inference_latency_ms=avg_lat,
            p95_inference_latency_ms=p95_lat,
            avg_ocr_latency_ms=avg_ocr_lat,
        )

        # -------------------------------------------------------------
        # Ground Truth & Performance Degradation (Pillar 4)
        # -------------------------------------------------------------
        # Check human-reviewed documents with verified corrections
        verified_corrections = [
            c for c in classifications if c.is_overridden or (c.classification_status == "REVIEWED")
        ]
        num_ground_truth = len(verified_corrections)
        ground_truth_available = num_ground_truth >= 10

        if ground_truth_available:
            correct_count = sum(
                1 for c in verified_corrections if not c.is_overridden or c.override_type == c.predicted_type.value
            )
            measured_accuracy = round(correct_count / num_ground_truth, 4)
            acc_drop = round(max(0.0, 1.0 - measured_accuracy), 4)
            explanation = (
                f"Evaluated on {num_ground_truth} human-verified review corrections. "
                f"Empirical accuracy: {measured_accuracy * 100:.1f}% (Baseline: 100%)."
            )
        else:
            measured_accuracy = None
            acc_drop = None
            explanation = (
                f"Performance claims require human-verified ground-truth labels ({num_ground_truth} available, "
                f"minimum 10 required). Operational and prediction drift are monitored below, but accuracy "
                f"degradation cannot be claimed without verified labels."
            )

        perf_summary = PerformanceDegradationSummary(
            labeled_ground_truth_samples=num_ground_truth,
            ground_truth_available=ground_truth_available,
            measured_accuracy=measured_accuracy,
            baseline_accuracy=1.0,
            accuracy_drop=acc_drop,
            explanation=explanation,
        )

        # -------------------------------------------------------------
        # Statistical Drift Metrics Calculation
        # -------------------------------------------------------------
        metrics_results: List[DriftMetricResult] = []
        target_win_str = f"Last {window_days} Days ({start_date.strftime('%Y-%m-%d')} to {now.strftime('%Y-%m-%d')})"
        active_version_tag = model_version or ref.get("model_version", "v1.0.0")

        # Metric 1: Document Type Prediction Distribution (Prediction Drift - PSI & Chi-Square)
        ref_doc_types = ref.get("document_type_distribution", {"INVOICE": 0.3333, "CONTRACT": 0.3333, "FORM": 0.3333})
        target_doc_counts: Dict[str, int] = {"INVOICE": 0, "CONTRACT": 0, "FORM": 0, "UNKNOWN": 0}
        for c in classifications:
            type_val = c.predicted_type.value.upper() if hasattr(c.predicted_type, "value") else str(c.predicted_type).upper()
            target_doc_counts[type_val] = target_doc_counts.get(type_val, 0) + 1

        n_cls = len(classifications)
        if n_cls < min_sample_size:
            metrics_results.append(
                DriftMetricResult(
                    metric_name="document_type_distribution",
                    metric_type="PSI",
                    category=DriftCategory.PREDICTION_DRIFT,
                    status=DriftStatus.INSUFFICIENT_DATA if n_cls > 0 else DriftStatus.NO_DATA,
                    calculated_value=None,
                    threshold=psi_threshold,
                    p_value=None,
                    sample_count=n_cls,
                    min_sample_size=min_sample_size,
                    is_drift_detected=False,
                    baseline_version=active_version_tag,
                    target_window=target_win_str,
                    message=f"Sample size ({n_cls}) is below statistical validity threshold ({min_sample_size}). Calculations withheld.",
                    distribution_comparison=None,
                    details={"target_counts": target_doc_counts, "reference_proportions": ref_doc_types},
                )
            )
        else:
            psi_val = self.calculate_psi(ref_doc_types, target_doc_counts)
            chi2_stat, chi2_p = self.calculate_chi_square(ref_doc_types, target_doc_counts)

            if psi_val >= psi_threshold:
                doc_status = DriftStatus.DRIFT_DETECTED
                doc_msg = f"Significant prediction drift detected in document types (PSI = {psi_val:.4f} >= {psi_threshold})."
            elif psi_val >= psi_warn_threshold:
                doc_status = DriftStatus.WARNING
                doc_msg = f"Moderate shift detected in document types (PSI = {psi_val:.4f} >= {psi_warn_threshold})."
            else:
                doc_status = DriftStatus.NORMAL
                doc_msg = f"Document type distribution is stable (PSI = {psi_val:.4f} < {psi_warn_threshold})."

            dist_points = []
            for k in sorted(ref_doc_types.keys()):
                dist_points.append(
                    MetricDistributionPoint(
                        label=k,
                        reference_prop=round(ref_doc_types[k], 4),
                        target_prop=round(target_doc_counts.get(k, 0) / max(1, n_cls), 4),
                        target_count=target_doc_counts.get(k, 0),
                    )
                )

            metrics_results.append(
                DriftMetricResult(
                    metric_name="document_type_distribution",
                    metric_type="PSI",
                    category=DriftCategory.PREDICTION_DRIFT,
                    status=doc_status,
                    calculated_value=psi_val,
                    threshold=psi_threshold,
                    p_value=chi2_p,
                    sample_count=n_cls,
                    min_sample_size=min_sample_size,
                    is_drift_detected=(doc_status == DriftStatus.DRIFT_DETECTED),
                    baseline_version=active_version_tag,
                    target_window=target_win_str,
                    message=doc_msg,
                    distribution_comparison=dist_points,
                    details={"chi2_statistic": chi2_stat, "chi2_p_value": chi2_p, "counts": target_doc_counts},
                )
            )

        # Metric 2: Classification Confidence Distribution (Prediction Drift - KS-Test)
        ref_cls_pts = ref.get("classification_confidence", {}).get("sample_points", [0.90, 0.95, 0.98])
        if len(cls_confs) < min_sample_size:
            metrics_results.append(
                DriftMetricResult(
                    metric_name="classification_confidence",
                    metric_type="KS_TEST",
                    category=DriftCategory.PREDICTION_DRIFT,
                    status=DriftStatus.INSUFFICIENT_DATA if len(cls_confs) > 0 else DriftStatus.NO_DATA,
                    calculated_value=None,
                    threshold=ks_stat_threshold,
                    p_value=None,
                    sample_count=len(cls_confs),
                    min_sample_size=min_sample_size,
                    is_drift_detected=False,
                    baseline_version=active_version_tag,
                    target_window=target_win_str,
                    message=f"Sample size ({len(cls_confs)}) below minimum {min_sample_size}. KS-test withheld.",
                )
            )
        else:
            ks_d, ks_p = self.calculate_ks_test(ref_cls_pts, cls_confs)
            if ks_p is not None and ks_p < ks_alpha and ks_d is not None and ks_d >= ks_stat_threshold:
                cls_drift_status = DriftStatus.DRIFT_DETECTED
                cls_msg = f"Confidence distribution drift detected (KS D = {ks_d:.4f}, p = {ks_p:.4f})."
            elif ks_p is not None and ks_p < ks_alpha:
                cls_drift_status = DriftStatus.WARNING
                cls_msg = f"Minor statistical variance in confidence (KS D = {ks_d:.4f}, p = {ks_p:.4f})."
            else:
                cls_drift_status = DriftStatus.NORMAL
                cls_msg = f"Confidence distribution consistent with baseline (p = {ks_p or 1.0:.4f})."

            metrics_results.append(
                DriftMetricResult(
                    metric_name="classification_confidence",
                    metric_type="KS_TEST",
                    category=DriftCategory.PREDICTION_DRIFT,
                    status=cls_drift_status,
                    calculated_value=ks_d,
                    threshold=ks_stat_threshold,
                    p_value=ks_p,
                    sample_count=len(cls_confs),
                    min_sample_size=min_sample_size,
                    is_drift_detected=(cls_drift_status == DriftStatus.DRIFT_DETECTED),
                    baseline_version=active_version_tag,
                    target_window=target_win_str,
                    message=cls_msg,
                    details={"mean_confidence": avg_cls_conf, "baseline_mean": ref.get("classification_confidence", {}).get("mean")},
                )
            )

        # Metric 3: OCR Quality / Confidence (Input Data Drift - KS-Test)
        ref_ocr_pts = ref.get("ocr_quality", {}).get("sample_points", [0.92, 0.95, 0.98])
        if len(ocr_confs) < min_sample_size:
            metrics_results.append(
                DriftMetricResult(
                    metric_name="ocr_quality_distribution",
                    metric_type="KS_TEST",
                    category=DriftCategory.INPUT_DATA_DRIFT,
                    status=DriftStatus.INSUFFICIENT_DATA if len(ocr_confs) > 0 else DriftStatus.NO_DATA,
                    calculated_value=None,
                    threshold=ks_stat_threshold,
                    p_value=None,
                    sample_count=len(ocr_confs),
                    min_sample_size=min_sample_size,
                    is_drift_detected=False,
                    baseline_version=active_version_tag,
                    target_window=target_win_str,
                    message=f"Sample size ({len(ocr_confs)}) below minimum {min_sample_size}. OCR drift test withheld.",
                )
            )
        else:
            ocr_d, ocr_p = self.calculate_ks_test(ref_ocr_pts, ocr_confs)
            if ocr_p is not None and ocr_p < ks_alpha and ocr_d is not None and ocr_d >= ks_stat_threshold:
                ocr_status = DriftStatus.DRIFT_DETECTED
                ocr_msg = f"OCR quality drift detected (KS D = {ocr_d:.4f}, p = {ocr_p:.4f}). Scanned image noise may have increased."
            elif ocr_p is not None and ocr_p < ks_alpha:
                ocr_status = DriftStatus.WARNING
                ocr_msg = f"Slight variance in OCR quality (KS D = {ocr_d:.4f}, p = {ocr_p:.4f})."
            else:
                ocr_status = DriftStatus.NORMAL
                ocr_msg = f"OCR quality distribution stable (p = {ocr_p or 1.0:.4f})."

            metrics_results.append(
                DriftMetricResult(
                    metric_name="ocr_quality_distribution",
                    metric_type="KS_TEST",
                    category=DriftCategory.INPUT_DATA_DRIFT,
                    status=ocr_status,
                    calculated_value=ocr_d,
                    threshold=ks_stat_threshold,
                    p_value=ocr_p,
                    sample_count=len(ocr_confs),
                    min_sample_size=min_sample_size,
                    is_drift_detected=(ocr_status == DriftStatus.DRIFT_DETECTED),
                    baseline_version=active_version_tag,
                    target_window=target_win_str,
                    message=ocr_msg,
                    details={"mean_ocr_confidence": avg_ocr_conf, "baseline_mean": ref.get("ocr_quality", {}).get("mean")},
                )
            )

        # Metric 4: Field Extraction Confidence (Prediction Drift - KS-Test)
        field_confs = [f.confidence for f in fields if f.confidence is not None]
        ref_field_pts = ref.get("field_confidence", {}).get("sample_points", [0.90, 0.95])
        if len(field_confs) < min_sample_size:
            metrics_results.append(
                DriftMetricResult(
                    metric_name="field_confidence_distribution",
                    metric_type="KS_TEST",
                    category=DriftCategory.PREDICTION_DRIFT,
                    status=DriftStatus.INSUFFICIENT_DATA if len(field_confs) > 0 else DriftStatus.NO_DATA,
                    calculated_value=None,
                    threshold=ks_stat_threshold,
                    p_value=None,
                    sample_count=len(field_confs),
                    min_sample_size=min_sample_size,
                    is_drift_detected=False,
                    baseline_version=active_version_tag,
                    target_window=target_win_str,
                    message=f"Sample size ({len(field_confs)}) below {min_sample_size}. Field confidence KS test withheld.",
                )
            )
        else:
            fld_d, fld_p = self.calculate_ks_test(ref_field_pts, field_confs)
            fld_status = DriftStatus.NORMAL
            if fld_p is not None and fld_p < ks_alpha and fld_d is not None and fld_d >= ks_stat_threshold:
                fld_status = DriftStatus.DRIFT_DETECTED
                fld_msg = f"Field confidence distribution drift detected (KS D = {fld_d:.4f}, p = {fld_p:.4f})."
            elif fld_p is not None and fld_p < ks_alpha:
                fld_status = DriftStatus.WARNING
                fld_msg = f"Minor variance in extracted field confidence (KS D = {fld_d:.4f})."
            else:
                fld_msg = f"Extracted field confidence distribution stable."

            metrics_results.append(
                DriftMetricResult(
                    metric_name="field_confidence_distribution",
                    metric_type="KS_TEST",
                    category=DriftCategory.PREDICTION_DRIFT,
                    status=fld_status,
                    calculated_value=fld_d,
                    threshold=ks_stat_threshold,
                    p_value=fld_p,
                    sample_count=len(field_confs),
                    min_sample_size=min_sample_size,
                    is_drift_detected=(fld_status == DriftStatus.DRIFT_DETECTED),
                    baseline_version=active_version_tag,
                    target_window=target_win_str,
                    message=fld_msg,
                )
            )

        # Metric 5: Validation Failure Rate (Operational Failure - Threshold)
        val_fail_threshold = 0.25
        if val_count == 0:
            val_stat = DriftStatus.NO_DATA
            val_msg = "No validation runs recorded in the selected window."
            val_fail_rate_val = None
        elif val_count < 10:
            val_stat = DriftStatus.INSUFFICIENT_DATA
            val_msg = f"Validation runs ({val_count}) insufficient for failure rate threshold check."
            val_fail_rate_val = None
        else:
            val_fail_rate = round(1.0 - val_pass_rate, 4)
            val_fail_rate_val = val_fail_rate
            if val_fail_rate >= val_fail_threshold:
                val_stat = DriftStatus.DRIFT_DETECTED
                val_msg = f"Critical operational failure: Validation failure rate ({val_fail_rate * 100:.1f}%) exceeds threshold ({val_fail_threshold * 100:.0f}%)."
            elif val_fail_rate >= 0.15:
                val_stat = DriftStatus.WARNING
                val_msg = f"Elevated validation failures ({val_fail_rate * 100:.1f}%)."
            else:
                val_stat = DriftStatus.NORMAL
                val_msg = f"Validation pass rate healthy ({val_pass_rate * 100:.1f}% pass)."

        metrics_results.append(
            DriftMetricResult(
                metric_name="validation_failure_rate",
                metric_type="THRESHOLD",
                category=DriftCategory.OPERATIONAL_FAILURE,
                status=val_stat,
                calculated_value=val_fail_rate_val,
                threshold=val_fail_threshold,
                sample_count=val_count,
                min_sample_size=10,
                is_drift_detected=(val_stat == DriftStatus.DRIFT_DETECTED),
                baseline_version=active_version_tag,
                target_window=target_win_str,
                message=val_msg,
            )
        )

        # Metric 6: Review Queue Routing Rate (Operational Failure - Threshold)
        review_threshold = 0.30
        if doc_count == 0:
            rev_stat = DriftStatus.NO_DATA
            rev_msg = "No documents processed in the selected window."
            review_rate_val = None
        elif doc_count < 10:
            rev_stat = DriftStatus.INSUFFICIENT_DATA
            rev_msg = f"Documents processed ({doc_count}) insufficient for review rate check."
            review_rate_val = None
        else:
            review_rate_val = review_rate
            if review_rate >= review_threshold:
                rev_stat = DriftStatus.DRIFT_DETECTED
                rev_msg = f"Operational escalation: Review queue rate ({review_rate * 100:.1f}%) exceeds threshold ({review_threshold * 100:.0f}%)."
            elif review_rate >= 0.20:
                rev_stat = DriftStatus.WARNING
                rev_msg = f"Elevated human review routing ({review_rate * 100:.1f}%)."
            else:
                rev_stat = DriftStatus.NORMAL
                rev_msg = f"Review queue routing normal ({review_rate * 100:.1f}%)."

        metrics_results.append(
            DriftMetricResult(
                metric_name="review_queue_routing_rate",
                metric_type="THRESHOLD",
                category=DriftCategory.OPERATIONAL_FAILURE,
                status=rev_stat,
                calculated_value=review_rate_val,
                threshold=review_threshold,
                sample_count=doc_count,
                min_sample_size=10,
                is_drift_detected=(rev_stat == DriftStatus.DRIFT_DETECTED),
                baseline_version=active_version_tag,
                target_window=target_win_str,
                message=rev_msg,
            )
        )

        # Overall Status Determination
        has_drift = any(m.status == DriftStatus.DRIFT_DETECTED for m in metrics_results)
        has_warning = any(m.status == DriftStatus.WARNING for m in metrics_results)
        all_insufficient = all(m.status in [DriftStatus.INSUFFICIENT_DATA, DriftStatus.NO_DATA] for m in metrics_results)

        if total_samples == 0:
            overall_status = DriftStatus.NO_DATA
        elif total_samples < min_sample_size or all_insufficient:
            overall_status = DriftStatus.INSUFFICIENT_DATA
        elif has_drift:
            overall_status = DriftStatus.DRIFT_DETECTED
        elif has_warning:
            overall_status = DriftStatus.WARNING
        else:
            overall_status = DriftStatus.NORMAL

        active_alerts_count = sum(1 for m in metrics_results if m.is_drift_detected)

        # -------------------------------------------------------------
        # Database Persistence & Alerting (Requirement 8)
        # -------------------------------------------------------------
        if save_to_db and metrics_results:
            self._persist_metrics_and_trigger_alerts(db, metrics_results, active_version_tag)

        return DriftReportResponse(
            window_days=window_days,
            start_date=start_date,
            end_date=now,
            model_version=active_version_tag,
            dataset_version=ref.get("dataset_version", "v1.0.0-synthetic-base"),
            total_samples=total_samples,
            overall_drift_status=overall_status,
            active_alerts_count=active_alerts_count,
            operational_metrics=op_summary,
            metrics=metrics_results,
            performance=perf_summary,
            reference_version_info={
                "dataset_version": ref.get("dataset_version", "v1.0.0-synthetic-base"),
                "model_version": ref.get("model_version", "v1.0.0"),
                "baseline_sample_size": ref.get("baseline_sample_size", 360),
                "disclaimer": "Evaluated on small synthetic dataset (360 samples, v1.0.0-synthetic-base).",
            },
        )

    def _persist_metrics_and_trigger_alerts(
        self,
        db: Session,
        metrics: List[DriftMetricResult],
        model_version: str,
    ):
        """
        Saves drift metric measurements to the drift_metrics table.
        If DRIFT_DETECTED, generates system review notifications without replacing production model.
        """
        try:
            for m in metrics:
                drift_rec = DriftMetric(
                    metric_name=m.metric_name,
                    metric_type=m.metric_type,
                    category=m.category.value,
                    calculated_value=m.calculated_value,
                    threshold=m.threshold,
                    p_value=m.p_value,
                    status=m.status.value,
                    baseline_window=m.baseline_version,
                    target_window=m.target_window,
                    sample_count=m.sample_count,
                    details=json.dumps(m.details) if m.details else None,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(drift_rec)

                # Record Prometheus drift gauge & alert metrics
                try:
                    from app.core.metrics import set_drift_metric, record_drift_alert
                    if m.calculated_value is not None:
                        set_drift_metric(m.metric_name, m.category.value, float(m.calculated_value))
                    if m.status == DriftStatus.DRIFT_DETECTED:
                        record_drift_alert(m.metric_name, m.category.value, "critical")
                    elif m.status == DriftStatus.WARNING:
                        record_drift_alert(m.metric_name, m.category.value, "warning")
                except Exception:
                    pass

                # Trigger alert notification if DRIFT_DETECTED
                if m.status == DriftStatus.DRIFT_DETECTED:
                    alert_title = f"Model Drift Alert: {m.metric_name}"
                    alert_msg = (
                        f"Statistical drift detected in {m.metric_name} ({m.metric_type} = {m.calculated_value or 0:.4f}, "
                        f"threshold = {m.threshold}). Category: {m.category.value}. "
                        f"Action: Human review recommended. Active production model {model_version} remains serving "
                        f"(no automated model replacement)."
                    )
                    # Check if matching unread alert already exists to prevent duplicate flood
                    recent_note = db.execute(
                        select(Notification).where(
                            Notification.title == alert_title,
                            Notification.is_read.is_(False),
                        )
                    ).scalar_one_or_none()

                    if not recent_note:
                        notification = Notification(
                            title=alert_title,
                            message=alert_msg,
                            notification_type=NotificationType.MODEL_DRIFT,
                            channel="IN_APP",
                            link_url="/drift",
                            is_read=False,
                            created_at=datetime.now(timezone.utc),
                        )
                        db.add(notification)

            db.commit()
        except Exception as exc:
            logger.error(f"Error persisting drift metrics and alerts: {exc}", exc_info=True)
            db.rollback()

    def get_drift_history(
        self,
        db: Session,
        limit: int = 50,
        metric_name: Optional[str] = None,
    ) -> DriftHistoryResponse:
        """Retrieves historical recorded drift checks from drift_metrics table."""
        stmt = select(DriftMetric)
        if metric_name:
            stmt = stmt.where(DriftMetric.metric_name == metric_name)
        stmt = stmt.order_by(desc(DriftMetric.created_at)).limit(limit)

        records = list(db.execute(stmt).scalars().all())
        total_stmt = select(func.count(DriftMetric.id))
        if metric_name:
            total_stmt = total_stmt.where(DriftMetric.metric_name == metric_name)
        total_count = db.execute(total_stmt).scalar() or 0

        items = [
            DriftMetricItemResponse(
                id=r.id,
                metric_name=r.metric_name,
                metric_type=r.metric_type,
                category=r.category,
                calculated_value=r.calculated_value,
                threshold=r.threshold,
                p_value=r.p_value,
                status=r.status,
                baseline_window=r.baseline_window,
                target_window=r.target_window,
                sample_count=r.sample_count,
                created_at=r.created_at,
            )
            for r in records
        ]

        return DriftHistoryResponse(total=total_count, items=items)


monitoring_service = MonitoringService()
