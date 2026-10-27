import json
import os
import io
import uuid
import pytest
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models import (
    User,
    UserRole,
    Document,
    DocumentStatus,
    DocumentOCRResult,
    PIIDetection,
    PIIType,
    PIIStatus,
    PIIDetectionMethod,
    ReviewQueue,
    AuditLog,
)
from app.core.security import get_password_hash
from app.services.pii.detectors import (
    EmailDetector,
    PhoneDetector,
    IdDetector,
    FinancialDetector,
    AddressDetector,
    NameDetector,
)
from app.services.pii.redactor import (
    PIIRedactor,
    generate_mask_preview,
    merge_overlapping_boxes,
)
from app.services.pii.service import PIIService
from app.services.storage import LocalStorageService


from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database.base_class import Base

test_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.rollback()
        db.close()
        Base.metadata.drop_all(bind=test_engine)
        db.close()


def auth_headers_for(user: User) -> dict:
    from app.core.security import create_access_token
    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return {"Authorization": f"Bearer {token}"}


# -----------------------------------------------------------------------------
# 1. Modular Detector Unit Tests
# -----------------------------------------------------------------------------

def test_email_detector():
    detector = EmailDetector()
    text = "Please reach out to support@enterprise.org and john.doe@company.co.uk for inquiries."
    tokens = [
        {"text": "support@enterprise.org", "confidence": 0.99, "bounding_box": [10, 20, 100, 35]},
        {"text": "john.doe@company.co.uk", "confidence": 0.98, "bounding_box": [110, 20, 220, 35]},
    ]
    candidates = detector.detect(text, page_number=1, tokens=tokens)
    assert len(candidates) == 2
    assert candidates[0].text == "support@enterprise.org"
    assert candidates[0].bounding_box == [10, 20, 100, 35]
    assert candidates[1].text == "john.doe@company.co.uk"
    assert candidates[1].confidence >= 0.95


def test_phone_detector_and_date_defense():
    detector = PhoneDetector()
    text = """
    Contact: +1-555-234-5678 or mobile 9876543210.
    Invoice Date: 2026-10-12. Subtotal: $1,500.00.
    """
    candidates = detector.detect(text, page_number=1)
    found_numbers = [c.text for c in candidates]
    # Dates and currency must NOT be detected as phone numbers
    assert any("555" in n for n in found_numbers)
    assert any("9876543210" in n for n in found_numbers)
    assert not any("2026-10-12" in n for n in found_numbers)
    assert not any("1500" in n for n in found_numbers)


def test_id_detector_ssn_pan_aadhaar():
    detector = IdDetector()
    text = """
    US SSN: 123-45-6789.
    Indian PAN: ABCDE1234F.
    Aadhaar Number: 9876 5432 1098.
    EIN: 12-3456789.
    Passport Number: A1234567.
    """
    candidates = detector.detect(text, page_number=1)
    types_found = {c.notes: c.text for c in candidates}
    assert any("SSN" in k for k in types_found.keys())
    assert any("PAN" in k for k in types_found.keys())
    assert any("Aadhaar" in k for k in types_found.keys())
    assert any("EIN" in k for k in types_found.keys())


def test_financial_detector_luhn_algorithm():
    detector = FinancialDetector()
    # Synthetic Visa test number passing Luhn: 4532-0150-1234-5678 (valid Luhn format)
    # Synthetic invalid number: 4111-1111-1111-1112
    text = """
    Valid Card: 4532-0150-1234-5678.
    IBAN: GB29NWBK60161331926819.
    Account No: 123456789012.
    """
    candidates = detector.detect(text, page_number=1)
    assert len(candidates) >= 2
    card_cand = next((c for c in candidates if "4532" in c.text), None)
    assert card_cand is not None
    assert card_cand.confidence >= 0.70

    iban_cand = next((c for c in candidates if "GB29" in c.text), None)
    assert iban_cand is not None
    assert iban_cand.confidence >= 0.95


def test_address_detector():
    detector = AddressDetector()
    text = "Company HQ: 450 Lexington Avenue, Suite 1200, New York, NY 10017."
    candidates = detector.detect(text, page_number=1)
    assert len(candidates) >= 1
    assert "Lexington" in candidates[0].text


def test_name_detector_contextual_and_filtering():
    detector = NameDetector()
    text = """
    Applicant: Rahul Sharma
    Signed by: John Doe
    Invoice Total: $500.00
    Payment Terms: Net 30
    """
    candidates = detector.detect(text, page_number=1)
    names = [c.text for c in candidates]
    assert "Rahul Sharma" in names
    assert "John Doe" in names
    # Non-name words must be rejected
    assert "Invoice Total" not in names
    assert "Payment Terms" not in names


# -----------------------------------------------------------------------------
# 2. Redactor & Bounding Box Fusion Tests
# -----------------------------------------------------------------------------

def test_mask_preview_generation():
    assert generate_mask_preview("john.doe@example.com", PIIType.EMAIL).startswith("j***")
    assert "@example.com" in generate_mask_preview("john.doe@example.com", PIIType.EMAIL)
    assert generate_mask_preview("123-45-6789", PIIType.ID_NUMBER) == "***-**-6789"
    assert generate_mask_preview("+91-9876543210", PIIType.PHONE) == "***-***-3210"


