import io
import json
import sys

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import client as test_client_fixture, test_engine, Base
from app.models.document import Document, DocumentOCRResult, DocumentStatus
from app.models.audit import AuditLog
from app.models.user import UserRole
from app.core.security import get_password_hash


def run_e2e_verification():
    print("=" * 70)
    print("STARTING PHASE 6 END-TO-END OCR VERIFICATION")
    print("=" * 70)

    from sqlalchemy.orm import sessionmaker
    from app.database.session import get_db

    Base.metadata.create_all(bind=test_engine)
    SessionTest = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        db = SessionTest()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    # 1. Register & Login
    print("\n[Step 1] Authenticating user...")
    reg_payload = {
        "email": "e2e_operator@enterprise.com",
        "username": "e2e_operator",
        "password": "Password123!",
        "full_name": "E2E Operator",
        "role": "ADMIN",
    }
    client.post("/api/v1/auth/register", json=reg_payload)
    login_resp = client.post("/api/v1/auth/login", json={"username_or_email": "e2e_operator", "password": "Password123!"})
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    
    headers = {"Authorization": f"Bearer {token}"}
    print("✓ User authenticated with JWT token.")

    # 2. Test Image Upload & OCR
    print("\n[Step 2] Testing PNG Image OCR...")
    img = Image.new("RGB", (650, 160), color=(255, 255, 255))
    d = ImageDraw.Draw(img)
    d.text((30, 50), "GLOBAL INVOICE INV-2026-X AMOUNT $12,450.00", fill=(0, 0, 0))
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    png_bytes = png_buf.getvalue()

    upload_resp = client.post(
        "/api/documents/upload",
        files={"file": ("vendor_invoice.png", io.BytesIO(png_bytes), "image/png")},
        headers=headers,
    )
    assert upload_resp.status_code == 201, f"Upload failed: {upload_resp.text}"
    img_doc_id = upload_resp.json()["document_id"]
    print(f"✓ Uploaded PNG image: {img_doc_id} (Status: {upload_resp.json()['status']})")

    # Run OCR on image
    ocr_resp = client.post(f"/api/documents/{img_doc_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200, f"OCR run failed: {ocr_resp.text}"
    ocr_data = ocr_resp.json()
    print(f"✓ OCR completed in {ocr_data['processing_time_ms']}ms with engine {ocr_data['ocr_engine']} {ocr_data['ocr_engine_version']}")
    print(f"✓ Extracted text: '{ocr_data['full_text'].strip()}'")
    print(f"✓ Confidence: {(ocr_data['average_confidence'] * 100):.1f}%")
    print(f"✓ Detected elements: {ocr_data['elements_count']} bounding box(es)")
    assert ocr_data["status"] == "OCR_COMPLETED"
    assert ocr_data["page_count"] == 1
    assert "INVOICE" in ocr_data["full_text"].upper()

    # 3. Test Multi-page PDF Upload & OCR
    print("\n[Step 3] Testing Multi-page PDF OCR...")
    page1 = Image.new("RGB", (650, 180), color=(255, 255, 255))
    d1 = ImageDraw.Draw(page1)
    d1.text((30, 50), "ENTERPRISE AGREEMENT PAGE 1 CONFIDENTIAL", fill=(0, 0, 0))

    page2 = Image.new("RGB", (650, 180), color=(255, 255, 255))
    d2 = ImageDraw.Draw(page2)
    d2.text((30, 50), "SCHEDULE B PAYMENT TERMS PAGE 2 SIGNED", fill=(0, 0, 0))

    pdf_buf = io.BytesIO()
    page1.save(pdf_buf, format="PDF", save_all=True, append_images=[page2])
    pdf_bytes = pdf_buf.getvalue()

    upload_pdf_resp = client.post(
        "/api/documents/upload",
        files={"file": ("two_page_agreement.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        headers=headers,
    )
    assert upload_pdf_resp.status_code == 201
    pdf_doc_id = upload_pdf_resp.json()["document_id"]
    print(f"✓ Uploaded 2-page PDF: {pdf_doc_id}")

    # Run OCR on multi-page PDF
    ocr_pdf_resp = client.post(f"/api/documents/{pdf_doc_id}/ocr", headers=headers)
    assert ocr_pdf_resp.status_code == 200
    pdf_ocr_data = ocr_pdf_resp.json()
    print(f"✓ Multi-page OCR completed in {pdf_ocr_data['processing_time_ms']}ms across {pdf_ocr_data['page_count']} pages")
    assert pdf_ocr_data["page_count"] == 2
    assert len(pdf_ocr_data["pages"]) == 2
    assert pdf_ocr_data["pages"][0]["page_number"] == 1
    assert pdf_ocr_data["pages"][1]["page_number"] == 2
    print(f"  Page 1: '{pdf_ocr_data['pages'][0]['page_text'].strip()}'")
    print(f"  Page 2: '{pdf_ocr_data['pages'][1]['page_text'].strip()}'")

    # 4. Test OCR Result Retrieval API
    print("\n[Step 4] Testing GET /api/documents/{id}/ocr...")
    get_ocr_resp = client.get(f"/api/documents/{pdf_doc_id}/ocr", headers=headers)
    assert get_ocr_resp.status_code == 200
    assert get_ocr_resp.json()["document_id"] == pdf_doc_id
    print("✓ Successfully retrieved structured OCR response via GET endpoint.")

    # 5. Test Corrupted Document Handling
    print("\n[Step 5] Testing Corrupted Document Error Handling...")
    from app.services.storage import get_storage_service
    storage = get_storage_service()

    # Upload clean PDF then corrupt disk file
    clean_upload = client.post(
        "/api/documents/upload",
        files={"file": ("corrupt_sample.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        headers=headers,
    )
    corrupt_id = clean_upload.json()["document_id"]
    clean_filename = clean_upload.json()["filename"]
    storage.save_file(b"%PDF-corrupted-raw-bytes-invalid-header", clean_filename, subfolder="documents")

    corrupt_ocr_resp = client.post(f"/api/documents/{corrupt_id}/ocr", headers=headers)
    assert corrupt_ocr_resp.status_code == 200
    corrupt_data = corrupt_ocr_resp.json()
    assert corrupt_data["status"] == "OCR_FAILED"
    print(f"✓ Corrupted document handled cleanly: Status='{corrupt_data['status']}', Error='{corrupt_data['error_message']}'")

    print("\n" + "=" * 70)
    print("ALL PHASE 6 E2E VERIFICATIONS PASSED SUCCESSFULLY!")
    print("=" * 70)


if __name__ == "__main__":
    run_e2e_verification()
