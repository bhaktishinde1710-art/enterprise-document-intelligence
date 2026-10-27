import json
import os
import sys
from datetime import date, datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Setup in-memory sqlite
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database.base_class import Base
from app.database.session import get_db
from app.main import app
from app.models.user import User, UserRole
from app.models.document import (
    Document,
    DocumentStatus,
    DocumentType,
    DocumentOCRResult,
)
from app.models.classification import Classification
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.contract import ContractDetails, ContractClause
from app.models.form import FormDetails, FormField
from app.models.validation import ValidationRun, ValidationResult
from app.models.audit import AuditLog
from app.core.security import get_password_hash, create_access_token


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
        ocr_raw_text=kwargs.get("ocr_raw_text", ""),
        ocr_page_count=1,
        ocr_confidence=0.95,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def run_e2e_verification():
    print("=" * 70)
    print("PHASE 12 E2E VERIFICATION: CROSS-DOCUMENT VALIDATION & ERROR DETECTION")
    print("=" * 70)

    db, client = setup_in_memory_db()

    try:
        # Seed Users
        admin_user = User(
            email="admin@enterprise.org",
            username="admin",
            hashed_password=get_password_hash("AdminPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
            is_superuser=True,
        )
        db.add(admin_user)
        db.commit()
        admin_auth = auth_headers_for(admin_user)

        # ----------------------------------------------------------------------
        # TEST 1: Clean Invoice Validation (All Checks PASS)
        # ----------------------------------------------------------------------
        print("\n>>> Test 1: Clean Invoice Validation (PASS)...")
        doc_inv_pass = create_mock_doc(db, "doc_p12_inv_clean", "clean_invoice.pdf", admin_user.id)
        cls_inv1 = Classification(
            document_id=doc_inv_pass.id,
            predicted_type=DocumentType.INVOICE,
            confidence=0.98,
            model_version="1.0.0",
        )
        db.add(cls_inv1)

        inv_clean = InvoiceDetails(
            document_id=doc_inv_pass.id,
            invoice_number="INV-2026-8801",
            vendor_name="Nexus Technologies",
            invoice_date=date(2026, 4, 1),
            due_date=date(2026, 4, 30),
            subtotal=2000.00,
            tax_amount=200.00,
            total_amount=2200.00,
            currency="USD",
        )
        db.add(inv_clean)
        db.flush()

        li1 = InvoiceLineItem(
            invoice_id=inv_clean.id,
            description="Cloud Hosting Services",
            quantity=2.0,
            unit_price=1000.0,
            line_total=2000.0,
        )
        db.add(li1)
        db.commit()

        resp1 = client.post(
            f"/api/documents/{doc_inv_pass.document_id}/validate",
            headers=admin_auth,
        )
        assert resp1.status_code == 200, f"Validation failed: {resp1.text}"
        data1 = resp1.json()

        print(f"  [PASS] Overall Status: {data1['overall_status']}")
        print(f"  [PASS] Total Rules: {data1['total_rules']}, Passed: {data1['passed_rules']}, Errors: {data1['error_rules']}")
        assert data1["overall_status"] == "PASS"
        assert data1["error_rules"] == 0
        assert data1["requires_review"] is False

        # ----------------------------------------------------------------------
        # TEST 2: Invoice Arithmetic Error (Subtotal + Tax != Total)
        # ----------------------------------------------------------------------
        print("\n>>> Test 2: Invoice Arithmetic Discrepancy (ERROR)...")
        doc_inv_err = create_mock_doc(db, "doc_p12_inv_bad_math", "bad_math_inv.pdf", admin_user.id)
        cls_inv2 = Classification(
            document_id=doc_inv_err.id,
            predicted_type=DocumentType.INVOICE,
            confidence=0.97,
            model_version="1.0.0",
        )
        db.add(cls_inv2)

        inv_bad_math = InvoiceDetails(
            document_id=doc_inv_err.id,
            invoice_number="INV-2026-BAD",
            vendor_name="Glitch Corp",
            invoice_date=date(2026, 4, 1),
            subtotal=1000.00,
            tax_amount=100.00,
            total_amount=1500.00,  # 1000 + 100 = 1100 != 1500!
            currency="USD",
        )
        db.add(inv_bad_math)
        db.commit()

        resp2 = client.post(
            f"/api/documents/{doc_inv_err.document_id}/validate",
            headers=admin_auth,
        )
        assert resp2.status_code == 200, f"Validation request failed: {resp2.text}"
        data2 = resp2.json()

        print(f"  [PASS] Overall Status: {data2['overall_status']}")
        print(f"  [PASS] Error Rules: {data2['error_rules']}, Requires Review: {data2['requires_review']}")
        assert data2["overall_status"] == "ERROR"
        assert data2["error_rules"] >= 1
        assert data2["requires_review"] is True

        arith_err = next(r for r in data2["results"] if r["rule_id"] == "INV_ARITH_TOTAL")
        assert arith_err["status"] == "ERROR"
        print(f"  [PASS] Arithmetic Error Message: {arith_err['message']}")

        # Verify document status updated to REVIEW_REQUIRED
        db.refresh(doc_inv_err)
        assert doc_inv_err.status == DocumentStatus.REVIEW_REQUIRED

        # ----------------------------------------------------------------------
        # TEST 3: Credit Note Negative Amount (REVIEW_REQUIRED, Not Fatal)
        # ----------------------------------------------------------------------
        print("\n>>> Test 3: Credit Note Negative Amount (REVIEW_REQUIRED)...")
        doc_credit = create_mock_doc(
            db,
            "doc_p12_credit_note",
            "credit_note_01.pdf",
            admin_user.id,
            ocr_raw_text="CREDIT MEMO # CM-5501\nAdjustment for returned shipment",
        )
        cls_inv3 = Classification(
            document_id=doc_credit.id,
            predicted_type=DocumentType.INVOICE,
            confidence=0.95,
            model_version="1.0.0",
        )
        db.add(cls_inv3)

        inv_credit = InvoiceDetails(
            document_id=doc_credit.id,
            invoice_number="CM-5501",
            vendor_name="Logistics Partner",
            invoice_date=date(2026, 4, 1),
            subtotal=-400.00,
            tax_amount=0.00,
            total_amount=-400.00,
            currency="USD",
        )
        db.add(inv_credit)
        db.commit()

        resp3 = client.post(
            f"/api/documents/{doc_credit.document_id}/validate",
            headers=admin_auth,
        )
        assert resp3.status_code == 200
        data3 = resp3.json()

        neg_rule = next(r for r in data3["results"] if r["rule_id"] == "INV_NON_NEGATIVE")
        print(f"  [PASS] Negative Amount Status: {neg_rule['status']}")
        print(f"  [PASS] Context Message: {neg_rule['message']}")
        assert neg_rule["status"] == "REVIEW_REQUIRED"
        assert "credit note" in neg_rule["message"].lower()

        # ----------------------------------------------------------------------
        # TEST 4: Contract Timeline Chronological Conflict (ERROR)
        # ----------------------------------------------------------------------
        print("\n>>> Test 4: Contract Timeline Chronological Conflict (ERROR)...")
        doc_con_err = create_mock_doc(db, "doc_p12_con_timeline_err", "bad_timeline.pdf", admin_user.id)
        cls_con1 = Classification(
            document_id=doc_con_err.id,
            predicted_type=DocumentType.CONTRACT,
            confidence=0.99,
            model_version="1.0.0",
        )
        db.add(cls_con1)

        con_bad_dates = ContractDetails(
            document_id=doc_con_err.id,
            contract_title="Consulting Framework Agreement",
            parties=json.dumps([{"name": "Client Org", "role": "Client"}, {"name": "Vendor LLC", "role": "Provider"}]),
            effective_date=date(2026, 9, 1),
            expiration_date=date(2026, 3, 1),  # Expiration precedes effective date!
        )
        db.add(con_bad_dates)
        db.commit()

        resp4 = client.post(
            f"/api/documents/{doc_con_err.document_id}/validate",
            headers=admin_auth,
        )
        assert resp4.status_code == 200
        data4 = resp4.json()

        print(f"  [PASS] Overall Status: {data4['overall_status']}")
        assert data4["overall_status"] == "ERROR"
        timeline_rule = next(r for r in data4["results"] if r["rule_id"] == "CON_TIMELINE_ORDER")
        assert timeline_rule["status"] == "ERROR"
        print(f"  [PASS] Timeline Conflict Explanation: {timeline_rule['message']}")

        # ----------------------------------------------------------------------
        # TEST 5: Contract Critical Clauses & High Risk Indicators
        # ----------------------------------------------------------------------
        print("\n>>> Test 5: Contract Critical Clauses & High Risk Indicators...")
        doc_con_risk = create_mock_doc(db, "doc_p12_con_risk", "nda_risky.pdf", admin_user.id)
        cls_con2 = Classification(
            document_id=doc_con_risk.id,
            predicted_type=DocumentType.CONTRACT,
            confidence=0.98,
            model_version="1.0.0",
        )
        db.add(cls_con2)

        con_risk = ContractDetails(
            document_id=doc_con_risk.id,
            contract_title="Non-Disclosure Agreement",
            parties=json.dumps([{"name": "Acme", "role": "Disclosing"}, {"name": "Partner", "role": "Receiving"}]),
            effective_date=date(2026, 1, 1),
            expiration_date=date(2028, 1, 1),
        )
        db.add(con_risk)
        db.flush()

        # Missing TERMINATION; High-Risk CONFIDENTIALITY
        cl_risk = ContractClause(
            contract_id=con_risk.id,
            clause_type="CONFIDENTIALITY",
            clause_text="Disclosing party may audit recipient without notice at any hour.",
            risk_level="HIGH",
            requires_human_attention=True,
            confidence=0.91,
        )
        db.add(cl_risk)
        db.commit()

        resp5 = client.post(
            f"/api/documents/{doc_con_risk.document_id}/validate",
            headers=admin_auth,
        )
        assert resp5.status_code == 200
        data5 = resp5.json()

        crit_clause_rule = next(r for r in data5["results"] if r["rule_id"] == "CON_CRITICAL_CLAUSES")
        risk_ind_rule = next(r for r in data5["results"] if r["rule_id"] == "CON_HIGH_RISK_CLAUSES")

        print(f"  [PASS] Missing Critical Clause Status: {crit_clause_rule['status']}")
        print(f"  [PASS] High-Risk Indicator Status: {risk_ind_rule['status']}")
        assert crit_clause_rule["status"] == "REVIEW_REQUIRED"
        assert risk_ind_rule["status"] == "REVIEW_REQUIRED"
        assert "TERMINATION" in crit_clause_rule["message"]
        assert "informational risk indicator" in risk_ind_rule["message"].lower()

        # ----------------------------------------------------------------------
        # TEST 6: Form Missing Explicitly Required Field (ERROR)
        # ----------------------------------------------------------------------
        print("\n>>> Test 6: Form Missing Explicitly Required Field (ERROR)...")
        doc_form_req = create_mock_doc(db, "doc_p12_form_missing", "app_form.pdf", admin_user.id)
        cls_form1 = Classification(
            document_id=doc_form_req.id,
            predicted_type=DocumentType.FORM,
            confidence=0.99,
            model_version="1.0.0",
        )
        db.add(cls_form1)

        form_missing = FormDetails(
            document_id=doc_form_req.id,
            form_name="Employee Intake Form",
            form_type="REGISTRATION_FORM",
            completion_status="INCOMPLETE",
        )
        db.add(form_missing)
        db.flush()

        f_name = FormField(
            form_id=form_missing.id,
            field_label="Full Name",
            field_value="Jane Smith",
            is_required=True,
            completion_status="FILLED",
        )
        f_email = FormField(
            form_id=form_missing.id,
            field_label="Work Email",
            field_value=None,  # Missing!
            is_required=True,
            completion_status="EMPTY",
        )
        db.add_all([f_name, f_email])
        db.commit()

        resp6 = client.post(
            f"/api/documents/{doc_form_req.document_id}/validate",
            headers=admin_auth,
        )
        assert resp6.status_code == 200
        data6 = resp6.json()

        print(f"  [PASS] Overall Status: {data6['overall_status']}")
        assert data6["overall_status"] == "ERROR"
        req_rule = next(r for r in data6["results"] if r["rule_id"] == "FORM_REQ_FIELDS")
        assert req_rule["status"] == "ERROR"
        assert "Work Email" in req_rule["affected_fields"]
        print(f"  [PASS] Required Fields Error: {req_rule['message']}")

        # ----------------------------------------------------------------------
        # TEST 7: Form Invalid Email & Phone Structural Check
        # ----------------------------------------------------------------------
        print("\n>>> Test 7: Form Invalid Email & Phone Structural Check...")
        doc_form_fmt = create_mock_doc(db, "doc_p12_form_format_err", "survey.pdf", admin_user.id)
        cls_form2 = Classification(
            document_id=doc_form_fmt.id,
            predicted_type=DocumentType.FORM,
            confidence=0.96,
            model_version="1.0.0",
        )
        db.add(cls_form2)

        form_fmt = FormDetails(
            document_id=doc_form_fmt.id,
            form_name="Customer Survey",
            email="not_a_valid_email_string",
            phone="+1-800-555-0199",
            completion_status="COMPLETE",
        )
        db.add(form_fmt)
        db.commit()

        resp7 = client.post(
            f"/api/documents/{doc_form_fmt.document_id}/validate",
            headers=admin_auth,
        )
        assert resp7.status_code == 200
        data7 = resp7.json()

        email_rule = next(r for r in data7["results"] if r["rule_id"] == "FORM_EMAIL_FORMAT")
        phone_rule = next(r for r in data7["results"] if r["rule_id"] == "FORM_PHONE_STRUCT")

        print(f"  [PASS] Email Format Status: {email_rule['status']}")
        print(f"  [PASS] Phone Structural Status: {phone_rule['status']}")
        assert email_rule["status"] == "ERROR"
        assert phone_rule["status"] == "PASS"

        # ----------------------------------------------------------------------
        # TEST 8: Prerequisite & Classification Guard Defense
        # ----------------------------------------------------------------------
        print("\n>>> Test 8: Prerequisite and Classification Guard Defense...")
        # Unextracted document
        doc_unextracted = create_mock_doc(db, "doc_p12_unextracted", "unextracted.pdf", admin_user.id)
        cls_unext = Classification(
            document_id=doc_unextracted.id,
            predicted_type=DocumentType.INVOICE,
            confidence=0.95,
            model_version="1.0.0",
        )
        db.add(cls_unext)
        db.commit()

        resp_unext = client.post(
            f"/api/documents/{doc_unextracted.document_id}/validate",
            headers=admin_auth,
        )
        assert resp_unext.status_code == 400
        print(f"  [PASS] Unextracted doc strictly rejected with HTTP 400:")
        print(f"    Detail: {resp_unext.json()['detail']}")

        # ----------------------------------------------------------------------
        # TEST 9: REST API GET, History Retrieval, Idempotency & Audit Trail
        # ----------------------------------------------------------------------
        print("\n>>> Test 9: REST API GET, History, Idempotency & Audit Trail...")
        # GET latest
        resp_get = client.get(
            f"/api/documents/{doc_inv_pass.document_id}/validation",
            headers=admin_auth,
        )
        assert resp_get.status_code == 200
        get_data = resp_get.json()
        assert get_data["document_id"] == doc_inv_pass.document_id
        assert get_data["overall_status"] == "PASS"
        print(f"  [PASS] GET latest validation returned active run: {get_data['run_id']}")

        # Re-run validation (idempotent new run, preserves historical tracking)
        resp_rerun = client.post(
            f"/api/documents/{doc_inv_pass.document_id}/validate",
            headers=admin_auth,
        )
        assert resp_rerun.status_code == 200

        # GET history
        resp_hist = client.get(
            f"/api/documents/{doc_inv_pass.document_id}/validation/history",
            headers=admin_auth,
        )
        assert resp_hist.status_code == 200
        hist_data = resp_hist.json()
        print(f"  [PASS] Validation history retrieved {hist_data['total_runs']} runs.")
        assert hist_data["total_runs"] >= 2

        # Check only 1 active run in DB
        active_runs_count = db.query(ValidationRun).filter(
            ValidationRun.document_id == doc_inv_pass.id,
            ValidationRun.is_active == True,
        ).count()
        assert active_runs_count == 1
        print(f"  [PASS] DB state has exactly 1 active run for document.")

        # Verify AuditLog entry
        audit = db.query(AuditLog).filter(
            AuditLog.resource_id == doc_inv_pass.document_id,
            AuditLog.action == "VALIDATION_EXECUTION_SUCCESS",
        ).first()
        assert audit is not None
        print(f"  [PASS] Immutable AuditLog verified: action={audit.action}, user_id={audit.user_id}")

        print("\n" + "=" * 70)
        print("ALL PHASE 12 E2E VERIFICATIONS PASSED SUCCESSFULLY!")
        print("=" * 70)

    finally:
        db.close()


if __name__ == "__main__":
    run_e2e_verification()
