import io
import json
import pytest
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, get_password_hash
from app.models.audit import AuditLog
from app.models.document import Document, DocumentOCRResult, DocumentStatus
from app.models.user import User, UserRole


def create_user(
    db: Session,
    email: str,
    username: str,
    role: UserRole = UserRole.EMPLOYEE,
) -> User:
    """Helper to create a user in test db."""
    user = User(
        email=email,
        username=username,
        hashed_password=get_password_hash("Password123!"),
        full_name="OCR Tester",
        role=role,
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def auth_header_for_user(user: User) -> dict:
    """Helper to generate Authorization header for user."""
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


def create_test_image_bytes(text: str, format: str = "PNG") -> bytes:
    """Creates a clean synthetic image containing readable text."""
    img = Image.new("RGB", (600, 150), color=(255, 255, 255))
    d = ImageDraw.Draw(img)
    d.text((30, 50), text, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format=format)
    return buf.getvalue()


def create_multipage_pdf_bytes(page1_text: str, page2_text: str) -> bytes:
    """Creates a multi-page PDF in memory using PIL Image page appending."""
    img1 = Image.new("RGB", (600, 200), color=(255, 255, 255))
    d1 = ImageDraw.Draw(img1)
    d1.text((30, 60), page1_text, fill=(0, 0, 0))

    img2 = Image.new("RGB", (600, 200), color=(255, 255, 255))
    d2 = ImageDraw.Draw(img2)
    d2.text((30, 60), page2_text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img1.save(buf, format="PDF", save_all=True, append_images=[img2])
    return buf.getvalue()


def test_ocr_png_image_extraction(client: TestClient, db_session: Session):
    """Test OCR execution on a PNG image document."""
    user = create_user(db_session, "png_ocr@test.com", "png_ocr", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    png_bytes = create_test_image_bytes("INVOICE #INV-8821 TOTAL $500", format="PNG")
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("invoice_8821.png", io.BytesIO(png_bytes), "image/png")},
        headers=headers,
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    # Execute OCR
    ocr_resp = client.post(f"/api/v1/documents/{doc_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200
    data = ocr_resp.json()

    assert data["document_id"] == doc_id
    assert data["status"] == "OCR_COMPLETED"
    assert data["ocr_engine"] in {"PaddleOCR", "TesseractOCR"}
    assert data["page_count"] == 1
    assert data["pages_succeeded"] == 1
    assert data["elements_count"] >= 1
    assert data["average_confidence"] > 0.5
    assert data["processing_time_ms"] > 0.0

    # Verify extracted text content
    extracted = data["full_text"].upper()
    assert "INVOICE" in extracted or "INV" in extracted

    # Check bounding box coordinates
    first_elem = data["pages"][0]["elements"][0]
    bbox = first_elem["bbox"]
    assert len(bbox) == 4
    assert bbox[2] >= bbox[0]  # x2 >= x1
    assert bbox[3] >= bbox[1]  # y2 >= y1


def test_ocr_jpg_image_extraction(client: TestClient, db_session: Session):
    """Test OCR execution on a JPEG image document."""
    user = create_user(db_session, "jpg_ocr@test.com", "jpg_ocr", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    jpg_bytes = create_test_image_bytes("CONFIDENTIAL MASTER CONTRACT", format="JPEG")
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("agreement.jpg", io.BytesIO(jpg_bytes), "image/jpeg")},
        headers=headers,
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    ocr_resp = client.post(f"/api/v1/documents/{doc_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200
    data = ocr_resp.json()
    assert data["status"] == "OCR_COMPLETED"
    assert "CONTRACT" in data["full_text"].upper() or "MASTER" in data["full_text"].upper()


def test_ocr_single_page_pdf(client: TestClient, db_session: Session):
    """Test OCR execution on a single-page rendered PDF."""
    user = create_user(db_session, "pdf_ocr@test.com", "pdf_ocr", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    pdf_bytes = create_multipage_pdf_bytes("STATEMENT OF WORK 2026", "UNUSED")
    # Take only first page as PDF
    img = Image.new("RGB", (500, 150), color=(255, 255, 255))
    d = ImageDraw.Draw(img)
    d.text((20, 40), "STATEMENT OF WORK 2026", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PDF")
    pdf_single = buf.getvalue()

    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("statement.pdf", io.BytesIO(pdf_single), "application/pdf")},
        headers=headers,
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    ocr_resp = client.post(f"/api/v1/documents/{doc_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200
    data = ocr_resp.json()
    assert data["page_count"] == 1
    assert data["status"] == "OCR_COMPLETED"
    assert "STATEMENT" in data["full_text"].upper() or "WORK" in data["full_text"].upper()


def test_ocr_multipage_pdf_page_preservation(client: TestClient, db_session: Session):
    """Test multi-page PDF processing with page count and sequence preservation."""
    user = create_user(db_session, "multi_ocr@test.com", "multi_ocr", UserRole.ADMIN)
    headers = auth_header_for_user(user)

    pdf_multi = create_multipage_pdf_bytes("FIRST PAGE TERMS", "SECOND PAGE CLAUSES")
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("multipage_contract.pdf", io.BytesIO(pdf_multi), "application/pdf")},
        headers=headers,
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.json()["document_id"]

    ocr_resp = client.post(f"/api/v1/documents/{doc_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200
    data = ocr_resp.json()

    assert data["page_count"] == 2
    assert len(data["pages"]) == 2
    assert data["pages"][0]["page_number"] == 1
    assert data["pages"][1]["page_number"] == 2
    assert data["pages_succeeded"] == 2


def test_ocr_get_result_api(client: TestClient, db_session: Session):
    """Test retrieving structured OCR results via GET /api/v1/documents/{id}/ocr."""
    user = create_user(db_session, "get_ocr@test.com", "get_ocr", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    png_bytes = create_test_image_bytes("TAX SUMMARY 2026", format="PNG")
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("tax_doc.png", io.BytesIO(png_bytes), "image/png")},
        headers=headers,
    )
    doc_id = upload_resp.json()["document_id"]

    # Before running OCR -> 404
    not_run_resp = client.get(f"/api/v1/documents/{doc_id}/ocr", headers=headers)
    assert not_run_resp.status_code == 404

    # Run OCR
    client.post(f"/api/v1/documents/{doc_id}/ocr", headers=headers)

    # After running OCR -> 200
    res_resp = client.get(f"/api/v1/documents/{doc_id}/ocr", headers=headers)
    assert res_resp.status_code == 200
    res_data = res_resp.json()
    assert res_data["document_id"] == doc_id
    assert res_data["status"] == "OCR_COMPLETED"
    assert len(res_data["pages"]) == 1


def test_ocr_access_control_and_permissions(client: TestClient, db_session: Session):
    """Test that unauthorized users cannot execute or view another user's OCR results."""
    emp1 = create_user(db_session, "emp1_ocr@test.com", "emp1_ocr", UserRole.EMPLOYEE)
    emp2 = create_user(db_session, "emp2_ocr@test.com", "emp2_ocr", UserRole.EMPLOYEE)

    png_bytes = create_test_image_bytes("PAYROLL DOCUMENT", format="PNG")
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("payroll.png", io.BytesIO(png_bytes), "image/png")},
        headers=auth_header_for_user(emp1),
    )
    doc_id = upload_resp.json()["document_id"]

    # emp2 tries to run OCR on emp1's document -> 403 Forbidden
    resp_unauth = client.post(f"/api/v1/documents/{doc_id}/ocr", headers=auth_header_for_user(emp2))
    assert resp_unauth.status_code == 403

    # Unauthenticated user -> 401
    resp_anon = client.post(f"/api/v1/documents/{doc_id}/ocr")
    assert resp_anon.status_code == 401


def test_ocr_database_persistence_and_audit_logging(client: TestClient, db_session: Session):
    """Test that OCR updates Document entity, writes DocumentOCRResult records, and emits audit logs."""
    user = create_user(db_session, "audit_ocr@test.com", "audit_ocr", UserRole.ADMIN)
    headers = auth_header_for_user(user)

    png_bytes = create_test_image_bytes("FORM 1099 MISCELLANEOUS", format="PNG")
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("form_1099.png", io.BytesIO(png_bytes), "image/png")},
        headers=headers,
    )
    doc_id = upload_resp.json()["document_id"]

    # Run OCR
    client.post(f"/api/v1/documents/{doc_id}/ocr", headers=headers)

    # 1. Verify Document table
    doc = db_session.query(Document).filter(Document.document_id == doc_id).first()
    assert doc is not None
    assert doc.status == DocumentStatus.OCR_COMPLETED
    assert doc.ocr_raw_text is not None
    assert doc.ocr_page_count == 1
    assert doc.ocr_confidence is not None
    assert doc.ocr_processing_time_ms is not None

    # 2. Verify DocumentOCRResult table
    ocr_rows = db_session.query(DocumentOCRResult).filter(DocumentOCRResult.document_id == doc.id).all()
    assert len(ocr_rows) >= 1
    for r in ocr_rows:
        assert r.text is not None
        assert r.confidence > 0.0
        assert r.page_number == 1
        bbox = json.loads(r.bounding_box)
        assert len(bbox) == 4

    # 3. Verify Audit Logs
    audit_start = db_session.query(AuditLog).filter(
        AuditLog.action == "OCR_STARTED",
        AuditLog.resource_id == doc_id,
    ).first()
    assert audit_start is not None

    audit_complete = db_session.query(AuditLog).filter(
        AuditLog.action == "OCR_COMPLETED",
        AuditLog.resource_id == doc_id,
    ).first()
    assert audit_complete is not None


def test_ocr_corrupted_document_handling(client: TestClient, db_session: Session):
    """Test that a corrupted PDF file does not cause an uncaught server exception."""
    from app.services.storage import get_storage_service

    user = create_user(db_session, "corrupt_user@test.com", "corrupt_user", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    # Upload valid PDF
    pdf_bytes = create_multipage_pdf_bytes("VALID HEADER", "PAGE 2")
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("corrupt_target.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        headers=headers,
    )
    doc_id = upload_resp.json()["document_id"]
    doc = db_session.query(Document).filter(Document.document_id == doc_id).first()

    # Corrupt the underlying storage file
    storage = get_storage_service()
    storage.save_file(b"%PDF-corrupted-binary-garbage-not-valid-pdf", doc.filename, subfolder="documents")

    # Run OCR -> should catch error gracefully without HTTP 500 crash
    ocr_resp = client.post(f"/api/v1/documents/{doc_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200
    data = ocr_resp.json()
    assert data["status"] == "OCR_FAILED"
    assert "corrupted" in data["error_message"].lower() or "failed" in data["error_message"].lower()

    # Verify document status updated to OCR_FAILED
    db_session.refresh(doc)
    assert doc.status == DocumentStatus.OCR_FAILED
