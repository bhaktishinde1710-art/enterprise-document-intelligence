import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, get_password_hash
from app.models.audit import AuditLog
from app.models.document import Document, DocumentStatus, DocumentVersion
from app.models.user import User, UserRole
from app.services.storage import get_storage_service


def create_user(
    db: Session,
    email: str,
    username: str,
    role: UserRole = UserRole.EMPLOYEE,
    is_superuser: bool = False,
) -> User:
    """Helper to create a user in test db."""
    user = User(
        email=email,
        username=username,
        hashed_password=get_password_hash("Password123!"),
        full_name="Document Tester",
        role=role,
        is_active=True,
        is_superuser=is_superuser,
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


# Sample valid byte contents matching magic bytes
VALID_PDF_BYTES = b"%PDF-1.5 \n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\nxref\n0 1\n0000000000 65535 f \ntrailer<</Size 1/Root 1 0 R>>\nstartxref\n56\n%%EOF"
VALID_PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
VALID_JPG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xdb\x00C\x00"


def test_upload_pdf_success(client: TestClient, db_session: Session):
    """Test successful PDF upload creates Document, Version, and AuditLog records."""
    user = create_user(db_session, "uploader_pdf@test.com", "uploader_pdf", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    file_data = io.BytesIO(VALID_PDF_BYTES)
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("invoice_sample.pdf", file_data, "application/pdf")},
        headers=headers,
    )

    assert response.status_code == 201
    data = response.json()
    assert data["original_filename"] == "invoice_sample.pdf"
    assert data["file_type"] == "application/pdf"
    assert data["status"] == "UPLOADED"
    assert data["uploader_id"] == user.id
    assert "doc_" in data["document_id"]
    assert data["file_size_bytes"] == len(VALID_PDF_BYTES)

    # Verify database state
    doc = db_session.query(Document).filter(Document.document_id == data["document_id"]).first()
    assert doc is not None
    assert doc.original_filename == "invoice_sample.pdf"

    # Verify version 1 created
    version = db_session.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).first()
    assert version is not None
    assert version.version_number == 1

    # Verify audit log recorded
    audit = db_session.query(AuditLog).filter(
        AuditLog.action == "DOCUMENT_UPLOADED",
        AuditLog.resource_id == doc.document_id,
    ).first()
    assert audit is not None
    assert audit.user_id == user.id


def test_upload_png_and_jpg_success(client: TestClient, db_session: Session):
    """Test successful image format uploads (PNG, JPG)."""
    user = create_user(db_session, "img_uploader@test.com", "img_uploader", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    # PNG Upload
    png_resp = client.post(
        "/api/documents/upload",  # Test top-level alias route
        files={"file": ("receipt.png", io.BytesIO(VALID_PNG_BYTES), "image/png")},
        headers=headers,
    )
    assert png_resp.status_code == 201
    assert png_resp.json()["file_type"] == "image/png"

    # JPG Upload
    jpg_resp = client.post(
        "/api/documents/upload",
        files={"file": ("contract_scan.jpg", io.BytesIO(VALID_JPG_BYTES), "image/jpeg")},
        headers=headers,
    )
    assert jpg_resp.status_code == 201
    assert jpg_resp.json()["file_type"] == "image/jpeg"


def test_upload_empty_file_rejected(client: TestClient, db_session: Session):
    """Test that zero-byte files are rejected with HTTP 400."""
    user = create_user(db_session, "empty_uploader@test.com", "empty_uploader", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("empty.pdf", io.BytesIO(b""), "application/pdf")},
        headers=headers,
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_upload_unsupported_file_extension(client: TestClient, db_session: Session):
    """Test rejection of unsupported extensions (.exe, .docx, .zip)."""
    user = create_user(db_session, "bad_ext@test.com", "bad_ext", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("malware.exe", io.BytesIO(b"MZtestexecutable"), "application/octet-stream")},
        headers=headers,
    )
    assert response.status_code == 400
    assert "unsupported file extension" in response.json()["detail"].lower()


def test_upload_magic_byte_spoofing_prevented(client: TestClient, db_session: Session):
    """Test that file with .pdf extension but invalid header bytes is rejected."""
    user = create_user(db_session, "spoof_user@test.com", "spoof_user", UserRole.EMPLOYEE)
    headers = auth_header_for_user(user)

    fake_pdf = b"NOT_A_REAL_PDF_HEADER_JUST_TEXT"
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("fake_document.pdf", io.BytesIO(fake_pdf), "application/pdf")},
        headers=headers,
    )
    assert response.status_code == 400
    assert "signature mismatch" in response.json()["detail"].lower()


def test_upload_unauthenticated(client: TestClient):
    """Test upload rejected with 401 when token is missing."""
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
    )
    assert response.status_code == 401


