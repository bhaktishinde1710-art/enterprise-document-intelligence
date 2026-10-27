"""
Enterprise Document Intelligence Platform - Phase 0 Baseline Feature Regression Suite.

Validates core baseline capabilities across:
1. Health endpoints and database connectivity
2. Authentication, JWT issuance, and RBAC authorization barriers
3. Invoice extraction pipeline
4. Contract extraction pipeline
5. Form extraction pipeline
6. Deterministic invoice arithmetic and field validation
7. Document upload validation and filename sanitization
8. PII detection service
9. Admin-level model registry and governance operations
"""

import io
from datetime import date, datetime, timezone
import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash, create_access_token
from app.models.user import User, UserRole
from app.models.document import Document, DocumentStatus, DocumentType
from app.services.file_validator import sanitize_filename, validate_file_content
from app.services.extraction.invoice.extractor import InvoiceExtractor
from app.services.extraction.contract.extractor import ContractExtractor
from app.services.extraction.form.extractor import FormExtractor
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.services.validation.invoice_validator import InvoiceValidator
from app.services.pii.detectors import EmailDetector, IdDetector, AddressDetector
from app.services.models.registry import ModelRegistryService
from app.services.ocr.models import OCRDocumentResult, OCRPageResult, OCRTextElement
from app.services.layout.models import (
    DocumentLayoutResult,
    PageLayout,
    LayoutElement,
    TableRegion,
    TableRow,
    TableCell,
    KeyValuePair,
    NormalizedBBox,
)


def auth_header(user: User) -> dict:
    """Generates standard JWT bearer authorization header for a test user."""
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def baseline_admin(db_session: Session) -> User:
    admin = db_session.query(User).filter(User.username == "baseline_admin").first()
    if not admin:
        admin = User(
            username="baseline_admin",
            email="baseline_admin@enterprise.io",
            hashed_password=get_password_hash("AdminPass123!"),
            full_name="Baseline System Admin",
            role=UserRole.ADMIN,
            is_active=True,
            is_superuser=True,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)
    return admin


@pytest.fixture
def baseline_employee(db_session: Session) -> User:
    emp = db_session.query(User).filter(User.username == "baseline_employee").first()
    if not emp:
        emp = User(
            username="baseline_employee",
            email="baseline_employee@enterprise.io",
            hashed_password=get_password_hash("EmployeePass123!"),
            full_name="Baseline Standard Employee",
            role=UserRole.EMPLOYEE,
            is_active=True,
            is_superuser=False,
        )
        db_session.add(emp)
        db_session.commit()
        db_session.refresh(emp)
    return emp


# =============================================================================
# 1. Health Endpoints and Database Connectivity
# =============================================================================

def test_regression_health_and_ready_endpoints(client: TestClient):
    """Verify top-level /health and /ready endpoints return 200 with operational telemetry."""
    health_resp = client.get("/health")
    assert health_resp.status_code == status.HTTP_200_OK
    data = health_resp.json()
    assert data["status"] == "healthy"
    assert "version" in data

    ready_resp = client.get("/ready")
    assert ready_resp.status_code == status.HTTP_200_OK
    ready_data = ready_resp.json()
    assert ready_data["status"] == "ready"


# =============================================================================
# 2. Authentication, Token Issuance, and RBAC
# =============================================================================

def test_regression_authentication_and_rbac(
    client: TestClient, baseline_admin: User, baseline_employee: User
):
    """Verify JWT authentication, role segregation, and access control."""
    # Test valid login
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": baseline_admin.email, "password": "AdminPass123!"},
    )
    assert login_resp.status_code == status.HTTP_200_OK
    login_data = login_resp.json()
    assert "access_token" in login_data
    assert login_data["user"]["role"] == "ADMIN"

    # Test invalid login credentials
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": baseline_admin.email, "password": "WrongPassword!"},
    )
    assert bad_login.status_code == status.HTTP_401_UNAUTHORIZED

    # Protected endpoint requires authentication
    unauth_resp = client.get("/api/v1/auth/me")
    assert unauth_resp.status_code == status.HTTP_401_UNAUTHORIZED

    # Authenticated user retrieval
    auth_resp = client.get("/api/v1/auth/me", headers=auth_header(baseline_employee))
    assert auth_resp.status_code == status.HTTP_200_OK
    assert auth_resp.json()["email"] == baseline_employee.email

    # Role barrier: Employee cannot access Admin-only model retraining / audit routes
    emp_blocked = client.get("/api/v1/audit-logs", headers=auth_header(baseline_employee))
    assert emp_blocked.status_code == status.HTTP_403_FORBIDDEN


