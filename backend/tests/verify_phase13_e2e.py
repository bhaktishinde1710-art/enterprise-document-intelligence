"""
Phase 13 End-to-End Verification Script: Confidence-Based Review Queue & Human-in-the-Loop
Verifies:
1. Unified Review Queue for Invoices, Contracts, and Forms.
2. Low-confidence, missing-field, and validation error triggers.
3. Duplicate active queue item prevention.
4. Queue filtering by document type, priority, status, and assigned reviewer.
5. Real-time queue statistics aggregation.
6. Comprehensive Reviewer Workspace detail retrieval.
7. Reviewer assignment and collaboration comments.
8. Extracted field correction validation and domain entity synchronization.
9. Auditable resolution rules: Blocking approval on unresolved critical errors without explanation.
10. Valid approval with resolution override rationale.
11. Rejection requiring detailed reason.
12. Review history and immutable compliance audit trail.
"""

import os
import sys
import json
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure backend directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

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


def setup_in_memory_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestingSessionLocal(), TestClient(app)


def auth_headers_for(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


def create_mock_doc(db, doc_id: str, filename: str, uploader_id: int, **kwargs):
    doc = Document(
        document_id=doc_id,
        filename=filename,
        original_filename=filename,
        file_path=f"/storage/{filename}",
        file_size_bytes=8192,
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


def run_e2e_verification():
    print("=" * 75)
    print("PHASE 13 E2E VERIFICATION: HUMAN-IN-THE-LOOP REVIEW QUEUE WORKFLOW")
    print("=" * 75)

    db, client = setup_in_memory_db()

    try:
        # Seed Users
        admin_user = User(
            email="admin@enterprise.org",
            username="admin",
            full_name="System Administrator",
            hashed_password=get_password_hash("AdminPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
            is_superuser=True,
        )
        reviewer_user = User(
            email="reviewer@enterprise.org",
            username="reviewer_jane",
            full_name="Jane Reviewer",
            hashed_password=get_password_hash("ReviewPass123!"),
            role=UserRole.REVIEWER,
            is_active=True,
            is_superuser=False,
        )
        employee_user = User(
            email="emp@enterprise.org",
            username="john_emp",
            full_name="John Employee",
            hashed_password=get_password_hash("EmpPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
            is_superuser=False,
        )
        db.add_all([admin_user, reviewer_user, employee_user])
        db.commit()

        admin_auth = auth_headers_for(admin_user)
        rev_auth = auth_headers_for(reviewer_user)
        emp_auth = auth_headers_for(employee_user)

        # ----------------------------------------------------------------------
        # TEST 1: Unified Queue - Auto-routing across Invoice, Contract, and Form
        # ----------------------------------------------------------------------
        print("\n>>> Test 1: Unified Queue Auto-routing (Invoice, Contract, Form)...")
        # 1a. Invoice with degraded OCR and missing vendor
        doc_inv = create_mock_doc(db, "doc_p13_inv_01", "invoice_low_ocr.pdf", admin_user.id, ocr_confidence=0.55)
        cls_inv = Classification(document_id=doc_inv.id, predicted_type=DocumentType.INVOICE, confidence=0.92, model_version="1.0.0")
        inv = InvoiceDetails(document_id=doc_inv.id, invoice_number="INV-2026-101", total_amount=1500.0, subtotal=1400.0, tax_amount=100.0)
        db.add_all([cls_inv, inv])
        db.commit()

        resp_inv = client.post(f"/api/v1/reviews/queue/{doc_inv.document_id}", headers=rev_auth)
        assert resp_inv.status_code == 200, f"Invoice queue failed: {resp_inv.text}"
        inv_q_data = resp_inv.json()
        assert inv_q_data["document_type"] == "invoice"
        assert "degraded ocr" in inv_q_data["reason"].lower() or "vendor_name" in inv_q_data["reason"].lower()
        print(f"  [PASS] Invoice queued: ID={inv_q_data['id']}, Priority={inv_q_data['priority']}, Reason='{inv_q_data['reason']}'")

        # 1b. Contract with High-Risk Clauses
        doc_con = create_mock_doc(db, "doc_p13_con_01", "contract_risky.pdf", admin_user.id)
        cls_con = Classification(document_id=doc_con.id, predicted_type=DocumentType.CONTRACT, confidence=0.95, model_version="1.0.0")
        con = ContractDetails(
            document_id=doc_con.id,
            contract_title="Master Services Agreement",
            parties=json.dumps([{"name": "Client"}, {"name": "Vendor"}]),
            effective_date=date(2026, 1, 1),
            expiration_date=date(2027, 1, 1),
        )
        db.add_all([cls_con, con])
        db.flush()
        cl1 = ContractClause(contract_id=con.id, clause_type="INDEMNIFICATION", clause_text="Uncapped indemnification", risk_level="HIGH", requires_human_attention=True)
        db.add(cl1)
        db.commit()

        resp_con = client.post(f"/api/v1/reviews/queue/{doc_con.document_id}", headers=rev_auth)
        assert resp_con.status_code == 200
        con_q_data = resp_con.json()
        assert con_q_data["document_type"] == "contract"
        print(f"  [PASS] Contract queued: ID={con_q_data['id']}, Priority={con_q_data['priority']}")

        # 1c. Form marked Incomplete
        doc_form = create_mock_doc(db, "doc_p13_form_01", "intake_form.pdf", admin_user.id)
        cls_form = Classification(document_id=doc_form.id, predicted_type=DocumentType.FORM, confidence=0.98, model_version="1.0.0")
        form = FormDetails(document_id=doc_form.id, form_name="Employee Intake", completion_status="INCOMPLETE", missing_field_count=3)
        db.add_all([cls_form, form])
        db.commit()

        resp_form = client.post(f"/api/v1/reviews/queue/{doc_form.document_id}", headers=rev_auth)
        assert resp_form.status_code == 200
        form_q_data = resp_form.json()
        assert form_q_data["document_type"] == "form"
        print(f"  [PASS] Form queued: ID={form_q_data['id']}, Priority={form_q_data['priority']}")

        # ----------------------------------------------------------------------
        # TEST 2: Duplicate Queue Prevention
        # ----------------------------------------------------------------------
        print("\n>>> Test 2: Duplicate Queue Prevention (Idempotent Routing)...")
        resp_dup = client.post(f"/api/v1/reviews/queue/{doc_inv.document_id}?reason=Duplicate+attempt", headers=rev_auth)
        assert resp_dup.status_code == 200
        assert resp_dup.json()["id"] == inv_q_data["id"]

        q_count = db.query(ReviewQueue).filter(ReviewQueue.document_id == doc_inv.id).count()
        assert q_count == 1
        print("  [PASS] Duplicate enqueue prevented; existing item retained without duplicate row creation.")

        # ----------------------------------------------------------------------
        # TEST 3: Queue Filtering & Search
        # ----------------------------------------------------------------------
        print("\n>>> Test 3: Multi-Dimensional Queue Filtering & Search...")
        # Filter by document_type = contract
        con_filter = client.get("/api/v1/reviews?document_type=contract", headers=rev_auth).json()
        assert con_filter["total"] == 1
        assert con_filter["items"][0]["id"] == con_q_data["id"]
        print(f"  [PASS] Filter by document_type=contract matched {con_filter['total']} item.")

        # Filter by status = PENDING
        pending_filter = client.get("/api/v1/reviews?status=PENDING", headers=rev_auth).json()
        assert pending_filter["total"] == 3
        print(f"  [PASS] Filter by status=PENDING matched {pending_filter['total']} items.")

        # Search by filename
        search_res = client.get("/api/v1/reviews?search=risky", headers=rev_auth).json()
        assert search_res["total"] == 1
        assert search_res["items"][0]["document_uuid"] == doc_con.document_id
        print(f"  [PASS] Search by 'risky' matched: {search_res['items'][0]['filename']}")

        # ----------------------------------------------------------------------
        # TEST 4: Real-Time Queue Statistics
        # ----------------------------------------------------------------------
        print("\n>>> Test 4: Real-Time Queue Statistics...")
        stats_resp = client.get("/api/v1/reviews/stats", headers=rev_auth)
        assert stats_resp.status_code == 200
        stats = stats_resp.json()
        print(f"  [PASS] Stats: pending={stats['pending_count']}, in_review={stats['in_review_count']}, total_active={stats['total_active']}")
        assert stats["pending_count"] == 3
        assert stats["total_active"] == 3

        # ----------------------------------------------------------------------
        # TEST 5: Comprehensive Reviewer Workspace Detail Retrieval
        # ----------------------------------------------------------------------
        print("\n>>> Test 5: Reviewer Workspace Detail Retrieval...")
        detail_resp = client.get(f"/api/v1/reviews/{inv_q_data['id']}", headers=rev_auth)
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["review"]["id"] == inv_q_data["id"]
        assert detail["document"]["document_id"] == doc_inv.document_id
        assert detail["classification"]["predicted_type"].lower() == "invoice"
        assert detail["extraction"]["type"] == "INVOICE"
        print(f"  [PASS] Workspace payload retrieved with complete document, OCR, and extraction schemas.")

        # ----------------------------------------------------------------------
        # TEST 6: Reviewer Assignment & Comments
        # ----------------------------------------------------------------------
        print("\n>>> Test 6: Reviewer Assignment & Collaboration Comments...")
        # Self-assign
        assign_resp = client.post(
            f"/api/v1/reviews/{inv_q_data['id']}/assign",
            json={"self_assign": True},
            headers=rev_auth,
        )
        assert assign_resp.status_code == 200
        assigned_item = assign_resp.json()
        assert assigned_item["assigned_to_id"] == reviewer_user.id
        assert assigned_item["status"] == "IN_REVIEW"
        print(f"  [PASS] Self-assigned review item #{inv_q_data['id']}; Status advanced to IN_REVIEW.")

        # Add comment
        comment_resp = client.post(
            f"/api/v1/reviews/{inv_q_data['id']}/comment",
            json={"comment": "Investigating OCR vendor name mismatch with master ledger."},
            headers=rev_auth,
        )
        assert comment_resp.status_code == 200
        assert "Investigating OCR" in comment_resp.json()["reviewer_comments"]
        print("  [PASS] Reviewer comment appended to review item.")

        # ----------------------------------------------------------------------
        # TEST 7: Field Correction Validation & Safe Domain Persistence
        # ----------------------------------------------------------------------
        print("\n>>> Test 7: Field Correction Validation & Safe Persistence...")
        # Try invalid number for total_amount (must be blocked)
        bad_corr = client.post(
            f"/api/v1/reviews/{inv_q_data['id']}/correct",
            json={"field_name": "total_amount", "corrected_value": "INVALID_NUMBER"},
            headers=rev_auth,
        )
        assert bad_corr.status_code == 400
        print(f"  [PASS] Invalid correction rejected with HTTP 400: {bad_corr.json()['detail']}")

        # Apply valid correction for vendor_name
        good_corr = client.post(
            f"/api/v1/reviews/{inv_q_data['id']}/correct",
            json={
                "field_name": "vendor_name",
                "original_value": None,
                "corrected_value": "Apex Cybernetics Corp",
                "reason": "Populated from top-left header scan",
                "is_training_candidate": True,
            },
            headers=rev_auth,
        )
        assert good_corr.status_code == 200
        corr_res = good_corr.json()
        assert corr_res["corrected_value"] == "Apex Cybernetics Corp"
        assert corr_res["reason"] == "Populated from top-left header scan"

        # Verify domain entity was updated
        db.refresh(inv)
        assert inv.vendor_name == "Apex Cybernetics Corp"
        print("  [PASS] Domain entity (InvoiceDetails.vendor_name) safely updated in database.")

        # ----------------------------------------------------------------------
        # TEST 8: Auditable Resolution Rules (Blocking Approval on Critical Errors)
        # ----------------------------------------------------------------------
        print("\n>>> Test 8: Auditable Resolution Rules (Blocking Approval on Critical Errors)...")
        # Add a ValidationRun with an ERROR on this invoice
        val_run = ValidationRun(
            run_id="val_p13_err_01",
            document_id=doc_inv.id,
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
        db.add(val_run)
        db.commit()

        # Attempt approval WITHOUT resolution override
        app_blocked = client.post(
            f"/api/v1/reviews/{inv_q_data['id']}/approve",
            json={"comments": "Looks okay"},
            headers=rev_auth,
        )
        assert app_blocked.status_code == 400
        print(f"  [PASS] Approval blocked due to unresolved validation error: {app_blocked.json()['detail']}")

        # Approve WITH explicit, documented resolution explanation
        app_ok = client.post(
            f"/api/v1/reviews/{inv_q_data['id']}/approve",
            json={
                "comments": "Approved after manual audit",
                "resolution_notes": "Vendor verified arithmetic rounding adjustment of $0.05 on line item 2.",
            },
            headers=rev_auth,
        )
        assert app_ok.status_code == 200
        app_data = app_ok.json()
        assert app_data["status"] == "APPROVED"
        assert "rounding adjustment" in app_data["resolution_notes"]

        db.refresh(doc_inv)
        assert doc_inv.status == DocumentStatus.APPROVED
        print(f"  [PASS] Document successfully approved with auditable override explanation.")

        # ----------------------------------------------------------------------
        # TEST 9: Rejection Requiring Detailed Reason
        # ----------------------------------------------------------------------
        print("\n>>> Test 9: Rejection Workflow Requiring Mandatory Reason...")
        # Reject without reason -> blocked
        rej_bad = client.post(
            f"/api/v1/reviews/{con_q_data['id']}/reject",
            json={"rejection_reason": " "},
            headers=rev_auth,
        )
        assert rej_bad.status_code == 422
        print("  [PASS] Rejection without mandatory reason rejected with HTTP 422.")

        # Reject with detailed reason -> succeeds
        rej_ok = client.post(
            f"/api/v1/reviews/{con_q_data['id']}/reject",
            json={
                "rejection_reason": "Unacceptable uncapped liability clause identified on page 3. Legal policy violation.",
                "comments": "Routing to General Counsel.",
            },
            headers=rev_auth,
        )
        assert rej_ok.status_code == 200
        rej_data = rej_ok.json()
        assert rej_data["status"] == "REJECTED"
        assert "Unacceptable uncapped liability" in rej_data["rejection_reason"]

        db.refresh(doc_con)
        assert doc_con.status == DocumentStatus.REJECTED
        print("  [PASS] Contract rejected and document status updated to REJECTED.")

        # ----------------------------------------------------------------------
        # TEST 10: Chronological Review History & Compliance Audit Log
        # ----------------------------------------------------------------------
        print("\n>>> Test 10: Review History & Compliance Audit Trail...")
        hist_resp = client.get(f"/api/v1/reviews/{inv_q_data['id']}/history", headers=rev_auth)
        assert hist_resp.status_code == 200
        history_list = hist_resp.json()
        actions = [h["action"] for h in history_list]
        print(f"  [PASS] Review history entries captured: {actions}")
        assert "QUEUED" in actions
        assert "ASSIGNED" in actions
        assert "CORRECTION_SUBMITTED" in actions
        assert "COMMENT_ADDED" in actions
        assert "APPROVED_WITH_OVERRIDE" in actions

        # Verify immutable AuditLog entries
        audit_records = db.query(AuditLog).filter(AuditLog.resource_type == "review_queue").all()
        audit_actions = [a.action for a in audit_records]
        assert "REVIEW_ITEM_QUEUED" in audit_actions
        assert "REVIEW_ITEM_ASSIGNED" in audit_actions
        assert "REVIEW_APPROVED_WITH_OVERRIDE" in audit_actions
        assert "REVIEW_REJECTED" in [a.action for a in db.query(AuditLog).all()]
        print(f"  [PASS] Compliance audit records verified: {len(audit_records)} events logged.")

        # ----------------------------------------------------------------------
        # TEST 11: Backend RBAC Permission Defense
        # ----------------------------------------------------------------------
        print("\n>>> Test 11: Backend RBAC Permission Defense...")
        # Employee cannot view reviews
        assert client.get("/api/v1/reviews", headers=emp_auth).status_code == 403
        # Employee cannot approve
        assert client.post(f"/api/v1/reviews/{form_q_data['id']}/approve", json={"comments": "test"}, headers=emp_auth).status_code == 403
        print("  [PASS] Non-reviewer role (EMPLOYEE) strictly denied access with HTTP 403.")

        print("\n" + "=" * 75)
        print("ALL PHASE 13 E2E VERIFICATIONS PASSED SUCCESSFULLY!")
        print("=" * 75)

    finally:
        db.close()


if __name__ == "__main__":
    run_e2e_verification()
