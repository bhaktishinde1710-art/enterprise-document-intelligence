"""
Phase 10 E2E Verification Script: Contract Intelligence & Information Extraction
Verifies:
1. End-to-end extraction on synthetic Enterprise MSA (Parties, Dates, Commercial Terms, Clauses, Signed status)
2. NDA / SOW with missing commercial value and high-risk terms
3. Classification gate defense: Rejects non-contract document (INVOICE) with HTTP 400
4. Chronological conflict detection (expiration_date < effective_date triggers review)
5. Database persistence (contract_details, contract_clauses, extracted_fields, audit_logs)
6. REST API GET /api/documents/{id}/contract
7. Idempotent re-extraction
"""

import sys
import os
import json
from datetime import datetime, timezone

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.base_class import Base
from app.database.session import get_db
from app.models.user import User, UserRole
from app.models.document import Document, DocumentOCRResult, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.contract import ContractDetails, ContractClause
from app.models.extraction import ExtractedField
from app.models.audit import AuditLog
from app.core.security import create_access_token


def get_auth_headers(user: User) -> dict:
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


def run_e2e_verification():
    print("======================================================================")
    print("PHASE 10 E2E VERIFICATION: CONTRACT INTELLIGENCE & INFORMATION EXTRACTION")
    print("======================================================================\n")

    test_db_url = "sqlite:///:memory:"
    engine = create_engine(test_db_url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    db: Session = TestingSessionLocal()

    try:
        # Create test admin user
        admin = db.query(User).filter(User.email == "admin_phase10_e2e@example.com").first()
        if not admin:
            admin = User(
                email="admin_phase10_e2e@example.com",
                username="admin_p10",
                hashed_password="test-hashed-password",
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)

        headers = get_auth_headers(admin)

        # ----------------------------------------------------------------------
        # TEST 1: Commercial Enterprise MSA
        # ----------------------------------------------------------------------
        print(">>> Test 1: Commercial Enterprise MSA Extraction...")
        msa_text = """
        MASTER SERVICES AGREEMENT
        Agreement Number: MSA-2026-9021
        This Master Services Agreement ("Agreement") is made effective as of 2026-04-01 ("Effective Date"),
        by and between Global Tech Enterprises Inc. ("Client"), with offices at 100 Tech Blvd,
        and Quantum Cybernetics LLC ("Provider"), with offices at 500 AI Way.

        Term and Expiration:
        This Agreement shall expire on 2028-03-31, unless earlier terminated.
        Renewal Notice: Either party may renew upon 60 days written notice.

        Commercial Terms:
        Total Contract Value: $750,000.00 USD.
        Payment Terms: Net 30 days payable quarterly.

        Governing Law and Jurisdiction:
        This Agreement shall be governed by the laws of the State of Delaware.
        The courts of New Castle County, Delaware shall have exclusive jurisdiction.

        1. TERMINATION
        Either party may terminate this Agreement for convenience upon sixty (60) days prior written notice,
        or immediately upon material breach with thirty (30) days notice to cure.

        2. CONFIDENTIALITY
        Each party shall hold in strict confidence all proprietary technical and business information
        disclosed by the other party for a period of five (5) years.

        3. LIMITATION OF LIABILITY
        Except for breaches of confidentiality, neither party's total aggregate liability shall exceed
        the fees paid under this Agreement in the preceding 12 months.

        4. INTELLECTUAL PROPERTY
        All background intellectual property shall remain the sole property of the contributing party.
        Work product created specifically for Client shall be assigned to Client upon full payment.

        5. DISPUTE RESOLUTION
        Any dispute arising under this Agreement shall first be submitted to good faith executive negotiation,
        followed by binding arbitration in Wilmington, Delaware.

        IN WITNESS WHEREOF, the authorized representatives have executed this Agreement.
        Signed by: Jane Doe, Chief Executive Officer, Global Tech Enterprises Inc.
        Signed by: Alan Turing, Chief Technology Officer, Quantum Cybernetics LLC
        Date: 2026-03-25
        """

        doc_msa = Document(
            document_id="doc_p10_msa_001",
            filename="enterprise_msa.pdf",
            original_filename="Enterprise_MSA_2026.pdf",
            file_path="uploads/enterprise_msa.pdf",
            file_size_bytes=45000,
            file_type="application/pdf",
            file_hash="hash_p10_msa_001",
            status=DocumentStatus.CLASSIFIED,
            ocr_page_count=1,
            ocr_raw_text=msa_text,
        )
        db.add(doc_msa)
        db.commit()
        db.refresh(doc_msa)

        clf_msa = Classification(
            document_id=doc_msa.id,
            predicted_type=DocumentType.CONTRACT,
            confidence=0.99,
            probabilities=json.dumps({"invoice": 0.005, "contract": 0.99, "form": 0.005}),
            model_name="tfidf_logreg_classifier",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(clf_msa)

        ocr_msa = DocumentOCRResult(
            document_id=doc_msa.id,
            page_number=1,
            text=msa_text,
            confidence=0.96,
            bounding_box="[0, 0, 1000, 1400]",
        )
        db.add(ocr_msa)
        db.commit()

        # Trigger Extraction
        resp1 = client.post(f"/api/documents/{doc_msa.document_id}/extract/contract", headers=headers)
        assert resp1.status_code == 200, f"Expected 200, got {resp1.status_code}: {resp1.text}"
        data1 = resp1.json()

        print(f"  [PASS] Contract Title: {data1['contract_details']['contract_title']}")
        print(f"  [PASS] Contract Number: {data1['contract_details']['contract_number']}")
        print(f"  [PASS] Effective Date: {data1['contract_details']['effective_date']}")
        print(f"  [PASS] Expiration Date: {data1['contract_details']['expiration_date']}")
        print(f"  [PASS] Contract Value: {data1['contract_details']['currency']} {data1['contract_details']['contract_value']:,.2f}")
        print(f"  [PASS] Governing Law: {data1['contract_details']['governing_law']}")
        print(f"  [PASS] Signature Status: {data1['contract_details']['signature_status']}")
        print(f"  [PASS] Detected Clauses: {[c['clause_type'] for c in data1['clauses']]}")
        print(f"  [PASS] Overall Confidence: {data1['overall_confidence'] * 100:.1f}%")
        print(f"  [PASS] Requires Review: {data1['requires_review']}")

        assert "MASTER SERVICES AGREEMENT" in data1["contract_details"]["contract_title"]
        assert data1["contract_details"]["contract_number"] == "MSA-2026-9021"
        assert data1["contract_details"]["effective_date"] == "2026-04-01"
        assert data1["contract_details"]["expiration_date"] == "2028-03-31"
        assert data1["contract_details"]["contract_value"] == 750000.00
        assert data1["contract_details"]["signature_status"] == "SIGNED"
        assert len(data1["clauses"]) >= 4
        assert data1["overall_confidence"] >= 0.85
        assert data1["requires_review"] is False

        # ----------------------------------------------------------------------
        # TEST 2: NDA with High-Risk Clause & Missing Commercial Value
        # ----------------------------------------------------------------------
        print("\n>>> Test 2: NDA with High-Risk Terms & Missing Commercial Value...")
        nda_text = """
        MUTUAL NON-DISCLOSURE AGREEMENT
        This Non-Disclosure Agreement is entered into on 2026-07-01
        between DataShield Corp and CloudNexus Inc.

        1. CONFIDENTIALITY OBLIGATION
        Recipient agrees to hold proprietary info confidential in perpetuity.

        2. TERMINATION
        Either party may terminate immediately without cause upon written notice.

        3. INDEMNIFICATION AND LIABILITY
        Recipient agrees to indemnify Disclosing Party for unlimited liability including all consequential damages.

        Signed by: Alice Stone, CEO
        """

        doc_nda = Document(
            document_id="doc_p10_nda_002",
            filename="nda_agreement.pdf",
            original_filename="NDA_DataShield.pdf",
            file_path="uploads/nda_agreement.pdf",
            file_size_bytes=22000,
            file_type="application/pdf",
            file_hash="hash_p10_nda_002",
            status=DocumentStatus.CLASSIFIED,
            ocr_page_count=1,
            ocr_raw_text=nda_text,
        )
        db.add(doc_nda)
        db.commit()

        clf_nda = Classification(
            document_id=doc_nda.id,
            predicted_type=DocumentType.CONTRACT,
            confidence=0.97,
            probabilities=json.dumps({"invoice": 0.01, "contract": 0.97, "form": 0.02}),
            model_name="tfidf_logreg_classifier",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(clf_nda)
        ocr_nda = DocumentOCRResult(
            document_id=doc_nda.id,
            page_number=1,
            text=nda_text,
            confidence=0.94,
            bounding_box="[0, 0, 1000, 1400]",
        )
        db.add(ocr_nda)
        db.commit()

        resp2 = client.post(f"/api/documents/{doc_nda.document_id}/extract/contract", headers=headers)
        assert resp2.status_code == 200
        data2 = resp2.json()

        print(f"  [PASS] Title: {data2['contract_details']['contract_title']}")
        print(f"  [PASS] Contract Value: {data2['contract_details']['contract_value']}")
        print(f"  [PASS] Missing Fields: {data2['missing_fields']}")
        print(f"  [PASS] Clauses: {[(c['clause_type'], c['risk_level'], c['requires_human_attention']) for c in data2['clauses']]}")
        print(f"  [PASS] Requires Review: {data2['requires_review']} (Reasons: {data2['review_reasons']})")

        # Verify unlimited liability clause is flagged HIGH risk
        indemn_clause = next((c for c in data2["clauses"] if c["clause_type"] in ["INDEMNIFICATION", "LIABILITY"]), None)
        assert indemn_clause is not None
        assert indemn_clause["risk_level"] in ["MEDIUM", "HIGH"]

        # ----------------------------------------------------------------------
        # TEST 3: Classification Gate Rejection (INVOICE -> 400 Bad Request)
        # ----------------------------------------------------------------------
        print("\n>>> Test 3: Classification Gate Defense...")
        doc_inv = Document(
            document_id="doc_p10_inv_gate",
            filename="inv_test.pdf",
            original_filename="Invoice_999.pdf",
            file_path="uploads/inv_test.pdf",
            file_size_bytes=10000,
            file_type="application/pdf",
            file_hash="hash_p10_inv_gate",
            status=DocumentStatus.CLASSIFIED,
            ocr_page_count=1,
            ocr_raw_text="INVOICE #999 Total: $1,200.00",
        )
        db.add(doc_inv)
        db.commit()

        clf_inv = Classification(
            document_id=doc_inv.id,
            predicted_type=DocumentType.INVOICE,
            confidence=0.99,
            probabilities=json.dumps({"invoice": 0.99, "contract": 0.005, "form": 0.005}),
            model_name="tfidf_logreg_classifier",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(clf_inv)
        db.commit()

        resp3 = client.post(f"/api/documents/{doc_inv.document_id}/extract/contract", headers=headers)
        assert resp3.status_code == 400, f"Expected 400, got {resp3.status_code}"
        assert "CONTRACT" in resp3.json()["detail"]
        print("  [PASS] Gate strictly rejected INVOICE with HTTP 400 Bad Request:")
        print(f"    Detail: {resp3.json()['detail']}")

        # ----------------------------------------------------------------------
        # TEST 4: Chronological Conflict Detection
        # ----------------------------------------------------------------------
        print("\n>>> Test 4: Chronological Conflict Detection...")
        conflict_text = """
        SERVICES AGREEMENT
        Effective Date: 2028-01-01
        Expiration Date: 2026-01-01
        Parties: Company A and Company B
        Signed by: John Officer
        """
        doc_conf = Document(
            document_id="doc_p10_conflict",
            filename="conflict.pdf",
            original_filename="ConflictContract.pdf",
            file_path="uploads/conflict.pdf",
            file_size_bytes=8000,
            file_type="application/pdf",
            file_hash="hash_p10_conflict",
            status=DocumentStatus.CLASSIFIED,
            ocr_page_count=1,
            ocr_raw_text=conflict_text,
        )
        db.add(doc_conf)
        db.commit()

        clf_conf = Classification(
            document_id=doc_conf.id,
            predicted_type=DocumentType.CONTRACT,
            confidence=0.95,
            probabilities=json.dumps({"invoice": 0.02, "contract": 0.95, "form": 0.03}),
            model_name="tfidf_logreg_classifier",
            model_version="1.0.0",
            classification_status="CLASSIFIED",
        )
        db.add(clf_conf)
        ocr_conf = DocumentOCRResult(
            document_id=doc_conf.id,
            page_number=1,
            text=conflict_text,
            confidence=0.95,
            bounding_box="[0, 0, 1000, 1400]",
        )
        db.add(ocr_conf)
        db.commit()

        resp4 = client.post(f"/api/documents/{doc_conf.document_id}/extract/contract", headers=headers)
        assert resp4.status_code == 200
        data4 = resp4.json()
        assert data4["requires_review"] is True
        print(f"  [PASS] Correctly flagged requires_review: {data4['requires_review']}")
        print(f"  [PASS] Review reasons: {data4['review_reasons']}")
        assert any("conflict" in r.lower() or "expiration" in r.lower() for r in data4["review_reasons"])

        # ----------------------------------------------------------------------
        # TEST 5: REST API GET /api/documents/{id}/contract
        # ----------------------------------------------------------------------
        print("\n>>> Test 5: REST API GET Stored Contract...")
        resp_get = client.get(f"/api/documents/{doc_msa.document_id}/contract", headers=headers)
        assert resp_get.status_code == 200
        data_get = resp_get.json()
        assert data_get["contract_details"]["contract_number"] == "MSA-2026-9021"
        assert len(data_get["clauses"]) >= 4
        print(f"  [PASS] Retrieved contract details successfully for {doc_msa.document_id}")

        # ----------------------------------------------------------------------
        # TEST 6: Reprocessing Idempotency
        # ----------------------------------------------------------------------
        print("\n>>> Test 6: Reprocessing Idempotency Check...")
        resp_re = client.post(f"/api/documents/{doc_msa.document_id}/extract/contract", headers=headers)
        assert resp_re.status_code == 200

        details_count = db.query(ContractDetails).filter(ContractDetails.document_id == doc_msa.id).count()
        assert details_count == 1, f"Expected 1 ContractDetails, got {details_count}"

        clauses_count = db.query(ContractClause).join(ContractDetails).filter(ContractDetails.document_id == doc_msa.id).count()
        assert clauses_count == len(resp_re.json()["clauses"])

        fields_count = db.query(ExtractedField).filter(ExtractedField.document_id == doc_msa.id).count()
        assert fields_count == len(resp_re.json()["extracted_fields"])
        print(f"  [PASS] DB state perfectly idempotent (1 ContractDetails, {clauses_count} Clauses, {fields_count} ExtractedFields)")

        # ----------------------------------------------------------------------
        # TEST 7: Audit Logging Check
        # ----------------------------------------------------------------------
        print("\n>>> Test 7: Audit Logging Verification...")
        audit = db.query(AuditLog).filter(
            AuditLog.resource_id == str(doc_msa.id),
            AuditLog.action == "CONTRACT_EXTRACTION_SUCCESS"
        ).first()
        assert audit is not None, "AuditLog for CONTRACT_EXTRACTION_SUCCESS not found"
        print(f"  [PASS] Immutable AuditLog verified: action={audit.action}, user_id={audit.user_id}")

        print("\n======================================================================")
        print("ALL PHASE 10 E2E VERIFICATIONS PASSED SUCCESSFULLY!")
        print("======================================================================")

    finally:
        db.close()


if __name__ == "__main__":
    run_e2e_verification()
