import json
import uuid
from datetime import date, datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.session import get_db
from app.database.base_class import Base
from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.contract import ContractDetails, ContractClause
from app.models.form import FormDetails, FormField
from app.models.validation import ValidationRun, ValidationResult, ValidationStatus, ValidationSeverity
from app.models.review import (
    ReviewQueue,
    ReviewCorrection,
    ReviewHistory,
    ReviewStatus,
    ReviewPriority,
    ReviewActionType,
)
from app.models.audit import AuditLog
from app.core.security import create_access_token, get_password_hash


# Setup in-memory test database for reviews
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def make_auth_headers(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


def create_user(db: Session, username: str, role: UserRole) -> User:
    user = User(
        email=f"{username}@enterprise.org",
        username=username,
        hashed_password=get_password_hash("SecretPass123!"),
        role=role,
        is_active=True,
        is_superuser=(role == UserRole.ADMIN),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_test_doc(db: Session, doc_id: str, filename: str, uploader_id: int, **kwargs) -> Document:
    doc = Document(
        document_id=doc_id,
        filename=filename,
        original_filename=filename,
        file_path=f"/storage/{filename}",
        file_size_bytes=4096,
        file_type="application/pdf",
        file_hash=f"hash_{doc_id}",
        status=kwargs.get("status", DocumentStatus.EXTRACTION_COMPLETED),
        uploader_id=uploader_id,
        ocr_raw_text=kwargs.get("ocr_raw_text", "Sample document OCR text"),
        ocr_page_count=1,
        ocr_confidence=kwargs.get("ocr_confidence", 0.95),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def test_review_queue_permissions(db_session, client):
    """
    Test RBAC enforcement:
    - Admin & Reviewer have access to view and decide.
    - Employee & Auditor are rejected with HTTP 403 Forbidden.
    """
    admin = create_user(db_session, "admin_user", UserRole.ADMIN)
    reviewer = create_user(db_session, "rev_user", UserRole.REVIEWER)
    employee = create_user(db_session, "emp_user", UserRole.EMPLOYEE)
    auditor = create_user(db_session, "aud_user", UserRole.AUDITOR)

    doc = create_test_doc(db_session, "doc_rbac_test", "rbac_test.pdf", admin.id)

    # Enqueue a review item
    rq = ReviewQueue(
        document_id=doc.id,
        priority=ReviewPriority.HIGH,
        reason="Test RBAC permissions",
        status=ReviewStatus.PENDING,
    )
    db_session.add(rq)
    db_session.commit()

    admin_auth = make_auth_headers(admin)
    reviewer_auth = make_auth_headers(reviewer)
    employee_auth = make_auth_headers(employee)
    auditor_auth = make_auth_headers(auditor)

    # 1. View queue
    assert client.get("/api/v1/reviews", headers=admin_auth).status_code == 200
    assert client.get("/api/v1/reviews", headers=reviewer_auth).status_code == 200
    assert client.get("/api/v1/reviews", headers=employee_auth).status_code == 403
    assert client.get("/api/v1/reviews", headers=auditor_auth).status_code == 403

    # 2. View detail
    assert client.get(f"/api/v1/reviews/{rq.id}", headers=admin_auth).status_code == 200
    assert client.get(f"/api/v1/reviews/{rq.id}", headers=reviewer_auth).status_code == 200
    assert client.get(f"/api/v1/reviews/{rq.id}", headers=employee_auth).status_code == 403

    # 3. Decision endpoints (assign, comment)
    assert client.post(f"/api/v1/reviews/{rq.id}/assign", json={"self_assign": True}, headers=employee_auth).status_code == 403
    assert client.post(f"/api/v1/reviews/{rq.id}/comment", json={"comment": "test"}, headers=auditor_auth).status_code == 403


def test_unified_queue_all_three_document_types(db_session, client):
    """
    Test routing for all 3 document types: Invoices, Contracts, and Forms.
    """
    reviewer = create_user(db_session, "reviewer_unified", UserRole.REVIEWER)
    auth = make_auth_headers(reviewer)

    # 1. Invoice with missing required field
    doc_inv = create_test_doc(db_session, "doc_inv_queue", "invoice_missing.pdf", reviewer.id)
    cls_inv = Classification(document_id=doc_inv.id, predicted_type=DocumentType.INVOICE, confidence=0.98, model_version="1.0.0")
    inv = InvoiceDetails(document_id=doc_inv.id, invoice_number=None, vendor_name="Acme Corp", total_amount=500.0)
    db_session.add_all([cls_inv, inv])
    db_session.commit()

    resp_inv = client.post(f"/api/v1/reviews/queue/{doc_inv.document_id}", headers=auth)
    assert resp_inv.status_code == 200
    data_inv = resp_inv.json()
    assert data_inv["document_type"] == "invoice"
    assert data_inv["priority"] == "HIGH"
    assert "invoice_number" in data_inv["reason"]

    # 2. Contract with risky clause
    doc_con = create_test_doc(db_session, "doc_con_queue", "contract_risky.pdf", reviewer.id)
    cls_con = Classification(document_id=doc_con.id, predicted_type=DocumentType.CONTRACT, confidence=0.95, model_version="1.0.0")
    con = ContractDetails(document_id=doc_con.id, contract_title="SLA", parties=json.dumps([{"name": "Client"}, {"name": "Vendor"}]), effective_date=date(2026, 1, 1))
    cl = ContractClause(contract_id=1, clause_type="LIABILITY", clause_text="Unlimited liability clause", risk_level="HIGH", requires_human_attention=True)
    con.clauses = [cl]
    db_session.add_all([cls_con, con])
    db_session.commit()

    resp_con = client.post(f"/api/v1/reviews/queue/{doc_con.document_id}", headers=auth)
    assert resp_con.status_code == 200
    data_con = resp_con.json()
    assert data_con["document_type"] == "contract"
    assert "risk" in data_con["reason"].lower()

    # 3. Form with incomplete status
    doc_form = create_test_doc(db_session, "doc_form_queue", "form_inc.pdf", reviewer.id)
    cls_form = Classification(document_id=doc_form.id, predicted_type=DocumentType.FORM, confidence=0.99, model_version="1.0.0")
    form = FormDetails(document_id=doc_form.id, form_name="Application", completion_status="INCOMPLETE", missing_field_count=2)
    db_session.add_all([cls_form, form])
    db_session.commit()

    resp_form = client.post(f"/api/v1/reviews/queue/{doc_form.document_id}", headers=auth)
    assert resp_form.status_code == 200
    data_form = resp_form.json()
    assert data_form["document_type"] == "form"
    assert data_form["priority"] == "HIGH"
    assert "incomplete" in data_form["reason"].lower()

    # Verify queue listing contains all 3 types
    q_list = client.get("/api/v1/reviews", headers=auth).json()
    assert q_list["total"] == 3
    doc_types = {item["document_type"] for item in q_list["items"]}
    assert doc_types == {"invoice", "contract", "form"}


def test_duplicate_queue_prevention(db_session, client):
    """
    Test duplicate queue item prevention:
    Multiple calls to enqueue the same document must update existing active item without inserting duplicates.
    """
    reviewer = create_user(db_session, "reviewer_dup", UserRole.REVIEWER)
    auth = make_auth_headers(reviewer)

    doc = create_test_doc(db_session, "doc_dup_test", "invoice_dup.pdf", reviewer.id, ocr_confidence=0.50)
    cls = Classification(document_id=doc.id, predicted_type=DocumentType.INVOICE, confidence=0.88, model_version="1.0.0")
    inv = InvoiceDetails(document_id=doc.id, invoice_number="INV-1", vendor_name="Vendor A", total_amount=100.0)
    db_session.add_all([cls, inv])
    db_session.commit()

    # Enqueue first time
    resp1 = client.post(f"/api/v1/reviews/queue/{doc.document_id}", headers=auth)
    assert resp1.status_code == 200
    id1 = resp1.json()["id"]

    # Enqueue second time with additional reason
    resp2 = client.post(
        f"/api/v1/reviews/queue/{doc.document_id}?reason=Secondary+check+triggered",
        headers=auth,
    )
    assert resp2.status_code == 200
    id2 = resp2.json()["id"]

    # Must be the exact same review queue ID
    assert id1 == id2

    # Exactly 1 row in the review_queue table
    count = db_session.query(ReviewQueue).filter(ReviewQueue.document_id == doc.id).count()
    assert count == 1


def test_queue_filters_and_stats(db_session, client):
    """
    Test filtering by document_type, status, priority, and real-time stats aggregation.
    """
    reviewer = create_user(db_session, "reviewer_filter", UserRole.REVIEWER)
    auth = make_auth_headers(reviewer)

    # Seed 3 items with distinct types and priorities
    d1 = create_test_doc(db_session, "doc_stat_1", "inv.pdf", reviewer.id)
    rq1 = ReviewQueue(document_id=d1.id, document_type="invoice", priority=ReviewPriority.CRITICAL, reason="Err", status=ReviewStatus.PENDING, confidence_score=0.7)

    d2 = create_test_doc(db_session, "doc_stat_2", "con.pdf", reviewer.id)
    rq2 = ReviewQueue(document_id=d2.id, document_type="contract", priority=ReviewPriority.MEDIUM, reason="Warn", status=ReviewStatus.IN_REVIEW, assigned_to_id=reviewer.id, confidence_score=0.85)

    d3 = create_test_doc(db_session, "doc_stat_3", "form.pdf", reviewer.id)
    rq3 = ReviewQueue(document_id=d3.id, document_type="form", priority=ReviewPriority.LOW, reason="Note", status=ReviewStatus.APPROVED, confidence_score=0.92)

    db_session.add_all([rq1, rq2, rq3])
    db_session.commit()

    # Test filtering by status
    res_pending = client.get("/api/v1/reviews?status=PENDING", headers=auth).json()
    assert res_pending["total"] == 1
    assert res_pending["items"][0]["id"] == rq1.id

    # Test filtering by priority
    res_crit = client.get("/api/v1/reviews?priority=CRITICAL", headers=auth).json()
    assert res_crit["total"] == 1
    assert res_crit["items"][0]["id"] == rq1.id

    # Test filtering by document_type
    res_con = client.get("/api/v1/reviews?document_type=contract", headers=auth).json()
    assert res_con["total"] == 1
    assert res_con["items"][0]["id"] == rq2.id

    # Test filtering by assigned_to
    res_me = client.get("/api/v1/reviews?assigned_to=me", headers=auth).json()
    assert res_me["total"] == 1
    assert res_me["items"][0]["id"] == rq2.id

    # Test stats endpoint
    stats = client.get("/api/v1/reviews/stats", headers=auth).json()
    assert stats["pending_count"] == 1
    assert stats["in_review_count"] == 1
    assert stats["approved_count"] == 1
    assert stats["critical_priority_count"] == 1
    assert stats["total_active"] == 2


def test_field_correction_valid_and_domain_update(db_session, client):
    """
    Test field correction workflow:
    - Reviewer submits correction with reason
    - Persisted in ReviewCorrection with original & corrected values
    - Underlying domain entity (InvoiceDetails & ExtractedField) is updated
    - Timeline history recorded
    """
    reviewer = create_user(db_session, "reviewer_corr", UserRole.REVIEWER)
    auth = make_auth_headers(reviewer)

    doc = create_test_doc(db_session, "doc_corr_test", "inv_corr.pdf", reviewer.id)
    inv = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-OLD-99",
        vendor_name="Acne Solutions",
        total_amount=100.00,
    )
    db_session.add(inv)

    rq = ReviewQueue(
        document_id=doc.id,
        document_type="invoice",
        priority=ReviewPriority.HIGH,
        reason="OCR typo on vendor name",
        status=ReviewStatus.PENDING,
    )
    db_session.add(rq)
    db_session.commit()

    correction_payload = {
        "field_name": "vendor_name",
        "original_value": "Acne Solutions",
        "corrected_value": "Acme Solutions",
        "reason": "OCR misread 'm' as 'n'",
        "is_training_candidate": True,
    }

    resp = client.post(f"/api/v1/reviews/{rq.id}/correct", json=correction_payload, headers=auth)
    assert resp.status_code == 200
    corr_data = resp.json()

    assert corr_data["field_name"] == "vendor_name"
    assert corr_data["original_value"] == "Acne Solutions"
    assert corr_data["corrected_value"] == "Acme Solutions"
    assert corr_data["reason"] == "OCR misread 'm' as 'n'"
    assert corr_data["reviewer_name"] is not None

    # Verify domain entity was updated
    db_session.refresh(inv)
    assert inv.vendor_name == "Acme Solutions"

    # Verify review status transitioned to IN_REVIEW
    db_session.refresh(rq)
    assert rq.status == ReviewStatus.IN_REVIEW

    # Verify history entry
    hist = db_session.query(ReviewHistory).filter(ReviewHistory.review_id == rq.id).first()
    assert hist is not None
    assert hist.action == ReviewActionType.CORRECTION_SUBMITTED


def test_field_correction_type_validation_defense(db_session, client):
    """
    Test strict correction data type validation defense:
    - Numeric fields must be valid numbers
    - Date fields must be valid ISO dates
    - Email fields must follow valid email syntax
    """
    reviewer = create_user(db_session, "reviewer_type_val", UserRole.REVIEWER)
    auth = make_auth_headers(reviewer)

    doc = create_test_doc(db_session, "doc_type_val", "doc.pdf", reviewer.id)
    rq = ReviewQueue(
        document_id=doc.id,
        document_type="invoice",
        priority=ReviewPriority.MEDIUM,
        reason="Check",
        status=ReviewStatus.PENDING,
    )
    db_session.add(rq)
    db_session.commit()

    # 1. Invalid numeric value for total_amount
    resp_bad_num = client.post(
        f"/api/v1/reviews/{rq.id}/correct",
        json={"field_name": "total_amount", "corrected_value": "NOT_A_NUMBER"},
        headers=auth,
    )
    assert resp_bad_num.status_code == 400
    assert "invalid numeric" in resp_bad_num.json()["detail"].lower()

    # 2. Invalid date format for invoice_date
    resp_bad_date = client.post(
        f"/api/v1/reviews/{rq.id}/correct",
        json={"field_name": "invoice_date", "corrected_value": "05/12/2026"},
        headers=auth,
    )
    assert resp_bad_date.status_code == 400
    assert "yyyy-mm-dd" in resp_bad_date.json()["detail"].lower()

    # 3. Invalid email syntax
    resp_bad_email = client.post(
        f"/api/v1/reviews/{rq.id}/correct",
        json={"field_name": "email", "corrected_value": "not-an-email"},
        headers=auth,
    )
    assert resp_bad_email.status_code == 400
    assert "invalid email" in resp_bad_email.json()["detail"].lower()


def test_approval_resolution_rules_for_critical_errors(db_session, client):
    """
    Test auditable approval resolution rules:
    - When critical validation errors are unresolved, approval is BLOCKED without explicit resolution_notes.
    - When explicit resolution_notes are provided, approval SUCCEEDS and logs override audit event.
    """
    reviewer = create_user(db_session, "reviewer_rules", UserRole.REVIEWER)
    auth = make_auth_headers(reviewer)

    doc = create_test_doc(db_session, "doc_err_res", "inv_bad_math.pdf", reviewer.id)

    # Seed an active validation run with an ERROR
    val_run = ValidationRun(
        run_id="val_run_err_1",
        document_id=doc.id,
        document_type="invoice",
        overall_status="ERROR",
        total_rules=9,
        passed_rules=8,
        warning_rules=0,
        review_required_rules=0,
        error_rules=1,
        requires_review=True,
        is_active=True,
    )
    db_session.add(val_run)

    rq = ReviewQueue(
        document_id=doc.id,
        document_type="invoice",
        priority=ReviewPriority.CRITICAL,
        reason="Validation arithmetic error",
        status=ReviewStatus.IN_REVIEW,
    )
    db_session.add(rq)
    db_session.commit()

    # 1. Attempt approval WITHOUT resolution_notes -> must fail with HTTP 400
    resp_blocked = client.post(
        f"/api/v1/reviews/{rq.id}/approve",
        json={"comments": "Looks okay to me"},
        headers=auth,
    )
    assert resp_blocked.status_code == 400
    assert "unresolved critical validation errors" in resp_blocked.json()["detail"].lower()

    # 2. Attempt approval WITH short/insufficient resolution_notes -> must fail
    resp_short = client.post(
        f"/api/v1/reviews/{rq.id}/approve",
        json={"resolution_notes": "ok"},
        headers=auth,
    )
    assert resp_short.status_code == 400

    # 3. Approve WITH explicit, auditable resolution explanation -> must succeed
    resp_approved = client.post(
        f"/api/v1/reviews/{rq.id}/approve",
        json={
            "comments": "Approved after vendor confirmation",
            "resolution_notes": "Verified vendor rounding discrepancy of $0.08 per attached credit addendum.",
        },
        headers=auth,
    )
    assert resp_approved.status_code == 200
    app_data = resp_approved.json()
    assert app_data["status"] == "APPROVED"
    assert "rounding discrepancy" in app_data["resolution_notes"]

    # Verify document status updated to APPROVED
    db_session.refresh(doc)
    assert doc.status == DocumentStatus.APPROVED

    # Verify history recorded APPROVED_WITH_OVERRIDE
    hist = db_session.query(ReviewHistory).filter(ReviewHistory.review_id == rq.id).first()
    assert hist.action == ReviewActionType.APPROVED_WITH_OVERRIDE

    # Verify audit log
    audit = db_session.query(AuditLog).filter(AuditLog.action == "REVIEW_APPROVED_WITH_OVERRIDE").first()
    assert audit is not None


def test_rejection_requires_detailed_reason(db_session, client):
    """
    Test rejection workflow:
    - Rejection requires non-empty reason (HTTP 422 if omitted or too short).
    - Valid rejection sets REJECTED status on review and document.
    """
    reviewer = create_user(db_session, "reviewer_reject", UserRole.REVIEWER)
    auth = make_auth_headers(reviewer)

    doc = create_test_doc(db_session, "doc_rej_test", "unreadable.pdf", reviewer.id)
    rq = ReviewQueue(
        document_id=doc.id,
        priority=ReviewPriority.HIGH,
        reason="Unreadable scan",
        status=ReviewStatus.PENDING,
    )
    db_session.add(rq)
    db_session.commit()

    # 1. Blank rejection reason -> rejected
    resp_bad = client.post(
        f"/api/v1/reviews/{rq.id}/reject",
        json={"rejection_reason": "   "},
        headers=auth,
    )
    assert resp_bad.status_code == 422

    # 2. Detailed rejection reason -> succeeds
    resp_good = client.post(
        f"/api/v1/reviews/{rq.id}/reject",
        json={
            "rejection_reason": "Document scan is blurry and illegible. Missing signature block on page 2.",
            "comments": "Requested re-upload from vendor.",
        },
        headers=auth,
    )
    assert resp_good.status_code == 200
    rej_data = resp_good.json()
    assert rej_data["status"] == "REJECTED"
    assert "blurry and illegible" in rej_data["rejection_reason"]

    # Verify document status
    db_session.refresh(doc)
    assert doc.status == DocumentStatus.REJECTED

    # Verify audit log
    audit = db_session.query(AuditLog).filter(AuditLog.action == "REVIEW_REJECTED").first()
    assert audit is not None


def test_reviewer_assignment_and_history_audit(db_session, client):
    """
    Test assignment to reviewer, comment addition, and history retrieval.
    """
    reviewer = create_user(db_session, "reviewer_assignee", UserRole.REVIEWER)
    admin = create_user(db_session, "admin_assigner", UserRole.ADMIN)
    auth = make_auth_headers(admin)

    doc = create_test_doc(db_session, "doc_assign_test", "test.pdf", admin.id)
    rq = ReviewQueue(
        document_id=doc.id,
        priority=ReviewPriority.MEDIUM,
        reason="Needs review",
        status=ReviewStatus.PENDING,
    )
    db_session.add(rq)
    db_session.commit()

    # 1. Assign to reviewer
    resp_assign = client.post(
        f"/api/v1/reviews/{rq.id}/assign",
        json={"reviewer_id": reviewer.id},
        headers=auth,
    )
    assert resp_assign.status_code == 200
    assert resp_assign.json()["assigned_to_id"] == reviewer.id
    assert resp_assign.json()["status"] == "IN_REVIEW"

    # 2. Add comment
    resp_comment = client.post(
        f"/api/v1/reviews/{rq.id}/comment",
        json={"comment": "Please verify vendor address on invoice."},
        headers=auth,
    )
    assert resp_comment.status_code == 200

    # 3. Retrieve history
    resp_hist = client.get(f"/api/v1/reviews/{rq.id}/history", headers=auth)
    assert resp_hist.status_code == 200
    history_entries = resp_hist.json()
    assert len(history_entries) >= 2
    actions = [h["action"] for h in history_entries]
    assert "ASSIGNED" in actions
    assert "COMMENT_ADDED" in actions
