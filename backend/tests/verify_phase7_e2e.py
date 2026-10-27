import io
import json
import sys
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.main import app
from tests.conftest import client as test_client_fixture, test_engine, Base
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.classification import Classification
from app.models.audit import AuditLog
from sqlalchemy.orm import sessionmaker
from app.database.session import get_db


def create_image_document(lines: list, size=(900, 480)) -> bytes:
    """Helper to render synthetic document text onto an image for OCR + Classification testing."""
    img = Image.new("RGB", size, color=(255, 255, 255))
    d = ImageDraw.Draw(img)
    y_offset = 25
    for line in lines:
        d.text((30, y_offset), line, fill=(0, 0, 0))
        y_offset += 36
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def run_e2e_verification():
    print("=" * 70)
    print("STARTING PHASE 7 END-TO-END DOCUMENT CLASSIFICATION VERIFICATION")
    print("=" * 70)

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

    # 1. Authenticate Operator
    print("\n[Step 1] Authenticating enterprise operator...")
    reg_payload = {
        "email": "phase7_operator@enterprise.com",
        "username": "phase7_operator",
        "password": "Password123!",
        "full_name": "Phase 7 Operator",
        "role": "ADMIN",
    }
    client.post("/api/v1/auth/register", json=reg_payload)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "phase7_operator", "password": "Password123!"},
    )
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("[OK] User authenticated with JWT token.")

    # 2. INVOICE Full Lifecycle Test: Upload -> OCR -> Classify -> DB -> GET
    print("\n[Step 2] Testing INVOICE Document Pipeline...")
    inv_png = create_image_document([
        "ACME ENTERPRISE INDUSTRIAL SOLUTIONS LLC",
        "COMMERCIAL INVOICE NUMBER: INV-2026-8801",
        "BILLED TO: SUMMIT FINANCIAL PARTNERS",
        "PURCHASE ORDER: PO-99401 | PAYMENT TERMS: NET 30",
        "ITEM: ENTERPRISE CLOUD SERVER SUBSCRIPTION | QTY: 2 | UNIT: $4,500.00",
        "ITEM: INDUSTRIAL HYDRAULIC PUMP MODEL HP-90 | QTY: 1 | UNIT: $3,200.00",
        "SUBTOTAL AMOUNT: $12,200.00 | SALES TAX 8.25%: $1,006.50",
        "TOTAL AMOUNT DUE: $13,206.50 | REMIT PAYMENT TO CHASE BANK",
        "BANK ROUTING: 021000021 | ACCOUNT NUMBER: 98402918402",
    ], size=(900, 420))

    up_inv = client.post(
        "/api/documents/upload",
        files={"file": ("acme_commercial_invoice.png", io.BytesIO(inv_png), "image/png")},
        headers=headers,
    )
    assert up_inv.status_code == 201
    inv_doc_id = up_inv.json()["document_id"]
    print(f"[OK] Uploaded INVOICE document: {inv_doc_id}")

    # OCR step
    ocr_inv = client.post(f"/api/documents/{inv_doc_id}/ocr", headers=headers)
    assert ocr_inv.status_code == 200
    print(f"[OK] OCR extracted {len(ocr_inv.json()['full_text'])} chars with {ocr_inv.json()['ocr_engine']}")

    # Classify step
    cls_inv = client.post(f"/api/documents/{inv_doc_id}/classify", headers=headers)
    assert cls_inv.status_code == 200
    inv_data = cls_inv.json()
    print(f"[OK] Classifier output: class='{inv_data['predicted_class']}', confidence={inv_data['confidence']*100:.1f}%, latency={inv_data['inference_time_ms']}ms")
    print(f"     Class Probabilities: {inv_data['probabilities']}")
    assert inv_data["predicted_class"] == "INVOICE"
    assert inv_data["confidence"] >= 0.70
    assert inv_data["status"] == "CLASSIFIED"

    # GET Classification endpoint verify
    get_inv = client.get(f"/api/documents/{inv_doc_id}/classification", headers=headers)
    assert get_inv.status_code == 200
    assert get_inv.json()["predicted_class"] == "INVOICE"
    print("[OK] Verified GET /api/documents/{id}/classification returns accurate classification result.")

    # 3. CONTRACT Full Lifecycle Test: Upload -> OCR -> Classify
    print("\n[Step 3] Testing CONTRACT Document Pipeline...")
    contract_png = create_image_document([
        "MASTER SERVICES AGREEMENT",
        "THIS AGREEMENT IS ENTERED INTO AS OF THE EFFECTIVE DATE",
        "BY AND BETWEEN FIRST PARTY AND SECOND PARTY",
        "WHEREAS FIRST PARTY PROVIDES SPECIALIZED SERVICES",
        "AND WHEREAS SECOND PARTY DESIRES TO ENGAGE FIRST PARTY",
        "NOW THEREFORE IN CONSIDERATION OF THE MUTUAL COVENANTS",
        "SECTION 1: DEFINITIONS AND CONFIDENTIAL INFORMATION",
        "SECTION 2: TERM AND TERMINATION EITHER PARTY MAY TERMINATE",
        "SECTION 3: INDEMNIFICATION AND GOVERNING LAW DELAWARE",
        "IN WITNESS WHEREOF THE PARTIES HAVE EXECUTED THIS AGREEMENT",
    ], size=(950, 550))

    up_con = client.post(
        "/api/documents/upload",
        files={"file": ("master_nda_agreement.png", io.BytesIO(contract_png), "image/png")},
        headers=headers,
    )
    assert up_con.status_code == 201
    con_doc_id = up_con.json()["document_id"]
    print(f"[OK] Uploaded CONTRACT document: {con_doc_id}")

    # OCR step
    ocr_con = client.post(f"/api/documents/{con_doc_id}/ocr", headers=headers)
    assert ocr_con.status_code == 200
    print(f"[OK] OCR extracted {len(ocr_con.json()['full_text'])} chars with {ocr_con.json()['ocr_engine']}")

    # Classify step
    cls_con = client.post(f"/api/documents/{con_doc_id}/classify", headers=headers)
    assert cls_con.status_code == 200
    con_data = cls_con.json()
    print(f"[OK] Classifier output: class='{con_data['predicted_class']}', confidence={con_data['confidence']*100:.1f}%, latency={con_data['inference_time_ms']}ms")
    print(f"     Class Probabilities: {con_data['probabilities']}")
    assert con_data["predicted_class"] == "CONTRACT"
    assert con_data["confidence"] >= 0.70
    assert con_data["status"] == "CLASSIFIED"

    # 4. FORM Full Lifecycle Test: Upload -> OCR -> Classify
    print("\n[Step 4] Testing FORM Document Pipeline...")
    form_png = create_image_document([
        "DEPARTMENT OF THE TREASURY INTERNAL REVENUE SERVICE",
        "FORM W-9 REQUEST FOR TAXPAYER IDENTIFICATION NUMBER AND CERTIFICATION",
        "PART I: TAXPAYER IDENTIFICATION AND EMPLOYEE REGISTRATION",
        "1. NAME AS SHOWN ON INCOME TAX RETURN: ALEXANDER J MERCER",
        "CHECK APPROPRIATE BOX FOR FEDERAL TAX CLASSIFICATION: [X] C CORPORATION",
        "PART II: TAXPAYER IDENTIFICATION NUMBER TIN",
        "SOCIAL SECURITY NUMBER: [ ]-[ ]-[8812] | EMPLOYER IDENTIFICATION NUMBER EIN: 74-9920194",
        "PART III: CERTIFICATION UNDER PENALTIES OF PERJURY",
        "I CERTIFY THAT I AM NOT SUBJECT TO BACKUP WITHHOLDING AND AM A US PERSON",
        "SIGNATURE OF US PERSON APPLICANT FORM SUBMISSION COMPLETED",
    ], size=(950, 560))

    up_frm = client.post(
        "/api/documents/upload",
        files={"file": ("irs_form_w9.png", io.BytesIO(form_png), "image/png")},
        headers=headers,
    )
    assert up_frm.status_code == 201
    frm_doc_id = up_frm.json()["document_id"]
    print(f"[OK] Uploaded FORM document: {frm_doc_id}")

    # OCR step
    ocr_frm = client.post(f"/api/documents/{frm_doc_id}/ocr", headers=headers)
    assert ocr_frm.status_code == 200
    print(f"[OK] OCR extracted {len(ocr_frm.json()['full_text'])} chars with {ocr_frm.json()['ocr_engine']}")

    # Classify step
    cls_frm = client.post(f"/api/documents/{frm_doc_id}/classify", headers=headers)
    assert cls_frm.status_code == 200
    frm_data = cls_frm.json()
    print(f"[OK] Classifier output: class='{frm_data['predicted_class']}', confidence={frm_data['confidence']*100:.1f}%, latency={frm_data['inference_time_ms']}ms")
    print(f"     Class Probabilities: {frm_data['probabilities']}")
    assert frm_data["predicted_class"] == "FORM"
    assert frm_data["confidence"] >= 0.70
    assert frm_data["status"] == "CLASSIFIED"

    # 5. Missing OCR Prerequisite Gate Check
    print("\n[Step 5] Testing Missing OCR Prerequisite Defense...")
    raw_doc = client.post(
        "/api/documents/upload",
        files={"file": ("unprocessed_doc.png", io.BytesIO(inv_png), "image/png")},
        headers=headers,
    )
    raw_id = raw_doc.json()["document_id"]
    classify_no_ocr = client.post(f"/api/documents/{raw_id}/classify", headers=headers)
    assert classify_no_ocr.status_code == 400
    print(f"[OK] Properly rejected classification prior to OCR: {classify_no_ocr.json()['detail']}")

    # 6. Low-Confidence Ambiguous Document Gate Check
    print("\n[Step 6] Testing Low-Confidence / Human Review Flagging...")
    db = SessionTest()
    ambiguous_doc = Document(
        document_id="doc_ambiguous_short",
        filename="ambiguous_note.pdf",
        original_filename="ambiguous_note.pdf",
        file_path="/storage/documents/ambiguous_note.pdf",
        file_size_bytes=512,
        file_type="application/pdf",
        file_hash="hash_ambiguous_doc",
        status=DocumentStatus.OCR_COMPLETED,
        ocr_raw_text="The quick brown fox jumps over the lazy dog memo sample text.",
        ocr_confidence=0.95,
    )
    db.add(ambiguous_doc)
    db.commit()
    db.close()

    # Low confidence handling test with threshold
    from app.services.classification.inference import MLClassifierEngine
    engine = MLClassifierEngine.get_instance()
    low_conf_result = engine.predict("The quick brown fox jumps over the lazy dog memo", confidence_threshold=0.99)
    assert low_conf_result.status == "REVIEW_REQUIRED"
    print(f"[OK] Handled low-confidence edge case: confidence={low_conf_result.confidence*100:.1f}%, status='{low_conf_result.status}' (routed to HITL review)")

    print("\n" + "=" * 70)
    print("ALL PHASE 7 END-TO-END VERIFICATIONS PASSED SUCCESSFULLY!")
    print("=" * 70)


if __name__ == "__main__":
    run_e2e_verification()