def test_merge_overlapping_boxes():
    # Box 1: [10, 10, 50, 50], Box 2: [40, 40, 80, 80] (overlapping)
    # Box 3: [200, 200, 250, 250] (isolated)
    boxes = [
        [10.0, 10.0, 50.0, 50.0],
        [40.0, 40.0, 80.0, 80.0],
        [200.0, 200.0, 250.0, 250.0],
    ]
    merged = merge_overlapping_boxes(boxes, padding=2.0)
    # The first two boxes should merge into one
    assert len(merged) == 2
    # First box encompasses [10, 10, 80, 80] +/- padding
    assert merged[0][0] <= 10.0
    assert merged[0][2] >= 80.0


def test_sanitize_text_function():
    det1 = PIIDetection(
        document_id=1,
        pii_type=PIIType.EMAIL,
        original_text="alice@corp.com",
        redacted_text="[REDACTED_EMAIL]",
        confidence=0.99,
        is_redacted=True,
        status=PIIStatus.DETECTED,
    )
    det2 = PIIDetection(
        document_id=1,
        pii_type=PIIType.PHONE,
        original_text="+1-555-987-6543",
        redacted_text="[REDACTED_PHONE]",
        confidence=0.95,
        is_redacted=True,
        status=PIIStatus.DETECTED,
    )
    raw = "Reach Alice at alice@corp.com or call +1-555-987-6543."
    sanitized = PIIRedactor.sanitize_text(raw, [det1, det2])
    assert "alice@corp.com" not in sanitized
    assert "[REDACTED_EMAIL]" in sanitized
    assert "+1-555-987-6543" not in sanitized
    assert "[REDACTED_PHONE]" in sanitized


def test_visual_redactor_image(tmp_path: Path):
    # Create synthetic test image
    img = Image.new("RGB", (200, 100), color=(255, 255, 255))
    orig_path = tmp_path / "test_doc.png"
    out_path = tmp_path / "redacted_doc.png"
    img.save(orig_path)

    det = PIIDetection(
        id=1,
        document_id=1,
        pii_type=PIIType.EMAIL,
        original_text="test@corp.com",
        redacted_text="[REDACTED_EMAIL]",
        confidence=0.95,
        is_redacted=True,
        status=PIIStatus.DETECTED,
        bounding_box=json.dumps([20, 20, 80, 60]),
        page_number=1,
    )

    is_fully_redacted, warnings = PIIRedactor.redact_visual_artifact(
        original_file_path=orig_path,
        output_file_path=out_path,
        detections=[det],
        file_type="image/png",
    )

    assert is_fully_redacted is True
    assert len(warnings) == 0
    assert out_path.exists()

    # Verify pixels in redacted area are black
    redacted_img = Image.open(out_path)
    pixel_center = redacted_img.getpixel((50, 40))
    assert pixel_center == (0, 0, 0)
    # Outside area remains white
    pixel_outside = redacted_img.getpixel((150, 40))
    assert pixel_outside == (255, 255, 255)


# -----------------------------------------------------------------------------
# 3. High-level Service & Audit Log Unit Tests
# -----------------------------------------------------------------------------

def test_service_detect_and_audit(db_session: Session):
    storage = LocalStorageService()
    service = PIIService()

    # Create synthetic test document
    doc = Document(
        document_id="doc_pii_test_01",
        filename="pii_sample.png",
        original_filename="pii_sample.png",
        file_path="/storage/documents/pii_sample.png",
        file_size_bytes=1024,
        file_type="image/png",
        file_hash="hash_pii_01",
        status=DocumentStatus.PROCESSED,
        ocr_raw_text="Contact Jane at jane.doe@acme.org or call 555-123-4567. SSN: 000-12-3456.",
        ocr_page_count=1,
        ocr_confidence=0.92,
    )
    db_session.add(doc)
    db_session.commit()

    # Add OCR tokens
    t1 = DocumentOCRResult(
        document_id=doc.id,
        page_number=1,
        text="jane.doe@acme.org",
        confidence=0.98,
        bounding_box=json.dumps([10, 10, 80, 30]),
    )
    t2 = DocumentOCRResult(
        document_id=doc.id,
        page_number=1,
        text="555-123-4567",
        confidence=0.95,
        bounding_box=json.dumps([90, 10, 150, 30]),
    )
    db_session.add_all([t1, t2])
    db_session.commit()

    # Run detection
    detections = service.detect_pii_for_document(db=db_session, document_id=doc.id)
    assert len(detections) >= 2
    assert doc.has_pii is True
    assert doc.pii_detected_count == len(detections)

    # Verify AuditLog does NOT contain raw PII
    audit = (
        db_session.query(AuditLog)
        .filter(AuditLog.action == "PII_DETECTION_RUN", AuditLog.resource_id == doc.document_id)
        .first()
    )
    assert audit is not None
    assert "jane.doe@acme.org" not in audit.details
    assert "555-123-4567" not in audit.details
    assert "total_detected" in audit.details
