import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.audit import AuditLog
from app.models.user import User, UserRole
from app.core.security import get_password_hash
from app.services.classification.preprocessing import clean_document_text
from app.services.classification.inference import MLClassifierEngine
from app.services.classification import get_classification_service


SAMPLE_INVOICE_TEXT = """
GLOBAL SUPPLIES & LOGISTICS CORP
100 Industrial Pkwy, Cleveland, OH 44101
Tax ID / Federal EIN: US-8829104

COMMERCIAL INVOICE
Invoice Number: INV-2026-9042
Purchase Order Reference: PO-99210
Invoice Issue Date: 2026-09-15
Payment Due Date: 2026-10-15
Payment Terms: Net 30 Days
Currency: USD ($)

BILLED TO (CUSTOMER):
Summit Financial Partners
400 Financial Plaza, Charlotte, NC 28202

ITEMIZED CHARGES AND SERVICES:
- Enterprise Cloud Server Subscription | Qty: 2 | Unit: $4,500.00 | Total: $9,000.00
- Senior Systems Consulting (Hours)     | Qty: 40 | Unit: $175.00  | Total: $7,000.00

Subtotal Amount:                                        $16,000.00
Applicable Sales Tax / VAT (8.25%):                     $1,320.00
TOTAL AMOUNT DUE:                                       $17,320.00

REMITTANCE INSTRUCTIONS:
Please remit payment via ACH Wire to Chase Commercial Banking.
Account Number: 98402918402
"""

SAMPLE_CONTRACT_TEXT = """
MASTER SERVICES AGREEMENT
Document Identification: MSA-2026-8801

THIS MASTER SERVICES AGREEMENT (the "Agreement") is entered into as of October 1, 2026 (the "Effective Date"),
BY AND BETWEEN:
Pinnacle Legal & Technology Advisory LLC ("First Party" or "Disclosing Party")
AND
Beacon Healthcare Systems Corporation ("Second Party" or "Receiving Party").

RECITALS (WHEREAS):
WHEREAS, First Party provides specialized professional enterprise technology systems; and
WHEREAS, Second Party desires to retain and engage First Party;
NOW, THEREFORE, in consideration of the mutual covenants herein contained, the parties agree as follows:

SECTION 1. DEFINITIONS AND INTERPRETATION
"Confidential Information" shall mean all proprietary, non-public information.
"Deliverables" shall mean all work product created under this Agreement.

SECTION 2. TERM AND TERMINATION
This Agreement shall commence on the Effective Date and continue for a period of 2 years. Either party may terminate upon thirty (30) days written notice.

SECTION 3. INDEMNIFICATION AND GOVERNING LAW
Each party shall indemnify and hold harmless the other party. This Agreement shall be governed by the laws of the State of Delaware.

IN WITNESS WHEREOF, the parties hereto have executed this Agreement by their duly authorized representatives.
Signature: __________________________ Date: 2026-10-01
Name: Robert C. Sterling, Jr., EVP Legal
"""

SAMPLE_FORM_TEXT = """
DEPARTMENT OF THE TREASURY - INTERNAL REVENUE SERVICE
FORM W-9: REQUEST FOR TAXPAYER IDENTIFICATION NUMBER AND CERTIFICATION
Form W-9 (Rev. October 2024) | Tracking Code: FORM-W9-2026-4401

PART I: TAXPAYER IDENTIFICATION AND REGISTRATION
1. Name (as shown on your income tax return): Alexander J. Mercer
2. Business name / disregarded entity name: Mercer Consulting Associates
3. Check appropriate box for federal tax classification:
   [ ] Individual/sole proprietor  [X] C Corporation  [ ] S Corporation  [ ] Partnership

PART II: TAXPAYER IDENTIFICATION NUMBER (TIN)
Social Security Number: [   ] [   ] [   ] - [   ] [   ] - [ 8812 ]
Employer Identification Number (EIN): [ 74-9920194 ]

PART III: CERTIFICATION
Under penalties of perjury, I certify that:
1. The number shown on this form is my correct taxpayer identification number;
2. I am not subject to backup withholding.

SIGN HERE:
Signature of U.S. Person: _____________________________________   Date: 2026-09-12
Print Full Name: Alexander J. Mercer
"""


# -------------------------------------------------------------
# Unit Tests: Preprocessing & ML Classifier Engine
# -------------------------------------------------------------

