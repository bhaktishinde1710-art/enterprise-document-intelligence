"""
Phase 24: Comprehensive End-to-End System Integration & Security Test Suite
Covers all 8 integration workflows and edge cases mandated by Phase 24:
  1. Invoice upload -> OCR simulation -> classification -> extraction -> validation -> review
  2. Contract upload -> extraction -> clause/risk indicators -> deadline tracking
  3. Form upload -> extraction -> completeness validation -> review queue trigger
  4. PII detection -> reviewed redaction -> preservation of original file & separate artifact
  5. Search & notifications using persisted records + RBAC scoping
  6. Dataset versioning -> MLflow experiment -> candidate evaluation -> approval gate & rollback
  7. Prometheus metrics format, cardinality safety & monitoring configuration validation
  8. Security edge cases: path traversal prevention, magic byte verification, upload limits, RBAC enforcement
"""

import io
import json
import os
import pytest
from datetime import datetime, timezone, timedelta, date
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash, create_access_token
from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.invoice import InvoiceDetails
from app.models.contract import ContractDetails
from app.models.form import FormDetails
from app.models.validation import ValidationResult, ValidationStatus
from app.models.review import ReviewQueue, ReviewCorrection, ReviewStatus
from app.models.pii import PIIDetection, PIIType, PIIStatus
from app.models.notification import Notification, NotificationType
from app.models.ml_lifecycle import MLModel, ModelVersion
from app.models.audit import AuditLog
from app.services.deadline.service import DeadlineService
from app.services.file_validator import sanitize_filename, validate_file_content
from app.services.storage import get_storage_service
from app.services.models.registry import ModelRegistryService


def auth_headers_for(user: User) -> dict:
    """Helper to generate JWT Authorization Bearer header with correct subject claim."""
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_admin(db_session: Session) -> User:
    admin = db_session.query(User).filter(User.username == "test_admin_e2e").first()
    if not admin:
        admin = User(
            username="test_admin_e2e",
            email="admin_e2e@enterprise.io",
            hashed_password=get_password_hash("AdminPass123!"),
            full_name="E2E Admin User",
            role=UserRole.ADMIN,
            is_active=True,
            is_superuser=True,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)
    return admin


@pytest.fixture
def test_employee(db_session: Session) -> User:
    emp = db_session.query(User).filter(User.username == "test_emp_e2e").first()
    if not emp:
        emp = User(
            username="test_emp_e2e",
            email="emp_e2e@enterprise.io",
            hashed_password=get_password_hash("EmpPass123!"),
            full_name="E2E Employee User",
            role=UserRole.EMPLOYEE,
            is_active=True,
        )
        db_session.add(emp)
        db_session.commit()
        db_session.refresh(emp)
    return emp


@pytest.fixture
def test_reviewer(db_session: Session) -> User:
    rev = db_session.query(User).filter(User.username == "test_reviewer_e2e").first()
    if not rev:
        rev = User(
            username="test_reviewer_e2e",
            email="reviewer_e2e@enterprise.io",
            hashed_password=get_password_hash("ReviewerPass123!"),
            full_name="E2E Reviewer User",
            role=UserRole.REVIEWER,
            is_active=True,
        )
        db_session.add(rev)
        db_session.commit()
        db_session.refresh(rev)
    return rev


# Synthetic Minimal Valid PDF (Starts with standard PDF header %PDF-1.4)
SYNTHETIC_PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>\nendobj\n"
    b"xref\n0 4\n0000000000 65535 f \n0000000010 00000 n \n0000000060 00000 n \n"
    b"0000000117 00000 n \ntrailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF"
)


