import json
import os
import shutil
import tempfile
import uuid
import pytest
from pathlib import Path
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.core.config import PROJECT_ROOT
from app.core.security import get_password_hash, create_access_token
from app.models.user import User, UserRole
from app.models.ml_lifecycle import MLModel, ModelVersion
from app.models.audit import AuditLog
from app.schemas.models import ModelLifecycleState
from app.services.models.registry import (
    ModelRegistryService,
    model_registry_service,
    SYNTHETIC_DATASET_DISCLAIMER,
)
from app.services.classification.inference import MLClassifierEngine, classifier_engine


@pytest.fixture
def auth_users(db_session: Session):
    admin = User(
        username="admin_ml",
        email="admin_ml@enterprise.io",
        hashed_password=get_password_hash("AdminPass123!"),
        full_name="ML Administrator",
        role=UserRole.ADMIN,
        is_active=True,
    )
    employee = User(
        username="employee_bob",
        email="employee_bob@enterprise.io",
        hashed_password=get_password_hash("EmployeePass123!"),
        full_name="Bob Employee",
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    reviewer = User(
        username="reviewer_alice",
        email="reviewer_alice@enterprise.io",
        hashed_password=get_password_hash("ReviewerPass123!"),
        full_name="Alice Reviewer",
        role=UserRole.REVIEWER,
        is_active=True,
    )
    db_session.add_all([admin, employee, reviewer])
    db_session.commit()
    return {"admin": admin, "employee": employee, "reviewer": reviewer}


def user_headers(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


# =============================================================================
# 1. Unit Tests for Service Layer & Model Registry
# =============================================================================

def test_ensure_default_models_seeding(db_session: Session):
    """Verify that default models and v1.0.0 are seeded in DB."""
    model_registry_service.ensure_default_models_registered(db_session)

    classifier = db_session.query(MLModel).filter(MLModel.name == "document-classifier-tfidf-lr").first()
    assert classifier is not None
    assert classifier.task_type == "CLASSIFICATION"

    v1 = db_session.query(ModelVersion).filter(
        ModelVersion.model_id == classifier.id,
        ModelVersion.version_tag == "v1.0.0",
    ).first()
    assert v1 is not None
    assert v1.is_production is True
    assert v1.approval_status == "ACTIVE"


def test_list_models_returns_synthetic_disclaimer(db_session: Session):
    """Ensure list_models includes prominent synthetic dataset disclaimer."""
    model_registry_service.ensure_default_models_registered(db_session)
    models = model_registry_service.list_models(db_session)

    assert len(models) >= 3
    classifier_summary = next((m for m in models if m.model_name == "document-classifier-tfidf-lr"), None)
    assert classifier_summary is not None
    assert classifier_summary.active_version == "v1.0.0"
    assert "synthetic" in classifier_summary.evaluation_disclaimer.lower()
    assert classifier_summary.dataset_version == "v1.0.0-synthetic-base"


def test_validate_model_artifacts_real_v1():
    """Verify pre-flight validation passes for actual v1.0.0 classifier artifacts."""
    v1_dir = PROJECT_ROOT / "models" / "registry" / "classifier" / "v1.0.0"
    assert v1_dir.exists(), "v1.0.0 model directory should exist"

    result = model_registry_service.validate_model_artifacts(v1_dir)
    assert result.passed is True
    assert len(result.checks) >= 4
    for check in result.checks:
        assert check.status == "PASSED"
    assert len(result.errors) == 0
    assert result.latency_ms is not None and result.latency_ms > 0


def test_validate_model_artifacts_missing_files(tmp_path):
    """Pre-flight validation fails cleanly when required artifact files are absent."""
    empty_dir = tmp_path / "empty_model"
    empty_dir.mkdir()

    result = model_registry_service.validate_model_artifacts(empty_dir)
    assert result.passed is False
    assert any("missing" in err.lower() for err in result.errors)


def test_validate_model_artifacts_corrupted_model(tmp_path):
    """Pre-flight validation fails cleanly when joblib file is corrupted."""
    bad_dir = tmp_path / "bad_model"
    bad_dir.mkdir()
    (bad_dir / "model.joblib").write_text("corrupted bytes not a joblib dump", encoding="utf-8")
    (bad_dir / "vectorizer.joblib").write_text("corrupted bytes", encoding="utf-8")
    (bad_dir / "metadata.json").write_text('{"classes": ["INVOICE"]}', encoding="utf-8")

    result = model_registry_service.validate_model_artifacts(bad_dir)
    assert result.passed is False
    assert any("deserialization" in err.lower() for err in result.errors)


def test_promotion_gate_and_lifecycle_transitions(db_session: Session, auth_users):
    """
    Test candidate -> approved -> active lifecycle transitions,
    dynamic inference engine reload, and audit trail generation.
    """
    model_registry_service.ensure_default_models_registered(db_session)
    admin = auth_users["admin"]

    classifier = db_session.query(MLModel).filter(MLModel.name == "document-classifier-tfidf-lr").first()

    # Create a candidate version pointing to valid v1.0.0 artifacts
    candidate_tag = f"v1.1.0-test-{uuid.uuid4().hex[:6]}"
    candidate_ver = ModelVersion(
        model_id=classifier.id,
        version_tag=candidate_tag,
        artifact_uri="models/registry/classifier/v1.0.0",
        framework="scikit-learn",
        hyperparameters=json.dumps({"c_parameter": 1.5, "max_features": 6000, "dataset_version": "v1.0.0-synthetic-base"}),
        approval_status="CANDIDATE",
        is_production=False,
    )
    db_session.add(candidate_ver)
    db_session.commit()

    # Step 1: Candidate -> APPROVED
    appr_res = model_registry_service.promote_version(
        db=db_session,
        model_name="document-classifier-tfidf-lr",
        version_tag=candidate_tag,
        target_state=ModelLifecycleState.APPROVED,
        user_id=admin.id,
        username=admin.username,
        reason="Peer-reviewed evaluation acceptable",
    )
    assert appr_res.lifecycle_state == ModelLifecycleState.APPROVED
    assert appr_res.is_active is False

    # Verify audit log for approval
    appr_audit = db_session.query(AuditLog).filter(
        AuditLog.action == "MODEL_OPERATION",
        AuditLog.user_id == admin.id,
    ).first()
    assert appr_audit is not None
    assert "MODEL_APPROVED" in (appr_audit.details or "")

    # Step 2: Approved -> ACTIVE
    active_res = model_registry_service.promote_version(
        db=db_session,
        model_name="document-classifier-tfidf-lr",
        version_tag=candidate_tag,
        target_state=ModelLifecycleState.ACTIVE,
        user_id=admin.id,
        username=admin.username,
        reason="Deploy candidate to production serving",
    )
    assert active_res.lifecycle_state == ModelLifecycleState.ACTIVE
    assert active_res.is_active is True

    # Check that previous v1.0.0 is no longer active
    v1_ver = db_session.query(ModelVersion).filter(
        ModelVersion.model_id == classifier.id,
        ModelVersion.version_tag == "v1.0.0",
    ).first()
    assert v1_ver.is_production is False

    # Check promotion audit log
    prom_audits = db_session.query(AuditLog).filter(
        AuditLog.action == "MODEL_OPERATION",
        AuditLog.user_id == admin.id,
    ).all()
    assert any("MODEL_PROMOTED" in (a.details or "") for a in prom_audits)


def test_rollback_production_version(db_session: Session, auth_users):
    """Verify rollback demotes current active and activates target version."""
    model_registry_service.ensure_default_models_registered(db_session)
    admin = auth_users["admin"]

    classifier = db_session.query(MLModel).filter(MLModel.name == "document-classifier-tfidf-lr").first()

    # Create temporary active v2.0.0
    v2_tag = f"v2.0.0-temp-{uuid.uuid4().hex[:6]}"
    v2 = ModelVersion(
        model_id=classifier.id,
        version_tag=v2_tag,
        artifact_uri="models/registry/classifier/v1.0.0",
        framework="scikit-learn",
        approval_status="ACTIVE",
        is_production=True,
    )
    # Deactivate v1.0.0
    v1 = db_session.query(ModelVersion).filter(
        ModelVersion.model_id == classifier.id,
        ModelVersion.version_tag == "v1.0.0",
    ).first()
    v1.is_production = False
    v1.approval_status = "APPROVED"

    db_session.add(v2)
    db_session.commit()

    # Now execute rollback to v1.0.0
    rb_res = model_registry_service.rollback_version(
        db=db_session,
        model_name="document-classifier-tfidf-lr",
        target_version_tag="v1.0.0",
        user_id=admin.id,
        username=admin.username,
        reason="Emergency rollback after test anomaly",
    )
    assert rb_res.version == "v1.0.0"
    assert rb_res.is_active is True
    assert rb_res.lifecycle_state == ModelLifecycleState.ACTIVE

    # v2 should now be demoted
    db_session.refresh(v2)
    assert v2.is_production is False
    assert v2.approval_status == "APPROVED"


def test_archive_version_restrictions(db_session: Session, auth_users):
    """Archiving active production models is prohibited; non-active models succeed."""
    model_registry_service.ensure_default_models_registered(db_session)
    admin = auth_users["admin"]

    classifier = db_session.query(MLModel).filter(MLModel.name == "document-classifier-tfidf-lr").first()

    # Attempt to archive active v1.0.0 -> must raise ValueError
    with pytest.raises(ValueError, match="Cannot archive the active production model version"):
        model_registry_service.archive_version(
            db=db_session,
            model_name="document-classifier-tfidf-lr",
            version_tag="v1.0.0",
            user_id=admin.id,
            username=admin.username,
        )

    # Create candidate version and archive it -> must succeed
    cand_tag = f"v0.9.0-legacy-{uuid.uuid4().hex[:6]}"
    cand = ModelVersion(
        model_id=classifier.id,
        version_tag=cand_tag,
        artifact_uri="models/registry/classifier/v1.0.0",
        framework="scikit-learn",
        approval_status="CANDIDATE",
        is_production=False,
    )
    db_session.add(cand)
    db_session.commit()

    arch_res = model_registry_service.archive_version(
        db=db_session,
        model_name="document-classifier-tfidf-lr",
        version_tag=cand_tag,
        user_id=admin.id,
        username=admin.username,
    )
    assert arch_res.lifecycle_state == ModelLifecycleState.ARCHIVED


def test_missing_metrics_never_invented(db_session: Session):
    """Verify that models without performance metrics return metrics=None and metrics_available=False."""
    model_registry_service.ensure_default_models_registered(db_session)
    classifier = db_session.query(MLModel).filter(MLModel.name == "document-classifier-tfidf-lr").first()

    no_metric_tag = f"v1.0.9-no-metrics-{uuid.uuid4().hex[:6]}"
    no_metric_ver = ModelVersion(
        model_id=classifier.id,
        version_tag=no_metric_tag,
        artifact_uri="models/registry/classifier/v1.0.0",
        framework="scikit-learn",
        approval_status="CANDIDATE",
        is_production=False,
        metrics=None,  # No metrics
    )
    db_session.add(no_metric_ver)
    db_session.commit()

    ver_res = model_registry_service.get_model_version(
        db_session, "document-classifier-tfidf-lr", no_metric_tag
    )
    assert ver_res.metrics is None
    assert ver_res.metrics_available is False


# =============================================================================
# 2. Integration Tests for REST API Endpoints & RBAC Protection
# =============================================================================

def test_api_list_models_authenticated(client: TestClient, db_session: Session, auth_users):
    """Any authenticated user can list registered models in the catalog."""
    model_registry_service.ensure_default_models_registered(db_session)
    employee = auth_users["employee"]

    response = client.get("/api/v1/models", headers=user_headers(employee))
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert data["total"] >= 3
    assert any(m["model_name"] == "document-classifier-tfidf-lr" for m in data["models"])


def test_api_get_model_versions(client: TestClient, db_session: Session, auth_users):
    """Returns all versions for a registered model."""
    model_registry_service.ensure_default_models_registered(db_session)
    reviewer = auth_users["reviewer"]

    response = client.get(
        "/api/v1/models/document-classifier-tfidf-lr/versions",
        headers=user_headers(reviewer),
    )
    assert response.status_code == 200
    data = response.json()
    assert data["model_name"] == "document-classifier-tfidf-lr"
    assert data["total_versions"] >= 1
    assert data["active_version"] == "v1.0.0"


def test_api_validate_model_version(client: TestClient, db_session: Session, auth_users):
    """Runs pre-flight artifact validation via POST API."""
    model_registry_service.ensure_default_models_registered(db_session)
    reviewer = auth_users["reviewer"]

    response = client.post(
        "/api/v1/models/document-classifier-tfidf-lr/versions/v1.0.0/validate",
        headers=user_headers(reviewer),
    )
    assert response.status_code == 200
    data = response.json()
    assert data["passed"] is True
    assert len(data["checks"]) >= 4


def test_api_promote_model_rbac(client: TestClient, db_session: Session, auth_users):
    """Non-admin users cannot promote models (403 Forbidden); Admin succeeds."""
    model_registry_service.ensure_default_models_registered(db_session)
    admin = auth_users["admin"]
    employee = auth_users["employee"]

    classifier = db_session.query(MLModel).filter(MLModel.name == "document-classifier-tfidf-lr").first()
    cand_tag = f"v1.2.0-api-{uuid.uuid4().hex[:6]}"
    cand = ModelVersion(
        model_id=classifier.id,
        version_tag=cand_tag,
        artifact_uri="models/registry/classifier/v1.0.0",
        framework="scikit-learn",
        approval_status="CANDIDATE",
        is_production=False,
    )
    db_session.add(cand)
    db_session.commit()

    # Employee attempt -> 403
    emp_resp = client.post(
        f"/api/v1/models/document-classifier-tfidf-lr/versions/{cand_tag}/promote",
        headers=user_headers(employee),
        json={"target_state": "APPROVED", "reason": "Attempt by employee"},
    )
    assert emp_resp.status_code == 403

    # Admin attempt -> 200
    adm_resp = client.post(
        f"/api/v1/models/document-classifier-tfidf-lr/versions/{cand_tag}/promote",
        headers=user_headers(admin),
        json={"target_state": "APPROVED", "reason": "Authorized admin approval"},
    )
    assert adm_resp.status_code == 200
    assert adm_resp.json()["lifecycle_state"] == "APPROVED"


def test_api_rollback_rbac(client: TestClient, db_session: Session, auth_users):
    """Non-admin users cannot trigger model rollbacks; Admin succeeds."""
    model_registry_service.ensure_default_models_registered(db_session)
    admin = auth_users["admin"]
    employee = auth_users["employee"]

    # Employee rollback attempt -> 403
    emp_resp = client.post(
        "/api/v1/models/document-classifier-tfidf-lr/versions/v1.0.0/rollback",
        headers=user_headers(employee),
        json={"target_version": "v1.0.0", "reason": "Unauthorized rollback"},
    )
    assert emp_resp.status_code == 403

    # Admin rollback to v1.0.0 -> 200
    adm_resp = client.post(
        "/api/v1/models/document-classifier-tfidf-lr/versions/v1.0.0/rollback",
        headers=user_headers(admin),
        json={"target_version": "v1.0.0", "reason": "Admin rollback test"},
    )
    assert adm_resp.status_code == 200
    assert adm_resp.json()["is_active"] is True


def test_api_archive_rbac(client: TestClient, db_session: Session, auth_users):
    """Non-admin users cannot archive model versions; Admin succeeds."""
    model_registry_service.ensure_default_models_registered(db_session)
    admin = auth_users["admin"]
    employee = auth_users["employee"]

    classifier = db_session.query(MLModel).filter(MLModel.name == "document-classifier-tfidf-lr").first()
    cand_tag = f"v1.3.0-archive-{uuid.uuid4().hex[:6]}"
    cand = ModelVersion(
        model_id=classifier.id,
        version_tag=cand_tag,
        artifact_uri="models/registry/classifier/v1.0.0",
        framework="scikit-learn",
        approval_status="CANDIDATE",
        is_production=False,
    )
    db_session.add(cand)
    db_session.commit()

    # Employee attempt -> 403
    emp_resp = client.post(
        f"/api/v1/models/document-classifier-tfidf-lr/versions/{cand_tag}/archive",
        headers=user_headers(employee),
    )
    assert emp_resp.status_code == 403

    # Admin attempt -> 200
    adm_resp = client.post(
        f"/api/v1/models/document-classifier-tfidf-lr/versions/{cand_tag}/archive",
        headers=user_headers(admin),
    )
    assert adm_resp.status_code == 200
    assert adm_resp.json()["lifecycle_state"] == "ARCHIVED"


def test_api_train_candidate_rbac(client: TestClient, db_session: Session, auth_users):
    """Training a new candidate model requires Admin permissions."""
    model_registry_service.ensure_default_models_registered(db_session)
    employee = auth_users["employee"]

    emp_resp = client.post(
        "/api/v1/models/train",
        headers=user_headers(employee),
        json={"c_parameter": 1.0, "max_features": 4000},
    )
    assert emp_resp.status_code == 403
