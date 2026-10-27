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
    DocumentLayout,
)
from app.models.classification import Classification
from app.models.form import FormDetails, FormField
from app.models.extraction import ExtractedField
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
    return TestingSessionLocal(), client_factory()


def client_factory():
    return TestClient(app)


def auth_headers_for(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


def create_mock_ocr_results(db, doc_id: int, lines: list):
    for idx, text in enumerate(lines):
        ocr_row = DocumentOCRResult(
            document_id=doc_id,
            page_number=1,
            text=text,
            confidence=0.95,
            bounding_box=json.dumps([idx * 30.0, 50.0, (idx + 1) * 30.0, 850.0]),
        )
        db.add(ocr_row)
    db.commit()


def run_e2e_verification():
    print("=" * 70)
    print("PHASE 11 E2E VERIFICATION: FORM INFORMATION EXTRACTION ENGINE")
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

        reviewer_user = User(
            email="reviewer@enterprise.org",
            username="reviewer",
            hashed_password=get_password_hash("ReviewerPass123!"),
            role=UserRole.REVIEWER,
            is_active=True,
        )
        db.add(reviewer_user)
        db.commit()

        admin_auth = auth_headers_for(admin_user)

        # ----------------------------------------------------------------------
        # TEST 1: Standard Employee Registration Form (COMPLETE status)
        # ----------------------------------------------------------------------
        print("\n>>> Test 1: Standard Registration Form Extraction (COMPLETE)...")
        reg_lines = [
            "STATE EMPLOYEE REGISTRATION FORM",
            "Form Number: REG-2026-9021",
            "Organization: State Department of Licensing",
            "Form Date: 2026-04-15",
            "Submission Deadline: 2026-05-31",
            "Reference Number: REF-APP-88410",
            "Full Name*: Eleanor Vance",
            "Email Address*: eleanor.vance@state.gov",
            "Phone Number*: +1-555-0199",
            "Department: Regulatory Affairs",
            "Designation: Chief Inspector",
            "Address: 400 Capitol Way, Suite 100, Olympia, WA 98501",
            "[X] Background Check Acknowledged",
            "[X] Ethics Oath Signed",
        ]
        doc_reg = Document(
            document_id="doc_p11_reg_001",
            filename="registration_form.pdf",
            original_filename="registration_form.pdf",
            file_path="/storage/registration_form.pdf",
            file_size_bytes=10240,
            file_type="application/pdf",
            file_hash="hash_reg_001",
            status=DocumentStatus.CLASSIFIED,
            uploader_id=admin_user.id,
            ocr_raw_text="\n".join(reg_lines),
            ocr_page_count=1,
            ocr_confidence=0.96,
        )
        db.add(doc_reg)
        db.commit()

        cls_reg = Classification(
            document_id=doc_reg.id,
            predicted_type=DocumentType.FORM,
            confidence=0.98,
            probabilities=json.dumps({"FORM": 0.98, "INVOICE": 0.01, "CONTRACT": 0.01}),
            model_name="document-classifier-tfidf-lr",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(cls_reg)
        db.commit()
        create_mock_ocr_results(db, doc_reg.id, reg_lines)

        resp1 = client.post(
            f"/api/documents/{doc_reg.document_id}/extract/form",
            headers=admin_auth,
        )
        assert resp1.status_code == 200, f"Extraction failed: {resp1.text}"
        data1 = resp1.json()

        print(f"  [PASS] Form Name: {data1['form_details']['form_name']}")
        print(f"  [PASS] Form Number: {data1['form_details']['form_number']}")
        print(f"  [PASS] Form Type: {data1['form_details']['form_type']}")
        print(f"  [PASS] Person Name: {data1['form_details']['person_name']}")
        print(f"  [PASS] Email: {data1['form_details']['email']}")
        print(f"  [PASS] Completion Status: {data1['completion_status']}")
        print(f"  [PASS] Overall Confidence: {data1['overall_confidence'] * 100:.1f}%")
        print(f"  [PASS] Structured Fields Count: {len(data1['structured_fields'])}")
        print(f"  [PASS] Requires Review: {data1['requires_review']}")

        assert data1["completion_status"] == "COMPLETE"
        assert data1["requires_review"] is False
        assert data1["form_details"]["person_name"] == "Eleanor Vance"
        assert data1["form_details"]["form_number"] == "REG-2026-9021"
        assert data1["form_details"]["form_date"] == "2026-04-15"
        assert data1["form_details"]["submission_deadline"] == "2026-05-31"

        # ----------------------------------------------------------------------
        # TEST 2: Form with Missing Required Fields (INCOMPLETE status)
        # ----------------------------------------------------------------------
        print("\n>>> Test 2: Form with Missing Required Fields (INCOMPLETE)...")
        missing_lines = [
            "MEMBERSHIP APPLICATION FORM",
            "Form No: MEM-2026-44",
            "Organization: Tech Alliance",
            "Full Name*: Thomas Anderson",
            "Email Address*: ",
            "Phone Number (Required): ________________",
            "Company: Nebuchadnezzar Systems",
        ]
        doc_missing = Document(
            document_id="doc_p11_missing_002",
            filename="missing_req.pdf",
            original_filename="missing_req.pdf",
            file_path="/storage/missing_req.pdf",
            file_size_bytes=8192,
            file_type="application/pdf",
            file_hash="hash_missing_002",
            status=DocumentStatus.CLASSIFIED,
            uploader_id=admin_user.id,
            ocr_raw_text="\n".join(missing_lines),
            ocr_page_count=1,
            ocr_confidence=0.92,
        )
        db.add(doc_missing)
        db.commit()

        cls_missing = Classification(
            document_id=doc_missing.id,
            predicted_type=DocumentType.FORM,
            confidence=0.96,
            probabilities=json.dumps({"FORM": 0.96, "INVOICE": 0.02, "CONTRACT": 0.02}),
            model_name="document-classifier-tfidf-lr",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(cls_missing)
        db.commit()
        create_mock_ocr_results(db, doc_missing.id, missing_lines)

        resp2 = client.post(
            f"/api/documents/{doc_missing.document_id}/extract/form",
            headers=admin_auth,
        )
        assert resp2.status_code == 200, f"Extraction failed: {resp2.text}"
        data2 = resp2.json()

        print(f"  [PASS] Completion Status: {data2['completion_status']}")
        print(f"  [PASS] Missing Fields: {data2['missing_fields']}")
        print(f"  [PASS] Requires Review: {data2['requires_review']}")
        print(f"  [PASS] Review Reasons: {data2['review_reasons']}")

        assert data2["completion_status"] == "INCOMPLETE"
        assert data2["requires_review"] is True
        assert any("email address" in m.lower() for m in data2["missing_fields"])
        assert any("phone number" in m.lower() for m in data2["missing_fields"])

        # ----------------------------------------------------------------------
        # TEST 3: Multi-line Address & Checkbox Options
        # ----------------------------------------------------------------------
        print("\n>>> Test 3: Multi-line Address and Checkbox Options...")
        addr_lines = [
            "CLIENT INTAKE FORM",
            "Form ID: CLI-9921",
            "Client Name: Bruce Wayne",
            "Address: 1007 Mountain Drive",
            "Suite 500",
            "Gotham, NJ 07101",
            "[X] Standard Service    [ ] Expedited Service",
            "[✓] Digital Delivery Agreed",
        ]
        doc_addr = Document(
            document_id="doc_p11_addr_003",
            filename="client_form.pdf",
            original_filename="client_form.pdf",
            file_path="/storage/client_form.pdf",
            file_size_bytes=9000,
            file_type="application/pdf",
            file_hash="hash_addr_003",
            status=DocumentStatus.CLASSIFIED,
            uploader_id=admin_user.id,
            ocr_raw_text="\n".join(addr_lines),
            ocr_page_count=1,
            ocr_confidence=0.95,
        )
        db.add(doc_addr)
        db.commit()

        cls_addr = Classification(
            document_id=doc_addr.id,
            predicted_type=DocumentType.FORM,
            confidence=0.97,
            probabilities=json.dumps({"FORM": 0.97, "INVOICE": 0.02, "CONTRACT": 0.01}),
            model_name="document-classifier-tfidf-lr",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(cls_addr)
        db.commit()
        create_mock_ocr_results(db, doc_addr.id, addr_lines)

        resp3 = client.post(
            f"/api/documents/{doc_addr.document_id}/extract/form",
            headers=admin_auth,
        )
        assert resp3.status_code == 200, f"Extraction failed: {resp3.text}"
        data3 = resp3.json()

        print(f"  [PASS] Address: {data3['form_details']['address']}")
        assert "1007 Mountain Drive" in data3["form_details"]["address"]
        assert "Gotham, NJ 07101" in data3["form_details"]["address"]

        # Check checkboxes
        cb_fields = {sf["field_label"].lower(): sf["field_value"] for sf in data3["structured_fields"]}
        print(f"  [PASS] Parsed Checkbox Options: {cb_fields}")
        assert "digital delivery agreed" in cb_fields
        assert cb_fields["digital delivery agreed"] == "Yes"

        # ----------------------------------------------------------------------
        # TEST 4: Ambiguous Date Format Handling
        # ----------------------------------------------------------------------
        print("\n>>> Test 4: Ambiguous Date Format Handling...")
        ambig_lines = [
            "FEEDBACK AND EVALUATION FORM",
            "Form Date: 05/06/2026",
            "Reviewer Name: Clark Kent",
            "Department: Media Relations",
        ]
        doc_ambig = Document(
            document_id="doc_p11_ambig_004",
            filename="feedback_ambig.pdf",
            original_filename="feedback_ambig.pdf",
            file_path="/storage/feedback_ambig.pdf",
            file_size_bytes=6000,
            file_type="application/pdf",
            file_hash="hash_ambig_004",
            status=DocumentStatus.CLASSIFIED,
            uploader_id=admin_user.id,
            ocr_raw_text="\n".join(ambig_lines),
            ocr_page_count=1,
            ocr_confidence=0.92,
        )
        db.add(doc_ambig)
        db.commit()

        cls_ambig = Classification(
            document_id=doc_ambig.id,
            predicted_type=DocumentType.FORM,
            confidence=0.95,
            probabilities=json.dumps({"FORM": 0.95, "INVOICE": 0.03, "CONTRACT": 0.02}),
            model_name="document-classifier-tfidf-lr",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(cls_ambig)
        db.commit()
        create_mock_ocr_results(db, doc_ambig.id, ambig_lines)

        resp4 = client.post(
            f"/api/documents/{doc_ambig.document_id}/extract/form",
            headers=admin_auth,
        )
        assert resp4.status_code == 200, f"Extraction failed: {resp4.text}"
        data4 = resp4.json()

        print(f"  [PASS] Completion Status: {data4['completion_status']}")
        print(f"  [PASS] Extraction Warnings: {data4['extraction_warnings']}")
        print(f"  [PASS] Preserved Raw Date Value: {data4['form_details']['form_date']}")

        assert any("Ambiguous date format" in w for w in data4["extraction_warnings"])
        assert data4["completion_status"] == "NEEDS_REVIEW"
        assert data4["requires_review"] is True

        # ----------------------------------------------------------------------
        # TEST 5: Degraded / Unreadable OCR Handling (UNREADABLE status)
        # ----------------------------------------------------------------------
        print("\n>>> Test 5: Degraded / Unreadable OCR Form (UNREADABLE)...")
        unreadable_lines = [
            "SECURITY CLEARANCE FORM",
            "Applicant Name: Bruce Wayne",
            "National ID Number: [unreadable]",
            "Security Clearance Code: ???",
        ]
        doc_unread = Document(
            document_id="doc_p11_unread_005",
            filename="degraded_form.pdf",
            original_filename="degraded_form.pdf",
            file_path="/storage/degraded_form.pdf",
            file_size_bytes=5500,
            file_type="application/pdf",
            file_hash="hash_unread_005",
            status=DocumentStatus.CLASSIFIED,
            uploader_id=admin_user.id,
            ocr_raw_text="\n".join(unreadable_lines),
            ocr_page_count=1,
            ocr_confidence=0.55,
        )
        db.add(doc_unread)
        db.commit()

        cls_unread = Classification(
            document_id=doc_unread.id,
            predicted_type=DocumentType.FORM,
            confidence=0.91,
            probabilities=json.dumps({"FORM": 0.91, "INVOICE": 0.05, "CONTRACT": 0.04}),
            model_name="document-classifier-tfidf-lr",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(cls_unread)
        db.commit()

        # Add OCR rows with low confidence
        for idx, text in enumerate(unreadable_lines):
            c = 0.35 if "[unreadable]" in text or "???" in text else 0.90
            ocr_row = DocumentOCRResult(
                document_id=doc_unread.id,
                page_number=1,
                text=text,
                confidence=c,
                bounding_box=json.dumps([idx * 30.0, 50.0, (idx + 1) * 30.0, 850.0]),
            )
            db.add(ocr_row)
        db.commit()

        resp5 = client.post(
            f"/api/documents/{doc_unread.document_id}/extract/form",
            headers=admin_auth,
        )
        assert resp5.status_code == 200, f"Extraction failed: {resp5.text}"
        data5 = resp5.json()

        print(f"  [PASS] Completion Status: {data5['completion_status']}")
        print(f"  [PASS] Unreadable Fields: {data5['unreadable_fields']}")
        print(f"  [PASS] Requires Review: {data5['requires_review']}")

        assert data5["completion_status"] == "UNREADABLE"
        assert data5["requires_review"] is True
        assert len(data5["unreadable_fields"]) > 0

        # ----------------------------------------------------------------------
        # TEST 6: Classification Gate Defense
        # ----------------------------------------------------------------------
        print("\n>>> Test 6: Classification Gate Defense...")
        doc_inv = Document(
            document_id="doc_p11_inv_006",
            filename="invoice.pdf",
            original_filename="invoice.pdf",
            file_path="/storage/invoice.pdf",
            file_size_bytes=1024,
            file_type="application/pdf",
            file_hash="hash_inv_006",
            status=DocumentStatus.CLASSIFIED,
            uploader_id=admin_user.id,
            ocr_raw_text="INVOICE # 1001",
        )
        db.add(doc_inv)
        db.commit()

        cls_inv = Classification(
            document_id=doc_inv.id,
            predicted_type=DocumentType.INVOICE,
            confidence=0.99,
            probabilities=json.dumps({"INVOICE": 0.99, "CONTRACT": 0.005, "FORM": 0.005}),
            model_name="document-classifier-tfidf-lr",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(cls_inv)
        db.commit()

        resp6 = client.post(
            f"/api/documents/{doc_inv.document_id}/extract/form",
            headers=admin_auth,
        )
        assert resp6.status_code == 400
        print(f"  [PASS] Gate strictly rejected INVOICE with HTTP 400 Bad Request:")
        print(f"    Detail: {resp6.json()['detail']}")

        # ----------------------------------------------------------------------
        # TEST 7: REST API GET Stored Form
        # ----------------------------------------------------------------------
        print("\n>>> Test 7: REST API GET Stored Form...")
        resp7 = client.get(
            f"/api/documents/{doc_reg.document_id}/form",
            headers=admin_auth,
        )
        assert resp7.status_code == 200
        get_data = resp7.json()
        assert get_data["document_id"] == doc_reg.document_id
        assert get_data["form_details"]["person_name"] == "Eleanor Vance"
        print(f"  [PASS] Retrieved form details successfully for {doc_reg.document_id}")

        # ----------------------------------------------------------------------
        # TEST 8: Reprocessing Idempotency Check
        # ----------------------------------------------------------------------
        print("\n>>> Test 8: Reprocessing Idempotency Check...")
        resp_re = client.post(
            f"/api/documents/{doc_reg.document_id}/extract/form",
            headers=admin_auth,
        )
        assert resp_re.status_code == 200
        forms_count = db.query(FormDetails).filter(FormDetails.document_id == doc_reg.id).count()
        assert forms_count == 1, f"Expected 1 FormDetails row, found {forms_count}"

        fields_count = db.query(FormField).filter(FormField.form_id == resp_re.json()["form_details"]["id"]).count()
        assert fields_count == len(resp_re.json()["structured_fields"])

        extracted_count = db.query(ExtractedField).filter(ExtractedField.document_id == doc_reg.id).count()
        assert extracted_count == len(resp_re.json()["extracted_fields"])
        print(f"  [PASS] DB state perfectly idempotent (1 FormDetails, {fields_count} FormFields, {extracted_count} ExtractedFields)")

        # ----------------------------------------------------------------------
        # TEST 9: Audit Logging Verification
        # ----------------------------------------------------------------------
        print("\n>>> Test 9: Audit Logging Verification...")
        audit = db.query(AuditLog).filter(
            AuditLog.resource_id == str(doc_reg.id),
            AuditLog.action == "FORM_EXTRACTION_SUCCESS",
        ).first()
        assert audit is not None, "AuditLog for FORM_EXTRACTION_SUCCESS not found"
        print(f"  [PASS] Immutable AuditLog verified: action={audit.action}, user_id={audit.user_id}")

        print("\n" + "=" * 70)
        print("ALL PHASE 11 E2E VERIFICATIONS PASSED SUCCESSFULLY!")
        print("=" * 70)

    finally:
        db.close()


if __name__ == "__main__":
    run_e2e_verification()