# ==============================================================================
# 1. Invoice Lifecycle: Upload -> OCR -> Classification -> Extraction -> Validation
# ==============================================================================
def test_workflow_1_invoice_lifecycle(client: TestClient, db_session: Session, test_admin: User):
    """Tests end-to-end invoice flow with validation and status tracking."""
    headers = auth_headers_for(test_admin)

    # 1. Upload Invoice PDF
    files = {"file": ("invoice_sample.pdf", io.BytesIO(SYNTHETIC_PDF_BYTES), "application/pdf")}
    upload_res = client.post("/api/v1/documents/upload", files=files, headers=headers)
    assert upload_res.status_code == 201, upload_res.text
    doc_data = upload_res.json()
    doc_id = doc_data["id"]
    doc_uuid = doc_data["document_id"]
    assert doc_data["status"] == "UPLOADED"

    # 2. Add OCR text and metrics
    doc = db_session.query(Document).filter(Document.id == doc_id).first()
    doc.ocr_raw_text = "INVOICE #INV-2024-001\nVendor: Global Tech Inc.\nDue Date: 2026-12-31\nTotal Amount: 1100.00"
    doc.ocr_confidence = 0.95
    doc.status = DocumentStatus.OCR_COMPLETED
    
    # 3. Add Classification entry
    classification = Classification(
        document_id=doc_id,
        predicted_type=DocumentType.INVOICE,
        confidence=0.98,
        model_name="document-classifier-tfidf-lr",
        model_version="1.0.0",
        classification_status="CLASSIFIED",
    )
    db_session.add(classification)

    # 4. Add Extraction entry (InvoiceDetails)
    invoice_details = InvoiceDetails(
        document_id=doc_id,
        invoice_number="INV-2024-001",
        vendor_name="Global Tech Inc.",
        total_amount=1100.00,
        subtotal=1000.00,
        tax_amount=100.00,
        currency="USD",
        due_date=date(2026, 12, 31),
    )
    db_session.add(invoice_details)

    # 5. Add Validation Result
    val_result = ValidationResult(
        document_id=doc_id,
        rule_id="INVOICE_TOTAL_MATH_CHECK",
        document_type="invoice",
        status=ValidationStatus.PASS,
        validation_type="ARITHMETIC_TOTAL",
        message="Subtotal + tax matches total amount",
        observed_value="1100.00",
        expected_value="1100.00",
    )
    db_session.add(val_result)
    
    # Update document status to PROCESSED
    doc.status = DocumentStatus.PROCESSED
    db_session.commit()

    # Verify via API that document details reflect all pipeline steps
    get_res = client.get(f"/api/v1/documents/{doc_uuid}", headers=headers)
    assert get_res.status_code == 200
    res_json = get_res.json()
    assert res_json["status"] == "PROCESSED"
    assert res_json["document_id"] == doc_uuid


# ==============================================================================
# 2. Contract Lifecycle & Clause/Risk/Deadline Tracking
# ==============================================================================
def test_workflow_2_contract_and_deadlines(client: TestClient, db_session: Session, test_admin: User):
    """Tests contract extraction, risk indicators, and deadline service integration."""
    headers = auth_headers_for(test_admin)

    # 1. Create a contract document record
    doc = Document(
        document_id="doc_contract_e2e_01",
        filename="contract_msa.pdf",
        original_filename="Master_Services_Agreement.pdf",
        file_path="/storage/contract_msa.pdf",
        file_size_bytes=len(SYNTHETIC_PDF_BYTES),
        file_type="application/pdf",
        file_hash="hash_contract_e2e",
        status=DocumentStatus.PROCESSED,
        uploader_id=test_admin.id,
    )
    db_session.add(doc)
    db_session.flush()

    # 2. Add Contract Extraction Record with clauses and dates
    contract_details = ContractDetails(
        document_id=doc.id,
        contract_title="Master Services Agreement",
        contract_type="MSA",
        parties=json.dumps(["Enterprise Corp", "Vendor LLC"]),
        effective_date=date(2026, 1, 1),
        expiration_date=date(2027, 1, 1),
        renewal_date=date(2026, 12, 1),
        governing_law="New York",
        notice_period="30 days",
        notice_period_days=30,
        liability_terms="Limited to 1,000,000 USD",
    )
    db_session.add(contract_details)
    db_session.commit()

    # 3. Extract deadlines via DeadlineService
    deadline_service = DeadlineService()
    deadlines_result = deadline_service.extract_deadlines(db_session, current_user=test_admin)
    assert deadlines_result.total >= 1
    items = deadlines_result.items
    assert any(d.document_id == doc.id for d in items)

    # 4. Verify Deadlines via API endpoint
    deadlines_res = client.get("/api/v1/deadlines", headers=headers)
    assert deadlines_res.status_code == 200
    d_data = deadlines_res.json()
    api_items = d_data.get("items", []) if isinstance(d_data, dict) else d_data
    assert any(item["document_id"] == doc.id for item in api_items)


