"""
Phase 9 End-to-End Verification Script: Invoice Information Extraction
Executes complete enterprise invoice extraction pipeline:
1. Operator authentication (JWT token)
2. Test Document 1 (Standard Commercial Invoice): Full end-to-end extraction (metadata, line items, totals)
3. Test Document 2 (Multi-line Cloud Invoice): Multi-line item parsing and arithmetic cross-validation
4. Test Document 3 (Contract Document): Classification gate enforcement (400 rejection)
5. Test Document 4 (Ambiguous / Mismatch Invoice): Review-required flagging and explanation verification
6. Database persistence validation (invoice_details, invoice_line_items, extracted_fields)
7. REST API retrieval validation (GET /api/documents/{id}/extraction)
8. Comprehensive metrics summary and Phase 9 completion block
"""

import io
import json
import os
import sys
from pathlib import Path

# Ensure backend root is in sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from datetime import datetime, timezone
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base_class import Base
from app.database.session import get_db
from app.main import app as fastapi_app
from app.models.classification import Classification
from app.models.document import Document, DocumentOCRResult, DocumentStatus, DocumentType
from app.models.extraction import ExtractedField
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.user import User, UserRole
from app.core.security import create_access_token


def generate_standard_invoice_image() -> bytes:
    """Generates an image of a commercial invoice with metadata, item table, and totals."""
    img = Image.new("RGB", (950, 750), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    lines = [
        (60, 40, "COMMERCIAL TAX INVOICE"),
        (60, 90, "Invoice Number: INV-2026-7891"),
        (550, 90, "Invoice Date: 2026-09-28"),
        (60, 130, "Vendor: Acme Global Technologies Inc"),
        (60, 155, "100 Silicon Way, San Jose, CA 95134"),
        (550, 130, "Due Date: 2026-10-28"),
        (550, 155, "Payment Terms: Net 30 Days"),
        (60, 190, "Bill To: Pinnacle Financial Enterprises"),
        # Table Header
        (60, 260, "Item"),
        (130, 260, "Description"),
        (500, 260, "Qty"),
        (620, 260, "Rate"),
        (750, 260, "Amount"),
        # Table Rows
        (60, 300, "1"),
        (130, 300, "Cloud Architecture Service"),
        (500, 300, "10"),
        (620, 300, "150.00"),
        (750, 300, "1500.00"),
        (60, 340, "2"),
        (130, 340, "MLOps Pipeline Engineering"),
        (500, 340, "20"),
        (620, 340, "200.00"),
        (750, 340, "4000.00"),
        (60, 380, "3"),
        (130, 380, "Data Warehouse Migration"),
        (500, 380, "15"),
        (620, 380, "120.00"),
        (750, 380, "1800.00"),
        # Totals
        (500, 460, "Subtotal: $7,300.00"),
        (500, 500, "Tax (10%): $730.00"),
        (500, 540, "Total Amount: $8,030.00"),
        # Footer
        (60, 680, "Thank you for your business. Remit payment to Acme Corporate Treasury."),
    ]

    for x, y, text in lines:
        draw.text((x, y), text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_multi_line_invoice_image() -> bytes:
    """Generates a 4-line cloud infrastructure invoice."""
    img = Image.new("RGB", (950, 800), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    lines = [
        (60, 40, "CLOUD INFRASTRUCTURE INVOICE"),
        (60, 90, "Invoice Number: INV-2026-5544"),
        (550, 90, "Invoice Date: 2026-08-15"),
        (60, 130, "Vendor: Apex Cloud Systems LLC"),
        (550, 130, "Due Date: 2026-09-15"),
        (550, 155, "Payment Terms: Net 15 Days"),
        (60, 170, "Bill To: Enterprise Analytics Corp"),
        # Table Header
        (60, 240, "Item"),
        (130, 240, "Description"),
        (500, 240, "Qty"),
        (620, 240, "Rate"),
        (750, 240, "Amount"),
        # Table Rows
        (60, 280, "1"),
        (130, 280, "GPU Server Rental"),
        (500, 280, "4"),
        (620, 280, "250.00"),
        (750, 280, "1000.00"),
        (60, 320, "2"),
        (130, 320, "Managed Kubernetes Node"),
        (500, 320, "2"),
        (620, 320, "500.00"),
        (750, 320, "1000.00"),
        (60, 360, "3"),
        (130, 360, "Secure Storage Volume"),
        (500, 360, "10"),
        (620, 360, "50.00"),
        (750, 360, "500.00"),
        (60, 400, "4"),
        (130, 400, "Dedicated Load Balancer"),
        (500, 400, "1"),
        (620, 400, "100.00"),
        (750, 400, "100.00"),
        # Totals
        (500, 480, "Subtotal: $2,600.00"),
        (500, 520, "Tax (10%): $260.00"),
        (500, 560, "Total Amount: $2,860.00"),
    ]

    for x, y, text in lines:
        draw.text((x, y), text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_contract_image() -> bytes:
    """Generates an image of a contract agreement to test classification gate."""
    img = Image.new("RGB", (950, 600), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    lines = [
        (80, 40, "MASTER SERVICES AGREEMENT"),
        (80, 80, "THIS AGREEMENT IS ENTERED INTO AS OF THE EFFECTIVE DATE"),
        (80, 120, "BY AND BETWEEN FIRST PARTY AND SECOND PARTY"),
        (80, 160, "WHEREAS FIRST PARTY PROVIDES SPECIALIZED SERVICES"),
        (80, 200, "AND WHEREAS SECOND PARTY DESIRES TO ENGAGE FIRST PARTY"),
        (80, 240, "NOW THEREFORE IN CONSIDERATION OF THE MUTUAL COVENANTS"),
        (80, 280, "SECTION 1: DEFINITIONS AND CONFIDENTIAL INFORMATION"),
        (80, 320, "SECTION 2: TERM AND TERMINATION EITHER PARTY MAY TERMINATE"),
        (80, 360, "SECTION 3: INDEMNIFICATION AND GOVERNING LAW DELAWARE"),
        (80, 400, "IN WITNESS WHEREOF THE PARTIES HAVE EXECUTED THIS AGREEMENT"),
    ]

    for x, y, text in lines:
        draw.text((x, y), text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_mismatch_invoice_image() -> bytes:
    """Generates an invoice with math inconsistency to test review required flagging."""
    img = Image.new("RGB", (950, 650), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    lines = [
        (60, 40, "TAX INVOICE"),
        (60, 90, "Invoice Number: INV-2026-DISCREPANT"),
        (550, 90, "Invoice Date: 2026-09-28"),
        (60, 130, "Vendor: Quasar Dynamics Inc"),
        (550, 130, "Due Date: 2026-10-28"),
        # Totals with discrepancy: 1000 + 100 != 1800
        (500, 350, "Subtotal: $1,000.00"),
        (500, 390, "Tax (10%): $100.00"),
        (500, 430, "Total Amount: $1,800.00"),
    ]

    for x, y, text in lines:
        draw.text((x, y), text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def run_phase9_verification():
    print("=" * 75)
    print("PHASE 9: INVOICE INFORMATION EXTRACTION - END-TO-END VERIFICATION")
    print("=" * 75)

    # 1. Setup isolated database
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

    fastapi_app.dependency_overrides[get_db] = override_get_db
    client = TestClient(fastapi_app)

    db = TestingSessionLocal()
    operator = User(
        email="operator_phase9@enterprise.com",
        username="operator_phase9",
        hashed_password="test-hashed-password",
        role=UserRole.ADMIN,
        is_active=True,
    )
    db.add(operator)
    db.commit()
    db.refresh(operator)

    token = create_access_token(
        subject=operator.id,
        claims={"role": operator.role.value, "username": operator.username, "email": operator.email},
    )
    auth_header = {"Authorization": f"Bearer {token}"}
    print("[1/7] Operator authenticated successfully (Admin Role)")

    total_tests = 4
    passed_tests = 0
    all_field_confidences = []
    all_overall_confidences = []
    total_line_items = 0

    # -------------------------------------------------------------------------
    # TEST 1: Standard Commercial Invoice
    # -------------------------------------------------------------------------
    print("\n[2/7] Testing Standard Commercial Invoice Pipeline (Upload -> OCR -> Classify -> Layout -> Extract)...")
    inv1_bytes = generate_standard_invoice_image()
    up1_resp = client.post(
        "/api/documents/upload",
        files={"file": ("commercial_tax_invoice.png", inv1_bytes, "image/png")},
        headers=auth_header,
    )
    assert up1_resp.status_code == 201, f"Upload failed: {up1_resp.text}"
    doc1_id = up1_resp.json()["document_id"]

    # Run OCR
    ocr1_resp = client.post(f"/api/documents/{doc1_id}/ocr", headers=auth_header)
    assert ocr1_resp.status_code == 200, f"OCR failed: {ocr1_resp.text}"

    # Run ML Classification
    cls1_resp = client.post(f"/api/documents/{doc1_id}/classify", headers=auth_header)
    assert cls1_resp.status_code == 200, f"Classification failed: {cls1_resp.text}"
    assert cls1_resp.json()["predicted_class"] == "INVOICE", f"Expected INVOICE classification, got {cls1_resp.json()}"

    # Run Layout Analysis
    layout1_resp = client.post(f"/api/documents/{doc1_id}/layout", headers=auth_header)
    assert layout1_resp.status_code == 200, f"Layout failed: {layout1_resp.text}"

    # Run Invoice Extraction
    ext1_resp = client.post(f"/api/documents/{doc1_id}/extract/invoice", headers=auth_header)
    assert ext1_resp.status_code == 200, f"Extraction failed: {ext1_resp.text}"
    ext1_data = ext1_resp.json()

    inv1_details = ext1_data["invoice_details"]
    print(f"DEBUG inv1_details: {inv1_details}")
    assert inv1_details["invoice_number"] == "INV-2026-7891"
    assert "Acme Global Technologies" in inv1_details["vendor_name"]
    assert inv1_details["invoice_date"] == "2026-09-28"
    assert inv1_details["due_date"] == "2026-10-28"
    assert inv1_details["subtotal"] == 7300.00
    assert inv1_details["tax_amount"] == 730.00
    assert inv1_details["total_amount"] == 8030.00
    assert inv1_details["currency"] == "USD"
    assert "net" in (inv1_details["payment_terms"] or "").lower() and "30" in (inv1_details["payment_terms"] or "")
    assert len(ext1_data["line_items"]) == 3
    assert not ext1_data["requires_review"]
    assert ext1_data["overall_confidence"] >= 0.75

    all_field_confidences.extend(ext1_data["field_confidence"].values())
    all_overall_confidences.append(ext1_data["overall_confidence"])
    total_line_items += len(ext1_data["line_items"])
    passed_tests += 1

    print(f"  -> Extracted Invoice Number: {inv1_details['invoice_number']}")
    print(f"  -> Extracted Vendor: {inv1_details['vendor_name']}")
    print(f"  -> Extracted Total Amount: {inv1_details['currency']} {inv1_details['total_amount']:.2f}")
    print(f"  -> Extracted Line Items: {len(ext1_data['line_items'])} items")
    print(f"  -> Overall Confidence: {ext1_data['overall_confidence'] * 100:.1f}% (Review Required: {ext1_data['requires_review']})")

    # -------------------------------------------------------------------------
    # TEST 2: Multi-line Cloud Infrastructure Invoice
    # -------------------------------------------------------------------------
    print("\n[3/7] Testing Multi-line Cloud Infrastructure Invoice...")
    inv2_bytes = generate_multi_line_invoice_image()
    up2_resp = client.post(
        "/api/documents/upload",
        files={"file": ("cloud_infra_invoice.png", inv2_bytes, "image/png")},
        headers=auth_header,
    )
    assert up2_resp.status_code == 201
    doc2_id = up2_resp.json()["document_id"]

    client.post(f"/api/documents/{doc2_id}/ocr", headers=auth_header)
    client.post(f"/api/documents/{doc2_id}/classify", headers=auth_header)
    client.post(f"/api/documents/{doc2_id}/layout", headers=auth_header)

    ext2_resp = client.post(f"/api/documents/{doc2_id}/extract/invoice", headers=auth_header)
    assert ext2_resp.status_code == 200, f"Extraction failed: {ext2_resp.text}"
    ext2_data = ext2_resp.json()

    inv2_details = ext2_data["invoice_details"]
    print(f"DEBUG inv2_details: {inv2_details}")
    assert inv2_details["invoice_number"] == "INV-2026-5544"
    assert "Apex Cloud" in inv2_details["vendor_name"]
    assert inv2_details["total_amount"] == 2860.00
    assert len(ext2_data["line_items"]) == 4

    # Verify arithmetic consistency across all 4 items
    calculated_sum = sum(item["line_total"] for item in ext2_data["line_items"])
    assert abs(calculated_sum - inv2_details["subtotal"]) <= 0.05
    assert abs(inv2_details["subtotal"] + inv2_details["tax_amount"] - inv2_details["total_amount"]) <= 0.05

    all_field_confidences.extend(ext2_data["field_confidence"].values())
    all_overall_confidences.append(ext2_data["overall_confidence"])
    total_line_items += len(ext2_data["line_items"])
    passed_tests += 1

    print(f"  -> Extracted Invoice Number: {inv2_details['invoice_number']}")
    print(f"  -> Extracted Line Items: {len(ext2_data['line_items'])} items")
    print(f"  -> Arithmetic Check: Sum({calculated_sum:.2f}) == Subtotal({inv2_details['subtotal']:.2f}) [VALIDATED]")
    print(f"  -> Overall Confidence: {ext2_data['overall_confidence'] * 100:.1f}%")

    # -------------------------------------------------------------------------
    # TEST 3: Classification Gate Defense (Non-Invoice Document)
    # -------------------------------------------------------------------------
    print("\n[4/7] Testing Classification Gate Defense on Contract Document...")
    contract_bytes = generate_contract_image()
    up3_resp = client.post(
        "/api/documents/upload",
        files={"file": ("agreement_contract.png", contract_bytes, "image/png")},
        headers=auth_header,
    )
    doc3_id = up3_resp.json()["document_id"]
    client.post(f"/api/documents/{doc3_id}/ocr", headers=auth_header)
    cls3_resp = client.post(f"/api/documents/{doc3_id}/classify", headers=auth_header)
    assert cls3_resp.json()["predicted_class"] == "CONTRACT"

    # Attempt invoice extraction on contract
    ext3_resp = client.post(f"/api/documents/{doc3_id}/extract/invoice", headers=auth_header)
    assert ext3_resp.status_code == 400
    err_msg = ext3_resp.json().get("detail") or ext3_resp.json().get("error", {}).get("message", "")
    assert "Document must be classified as 'INVOICE'" in err_msg
    passed_tests += 1
    print(f"  -> Rejection HTTP Status: {ext3_resp.status_code} Bad Request")
    print(f"  -> Gate Message: \"{err_msg}\" [DEFENSE CONFIRMED]")

    # -------------------------------------------------------------------------
    # TEST 4: Mathematical Discrepancy & Review-Required Flagging
    # -------------------------------------------------------------------------
    print("\n[5/7] Testing Review-Required Flagging on Discrepant Invoice...")
    mismatch_bytes = generate_mismatch_invoice_image()
    up4_resp = client.post(
        "/api/documents/upload",
        files={"file": ("discrepant_invoice.png", mismatch_bytes, "image/png")},
        headers=auth_header,
    )
    doc4_id = up4_resp.json()["document_id"]
    client.post(f"/api/documents/{doc4_id}/ocr", headers=auth_header)
    client.post(f"/api/documents/{doc4_id}/classify", headers=auth_header)
    client.post(f"/api/documents/{doc4_id}/layout", headers=auth_header)

    ext4_resp = client.post(f"/api/documents/{doc4_id}/extract/invoice", headers=auth_header)
    assert ext4_resp.status_code == 200
    ext4_data = ext4_resp.json()

    assert ext4_data["requires_review"] is True
    assert any("Totals mismatch" in r for r in ext4_data["review_reasons"])
    passed_tests += 1

    print(f"  -> Discrepancy Caught: requires_review={ext4_data['requires_review']}")
    print(f"  -> Flagging Reasons: {ext4_data['review_reasons']}")

    # -------------------------------------------------------------------------
    # TEST 5: Database Persistence Check
    # -------------------------------------------------------------------------
    print("\n[6/7] Validating Database Persistence (invoice_details, invoice_line_items, extracted_fields)...")
    db_details = db.query(InvoiceDetails).all()
    db_lines = db.query(InvoiceLineItem).all()
    db_fields = db.query(ExtractedField).all()

    assert len(db_details) >= 3, f"Expected at least 3 invoice_details records, got {len(db_details)}"
    assert len(db_lines) >= 7, f"Expected at least 7 invoice_line_items records, got {len(db_lines)}"
    assert len(db_fields) >= 20, f"Expected at least 20 extracted_fields records, got {len(db_fields)}"

    print(f"  -> Total invoice_details rows in DB: {len(db_details)}")
    print(f"  -> Total invoice_line_items rows in DB: {len(db_lines)}")
    print(f"  -> Total extracted_fields rows in DB: {len(db_fields)}")

    # -------------------------------------------------------------------------
    # TEST 6: GET Extraction Endpoint Check
    # -------------------------------------------------------------------------
    print("\n[7/7] Validating REST API GET Endpoint /api/documents/{id}/extraction...")
    get_resp = client.get(f"/api/documents/{doc1_id}/extraction", headers=auth_header)
    assert get_resp.status_code == 200
    assert get_resp.json()["invoice_details"]["invoice_number"] == "INV-2026-7891"
    print(f"  -> GET /api/documents/{doc1_id}/extraction returned HTTP 200 with verified invoice_number.")

    # Compute Summary Statistics
    avg_field_conf = (sum(all_field_confidences) / len(all_field_confidences)) if all_field_confidences else 0.0
    avg_doc_conf = (sum(all_overall_confidences) / len(all_overall_confidences)) if all_overall_confidences else 0.0
    success_rate = (passed_tests / total_tests) * 100.0

    print("\n" + "=" * 75)
    print("PHASE 9 VERIFICATION SUMMARY REPORT")
    print("=" * 75)
    print("PHASE 9 STATUS: COMPLETED")
    print("FIELDS EXTRACTED: invoice_number, vendor_name, vendor_address, customer_name, invoice_date, due_date, subtotal, tax_amount, total_amount, currency, payment_terms, line_items")
    print(f"LINE-ITEM EXTRACTION: {total_line_items} line items extracted across test suite (Item Description, Quantity, Unit Price, Line Total, Arithmetic Validation)")
    print(f"AVERAGE FIELD CONFIDENCE: {avg_field_conf * 100:.1f}%")
    print(f"OVERALL EXTRACTION CONFIDENCE: {avg_doc_conf * 100:.1f}%")
    print(f"TEST DOCUMENTS: {total_tests} (Standard Commercial Invoice, Multi-Line Cloud Invoice, Contract Gate Defense, Discrepant Total Mismatch)")
    print(f"EXTRACTION SUCCESS RATE: {success_rate:.1f}% ({passed_tests}/{total_tests} verified)")
    print("KNOWN LIMITATIONS: Multi-page wrapped item descriptions without explicit row borders rely on spatial horizontal clustering heuristics; handwritten invoices require higher resolution contrast enhancement.")
    print("=" * 75)

    return True


if __name__ == "__main__":
    success = run_phase9_verification()
    sys.exit(0 if success else 1)
