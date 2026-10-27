import json
from datetime import date, datetime, timezone
import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.classification import Classification
from app.models.document import Document, DocumentOCRResult, DocumentStatus, DocumentType
from app.models.contract import ContractDetails, ContractClause
from app.models.extraction import ExtractedField
from app.models.user import User, UserRole
from app.services.extraction.invoice.base import ExtractedFieldValue
from app.services.extraction.contract.base import ExtractedParty, ExtractedClause, ContractExtractionResult
from app.services.extraction.contract.clause_detector import ClauseDetector
from app.services.extraction.contract.metadata_extractor import ContractMetadataExtractor
from app.services.extraction.contract.confidence import ContractConfidenceScorer
from app.services.extraction.contract.extractor import ContractExtractor
from app.services.extraction.contract_service import ContractExtractionService, get_contract_extraction_service


def _create_user(db: Session, email: str, role: UserRole) -> User:
    user = User(
        email=email,
        username=email.split("@")[0],
        hashed_password="test-hashed-password",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_header(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. METADATA EXTRACTOR UNIT TESTS
# ---------------------------------------------------------------------------

def test_extract_contract_title_and_number():
    text = """
    MASTER SERVICES AGREEMENT
    Contract Number: MSA-2026-8812
    This Master Services Agreement is entered into...
    """
    title_res = ContractMetadataExtractor.extract_contract_title([], text)
    assert title_res is not None
    assert "MASTER SERVICES AGREEMENT" in title_res.value

    ctype_res = ContractMetadataExtractor.derive_contract_type(title_res.value, text)
    assert ctype_res is not None
    assert "Master Services Agreement" in ctype_res.value

    num_res = ContractMetadataExtractor.extract_contract_number([], [], text)
    assert num_res is not None
    assert num_res.value == "MSA-2026-8812"


def test_extract_parties_with_roles():
    text = """
    This Agreement is entered into by and between Acme Global Corp ("Client")
    and Cyberdyne Systems LLC ("Provider").
    """
    parties = ContractMetadataExtractor.extract_parties([], text)
    assert len(parties) >= 2
    party_names = [p.name for p in parties]
    assert any("Acme Global" in name for name in party_names)
    assert any("Cyberdyne" in name for name in party_names)
    client_party = next(p for p in parties if "Acme Global" in p.name)
    assert client_party.role.lower() == "client"


def test_extract_dates_iso_and_ambiguity():
    text = """
    Effective Date: 2026-06-01
    Expiration Date: 2027-05-31
    Renewal Notice: 30 days prior to expiration
    """
    eff_val, exp_val, ren_val, not_val, not_days, warnings = ContractMetadataExtractor.extract_dates([], [], text)
    assert eff_val is not None
    assert eff_val.value == "2026-06-01"
    assert exp_val is not None
    assert exp_val.value == "2027-05-31"
    assert not_days == 30
    assert len(warnings) == 0

    # Ambiguous date format e.g. 05/06/2026
    ambiguous_text = "Effective Date: 05/06/2026"
    _, _, _, _, _, amb_warnings = ContractMetadataExtractor.extract_dates([], [], ambiguous_text)
    assert any("ambiguous" in w.lower() for w in amb_warnings)


def test_extract_governing_law_and_jurisdiction():
    text = """
    GOVERNING LAW
    This Agreement shall be governed by and construed in accordance with the laws of the State of Delaware,
    and the courts of New Castle County shall have exclusive jurisdiction.
    """
    gov_val, jur_val = ContractMetadataExtractor.extract_legal_venue([], [], text)
    assert gov_val is not None
    assert "Delaware" in gov_val.raw_value
    assert jur_val is not None
    assert "New Castle" in jur_val.raw_value


def test_extract_commercial_terms():
    text = """
    FEES AND PAYMENT
    Total contract value is $250,000.00 payable monthly net 30 days.
    """
    val_val, cur_val, terms_val, freq_val = ContractMetadataExtractor.extract_commercial_terms([], [], text)
    assert val_val is not None
    assert val_val.value == 250000.00
    assert cur_val is not None
    assert cur_val.value == "USD"
    assert terms_val is not None
    assert "net 30" in terms_val.raw_value.lower()
    assert freq_val is not None
    assert freq_val.value == "Monthly"


def test_extract_signature_status():
    signed_text = """
    IN WITNESS WHEREOF, the parties have executed this Agreement.
    Signed by John Doe, CEO
    Date: June 1, 2026
    """
    status_signed = ContractMetadataExtractor.extract_signature_status([], signed_text)
    assert status_signed is not None
    assert status_signed.value == "SIGNED"

    unsigned_text = """
    [DRAFT / UNSIGNED CONTRACT]
    Signature: _______________________
    """
    status_unsigned = ContractMetadataExtractor.extract_signature_status([], unsigned_text)
    assert status_unsigned is not None
    assert status_unsigned.value == "UNSIGNED"


# ---------------------------------------------------------------------------
# 2. CLAUSE DETECTOR UNIT TESTS
# ---------------------------------------------------------------------------

def test_detect_clauses_and_risk_assessment():
    text = """
    1. TERMINATION
    Either party may terminate this Agreement immediately without cause, or upon 30 days written notice.

    2. CONFIDENTIALITY
    Recipient shall protect Confidential Information with at least reasonable care for a period in perpetuity.

    3. LIMITATION OF LIABILITY
    IN NO EVENT SHALL EITHER PARTY BE LIABLE FOR UNLIMITED LIABILITY OR CONSEQUENTIAL DAMAGES.
    """
    clauses = ClauseDetector.detect_clauses(elements=[], raw_text=text)
    clause_types = [c.clause_type for c in clauses]
    assert "TERMINATION" in clause_types
    assert "CONFIDENTIALITY" in clause_types
    assert "LIABILITY" in clause_types

    # Check liability clause risk assessment
    liability_clause = next(c for c in clauses if c.clause_type == "LIABILITY")
    assert liability_clause.risk_level in ["MEDIUM", "HIGH"]
    assert liability_clause.confidence > 0.7


# ---------------------------------------------------------------------------
# 3. CONFIDENCE SCORER & REVIEW DECISION TESTS
# ---------------------------------------------------------------------------

def test_confidence_scorer_date_conflict():
    fields = {
        "contract_title": ExtractedFieldValue(field_name="contract_title", value="CONSULTING AGREEMENT", raw_value="Consulting Agreement", confidence=0.9),
        "contract_number": ExtractedFieldValue(field_name="contract_number", value="CA-101", raw_value="CA-101", confidence=0.9),
        "effective_date": ExtractedFieldValue(field_name="effective_date", value="2027-01-01", raw_value="2027-01-01", confidence=0.9),
        "expiration_date": ExtractedFieldValue(field_name="expiration_date", value="2026-01-01", raw_value="2026-01-01", confidence=0.9),
        "signature_status": ExtractedFieldValue(field_name="signature_status", value="SIGNED", raw_value="Signed", confidence=0.9),
    }
    parties = [ExtractedParty(name="Client Co", role="client")]
    clauses = [
        ExtractedClause(
            clause_type="TERMINATION", clause_text="Termination clause text",
            confidence=0.9, risk_level="LOW", requires_human_attention=False,
            page_number=1, bounding_box=[10, 10, 100, 100]
        )
    ]
    date_warnings = ["Chronological conflict: Expiration date (2026-01-01) precedes Effective date (2027-01-01)."]
    overall_conf, field_confs, requires_review, review_reasons, missing_fields, warnings = (
        ContractConfidenceScorer.evaluate(fields, parties, clauses, date_warnings=date_warnings)
    )
    assert requires_review is True
    assert any("conflict" in r.lower() or "expiration" in r.lower() for r in review_reasons)


def test_confidence_scorer_clean_contract():
    fields = {
        "contract_title": ExtractedFieldValue(field_name="contract_title", value="MASTER SERVICES AGREEMENT", raw_value="Master Services Agreement", confidence=0.95),
        "effective_date": ExtractedFieldValue(field_name="effective_date", value="2026-01-01", raw_value="2026-01-01", confidence=0.95),
        "governing_law": ExtractedFieldValue(field_name="governing_law", value="State of California", raw_value="State of California", confidence=0.9),
        "contract_value": ExtractedFieldValue(field_name="contract_value", value=100000.0, raw_value="100,000", data_type="decimal", confidence=0.9),
        "payment_terms": ExtractedFieldValue(field_name="payment_terms", value="Net 30", raw_value="Net 30", confidence=0.9),
        "signature_status": ExtractedFieldValue(field_name="signature_status", value="SIGNED", raw_value="Signed", confidence=0.9),
    }
    parties = [
        ExtractedParty(name="Alpha Corp", role="client"),
        ExtractedParty(name="Beta LLC", role="provider"),
    ]
    clauses = [
        ExtractedClause(clause_type="TERMINATION", clause_text="Standard 30 days notice", confidence=0.95, risk_level="LOW", requires_human_attention=False, page_number=1),
        ExtractedClause(clause_type="CONFIDENTIALITY", clause_text="Mutual confidentiality 3 years", confidence=0.95, risk_level="LOW", requires_human_attention=False, page_number=1),
        ExtractedClause(clause_type="LIABILITY", clause_text="Limited to fees paid under contract", confidence=0.92, risk_level="LOW", requires_human_attention=False, page_number=1),
    ]
    overall_conf, field_confs, requires_review, review_reasons, missing_fields, warnings = (
        ContractConfidenceScorer.evaluate(fields, parties, clauses)
    )
    assert overall_conf >= 0.80
    assert requires_review is False


# ---------------------------------------------------------------------------
# 4. SERVICE & ENDPOINT INTEGRATION TESTS
# ---------------------------------------------------------------------------

@pytest.fixture
def test_contract_doc(db_session: Session) -> Document:
    doc = Document(
        document_id="doc_test_contract_001",
        filename="test_contract.pdf",
        original_filename="Enterprise_MSA.pdf",
        file_path="uploads/test_contract.pdf",
        file_size_bytes=15000,
        file_type="application/pdf",
        file_hash="testhashcontract001",
        status=DocumentStatus.CLASSIFIED,
        ocr_page_count=1,
        ocr_raw_text="""
        MASTER SERVICES AGREEMENT
        Contract No: MSA-2026-5544
        Between Enterprise One Corp ("Customer") and Cloud Services Inc ("Provider")
        Effective Date: 2026-05-01
        Expiration Date: 2027-04-30
        Total Contract Value: $120,000.00 USD
        Payment Terms: Net 30 days, payable monthly.
        Governing Law: This Agreement is governed by the laws of New York.
        
        1. TERMINATION
        Either party may terminate this Agreement upon thirty (30) days prior written notice.
        
        2. CONFIDENTIALITY
        Each party agrees to maintain confidentiality of proprietary information.
        
        3. LIMITATION OF LIABILITY
        Each party's aggregate liability under this Agreement shall not exceed the amounts paid in the preceding 12 months.
        
        IN WITNESS WHEREOF, the parties have executed this Agreement.
        Signed by: John Smith, VP
        """,
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    # Add Classification record (CONTRACT)
    clf = Classification(
        document_id=doc.id,
        predicted_type=DocumentType.CONTRACT,
        confidence=0.98,
        probabilities=json.dumps({"invoice": 0.01, "contract": 0.98, "form": 0.01}),
        model_name="tfidf_logreg_classifier",
        model_version="1.0.0",
        classification_status="CLASSIFIED",
    )
    db_session.add(clf)

    # Add OCR Result record
    ocr_result = DocumentOCRResult(
        document_id=doc.id,
        page_number=1,
        text=doc.ocr_raw_text,
        confidence=0.95,
        bounding_box="[0, 0, 1000, 1400]",
    )
    db_session.add(ocr_result)
    db_session.commit()
    return doc


def test_contract_classification_gate_rejection(client: TestClient, db_session: Session):
    """Verify that attempting to extract contract on an INVOICE document returns HTTP 400 Bad Request."""
    admin_user = _create_user(db_session, "admin_gate@example.com", UserRole.ADMIN)

    # Create document classified as INVOICE
    inv_doc = Document(
        document_id="doc_gate_invoice_001",
        filename="invoice.pdf",
        original_filename="Invoice.pdf",
        file_path="uploads/invoice.pdf",
        file_size_bytes=5000,
        file_type="application/pdf",
        file_hash="hashgateinvoice001",
        status=DocumentStatus.CLASSIFIED,
        ocr_raw_text="Invoice #12345 Total: $500.00",
    )
    db_session.add(inv_doc)
    db_session.commit()

    clf = Classification(
        document_id=inv_doc.id,
        predicted_type=DocumentType.INVOICE,
        confidence=0.96,
        probabilities=json.dumps({"invoice": 0.96, "contract": 0.02, "form": 0.02}),
        model_name="tfidf_logreg_classifier",
        model_version="1.0.0",
        classification_status="CLASSIFIED",
    )
    db_session.add(clf)
    db_session.commit()

    resp = client.post(
        f"/api/documents/{inv_doc.document_id}/extract/contract",
        headers=_auth_header(admin_user),
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert "CONTRACT" in resp.json()["detail"]


def test_contract_extraction_service_and_api(client: TestClient, db_session: Session, test_contract_doc: Document):
    """Verify full extraction pipeline, database persistence, and API response."""
    admin_user = _create_user(db_session, "admin_contract@example.com", UserRole.ADMIN)

    resp = client.post(
        f"/api/documents/{test_contract_doc.document_id}/extract/contract",
        headers=_auth_header(admin_user),
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert data["document_id"] == test_contract_doc.document_id
    assert data["contract_details"] is not None
    assert "MASTER SERVICES AGREEMENT" in data["contract_details"]["contract_title"]
    assert data["contract_details"]["contract_number"] == "MSA-2026-5544"
    assert data["contract_details"]["effective_date"] == "2026-05-01"
    assert data["contract_details"]["expiration_date"] == "2027-04-30"
    assert data["contract_details"]["contract_value"] == 120000.00
    assert data["contract_details"]["currency"] == "USD"
    assert "New York" in data["contract_details"]["governing_law"]
    assert data["contract_details"]["signature_status"] == "SIGNED"

    # Verify clauses detected
    assert len(data["clauses"]) >= 2
    clause_types = [c["clause_type"] for c in data["clauses"]]
    assert "TERMINATION" in clause_types
    assert "CONFIDENTIALITY" in clause_types

    # Verify extracted fields provenance
    assert len(data["extracted_fields"]) >= 5
    field_names = [ef["field_name"] for ef in data["extracted_fields"]]
    assert "contract_title" in field_names
    assert "effective_date" in field_names
    assert "contract_value" in field_names

    # Verify DB persistence
    con_db = db_session.query(ContractDetails).filter(ContractDetails.document_id == test_contract_doc.id).first()
    assert con_db is not None
    assert con_db.contract_number == "MSA-2026-5544"

    db_clauses = db_session.query(ContractClause).filter(ContractClause.contract_id == con_db.id).all()
    assert len(db_clauses) == len(data["clauses"])

    # Test GET endpoint
    get_resp = client.get(
        f"/api/documents/{test_contract_doc.document_id}/contract",
        headers=_auth_header(admin_user),
    )
    assert get_resp.status_code == status.HTTP_200_OK
    assert get_resp.json()["contract_details"]["contract_number"] == "MSA-2026-5544"


def test_contract_extraction_idempotency(client: TestClient, db_session: Session, test_contract_doc: Document):
    """Verify that running extract/contract multiple times does not duplicate database records."""
    admin_user = _create_user(db_session, "admin_idemp@example.com", UserRole.ADMIN)

    # First run
    resp1 = client.post(
        f"/api/documents/{test_contract_doc.document_id}/extract/contract",
        headers=_auth_header(admin_user),
    )
    assert resp1.status_code == status.HTTP_200_OK

    # Second run
    resp2 = client.post(
        f"/api/documents/{test_contract_doc.document_id}/extract/contract",
        headers=_auth_header(admin_user),
    )
    assert resp2.status_code == status.HTTP_200_OK

    # Check database counts
    con_details_count = (
        db_session.query(ContractDetails)
        .filter(ContractDetails.document_id == test_contract_doc.id)
        .count()
    )
    assert con_details_count == 1

    extracted_fields_count = (
        db_session.query(ExtractedField)
        .filter(ExtractedField.document_id == test_contract_doc.id)
        .count()
    )
    assert extracted_fields_count == len(resp2.json()["extracted_fields"])