def test_clean_document_text():
    # Empty and None
    assert clean_document_text("") == ""
    assert clean_document_text(None) == ""
    assert clean_document_text("   \n\t  ") == ""

    # Normalization of whitespace and preservation of critical tokens
    raw = "Invoice  #INV-2026-01\t\tTotal:\r\n\r\n$1,250.00   due: 2026-10-01"
    cleaned = clean_document_text(raw)
    assert "#INV-2026-01" in cleaned
    assert "$1,250.00" in cleaned
    assert "due: 2026-10-01" in cleaned
    assert "\t" not in cleaned
    assert "\r" not in cleaned


def test_ml_classifier_engine_invoice():
    engine = MLClassifierEngine.get_instance()
    result = engine.predict(SAMPLE_INVOICE_TEXT, confidence_threshold=0.70)

    assert result.predicted_class == "INVOICE"
    assert result.predicted_type == DocumentType.INVOICE
    assert result.confidence >= 0.70
    assert result.status == "CLASSIFIED"
    assert "INVOICE" in result.probabilities
    assert "CONTRACT" in result.probabilities
    assert "FORM" in result.probabilities
    assert result.probabilities["INVOICE"] >= 0.70
    assert result.inference_time_ms >= 0.0


def test_ml_classifier_engine_contract():
    engine = MLClassifierEngine.get_instance()
    result = engine.predict(SAMPLE_CONTRACT_TEXT, confidence_threshold=0.70)

    assert result.predicted_class == "CONTRACT"
    assert result.predicted_type == DocumentType.CONTRACT
    assert result.confidence >= 0.70
    assert result.status == "CLASSIFIED"
    assert result.probabilities["CONTRACT"] >= 0.70


def test_ml_classifier_engine_form():
    engine = MLClassifierEngine.get_instance()
    result = engine.predict(SAMPLE_FORM_TEXT, confidence_threshold=0.70)

    assert result.predicted_class == "FORM"
    assert result.predicted_type == DocumentType.FORM
    assert result.confidence >= 0.70
    assert result.status == "CLASSIFIED"
    assert result.probabilities["FORM"] >= 0.70


def test_ml_classifier_low_confidence_or_empty():
    engine = MLClassifierEngine.get_instance()

    # Empty text
    empty_result = engine.predict("", confidence_threshold=0.70)
    assert empty_result.predicted_class == "UNKNOWN"
    assert empty_result.status == "REVIEW_REQUIRED"
    assert empty_result.confidence == 0.0

    # Short / ambiguous text with high threshold
    ambiguous_text = "The quick brown fox jumps over the lazy dog"
    ambiguous_result = engine.predict(ambiguous_text, confidence_threshold=0.99)
    # Even if it picks a class, confidence < 0.99 should trigger REVIEW_REQUIRED
    assert ambiguous_result.status == "REVIEW_REQUIRED"


# -------------------------------------------------------------
# Fixtures & Auth Helpers
# -------------------------------------------------------------

from app.core.security import create_access_token