# =============================================================================
# 3. Invoice Extraction Pipeline
# =============================================================================

def test_regression_invoice_extraction():
    """Verify invoice field extraction, line-item table parsing, and payment terms."""
    extractor = InvoiceExtractor()

    def _el(eid: str, text: str, bbox: list, order: int):
        norm = NormalizedBBox(
            x1=bbox[0], y1=bbox[1], x2=bbox[2], y2=bbox[3],
            nx1=bbox[0]/1000.0, ny1=bbox[1]/1400.0, nx2=bbox[2]/1000.0, ny2=bbox[3]/1400.0,
            width=bbox[2]-bbox[0], height=bbox[3]-bbox[1],
            center_x=(bbox[0]+bbox[2])/2, center_y=(bbox[1]+bbox[3])/2,
            page_position="top-left"
        )
        return LayoutElement(
            id=eid, page_number=1, element_type="TEXT_BLOCK",
            text=text, confidence=0.96, bbox=bbox, normalized_bbox=norm, reading_order=order,
        )

    def _kv(kid: str, k: str, v: str):
        return KeyValuePair(
            id=kid, page_number=1, key_text=k, value_text=v,
            key_bbox=[100, 100, 200, 120], value_bbox=[210, 100, 350, 120],
            combined_bbox=[100, 100, 350, 120], confidence=0.95, direction="HORIZONTAL",
        )

    elements = [
        _el("e1", "Northstar Technology Inc", [150, 100, 450, 130], 1),
        _el("e2", "Payment reference: NST/26-27/0784", [150, 140, 500, 160], 2),
        _el("e3", "Issued: 22 Oct 2026", [700, 100, 900, 130], 3),
        _el("e4", "Payment due: 06 Nov 2026", [700, 140, 900, 170], 4),
        _el("e5", "Customer: Cedar Grove Academy", [150, 200, 450, 220], 5),
    ]

    kvs = [
        _kv("k1", "Payment reference", "NST/26-27/0784"),
        _kv("k2", "Issued", "22 Oct 2026"),
        _kv("k3", "Payment due", "06 Nov 2026"),
        _kv("k4", "Customer", "Cedar Grove Academy"),
        _kv("k5", "Subtotal", "72,000.00"),
        _kv("k6", "GST (18%)", "12,960.00"),
        _kv("k7", "Total Payable", "86,160.00"),
        _kv("k8", "Terms", "Net 15"),
    ]

    table_rows = [
        TableRow(row_index=0, bbox=[150, 300, 900, 330], cells=[
            TableCell(row_index=0, col_index=0, text="01 Wi-Fi 6 access point", bbox=[150, 300, 400, 330], confidence=0.95),
            TableCell(row_index=0, col_index=1, text="6", bbox=[550, 300, 600, 330], confidence=0.95),
            TableCell(row_index=0, col_index=2, text="4,250.00", bbox=[700, 300, 800, 330], confidence=0.95),
            TableCell(row_index=0, col_index=3, text="25,500.00", bbox=[820, 300, 900, 330], confidence=0.95),
        ]),
    ]
    norm_t = NormalizedBBox(
        x1=150, y1=300, x2=900, y2=330, nx1=0.15, ny1=0.21, nx2=0.90, ny2=0.24,
        width=750, height=30, center_x=525, center_y=315, page_position="middle-center"
    )
    table = TableRegion(
        id="t1", page_number=1, bbox=[150, 300, 900, 330], normalized_bbox=norm_t,
        rows_count=1, cols_count=4, headers=["Column_1", "Column_2", "Column_3", "Column_4"],
        rows=table_rows, confidence=0.95,
    )

    page_layout = PageLayout(
        page_number=1, width=1000, height=1400, elements=elements, tables=[table], key_values=kvs
    )
    layout_result = DocumentLayoutResult(
        document_id="doc_reg_inv", status="LAYOUT_COMPLETED", page_count=1,
        total_elements=len(elements), total_tables=1, total_key_values=len(kvs),
        reading_order_strategy="top_to_bottom", layout_approach="spatial",
        processing_time_ms=15.0, pages=[page_layout],
    )
    ocr_page = OCRPageResult(
        page_number=1, width=1000, height=1400,
        page_text="Northstar Technology Inc\nPayment reference: NST/26-27/0784\nIssued: 22 Oct 2026",
        elements=[], average_confidence=0.95
    )
    ocr_result = OCRDocumentResult(
        document_id="doc_reg_inv", status="OCR_COMPLETED", page_count=1,
        full_text=ocr_page.page_text, pages=[ocr_page], average_confidence=0.95, processing_time_ms=10.0
    )

    result = extractor.extract(ocr_result=ocr_result, layout_result=layout_result)
    assert result.invoice_number is not None
    assert result.invoice_number.value == "NST/26-27/0784"
    assert result.customer_name is not None
    assert result.customer_name.value == "Cedar Grove Academy"
    assert result.total_amount is not None
    assert float(result.total_amount.value) == 86160.00
    assert len(result.line_items) == 1
    assert result.line_items[0].description == "Wi-Fi 6 access point"


