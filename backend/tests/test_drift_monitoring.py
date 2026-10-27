import json
import uuid
import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import get_password_hash, create_access_token
from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.extraction import ExtractedField
from app.models.validation import ValidationRun, ValidationStatus
from app.models.review import ReviewQueue, ReviewStatus, ReviewPriority
from app.models.monitoring import DriftMetric
from app.models.notification import Notification, NotificationType
from app.models.ml_lifecycle import MLModel, ModelVersion
from app.schemas.monitoring import DriftStatus, DriftCategory
from app.services.monitoring.service import (
    monitoring_service,
    MonitoringService,
    DEFAULT_BASELINE_DISTRIBUTIONS,
)


@pytest.fixture
def auth_users(db_session: Session):
    admin = User(
        username="admin_monitor",
        email="admin_monitor@enterprise.io",
        hashed_password=get_password_hash("AdminPass123!"),
        full_name="Monitoring Admin",
        role=UserRole.ADMIN,
        is_active=True,
    )
    reviewer = User(
        username="reviewer_drift",
        email="reviewer_drift@enterprise.io",
        hashed_password=get_password_hash("ReviewerPass123!"),
        full_name="Drift Reviewer",
        role=UserRole.REVIEWER,
        is_active=True,
    )
    employee = User(
        username="employee_norm",
        email="employee_norm@enterprise.io",
        hashed_password=get_password_hash("EmployeePass123!"),
        full_name="Norm Employee",
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    db_session.add_all([admin, reviewer, employee])
    db_session.commit()
    return {"admin": admin, "reviewer": reviewer, "employee": employee}


def user_headers(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


# =============================================================================
# 1. Mathematical & Statistical Unit Tests
# =============================================================================

def test_reference_distributions_integrity():
    """Verify stored baseline reference distributions contain mandatory version tags and metadata."""
    ref = monitoring_service.get_reference_distributions()
    assert "dataset_version" in ref
    assert ref["dataset_version"] == "v1.0.0-synthetic-base"
    assert "model_version" in ref
    assert "document_type_distribution" in ref
    assert "classification_confidence" in ref
    assert "ocr_quality" in ref
    assert ref["baseline_sample_size"] == 360


def test_psi_calculation_stable():
    """Identical or near-identical distributions result in PSI < 0.10 (STABLE)."""
    ref_props = {"INVOICE": 0.3333, "CONTRACT": 0.3333, "FORM": 0.3333}
    target_counts = {"INVOICE": 34, "CONTRACT": 33, "FORM": 33}

    psi = MonitoringService.calculate_psi(ref_props, target_counts)
    assert psi < 0.05, f"Expected stable PSI, got {psi}"


def test_psi_calculation_shifted():
    """Significant shifts (e.g. 90% invoices) result in PSI >= 0.25 (DRIFT_DETECTED)."""
    ref_props = {"INVOICE": 0.3333, "CONTRACT": 0.3333, "FORM": 0.3333}
    target_counts = {"INVOICE": 90, "CONTRACT": 5, "FORM": 5}

    psi = MonitoringService.calculate_psi(ref_props, target_counts)
    assert psi >= 0.25, f"Expected drift PSI >= 0.25, got {psi}"


def test_ks_test_stable_samples():
    """Two samples drawn from the same baseline distribution yield high p-value (p > 0.05)."""
    ref = [0.91, 0.93, 0.94, 0.95, 0.95, 0.96, 0.97, 0.98, 0.98, 0.99]
    target = [0.92, 0.93, 0.94, 0.95, 0.96, 0.96, 0.97, 0.97, 0.98, 0.99]

    d_stat, p_val = MonitoringService.calculate_ks_test(ref, target)
    assert d_stat is not None and p_val is not None
    assert p_val > 0.05, f"Expected non-significant p-value, got {p_val}"


def test_ks_test_shifted_samples():
    """Significant downward shift in confidence yields p < 0.05 and D >= 0.15."""
    ref = [0.91, 0.93, 0.94, 0.95, 0.95, 0.96, 0.97, 0.98, 0.98, 0.99] * 3
    shifted_target = [0.60, 0.62, 0.65, 0.68, 0.70, 0.71, 0.72, 0.73, 0.75, 0.78] * 3

    d_stat, p_val = MonitoringService.calculate_ks_test(ref, shifted_target)
    assert d_stat is not None and p_val is not None
    assert p_val < 0.05, f"Expected significant p-value, got {p_val}"
    assert d_stat >= 0.15, f"Expected large D statistic, got {d_stat}"


def test_chi_square_categorical():
    """Chi-square test identifies categorical deviations with valid p-values."""
    ref_props = {"INVOICE": 0.3333, "CONTRACT": 0.3333, "FORM": 0.3333}
    balanced_counts = {"INVOICE": 30, "CONTRACT": 30, "FORM": 30}

    stat, p_val = MonitoringService.calculate_chi_square(ref_props, balanced_counts)
    assert stat is not None and p_val is not None
    assert p_val > 0.50, f"Expected balanced p-value, got {p_val}"


# =============================================================================
# 2. Service Layer & Policy Enforcement Tests
# =============================================================================

def test_empty_window_handling(db_session: Session):
    """When no documents exist in window, reports NO_DATA without fabrication."""
    report = monitoring_service.generate_drift_report(db_session, window_days=7, save_to_db=False)
    assert report.total_samples == 0
    assert report.overall_drift_status == DriftStatus.NO_DATA
    for metric in report.metrics:
        assert metric.status in [DriftStatus.NO_DATA, DriftStatus.INSUFFICIENT_DATA]
        assert metric.calculated_value is None


def test_insufficient_sample_size_policy(db_session: Session):
    """When sample size N < 30, reports INSUFFICIENT_DATA and withholds statistical conclusions."""
    # Insert 15 documents (below N=30 threshold)
    for i in range(15):
        doc = Document(
            document_id=f"doc_small_{i}_{uuid.uuid4().hex[:6]}",
            filename=f"doc_{i}.pdf",
            original_filename=f"doc_{i}.pdf",
            file_path=f"/storage/doc_{i}.pdf",
            file_size_bytes=1000,
            file_type="application/pdf",
            file_hash=f"hash_{i}_{uuid.uuid4().hex[:8]}",
            status=DocumentStatus.PROCESSED,
            ocr_confidence=0.95,
        )
        db_session.add(doc)
        db_session.flush()

        cls = Classification(
            document_id=doc.id,
            predicted_type=DocumentType.INVOICE,
            confidence=0.96,
            model_name="document-classifier-tfidf-lr",
            model_version="v1.0.0",
            inference_time_ms=5.0,
        )
        db_session.add(cls)

    db_session.commit()

    report = monitoring_service.generate_drift_report(db_session, window_days=7, save_to_db=False)
    assert report.total_samples == 15
    assert report.overall_drift_status == DriftStatus.INSUFFICIENT_DATA
    doc_metric = next(m for m in report.metrics if m.metric_name == "document_type_distribution")
    assert doc_metric.status == DriftStatus.INSUFFICIENT_DATA
    assert doc_metric.calculated_value is None
    assert "below statistical validity threshold" in doc_metric.message


def test_stable_distribution_monitoring(db_session: Session):
    """When 36 balanced production records are present, verifies NORMAL status."""
    types = [DocumentType.INVOICE, DocumentType.CONTRACT, DocumentType.FORM]
    for i in range(36):
        doc_type = types[i % 3]
        doc = Document(
            document_id=f"doc_stable_{i}_{uuid.uuid4().hex[:6]}",
            filename=f"stable_{i}.pdf",
            original_filename=f"stable_{i}.pdf",
            file_path=f"/storage/stable_{i}.pdf",
            file_size_bytes=2000,
            file_type="application/pdf",
            file_hash=f"hash_stable_{i}_{uuid.uuid4().hex[:8]}",
            status=DocumentStatus.PROCESSED,
            ocr_confidence=0.95,
        )
        db_session.add(doc)
        db_session.flush()

        cls = Classification(
            document_id=doc.id,
            predicted_type=doc_type,
            confidence=0.95,
            model_name="document-classifier-tfidf-lr",
            model_version="v1.0.0",
            inference_time_ms=4.5,
        )
        db_session.add(cls)

    db_session.commit()

    report = monitoring_service.generate_drift_report(db_session, window_days=7, save_to_db=False)
    assert report.total_samples >= 36
    doc_metric = next(m for m in report.metrics if m.metric_name == "document_type_distribution")
    assert doc_metric.status == DriftStatus.NORMAL
    assert doc_metric.calculated_value is not None
    assert doc_metric.calculated_value < 0.10


def test_shifted_distribution_triggers_drift_alert_without_auto_deploy(db_session: Session):
    """
    When production distribution is heavily skewed (e.g. 35 invoices, 1 contract),
    verifies DRIFT_DETECTED status, alert persistence, and no auto-replacement of model.
    """
    for i in range(36):
        doc_type = DocumentType.INVOICE if i < 34 else DocumentType.CONTRACT
        doc = Document(
            document_id=f"doc_shift_{i}_{uuid.uuid4().hex[:6]}",
            filename=f"shift_{i}.pdf",
            original_filename=f"shift_{i}.pdf",
            file_path=f"/storage/shift_{i}.pdf",
            file_size_bytes=2000,
            file_type="application/pdf",
            file_hash=f"hash_shift_{i}_{uuid.uuid4().hex[:8]}",
            status=DocumentStatus.PROCESSED,
            ocr_confidence=0.95,
        )
        db_session.add(doc)
        db_session.flush()

        cls = Classification(
            document_id=doc.id,
            predicted_type=doc_type,
            confidence=0.95,
            model_name="document-classifier-tfidf-lr",
            model_version="v1.0.0",
            inference_time_ms=4.5,
        )
        db_session.add(cls)

    db_session.commit()

    report = monitoring_service.generate_drift_report(db_session, window_days=7, save_to_db=True)
    assert report.overall_drift_status == DriftStatus.DRIFT_DETECTED
    assert report.active_alerts_count >= 1

    doc_metric = next(m for m in report.metrics if m.metric_name == "document_type_distribution")
    assert doc_metric.status == DriftStatus.DRIFT_DETECTED
    assert doc_metric.calculated_value >= 0.25

    # Check that alert notification was created
    alert_notif = db_session.query(Notification).filter(
        Notification.notification_type == NotificationType.MODEL_DRIFT
    ).first()
    assert alert_notif is not None
    assert "Model Drift Alert" in alert_notif.title
    assert "no automated model replacement" in alert_notif.message.lower()

    # Verify that drift_metrics table persisted the measurement
    saved_drift = db_session.query(DriftMetric).filter(
        DriftMetric.metric_name == "document_type_distribution",
        DriftMetric.status == "DRIFT_DETECTED",
    ).first()
    assert saved_drift is not None
    assert saved_drift.calculated_value >= 0.25


def test_performance_claims_require_ground_truth(db_session: Session):
    """
    Performance degradation (Pillar 4) strictly requires human-verified ground-truth labels.
    If ground-truth is pending, accuracy is not fabricated.
    """
    report = monitoring_service.generate_drift_report(db_session, window_days=7, save_to_db=False)
    assert report.performance.ground_truth_available is False
    assert report.performance.measured_accuracy is None
    assert "require human-verified ground-truth labels" in report.performance.explanation


# =============================================================================
# 3. REST API Endpoint & RBAC Tests
# =============================================================================

def test_api_get_drift_report(client: TestClient, db_session: Session, auth_users):
    """Any authenticated user can fetch the time-windowed drift report."""
    employee = auth_users["employee"]
    response = client.get("/api/v1/monitoring/drift?window_days=7", headers=user_headers(employee))
    assert response.status_code == 200
    data = response.json()
    assert "overall_drift_status" in data
    assert "operational_metrics" in data
    assert "metrics" in data
    assert "performance" in data
    assert "reference_version_info" in data


def test_api_get_drift_history(client: TestClient, db_session: Session, auth_users):
    """Authenticated user can fetch drift history and past alerts."""
    reviewer = auth_users["reviewer"]
    response = client.get("/api/v1/monitoring/drift/history?limit=10", headers=user_headers(reviewer))
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "items" in data


def test_api_get_reference_distributions(client: TestClient, auth_users):
    """Returns baseline reference distribution metadata."""
    employee = auth_users["employee"]
    response = client.get("/api/v1/monitoring/reference", headers=user_headers(employee))
    assert response.status_code == 200
    data = response.json()
    assert data["dataset_version"] == "v1.0.0-synthetic-base"
    assert "document_type_distribution" in data


def test_api_get_operational_metrics(client: TestClient, auth_users):
    """Returns operational telemetry summary."""
    employee = auth_users["employee"]
    response = client.get("/api/v1/monitoring/metrics?window_days=14", headers=user_headers(employee))
    assert response.status_code == 200
    data = response.json()
    assert "ocr_success_rate" in data
    assert "extraction_success_rate" in data
    assert "validation_pass_rate" in data


def test_api_calculate_drift_rbac(client: TestClient, auth_users):
    """Only ADMIN or REVIEWER can trigger on-demand drift calculation."""
    employee = auth_users["employee"]
    admin = auth_users["admin"]
    reviewer = auth_users["reviewer"]

    # Employee attempt -> 403 Forbidden
    emp_resp = client.post(
        "/api/v1/monitoring/drift/calculate",
        headers=user_headers(employee),
        json={"window_days": 7, "save_to_db": False},
    )
    assert emp_resp.status_code == 403

    # Reviewer attempt -> 200 OK
    rev_resp = client.post(
        "/api/v1/monitoring/drift/calculate",
        headers=user_headers(reviewer),
        json={"window_days": 7, "save_to_db": False},
    )
    assert rev_resp.status_code == 200

    # Admin attempt -> 200 OK
    adm_resp = client.post(
        "/api/v1/monitoring/drift/calculate",
        headers=user_headers(admin),
        json={"window_days": 7, "save_to_db": False},
    )
    assert adm_resp.status_code == 200