@pytest.fixture
def admin_user(db_session: Session) -> User:
    user = User(
        email="classify_admin@test.com",
        username="classify_admin",
        hashed_password=get_password_hash("Password123!"),
        full_name="Classify Admin",
        role=UserRole.ADMIN,
        is_active=True,
        is_superuser=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def admin_token_headers(admin_user: User) -> dict:
    token = create_access_token(
        subject=admin_user.id,
        claims={"role": admin_user.role.value, "username": admin_user.username, "email": admin_user.email},
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def employee_user(db_session: Session) -> User:
    user = User(
        email="classify_emp@test.com",
        username="classify_emp",
        hashed_password=get_password_hash("Password123!"),
        full_name="Classify Employee",
        role=UserRole.EMPLOYEE,
        is_active=True,
        is_superuser=False,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def employee_token_headers(employee_user: User) -> dict:
    token = create_access_token(
        subject=employee_user.id,
        claims={"role": employee_user.role.value, "username": employee_user.username, "email": employee_user.email},
    )
    return {"Authorization": f"Bearer {token}"}


# -------------------------------------------------------------
# API Integration Tests
# -------------------------------------------------------------

def test_classify_document_missing_ocr(client: TestClient, admin_token_headers: dict, db_session: Session):
    # Create document without OCR
    doc = Document(
        document_id="doc_missing_ocr_test",
        filename="test.pdf",
        original_filename="test.pdf",
        file_path="/storage/documents/test.pdf",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash="hash_missing_ocr",
        status=DocumentStatus.UPLOADED,
        ocr_raw_text=None,
    )
    db_session.add(doc)
    db_session.commit()

    resp = client.post(f"/api/documents/{doc.document_id}/classify", headers=admin_token_headers)
    assert resp.status_code == 400
    assert "has not undergone OCR processing" in resp.json()["detail"]


def test_classify_document_not_found(client: TestClient, admin_token_headers: dict):
    resp = client.post("/api/documents/non_existent_doc_id/classify", headers=admin_token_headers)
    assert resp.status_code == 404


def test_classify_invoice_document_api(client: TestClient, admin_token_headers: dict, db_session: Session):
    doc = Document(
        document_id="doc_classify_inv_test",
        filename="invoice_sample.pdf",
        original_filename="invoice_sample.pdf",
        file_path="/storage/documents/invoice_sample.pdf",
        file_size_bytes=2048,
        file_type="application/pdf",
        file_hash="hash_inv_test_001",
        status=DocumentStatus.OCR_COMPLETED,
        ocr_raw_text=SAMPLE_INVOICE_TEXT,
        ocr_page_count=1,
        ocr_confidence=0.98,
    )
    db_session.add(doc)
    db_session.commit()

    resp = client.post(f"/api/documents/{doc.document_id}/classify", headers=admin_token_headers)
    assert resp.status_code == 200
    data = resp.json()

    assert data["predicted_class"] == "INVOICE"
    assert data["predicted_type"] == "invoice"
    assert data["confidence"] >= 0.70
    assert data["status"] == "CLASSIFIED"
    assert "INVOICE" in data["probabilities"]
    assert data["probabilities"]["INVOICE"] >= 0.70
    assert data["model_name"] == "document-classifier-tfidf-lr"
    assert data["model_version"] == "v1.0.0"

    # Verify DB state
    db_session.refresh(doc)
    assert doc.status == DocumentStatus.CLASSIFIED

    classification = db_session.query(Classification).filter(Classification.document_id == doc.id).first()
    assert classification is not None
    assert classification.predicted_type == DocumentType.INVOICE
    assert classification.confidence >= 0.70
    assert classification.classification_status == "CLASSIFIED"

    # Verify audit log
    audit = db_session.query(AuditLog).filter(
        AuditLog.resource_id == doc.document_id,
        AuditLog.action == "DOCUMENT_CLASSIFIED",
    ).first()
    assert audit is not None


def test_get_document_classification_api(client: TestClient, admin_token_headers: dict, db_session: Session):
    doc = Document(
        document_id="doc_get_class_test",
        filename="contract_sample.pdf",
        original_filename="contract_sample.pdf",
        file_path="/storage/documents/contract_sample.pdf",
        file_size_bytes=3000,
        file_type="application/pdf",
        file_hash="hash_contract_test_001",
        status=DocumentStatus.OCR_COMPLETED,
        ocr_raw_text=SAMPLE_CONTRACT_TEXT,
    )
    db_session.add(doc)
    db_session.commit()

    # Before classification: GET returns 404
    pre_resp = client.get(f"/api/documents/{doc.document_id}/classification", headers=admin_token_headers)
    assert pre_resp.status_code == 404

    # Run classification
    classify_resp = client.post(f"/api/documents/{doc.document_id}/classify", headers=admin_token_headers)
    assert classify_resp.status_code == 200

    # After classification: GET returns 200
    get_resp = client.get(f"/api/documents/{doc.document_id}/classification", headers=admin_token_headers)
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["predicted_class"] == "CONTRACT"
    assert data["confidence"] >= 0.70
    assert "CONTRACT" in data["probabilities"]


def test_classification_rbac_scoping(client: TestClient, employee_user: User, employee_token_headers: dict, db_session: Session):
    # Create an independent user to own the document
    other_user = User(
        email="other_owner@test.com",
        username="other_owner",
        hashed_password=get_password_hash("Password123!"),
        full_name="Other Owner",
        role=UserRole.ADMIN,
        is_active=True,
        is_superuser=True,
    )
    db_session.add(other_user)
    db_session.commit()
    db_session.refresh(other_user)

    doc = Document(
        document_id="doc_admin_classified_test",
        filename="admin_doc.pdf",
        original_filename="admin_doc.pdf",
        file_path="/storage/documents/admin_doc.pdf",
        file_size_bytes=1000,
        file_type="application/pdf",
        file_hash="hash_admin_doc",
        status=DocumentStatus.OCR_COMPLETED,
        ocr_raw_text=SAMPLE_FORM_TEXT,
        uploader_id=other_user.id,
    )
    db_session.add(doc)
    db_session.commit()

    # Employee tries to classify someone else's document -> 403 Forbidden
    resp = client.post(f"/api/documents/{doc.document_id}/classify", headers=employee_token_headers)
    assert resp.status_code == 403
    assert "permission" in resp.json()["detail"].lower()