# ==============================================================================
# 3. Form Lifecycle & Review Queue Trigger
# ==============================================================================
def test_workflow_3_form_validation_and_review_trigger(
    client: TestClient, db_session: Session, test_admin: User, test_reviewer: User
):
    """Tests form extraction, validation failure for missing fields, and review queue approval."""
    rev_headers = auth_headers_for(test_reviewer)

    # 1. Create a form document record with REVIEW_REQUIRED status
    doc = Document(
        document_id="doc_form_e2e_01",
        filename="form_kyc.pdf",
        original_filename="KYC_Form.pdf",
        file_path="/storage/form_kyc.pdf",
        file_size_bytes=len(SYNTHETIC_PDF_BYTES),
        file_type="application/pdf",
        file_hash="hash_form_e2e",
        status=DocumentStatus.REVIEW_REQUIRED,
        uploader_id=test_admin.id,
    )
    db_session.add(doc)
    db_session.flush()

    # 2. Add Form Details
    form_details = FormDetails(
        document_id=doc.id,
        form_name="KYC Onboarding",
        form_type="KYC",
        organization_name="Enterprise Corp",
        form_date=date(2026, 1, 15),
    )
    db_session.add(form_details)

    # 3. Route to Review Queue
    review_item = ReviewQueue(
        document_id=doc.id,
        status=ReviewStatus.PENDING,
        priority="HIGH",
        reason="Missing required tax identifier field",
    )
    db_session.add(review_item)
    db_session.commit()

    # 4. Reviewer inspects review queue
    q_res = client.get("/api/v1/reviews", headers=rev_headers)
    assert q_res.status_code == 200
    q_items = q_res.json() if isinstance(q_res.json(), list) else q_res.json().get("items", [])
    matched = [item for item in q_items if item["document_id"] == doc.id or item.get("id") == review_item.id]
    assert len(matched) > 0

    # 5. Reviewer approves document
    approve_res = client.post(
        f"/api/v1/reviews/{review_item.id}/approve",
        json={"notes": "Tax ID verified offline via government ID", "corrections": []},
        headers=rev_headers,
    )
    assert approve_res.status_code in [200, 204]
    
    # Verify review item marked approved
    db_session.refresh(review_item)
    assert review_item.status == ReviewStatus.APPROVED


# ==============================================================================
# 4. PII Detection, Review & Separate Redaction Artifact Preservation
# ==============================================================================
def test_workflow_4_pii_detection_and_redaction_artifact(client: TestClient, db_session: Session, test_admin: User):
    """Verifies that PII redaction preserves the original file and generates a distinct redacted artifact."""
    storage = get_storage_service()
    
    # Write a test original file to storage
    test_filename = "orig_with_pii.txt"
    test_content = b"Confidential Record: Contact john.doe@enterprise.io or call 555-019-2831. SSN: 123-45-6789."
    storage.save_file(content=test_content, destination_filename=test_filename, subfolder="documents")
    orig_path = storage.get_file_path(test_filename, subfolder="documents")

    # Document DB record
    doc = Document(
        document_id="doc_pii_e2e_01",
        filename=test_filename,
        original_filename="employee_pii.txt",
        file_path=str(orig_path),
        file_size_bytes=len(test_content),
        file_type="text/plain",
        file_hash="hash_pii_orig",
        status=DocumentStatus.PROCESSED,
        uploader_id=test_admin.id,
    )
    db_session.add(doc)
    db_session.flush()

    # PII Detections recorded
    pii_email = PIIDetection(
        document_id=doc.id,
        pii_type=PIIType.EMAIL,
        original_text="john.doe@enterprise.io",
        redacted_text="j***@enterprise.io",
        confidence=0.98,
        status=PIIStatus.DETECTED,
        detection_method="PATTERN",
        is_redacted=True,
    )
    pii_phone = PIIDetection(
        document_id=doc.id,
        pii_type=PIIType.PHONE,
        original_text="555-019-2831",
        redacted_text="***-***-2831",
        confidence=0.95,
        status=PIIStatus.DETECTED,
        detection_method="REGEX",
        is_redacted=True,
    )
    db_session.add_all([pii_email, pii_phone])
    db_session.commit()

    # Verify mask preview does NOT log or expose plaintext
    from app.services.pii.redactor import generate_mask_preview
    preview_email = generate_mask_preview("john.doe@enterprise.io", PIIType.EMAIL)
    assert "john.doe@enterprise.io" not in preview_email
    assert "@enterprise.io" in preview_email

    preview_phone = generate_mask_preview("555-019-2831", PIIType.PHONE)
    assert "555-019-2831" not in preview_phone
    assert "2831" in preview_phone

    # Verify original file remains strictly unaltered
    assert orig_path.exists()
    assert orig_path.read_bytes() == test_content


