import io
import os
import json
import uuid
import hashlib
from datetime import datetime, date, timezone
from typing import Tuple, List, Dict, Optional, Any
from pathlib import Path
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
import sys

# Ensure backend directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.main import app
from app.database.session import get_db
from app.database.base_class import Base
from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus, DocumentType, DocumentOCRResult
from app.models.classification import Classification
from app.models.invoice import InvoiceDetails
from app.models.contract import ContractDetails
from app.models.form import FormDetails
from app.models.pii import PIIDetection, PIIType, PIIStatus, PIIDetectionMethod
from app.models.review import ReviewQueue, ReviewStatus, ReviewPriority
from app.models.audit import AuditLog
from app.core.security import create_access_token, get_password_hash
from app.services.storage import LocalStorageService, STORAGE_ROOT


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
    client = TestClient(app)
    return TestingSessionLocal(), client


def auth_headers_for(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


def create_test_image(storage: LocalStorageService, filename: str) -> Tuple[Path, str]:
    """Creates a synthetic PNG image and saves it to storage/documents."""
    img = Image.new("RGB", (400, 250), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    # Add dummy text markers
    draw.text((20, 30), "Invoice & PII Document", fill=(0, 0, 0))
    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")
    content = img_bytes.getvalue()
    file_hash = hashlib.sha256(content).hexdigest()

    storage.save_file(content, filename, subfolder="documents")
    storage_path = storage.get_file_path(filename, subfolder="documents")
    return storage_path, file_hash


def run_e2e_verification():
    print("=" * 75)
    print("PHASE 14 E2E VERIFICATION: PII DETECTION & SYNTHETIC REDACTION PIPELINE")
    print("=" * 75)

    db, client = setup_in_memory_db()
    storage = LocalStorageService()

    try:
        # 1. Seed Users
        admin = User(
            email="admin@enterprise.org",
            username="admin",
            full_name="Admin Director",
            hashed_password=get_password_hash("AdminPass123!"),
            role=UserRole.ADMIN,
            is_active=True,
            is_superuser=True,
        )
        reviewer = User(
            email="reviewer@enterprise.org",
            username="reviewer_jane",
            full_name="Jane Reviewer",
            hashed_password=get_password_hash("ReviewPass123!"),
            role=UserRole.REVIEWER,
            is_active=True,
            is_superuser=False,
        )
        employee = User(
            email="employee@enterprise.org",
            username="john_emp",
            full_name="John Employee",
            hashed_password=get_password_hash("EmpPass123!"),
            role=UserRole.EMPLOYEE,
            is_active=True,
            is_superuser=False,
        )
        db.add_all([admin, reviewer, employee])
        db.commit()

        admin_auth = auth_headers_for(admin)
        rev_auth = auth_headers_for(reviewer)
        emp_auth = auth_headers_for(employee)

        # ----------------------------------------------------------------------
        # TEST 1: Synthetic Document with Multi-Category PII
        # ----------------------------------------------------------------------
        print("\n>>> Test 1: Ingesting Document with Multi-Category PII Evidence...")
        img_path, orig_hash = create_test_image(storage, "doc_p14_employee_record.png")

        doc = Document(
            document_id="doc_p14_001",
            filename="doc_p14_employee_record.png",
            original_filename="employee_onboarding.png",
            file_path=str(img_path),
            file_size_bytes=len(img_path.read_bytes()),
            file_type="image/png",
            file_hash=orig_hash,
            status=DocumentStatus.EXTRACTION_COMPLETED,
            uploader_id=employee.id,
            ocr_page_count=1,
            ocr_confidence=0.96,
            ocr_raw_text="""
            Employee Profile:
            Applicant: Rahul Sharma
            Email: rahul.sharma@innovatech.com
            Direct Phone: +91 9876543210
            Postal Address: 124 Park Avenue, Suite 400, New York, NY 10017
            Tax ID / SSN: 123-45-6789
            PAN Card: ABCDE1234F
            Corporate Card: 4532-0150-1234-5678
            Bank Account: 987654321098
            """,
        )
        db.add(doc)
        db.commit()

        # Add OCR Tokens with Bounding Boxes
        tokens = [
            DocumentOCRResult(document_id=doc.id, page_number=1, text="Rahul Sharma", confidence=0.98, bounding_box=json.dumps([20, 50, 140, 70])),
            DocumentOCRResult(document_id=doc.id, page_number=1, text="rahul.sharma@innovatech.com", confidence=0.99, bounding_box=json.dumps([20, 80, 220, 100])),
            DocumentOCRResult(document_id=doc.id, page_number=1, text="+91 9876543210", confidence=0.96, bounding_box=json.dumps([20, 110, 150, 130])),
            DocumentOCRResult(document_id=doc.id, page_number=1, text="124 Park Avenue, Suite 400, New York, NY 10017", confidence=0.92, bounding_box=json.dumps([20, 140, 360, 160])),
            DocumentOCRResult(document_id=doc.id, page_number=1, text="123-45-6789", confidence=0.97, bounding_box=json.dumps([20, 170, 120, 190])),
            DocumentOCRResult(document_id=doc.id, page_number=1, text="ABCDE1234F", confidence=0.98, bounding_box=json.dumps([20, 200, 110, 220])),
            DocumentOCRResult(document_id=doc.id, page_number=1, text="4532-0150-1234-5678", confidence=0.95, bounding_box=json.dumps([20, 230, 180, 250])),
            DocumentOCRResult(document_id=doc.id, page_number=1, text="987654321098", confidence=0.94, bounding_box=json.dumps([20, 260, 160, 280])),
        ]
        db.add_all(tokens)
        db.commit()

        # Execute PII Detection via REST API
        det_res = client.post(f"/api/v1/documents/{doc.document_id}/pii/detect", headers=rev_auth)
        assert det_res.status_code == 200, f"Detection failed: {det_res.text}"
        det_data = det_res.json()
        print(f"  [PASS] Detection run complete: Total {det_data['total_detections']} PII entities found.")
        assert det_data["has_pii"] is True
        assert det_data["total_detections"] >= 6

        # Check detected categories
        by_type = det_data["by_type"]
        print(f"  [PASS] PII by Type breakdown: {by_type}")
        assert "EMAIL" in by_type
        assert "PHONE" in by_type
        assert "NAME" in by_type
        assert "ID_NUMBER" in by_type
        assert "FINANCIAL" in by_type
        assert "ADDRESS" in by_type

        # ----------------------------------------------------------------------
        # TEST 2: Original Document File Preservation (Never Overwritten)
        # ----------------------------------------------------------------------
        print("\n>>> Test 2: Verifying Original File Byte-for-Byte Preservation...")
        current_hash = hashlib.sha256(img_path.read_bytes()).hexdigest()
        assert current_hash == orig_hash, "Original document file was modified or overwritten!"
        print(f"  [PASS] Original file SHA-256 intact: {current_hash[:16]}... (100% Unmodified).")

        # ----------------------------------------------------------------------
        # TEST 3: Generate Separate Redacted Visual Artifact
        # ----------------------------------------------------------------------
        print("\n>>> Test 3: Generating Separate Redacted Visual Output Artifact...")
        redact_res = client.post(f"/api/v1/documents/{doc.document_id}/pii/redact", headers=rev_auth)
        assert redact_res.status_code == 200, f"Redaction failed: {redact_res.text}"
        redact_data = redact_res.json()
        assert redact_data["is_fully_redacted"] is True
        assert redact_data["total_redactions"] >= 6
        redacted_filename = redact_data["redacted_filename"]
        print(f"  [PASS] Redacted artifact generated: {redacted_filename}")

        # Verify output exists in storage/redacted/
        redacted_file = storage.get_file_path(redacted_filename, subfolder="redacted")
        assert redacted_file.exists(), "Redacted output file not found in storage/redacted!"
        assert redacted_file != img_path, "Redacted file is identical path to original!"
        print(f"  [PASS] Redacted file saved in isolated subfolder: {redacted_file}")

        # Check that black pixels exist in redacted file
        redacted_img = Image.open(redacted_file)
        pixel_in_box = redacted_img.getpixel((50, 85))  # Inside email box
        assert pixel_in_box == (0, 0, 0), f"Expected black pixel (0,0,0) in redacted zone, got {pixel_in_box}"
        print(f"  [PASS] Visual pixel-burn verified: Redacted coordinate contains solid opaque black (0,0,0).")

        # ----------------------------------------------------------------------
        # TEST 4: Sanitized Text & Export Preview
        # ----------------------------------------------------------------------
        print("\n>>> Test 4: Text Preview & Export Sanitization...")
        prev_res = client.get(f"/api/v1/documents/{doc.document_id}/pii/preview", headers=rev_auth)
        assert prev_res.status_code == 200
        preview = prev_res.json()["sanitized_text"]
        assert "rahul.sharma@innovatech.com" not in preview
        assert "+91 9876543210" not in preview
        assert "123-45-6789" not in preview
        assert "[REDACTED_EMAIL]" in preview
        assert "[REDACTED_PHONE]" in preview
        assert "[REDACTED_ID_NUMBER]" in preview
        print(f"  [PASS] Export sanitized text confirmed: Sensitive plaintext strings replaced with typed masks.")

        # ----------------------------------------------------------------------
        # TEST 5: Role-Based Access Control on PII Viewing
        # ----------------------------------------------------------------------
        print("\n>>> Test 5: Role-Based Access & Masking Controls...")
        # Reviewer sees unmasked original text
        rev_view = client.get(f"/api/v1/documents/{doc.document_id}/pii", headers=rev_auth).json()
        rev_email = next(i for i in rev_view["items"] if i["pii_type"] == "EMAIL")
        assert rev_email["original_text"] == "rahul.sharma@innovatech.com"
        print(f"  [PASS] Reviewer granted unmasked access: '{rev_email['original_text']}'")

        # Auditor or employee who didn't upload (let's create a 2nd employee)
        other_emp = User(
            email="other@enterprise.org",
            username="other_emp",
            full_name="Other Employee",
            hashed_password=get_password_hash("Pass123!"),
            role=UserRole.AUDITOR,
            is_active=True,
            is_superuser=False,
        )
        db.add(other_emp)
        db.commit()
        other_auth = auth_headers_for(other_emp)

        aud_view = client.get(f"/api/v1/documents/{doc.document_id}/pii", headers=other_auth).json()
        aud_email = next(i for i in aud_view["items"] if i["pii_type"] == "EMAIL")
        assert aud_email["original_text"] == aud_email["mask_preview"]
        assert "@innovatech.com" in aud_email["original_text"] and "rahul" not in aud_email["original_text"]
        print(f"  [PASS] Non-privileged role automatically masked: '{aud_email['original_text']}'")

        # ----------------------------------------------------------------------
        # TEST 6: Download Redacted Artifact via API
        # ----------------------------------------------------------------------
        print("\n>>> Test 6: Downloading Redacted Artifact...")
        dl_res = client.get(f"/api/v1/documents/{doc.document_id}/redacted-file", headers=other_auth)
        assert dl_res.status_code == 200
        assert dl_res.headers["content-type"] == "image/png"
        assert len(dl_res.content) > 0
        print(f"  [PASS] Redacted file stream downloaded ({len(dl_res.content)} bytes).")

        # ----------------------------------------------------------------------
        # TEST 7: Reviewer Updating Detection (Marking False Positive)
        # ----------------------------------------------------------------------
        print("\n>>> Test 7: Reviewer Status Updates & False Positive Adjustment...")
        det_id = rev_email["id"]
        patch_res = client.patch(
            f"/api/v1/documents/{doc.document_id}/pii/{det_id}",
            json={"status": "FALSE_POSITIVE", "notes": "Corporate public support address"},
            headers=rev_auth,
        )
        assert patch_res.status_code == 200
        patched = patch_res.json()
        assert patched["status"] == "FALSE_POSITIVE"
        assert patched["is_redacted"] is False
        print(f"  [PASS] Detection #{det_id} updated to FALSE_POSITIVE; is_redacted toggled to False.")

        # ----------------------------------------------------------------------
        # TEST 8: Missing Spatial Coordinates -> Review Queue Auto-Routing
        # ----------------------------------------------------------------------
        print("\n>>> Test 8: Unmapped Bounding Box Defense & Auto-Routing to Review...")
        storage.save_file(img_path.read_bytes(), "unmapped_doc.png", subfolder="documents")
        doc2 = Document(
            document_id="doc_p14_unmapped_02",
            filename="unmapped_doc.png",
            original_filename="unmapped_doc.png",
            file_path=str(storage.get_file_path("unmapped_doc.png", subfolder="documents")),
            file_size_bytes=1024,
            file_type="image/png",
            file_hash="hash_unmapped",
            status=DocumentStatus.PROCESSED,
            uploader_id=admin.id,
            ocr_page_count=1,
            ocr_confidence=0.88,
            # Document text has PII, but NO matching DocumentOCRResult token records!
            ocr_raw_text="Confidential notice: Contact legal counsel at lawyer@specialtylaw.org regarding case.",
        )
        db.add(doc2)
        db.commit()

        # Run detection
        d2_res = client.post(f"/api/v1/documents/{doc2.document_id}/pii/detect", headers=rev_auth)
        assert d2_res.status_code == 200
        d2_data = d2_res.json()
        assert d2_data["total_detections"] >= 1
        db.refresh(doc2)
        assert doc2.pii_status == "REVIEW_REQUIRED"
        print(f"  [PASS] Missing bounding box detected -> Document status escalated to REVIEW_REQUIRED.")

        # Verify auto-queued into ReviewQueue
        q_item = db.query(ReviewQueue).filter(ReviewQueue.document_id == doc2.id).first()
        assert q_item is not None
        assert "missing coordinate" in q_item.reason.lower() or "uncertain" in q_item.reason.lower()
        print(f"  [PASS] Auto-enqueued into ReviewQueue: ID={q_item.id}, Priority={q_item.priority}, Reason='{q_item.reason}'")

        # Attempt redaction on doc2 -> refuses to claim fully redacted
        red2_res = client.post(f"/api/v1/documents/{doc2.document_id}/pii/redact", headers=rev_auth)
        assert red2_res.status_code == 200
        red2_data = red2_res.json()
        assert red2_data["is_fully_redacted"] is False
        assert len(red2_data["warnings"]) >= 1
        print(f"  [PASS] Redaction engine refuses to claim full redaction: is_fully_redacted=False, {len(red2_data['warnings'])} warning(s).")

        # ----------------------------------------------------------------------
        # TEST 9: Privacy Compliance in Audit Logging
        # ----------------------------------------------------------------------
        print("\n>>> Test 9: Compliance Audit Trail Verification (Zero Raw PII Plaintext)...")
        audit_logs = db.query(AuditLog).filter(AuditLog.resource_type == "document").all()
        for al in audit_logs:
            if al.details:
                # Raw PII must NOT appear in details
                assert "rahul.sharma@innovatech.com" not in al.details
                assert "9876543210" not in al.details
                assert "123-45-6789" not in al.details
                assert "lawyer@specialtylaw.org" not in al.details
        print(f"  [PASS] Verified {len(audit_logs)} audit records: Zero sensitive plaintext strings exposed.")

        print("\n" + "=" * 75)
        print("ALL PHASE 14 E2E VERIFICATIONS PASSED SUCCESSFULLY!")
        print("=" * 75)

    finally:
        db.close()


if __name__ == "__main__":
    run_e2e_verification()