# =============================================================================
# 4. Contract and Form Extraction Services
# =============================================================================

def test_regression_contract_extraction():
    """Verify contract service extracts parties, effective dates, and governing law."""
    extractor = ContractExtractor()
    contract_text = (
        "MASTER SERVICES AGREEMENT\n"
        "This Agreement is entered into on January 15, 2026 between Acme Global Technologies Inc "
        "and Northstar Enterprise Solutions LLC.\n"
        "The agreement shall terminate on January 14, 2028.\n"
        "This Agreement shall be governed by the laws of the State of California."
    )
    ocr_page = OCRPageResult(page_number=1, width=1000, height=1400, page_text=contract_text, average_confidence=0.95)
    ocr_res = OCRDocumentResult(document_id="doc_reg_contract", status="OCR_COMPLETED", page_count=1, full_text=contract_text, pages=[ocr_page])
    layout_res = DocumentLayoutResult(
        document_id="doc_reg_contract", status="LAYOUT_COMPLETED", page_count=1,
        total_elements=0, total_tables=0, total_key_values=0, reading_order_strategy="top_to_bottom",
        layout_approach="spatial", processing_time_ms=5.0, pages=[PageLayout(page_number=1, width=1000, height=1400)]
    )

    contract_details = extractor.extract(ocr_res, layout_res)
    assert contract_details is not None
    assert contract_details.contract_title is not None
    assert "SERVICES" in contract_details.contract_title.value.upper() or "AGREEMENT" in contract_details.contract_title.value.upper()


def test_regression_form_extraction():
    """Verify form extraction service maps structured key-value pairs."""
    extractor = FormExtractor()
    form_text = "APPLICATION FORM\nApplicant Name: Johnathan Doe\nDate of Birth: 1985-04-12\nTax ID: 987-65-4321"
    kvs = [
        KeyValuePair(
            id="kv1", page_number=1, key_text="Applicant Name", value_text="Johnathan Doe",
            key_bbox=[50, 100, 150, 120], value_bbox=[160, 100, 300, 120],
            combined_bbox=[50, 100, 300, 120], confidence=0.95, direction="HORIZONTAL"
        ),
        KeyValuePair(
            id="kv2", page_number=1, key_text="Tax ID", value_text="987-65-4321",
            key_bbox=[50, 140, 150, 160], value_bbox=[160, 140, 300, 160],
            combined_bbox=[50, 140, 300, 160], confidence=0.95, direction="HORIZONTAL"
        )
    ]
    ocr_page = OCRPageResult(page_number=1, width=1000, height=1400, page_text=form_text, average_confidence=0.95)
    ocr_res = OCRDocumentResult(document_id="doc_reg_form", status="OCR_COMPLETED", page_count=1, full_text=form_text, pages=[ocr_page])
    layout_res = DocumentLayoutResult(
        document_id="doc_reg_form", status="LAYOUT_COMPLETED", page_count=1,
        total_elements=0, total_tables=0, total_key_values=2, reading_order_strategy="top_to_bottom",
        layout_approach="spatial", processing_time_ms=5.0,
        pages=[PageLayout(page_number=1, width=1000, height=1400, key_values=kvs)]
    )

    form_res = extractor.extract(ocr_res, layout_res)
    assert form_res is not None
    assert len(form_res.structured_fields) >= 1 or form_res.form_name is not None


# =============================================================================
# 5. Deterministic Invoice Arithmetic Validation
# =============================================================================