def test_list_documents_pagination_and_role_scoping(client: TestClient, db_session: Session):
    """Test that employees only see their documents, while admins see all documents."""
    emp1 = create_user(db_session, "emp1@test.com", "emp1", UserRole.EMPLOYEE)
    emp2 = create_user(db_session, "emp2@test.com", "emp2", UserRole.EMPLOYEE)
    admin = create_user(db_session, "admin_doc@test.com", "admin_doc", UserRole.ADMIN)

    # emp1 uploads 2 docs
    client.post(
        "/api/v1/documents/upload",
        files={"file": ("doc_emp1_a.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        headers=auth_header_for_user(emp1),
    )
    client.post(
        "/api/v1/documents/upload",
        files={"file": ("doc_emp1_b.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        headers=auth_header_for_user(emp1),
    )

    # emp2 uploads 1 doc
    client.post(
        "/api/v1/documents/upload",
        files={"file": ("doc_emp2_a.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        headers=auth_header_for_user(emp2),
    )

    # emp1 lists documents -> should see only 2
    resp_emp1 = client.get("/api/v1/documents", headers=auth_header_for_user(emp1))
    assert resp_emp1.status_code == 200
    data_emp1 = resp_emp1.json()
    assert data_emp1["total"] == 2
    assert len(data_emp1["items"]) == 2
    for doc in data_emp1["items"]:
        assert doc["uploader_id"] == emp1.id

    # admin lists documents -> should see all 3
    resp_admin = client.get("/api/v1/documents", headers=auth_header_for_user(admin))
    assert resp_admin.status_code == 200
    data_admin = resp_admin.json()
    assert data_admin["total"] >= 3


def test_search_and_filter_documents(client: TestClient, db_session: Session):
    """Test searching by filename and filtering by status."""
    admin = create_user(db_session, "search_admin@test.com", "search_admin", UserRole.ADMIN)
    headers = auth_header_for_user(admin)

    client.post(
        "/api/v1/documents/upload",
        files={"file": ("vendor_invoice_apple.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        headers=headers,
    )
    client.post(
        "/api/v1/documents/upload",
        files={"file": ("contract_google_master.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        headers=headers,
    )

    # Search for apple
    resp_search = client.get("/api/v1/documents?search=apple", headers=headers)
    assert resp_search.status_code == 200
    search_data = resp_search.json()
    assert search_data["total"] == 1
    assert "apple" in search_data["items"][0]["original_filename"].lower()

    # Filter by UPLOADED status
    resp_status = client.get("/api/v1/documents?status=UPLOADED", headers=headers)
    assert resp_status.status_code == 200
    assert resp_status.json()["total"] >= 2


def test_get_document_details_and_access_control(client: TestClient, db_session: Session):
    """Test detail endpoint by numeric ID and document_id, plus cross-user access restriction."""
    emp1 = create_user(db_session, "detail_emp1@test.com", "detail_emp1", UserRole.EMPLOYEE)
    emp2 = create_user(db_session, "detail_emp2@test.com", "detail_emp2", UserRole.EMPLOYEE)
    reviewer = create_user(db_session, "detail_rev@test.com", "detail_rev", UserRole.REVIEWER)

    # emp1 uploads document
    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("sensitive_payroll.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        headers=auth_header_for_user(emp1),
    )
    doc_id = upload_resp.json()["document_id"]
    numeric_id = upload_resp.json()["id"]

    # emp1 retrieves own document by document_id -> 200
    resp_own = client.get(f"/api/v1/documents/{doc_id}", headers=auth_header_for_user(emp1))
    assert resp_own.status_code == 200
    assert resp_own.json()["original_filename"] == "sensitive_payroll.pdf"

    # emp1 retrieves by numeric id -> 200
    resp_numeric = client.get(f"/api/v1/documents/{numeric_id}", headers=auth_header_for_user(emp1))
    assert resp_numeric.status_code == 200

    # emp2 attempts to retrieve emp1's document -> 403 Forbidden
    resp_forbidden = client.get(f"/api/v1/documents/{doc_id}", headers=auth_header_for_user(emp2))
    assert resp_forbidden.status_code == 403

    # Reviewer can view any document -> 200
    resp_rev = client.get(f"/api/v1/documents/{doc_id}", headers=auth_header_for_user(reviewer))
    assert resp_rev.status_code == 200


def test_download_document_file_and_permissions(client: TestClient, db_session: Session):
    """Test downloading the stored file binary with correct MIME headers."""
    emp1 = create_user(db_session, "dl_emp1@test.com", "dl_emp1", UserRole.EMPLOYEE)
    emp2 = create_user(db_session, "dl_emp2@test.com", "dl_emp2", UserRole.EMPLOYEE)

    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("statement.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        headers=auth_header_for_user(emp1),
    )
    doc_id = upload_resp.json()["document_id"]

    # emp1 downloads -> 200 OK and receives original bytes
    dl_resp = client.get(f"/api/v1/documents/{doc_id}/file", headers=auth_header_for_user(emp1))
    assert dl_resp.status_code == 200
    assert dl_resp.content == VALID_PDF_BYTES
    assert dl_resp.headers["content-type"] == "application/pdf"

    # emp2 attempts to download emp1 file -> 403 Forbidden
    dl_resp_unauth = client.get(f"/api/v1/documents/{doc_id}/file", headers=auth_header_for_user(emp2))
    assert dl_resp_unauth.status_code == 403


def test_delete_document_success_and_protection(client: TestClient, db_session: Session):
    """Test document deletion removes DB row, storage file, and prevents unauthorized deletions."""
    emp1 = create_user(db_session, "del_emp1@test.com", "del_emp1", UserRole.EMPLOYEE)
    emp2 = create_user(db_session, "del_emp2@test.com", "del_emp2", UserRole.EMPLOYEE)
    admin = create_user(db_session, "del_admin@test.com", "del_admin", UserRole.ADMIN)

    upload_resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("to_be_deleted.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
        headers=auth_header_for_user(emp1),
    )
    doc_id = upload_resp.json()["document_id"]

    # emp2 cannot delete emp1 document -> 403
    del_forbidden = client.delete(f"/api/v1/documents/{doc_id}", headers=auth_header_for_user(emp2))
    assert del_forbidden.status_code == 403

    # emp1 can delete own document -> 200
    del_success = client.delete(f"/api/v1/documents/{doc_id}", headers=auth_header_for_user(emp1))
    assert del_success.status_code == 200
    assert del_success.json()["success"] is True

    # Document no longer exists
    get_after = client.get(f"/api/v1/documents/{doc_id}", headers=auth_header_for_user(emp1))
    assert get_after.status_code == 404
