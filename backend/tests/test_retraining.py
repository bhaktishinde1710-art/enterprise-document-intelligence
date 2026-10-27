import json
import uuid
import pytest
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus
from app.models.review import ReviewQueue, ReviewCorrection, ReviewStatus, ReviewPriority
from app.models.retraining import RetrainingJob
from app.models.ml_lifecycle import MLModel, ModelVersion
from app.models.audit import AuditLog
from app.core.security import get_password_hash, create_access_token
from app.services.retraining.service import RetrainingService, RetrainingManager
from app.services.models.registry import ModelRegistryService


@pytest.fixture
def auth_users(db_session: Session):
    admin = User(
        username="admin_retrain",
        email="admin_retrain@enterprise.io",
        hashed_password=get_password_hash("AdminPass123!"),
        full_name="Admin Retrainer",
        role=UserRole.ADMIN,
        is_active=True,
    )
    reviewer = User(
        username="reviewer_retrain",
        email="reviewer_retrain@enterprise.io",
        hashed_password=get_password_hash("ReviewerPass123!"),
        full_name="Reviewer Retrainer",
        role=UserRole.REVIEWER,
        is_active=True,
    )
    employee = User(
        username="employee_retrain",
        email="employee_retrain@enterprise.io",
        hashed_password=get_password_hash("EmployeePass123!"),
        full_name="Employee Retrainer",
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    db_session.add_all([admin, reviewer, employee])
    db_session.commit()
    return {"admin": admin, "reviewer": reviewer, "employee": employee}


def get_auth_headers(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def reset_retraining_manager():
    """Ensure singleton manager lock and running state are clear before and after each test."""
    manager = RetrainingManager.get_instance()
    with manager._lock:
        manager._running_job_id = None
    yield
    with manager._lock:
        manager._running_job_id = None


# =============================================================================
# 1. Corrections Summary & Sensitive Data Filtering
# =============================================================================

def test_corrections_summary_and_sensitive_filtering(client: TestClient, db_session: Session, auth_users):
    """
    Requirement 3 & 12: Exclude unapproved reviewer edits, sensitive field names,
    and documents with unverified PII.
    """
    admin = auth_users["admin"]
    reviewer = auth_users["reviewer"]

    # 1. Valid approved document & correction
    doc1 = Document(
        document_id=f"doc_{uuid.uuid4().hex[:8]}",
        filename="invoice_sample.pdf",
        original_filename="invoice_sample.pdf",
        file_path="/storage/inv.pdf",
        file_size_bytes=1000,
        file_type="application/pdf",
        file_hash="hash1",
        status=DocumentStatus.PROCESSED,
        ocr_raw_text="Commercial Invoice INV-001 Acme Corp Total: $500",
        has_pii=False,
    )
    # 2. Document with unverified PII
    doc2 = Document(
        document_id=f"doc_{uuid.uuid4().hex[:8]}",
        filename="pii_sample.pdf",
        original_filename="pii_sample.pdf",
        file_path="/storage/pii.pdf",
        file_size_bytes=1000,
        file_type="application/pdf",
        file_hash="hash2",
        status=DocumentStatus.PROCESSED,
        ocr_raw_text="Confidential doc with unverified SSN 123-45-6789",
        has_pii=True,
        redaction_verified=False,
    )
    db_session.add_all([doc1, doc2])
    db_session.commit()

    # Review queue items
    rq1 = ReviewQueue(
        document_id=doc1.id,
        status=ReviewStatus.APPROVED,
        document_type="invoice",
        reason="Low confidence classification",
    )
    rq2 = ReviewQueue(
        document_id=doc2.id,
        status=ReviewStatus.APPROVED,
        document_type="contract",
        reason="PII detected",
    )
    db_session.add_all([rq1, rq2])
    db_session.commit()

    # Corrections:
    # corr1: Eligible training correction
    corr1 = ReviewCorrection(
        review_id=rq1.id,
        document_id=doc1.id,
        field_name="document_type",
        original_value="unknown",
        corrected_value="invoice",
        reviewer_id=reviewer.id,
        is_training_candidate=True,
    )
    # corr2: Sensitive field name (password) -> must be excluded
    corr2 = ReviewCorrection(
        review_id=rq1.id,
        document_id=doc1.id,
        field_name="password",
        original_value="***",
        corrected_value="secret123",
        reviewer_id=reviewer.id,
        is_training_candidate=True,
    )
    # corr3: From unverified PII document -> must be excluded
    corr3 = ReviewCorrection(
        review_id=rq2.id,
        document_id=doc2.id,
        field_name="document_type",
        original_value="unknown",
        corrected_value="contract",
        reviewer_id=reviewer.id,
        is_training_candidate=True,
    )
    # corr4: Not a training candidate
    corr4 = ReviewCorrection(
        review_id=rq1.id,
        document_id=doc1.id,
        field_name="vendor_name",
        original_value="Acme",
        corrected_value="Acme Corp LLC",
        reviewer_id=reviewer.id,
        is_training_candidate=False,
    )
    db_session.add_all([corr1, corr2, corr3, corr4])
    db_session.commit()

    headers = get_auth_headers(admin)
    res = client.get("/api/v1/retraining/corrections-summary", headers=headers)
    assert res.status_code == 200
    data = res.json()

    assert data["total_approved_corrections"] == 3  # corr1, corr2, corr3 (corr4 has is_training_candidate=False)
    assert data["eligible_training_corrections"] == 1  # Only corr1
    assert data["sensitive_excluded_count"] == 2  # corr2 (sensitive field) and corr3 (unverified PII doc)
    assert data["by_document_type"].get("INVOICE") == 1


# =============================================================================
# 2. Pre-Training Validation Gates & Limitations Reporting
# =============================================================================

def test_pre_training_validation_insufficient_samples_fails_gracefully(db_session: Session):
    """
    Requirement 2 & Guideline: If data is insufficient for meaningful training,
    report limitation instead of manufacturing success.
    """
    service = RetrainingService()
    # Mock dataset load to return insufficient samples (e.g. 10 samples instead of 30)
    fake_small_data = [
        {"id": f"s_{i}", "label": "INVOICE", "text": f"Invoice text number {i} with details"}
        for i in range(10)
    ]
    with patch("app.services.retraining.service.load_jsonl", return_value=fake_small_data):
        passed, report, train, val, test = service.validate_pre_training_dataset(
            db=db_session, include_review_corrections=False
        )
        assert passed is False
        assert report["passed"] is False
        sample_check = next((c for c in report["checks"] if c["name"] == "sample_adequacy_and_balance"), None)
        assert sample_check is not None
        assert sample_check["passed"] is False
        assert "Inadequate sample size" in sample_check["message"]


def test_pre_training_validation_invalid_labels_fails(db_session: Session):
    """
    Requirement 2: Reject training if unapproved labels or taxonomy violations exist.
    """
    service = RetrainingService()
    fake_data = [
        {"id": f"s_{i}", "label": "UNAUTHORIZED_TAXONOMY", "text": f"Document text {i}"}
        for i in range(40)
    ]
    with patch("app.services.retraining.service.load_jsonl", return_value=fake_data):
        passed, report, _, _, _ = service.validate_pre_training_dataset(
            db=db_session, include_review_corrections=False
        )
        assert passed is False
        label_check = next((c for c in report["checks"] if c["name"] == "approved_label_verification"), None)
        assert label_check is not None
        assert label_check["passed"] is False


# =============================================================================
# 3. Concurrency Locking & 409 Conflict
# =============================================================================

def test_concurrency_lock_rejects_simultaneous_retraining(client: TestClient, db_session: Session, auth_users):
    """
    Requirement 11: Background job concurrency lock rejects concurrent runs with 409 Conflict.
    """
    admin = auth_users["admin"]
    headers = get_auth_headers(admin)

    manager = RetrainingManager.get_instance()
    with manager._lock:
        manager._running_job_id = "retrain-active-mock"

    payload = {
        "model_name": "document-classifier-tfidf-lr",
        "dataset_version": "v1.0.0-synthetic-base",
        "include_review_corrections": False,
    }
    res = client.post("/api/v1/retraining/trigger", json=payload, headers=headers)
    assert res.status_code == 409
    assert "currently executing" in res.json()["detail"]


# =============================================================================
# 4. Successful Controlled Retraining Pipeline Execution
# =============================================================================

def test_controlled_retraining_pipeline_lifecycle(client: TestClient, db_session: Session, auth_users):
    """
    Requirements 1, 2, 4, 5, 6, 7, 8:
    Full pipeline execution on versioned dataset.
    Candidate is registered with approval_status="CANDIDATE" and is_production=False.
    Macro F1, confusion matrix, and delta comparisons are recorded.
    """
    admin = auth_users["admin"]
    headers = get_auth_headers(admin)

    # Ensure baseline model is registered
    ModelRegistryService().ensure_default_models_registered(db_session)

    payload = {
        "model_name": "document-classifier-tfidf-lr",
        "dataset_version": "v1.0.0-synthetic-base",
        "include_review_corrections": True,
        "hyperparameters": {
            "C": 5.0,
            "max_iter": 500,
            "ngram_min": 1,
            "ngram_max": 2,
            "max_features": 5000,
        },
    }

    # Execute retraining synchronously for verification
    res = client.post("/api/v1/retraining/trigger?sync=true", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()

    assert data["status"] == "COMPLETED"
    assert data["candidate_version_tag"] is not None
    assert data["candidate_version_tag"].startswith("v1.")
    assert data["acceptance_status"] == "MEETS_CRITERIA"
    assert data["approval_status"] == "PENDING_REVIEW"
    assert data["evaluation_metrics"] is not None
    assert "confusion_matrix" in data["evaluation_metrics"]
    assert "per_class" in data["evaluation_metrics"]
    assert data["baseline_comparison"] is not None
    assert data["baseline_comparison"]["meets_criteria"] is True

    # STRICT NON-AUTO-DEPLOY POLICY CHECK (Requirement 8):
    # The candidate model must NOT be marked active or production!
    cand_version_tag = data["candidate_version_tag"]
    cand_model_version = db_session.query(ModelVersion).filter_by(version_tag=cand_version_tag).first()
    assert cand_model_version is not None
    assert cand_model_version.is_production is False
    assert cand_model_version.approval_status == "CANDIDATE"

    # Active model must remain the baseline
    active_version = db_session.query(ModelVersion).filter_by(is_production=True).first()
    assert active_version is not None
    assert active_version.version_tag == "v1.0.0"


# =============================================================================
# 5. RBAC Gates & Governance Approval / Rejection / Rollback
# =============================================================================

def test_non_admin_cannot_trigger_or_govern_retraining(client: TestClient, db_session: Session, auth_users):
    """
    Requirement 8 & 10: Non-admin users are strictly blocked from triggering or approving candidates.
    """
    employee = auth_users["employee"]
    emp_headers = get_auth_headers(employee)

    # 1. Trigger
    payload = {"model_name": "document-classifier-tfidf-lr"}
    res = client.post("/api/v1/retraining/trigger", json=payload, headers=emp_headers)
    assert res.status_code == 403

    # 2. Approve
    res = client.post("/api/v1/retraining/jobs/retrain-123/approve", headers=emp_headers)
    assert res.status_code == 403

    # 3. Reject
    res = client.post("/api/v1/retraining/jobs/retrain-123/reject", json={"rejection_reason": "test"}, headers=emp_headers)
    assert res.status_code == 403

    # 4. Rollback
    res = client.post("/api/v1/retraining/rollback", json={"model_name": "document-classifier-tfidf-lr", "reason": "test"}, headers=emp_headers)
    assert res.status_code == 403


def test_admin_approval_promotes_candidate_and_logs_audit(client: TestClient, db_session: Session, auth_users):
    """
    Requirements 7, 8, 9:
    Admin approves candidate -> candidate is promoted to ACTIVE production,
    previous active is demoted, inference engine hot-reloaded, and audit log recorded.
    """
    admin = auth_users["admin"]
    admin_headers = get_auth_headers(admin)

    # Seed baseline and completed retraining job
    registry = ModelRegistryService()
    registry.ensure_default_models_registered(db_session)
    ml_model = db_session.query(MLModel).filter_by(name="document-classifier-tfidf-lr").first()

    # Create candidate version
    cand_ver = ModelVersion(
        model_id=ml_model.id,
        version_tag="v1.1.0",
        framework="scikit-learn",
        artifact_uri="models/registry/classifier/v1.0.0",  # Use existing valid directory
        is_production=False,
        approval_status="CANDIDATE",
    )
    db_session.add(cand_ver)

    job = RetrainingJob(
        job_id="retrain-job-approve-test",
        model_name="document-classifier-tfidf-lr",
        base_version_tag="v1.0.0",
        candidate_version_tag="v1.1.0",
        dataset_version="v1.0.0-synthetic-base",
        include_review_corrections=True,
        status="COMPLETED",
        current_step="Candidate registered",
        acceptance_status="MEETS_CRITERIA",
        approval_status="PENDING_REVIEW",
        triggered_by_id=admin.id,
    )
    db_session.add(job)
    db_session.commit()

    # Admin calls approve endpoint
    res = client.post(
        f"/api/v1/retraining/jobs/{job.job_id}/approve",
        json={"approval_notes": "Governance review passed. Approved for live production."},
        headers=admin_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["approval_status"] == "APPROVED"
    assert data["approved_by_id"] == admin.id
    assert "Approved for live production" in data["approval_notes"]

    # Verify model versions in database
    db_session.refresh(cand_ver)
    assert cand_ver.is_production is True
    assert cand_ver.approval_status == "ACTIVE"

    # Verify audit log recorded
    audit = db_session.query(AuditLog).filter(
        AuditLog.resource_id == "document-classifier-tfidf-lr:v1.1.0"
    ).order_by(AuditLog.id.desc()).first()
    assert audit is not None
    assert "MODEL_PROMOTED" in audit.details


def test_admin_rejection_archives_candidate(client: TestClient, db_session: Session, auth_users):
    """
    Requirement 10: Admin rejects candidate -> candidate is marked REJECTED and ARCHIVED in registry.
    """
    admin = auth_users["admin"]
    admin_headers = get_auth_headers(admin)

    registry = ModelRegistryService()
    registry.ensure_default_models_registered(db_session)
    ml_model = db_session.query(MLModel).filter_by(name="document-classifier-tfidf-lr").first()

    cand_ver = ModelVersion(
        model_id=ml_model.id,
        version_tag="v1.2.0-inferior",
        framework="scikit-learn",
        artifact_uri="models/registry/classifier/v1.0.0",
        is_production=False,
        approval_status="CANDIDATE",
    )
    db_session.add(cand_ver)

    job = RetrainingJob(
        job_id="retrain-job-reject-test",
        model_name="document-classifier-tfidf-lr",
        base_version_tag="v1.0.0",
        candidate_version_tag="v1.2.0-inferior",
        dataset_version="v1.0.0-synthetic-base",
        include_review_corrections=True,
        status="COMPLETED",
        current_step="Candidate registered",
        acceptance_status="INFERIOR_CANDIDATE",
        approval_status="PENDING_REVIEW",
        triggered_by_id=admin.id,
    )
    db_session.add(job)
    db_session.commit()

    res = client.post(
        f"/api/v1/retraining/jobs/{job.job_id}/reject",
        json={"rejection_reason": "Failed edge-case validation on contract classification."},
        headers=admin_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["approval_status"] == "REJECTED"
    assert "Failed edge-case validation" in data["rejection_reason"]

    db_session.refresh(cand_ver)
    assert cand_ver.approval_status == "ARCHIVED"
    assert cand_ver.is_production is False


def test_admin_rollback_restores_previous_approved_version(client: TestClient, db_session: Session, auth_users):
    """
    Requirement 9: Safe rollback to previous approved version with audit logging.
    """
    admin = auth_users["admin"]
    admin_headers = get_auth_headers(admin)

    registry = ModelRegistryService()
    registry.ensure_default_models_registered(db_session)
    ml_model = db_session.query(MLModel).filter_by(name="document-classifier-tfidf-lr").first()

    # Active is v1.1.0, previous is v1.0.0
    v1_0 = db_session.query(ModelVersion).filter_by(model_id=ml_model.id, version_tag="v1.0.0").first()
    v1_0.is_production = False
    v1_0.approval_status = "APPROVED"

    v1_1 = ModelVersion(
        model_id=ml_model.id,
        version_tag="v1.1.0",
        framework="scikit-learn",
        artifact_uri="models/registry/classifier/v1.0.0",
        is_production=True,
        approval_status="ACTIVE",
    )
    db_session.add(v1_1)
    db_session.commit()

    # Execute rollback to v1.0.0
    res = client.post(
        "/api/v1/retraining/rollback",
        json={
            "model_name": "document-classifier-tfidf-lr",
            "target_version_tag": "v1.0.0",
            "reason": "Production accuracy degradation detected; restoring baseline v1.0.0.",
        },
        headers=admin_headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ROLLED_BACK"
    assert data["active_version"] == "v1.0.0"

    db_session.refresh(v1_0)
    db_session.refresh(v1_1)
    assert v1_0.is_production is True
    assert v1_0.approval_status == "ACTIVE"
    assert v1_1.is_production is False

    # Check audit log
    audit = db_session.query(AuditLog).filter(
        AuditLog.resource_id == "document-classifier-tfidf-lr:v1.0.0"
    ).order_by(AuditLog.id.desc()).first()
    assert audit is not None
    assert "MODEL_ROLLBACK" in audit.details