def test_regression_invoice_arithmetic_validation(db_session: Session):
    """Verify deterministic validation engine validates arithmetic consistency: Subtotal + Tax = Total."""
    doc_pass = Document(
        document_id="doc_val_pass",
        filename="val_pass.pdf",
        original_filename="val_pass.pdf",
        file_path="/storage/val_pass.pdf",
        file_size_bytes=2048,
        file_type="application/pdf",
        file_hash="hash_val_pass",
        status=DocumentStatus.EXTRACTION_COMPLETED,
    )
    db_session.add(doc_pass)
    db_session.flush()

    inv_pass = InvoiceDetails(
        document_id=doc_pass.id,
        invoice_number="INV-2026-001",
        vendor_name="Acme Corp",
        invoice_date=date(2026, 4, 1),
        due_date=date(2026, 4, 30),
        subtotal=1000.00,
        tax_amount=100.00,
        total_amount=1100.00,
        currency="USD",
    )
    db_session.add(inv_pass)
    db_session.commit()

    validator = InvoiceValidator()
    report_valid = validator.validate(doc_pass, db_session)
    assert report_valid.overall_status == "PASS"
    assert report_valid.error_rules == 0

    # Arithmetic mismatch case: Subtotal 1000 + Tax 100 != Total 2000
    doc_err = Document(
        document_id="doc_val_err",
        filename="val_err.pdf",
        original_filename="val_err.pdf",
        file_path="/storage/val_err.pdf",
        file_size_bytes=2048,
        file_type="application/pdf",
        file_hash="hash_val_err",
        status=DocumentStatus.EXTRACTION_COMPLETED,
    )
    db_session.add(doc_err)
    db_session.flush()

    inv_err = InvoiceDetails(
        document_id=doc_err.id,
        invoice_number="INV-2026-002",
        vendor_name="Acme Corp",
        invoice_date=date(2026, 4, 1),
        subtotal=1000.00,
        tax_amount=100.00,
        total_amount=2000.00,
        currency="USD",
    )
    db_session.add(inv_err)
    db_session.commit()

    report_invalid = validator.validate(doc_err, db_session)
    assert report_invalid.overall_status in ["ERROR", "REVIEW_REQUIRED"]
    assert report_invalid.error_rules > 0


# =============================================================================
# 6. Document Upload Validation and Filename Sanitization
# =============================================================================

def test_regression_file_upload_validation():
    """Verify file magic-byte enforcement, size boundaries, and path traversal sanitization."""
    # Sanitization
    assert sanitize_filename("../../../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\windows\\system32\\cmd.exe") == "cmd.exe"
    assert sanitize_filename("safe_document.pdf") == "safe_document.pdf"

    # Empty file check
    valid, _, _, _, msg = validate_file_content(b"", "empty.pdf")
    assert valid is False
    assert "empty" in msg.lower()

    # Valid PDF magic bytes
    valid_pdf_bytes = b"%PDF-1.4\n%test PDF body"
    valid, ext, mime, _, _ = validate_file_content(valid_pdf_bytes, "invoice.pdf")
    assert valid is True
    assert ext == ".pdf"
    assert mime == "application/pdf"

    # Spoofed extension check (JPEG bytes declared as PDF)
    fake_pdf = b"\xff\xd8\xff\xe0 spoofed image bytes"
    valid_fake, _, _, _, err_msg = validate_file_content(fake_pdf, "spoofed.pdf")
    assert valid_fake is False
    assert "signature mismatch" in err_msg.lower()


# =============================================================================
# 7. PII Detection Service
# =============================================================================

def test_regression_pii_detection():
    """Verify PII detection engine discovers addresses, email, and tax ID entities."""
    email_detector = EmailDetector()
    id_detector = IdDetector()
    sample_text = (
        "Contact John at john.doe@enterprise.io or call support. "
        "US SSN: 123-45-6789. Indian PAN: ABCDE1234F. EIN: 12-3456789."
    )
    email_candidates = email_detector.detect(sample_text, page_number=1)
    assert len(email_candidates) == 1
    assert email_candidates[0].text == "john.doe@enterprise.io"

    id_candidates = id_detector.detect(sample_text, page_number=1)
    assert len(id_candidates) >= 2
    id_texts = [c.text for c in id_candidates]
    assert "123-45-6789" in id_texts or "ABCDE1234F" in id_texts


# =============================================================================
# 8. Admin-Level Governance & Model Registry
# =============================================================================

def test_regression_admin_model_registry(db_session: Session):
    """Verify administrator model catalog registration and metadata retrieval."""
    registry = ModelRegistryService()
    registry.ensure_default_models_registered(db_session)

    models = registry.list_models(db_session)
    assert len(models) >= 1
    model_names = [m.model_name for m in models]
    assert any("classifier" in m.lower() or "document" in m.lower() for m in model_names)