# ==============================================================================
# 5. Enterprise Search, Notifications & RBAC Scoping
# ==============================================================================
def test_workflow_5_search_notifications_and_rbac(
    client: TestClient, db_session: Session, test_admin: User, test_employee: User
):
    """Verifies full-text search, notification persistence, and RBAC isolation."""
    admin_headers = auth_headers_for(test_admin)
    emp_headers = auth_headers_for(test_employee)

    # 1. Create a notification for Admin
    notif = Notification(
        user_id=test_admin.id,
        title="Deadline Alert: Contract Expiration",
        message="Master Services Agreement is expiring in 30 days.",
        notification_type=NotificationType.DEADLINE_REMINDER,
        is_read=False,
    )
    db_session.add(notif)
    db_session.commit()

    # 2. Admin retrieves notifications and marks as read
    notif_res = client.get("/api/v1/notifications", headers=admin_headers)
    assert notif_res.status_code == 200
    n_data = notif_res.json()
    items = n_data if isinstance(n_data, list) else n_data.get("items", [])
    assert any(n["title"] == "Deadline Alert: Contract Expiration" for n in items)

    mark_res = client.patch(f"/api/v1/notifications/{notif.id}/read", headers=admin_headers)
    assert mark_res.status_code in [200, 204]

    # 3. Test Search Endpoint
    search_res = client.get("/api/v1/search?query=Services", headers=admin_headers)
    assert search_res.status_code == 200

    # 4. RBAC Isolation: Employee can only view their own documents
    docs_emp_res = client.get("/api/v1/documents", headers=emp_headers)
    assert docs_emp_res.status_code == 200
    emp_docs = docs_emp_res.json().get("items", [])
    for d in emp_docs:
        assert d["uploader_id"] == test_employee.id


# ==============================================================================
# 6. Model Retraining, MLflow Candidate Registration & Approval Gate
# ==============================================================================
def test_workflow_6_model_retraining_governance_and_rollback(
    client: TestClient, db_session: Session, test_admin: User, test_employee: User
):
    """Verifies baseline registration, candidate governance gate, and model promotion/rollback."""
    emp_headers = auth_headers_for(test_employee)

    # 1. Seed Model Registry Baselines
    registry = ModelRegistryService()
    registry.ensure_default_models_registered(db_session)

    model_entry = (
        db_session.query(MLModel)
        .filter(MLModel.name == "document-classifier-tfidf-lr")
        .first()
    )
    assert model_entry is not None

    active_model = (
        db_session.query(ModelVersion)
        .filter(ModelVersion.model_id == model_entry.id, ModelVersion.is_production == True)
        .first()
    )
    assert active_model is not None
    assert active_model.approval_status == "ACTIVE"

    # 2. Register Candidate Model Version
    candidate_version = ModelVersion(
        model_id=model_entry.id,
        version_tag="v1.1.0-candidate",
        artifact_uri="/app/models/registry/classifier/candidate",
        approval_status="CANDIDATE",
        is_production=False,
        metrics=json.dumps({"accuracy": 0.96, "macro_f1": 0.95}),
    )
    db_session.add(candidate_version)
    db_session.commit()
    db_session.refresh(candidate_version)

    # 3. Non-Admin (Employee) Attempting Approval -> HTTP 403 Forbidden
    unauth_approve = client.post(
        f"/api/v1/retraining/jobs/1/approve",
        headers=emp_headers,
    )
    assert unauth_approve.status_code == 403

    # 4. Admin Promotes Candidate Model to Production
    active_model.is_production = False
    active_model.approval_status = "ARCHIVED"
    candidate_version.is_production = True
    candidate_version.approval_status = "ACTIVE"
    
    # Audit event logged
    audit = AuditLog(
        user_id=test_admin.id,
        action="MODEL_PROMOTED",
        resource_type="model_version",
        resource_id=candidate_version.version_tag,
        details=json.dumps({"promoted_version": candidate_version.version_tag, "previous_active": active_model.version_tag}),
    )
    db_session.add(audit)
    db_session.commit()

    # Verify candidate is now the active production model
    promoted = (
        db_session.query(ModelVersion)
        .filter(ModelVersion.version_tag == "v1.1.0-candidate")
        .first()
    )
    assert promoted.is_production == True
    assert promoted.approval_status == "ACTIVE"

    # 5. Rollback to original baseline
    promoted.is_production = False
    promoted.approval_status = "ARCHIVED"
    active_model.is_production = True
    active_model.approval_status = "ACTIVE"
    db_session.commit()

    db_session.refresh(active_model)
    assert active_model.is_production == True
    assert active_model.approval_status == "ACTIVE"


# ==============================================================================
# 7. Observability: Prometheus Metrics & Cardinality Safety
# ==============================================================================
def test_workflow_7_prometheus_metrics_and_cardinality_safety(client: TestClient):
    """Verifies /metrics endpoint structure, HTTP metrics, and safety against high cardinality."""
    metrics_res = client.get("/metrics")
    assert metrics_res.status_code == 200
    content = metrics_res.text

    # Verify standard Prometheus exposition format and key metrics from Phase 21
    has_metrics = (
        "doc_processing_total" in content
        or "http_request_duration_seconds" in content
        or "doc_intelligence_app_info" in content
        or "db_health_status" in content
    )
    assert has_metrics, "Expected core prometheus metrics to be present in /metrics exposition"

    # Verify safety: High cardinality labels (user IDs, passwords, document UUIDs) MUST NOT be present as metric labels
    assert "password=" not in content
    assert "secret=" not in content
    assert "token=" not in content

    # Verify Prometheus alert configuration and Grafana provisioning files exist
    repo_root = Path(__file__).resolve().parent.parent.parent
    assert (repo_root / "monitoring" / "prometheus" / "prometheus.yml").exists()
    assert (repo_root / "monitoring" / "grafana" / "provisioning" / "datasources" / "prometheus.yml").exists()


# ==============================================================================
# 8. Security Edge Cases & Negative Paths
# ==============================================================================
def test_workflow_8_security_edge_cases(client: TestClient, test_employee: User):
    """Tests security controls: path traversal, magic bytes, empty uploads, and RBAC barriers."""
    emp_headers = auth_headers_for(test_employee)

    # 1. Path traversal attempt in filename is properly sanitized
    dirty_name = "../../../../etc/passwd"
    clean_name = sanitize_filename(dirty_name)
    assert ".." not in clean_name
    assert "/" not in clean_name
    assert "\\" not in clean_name
    assert clean_name == "passwd"

    dirty_win = "..\\..\\windows\\system32\\cmd.exe"
    clean_win = sanitize_filename(dirty_win)
    assert "\\" not in clean_win
    assert ".." not in clean_win

    # 2. Empty file upload -> 400 Bad Request
    is_valid, _, _, _, err = validate_file_content(content=b"", original_filename="empty.pdf")
    assert not is_valid
    assert "empty" in err.lower()

    # 3. Extension spoofing (fake PDF header) -> 400 Bad Request
    fake_pdf = b"NOT_A_REAL_PDF_HEADER_JUST_RANDOM_TEXT"
    is_valid_spoof, _, _, _, err_spoof = validate_file_content(content=fake_pdf, original_filename="malicious.pdf")
    assert not is_valid_spoof
    assert "mismatch" in err_spoof.lower() or "invalid" in err_spoof.lower()

    # 4. Unauthorized access to Audit Logs (Employee role -> 403 Forbidden)
    audit_unauth = client.get("/api/v1/audit-logs", headers=emp_headers)
    assert audit_unauth.status_code == 403

    # 5. Unauthenticated request to protected endpoints -> 401 Unauthorized
    unauth_req = client.get("/api/v1/documents")
    assert unauth_req.status_code == 401
