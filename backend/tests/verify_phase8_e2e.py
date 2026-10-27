"""
Phase 8 End-to-End Verification Script: Document Layout Analysis
Executes a complete verification workflow across Invoices, Contracts, and Forms:
1. Authenticate enterprise operator (JWT token)
2. Process INVOICE: Upload -> PaddleOCR -> Layout Analysis -> Tables, Key-Values, Zoning
3. Process CONTRACT: Upload -> PaddleOCR -> Layout Analysis -> Reading Order, Headings, Clauses, Signatures
4. Process FORM: Upload -> PaddleOCR -> Layout Analysis -> Key-Value Fields, Form Zoning
5. Verify Missing OCR Prerequisite Defense
6. Verify Database Persistence (document_layouts and document_layout_elements)
"""

import io
import sys
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base_class import Base
from app.database.session import get_db
from app.main import app as fastapi_app
from app.models.document import DocumentLayout, DocumentLayoutElement, DocumentStatus


def generate_invoice_image() -> bytes:
    """Generates an image of a commercial invoice with metadata, item table, and totals."""
    img = Image.new("RGB", (950, 750), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    lines = [
        (60, 40, "COMMERCIAL TAX INVOICE"),
        (60, 90, "Invoice Number: INV-2026-7891"),
        (550, 90, "Invoice Date: 2026-09-28"),
        (60, 130, "Vendor: Acme Global Technologies Inc"),
        (550, 130, "Due Date: 2026-10-28"),
        (60, 170, "Bill To: Pinnacle Financial Enterprises"),
        (550, 170, "Payment Terms: Net 30 Days"),
        # Table Header
        (60, 240, "Item        Description                   Qty     Rate       Amount"),
        # Table Rows
        (60, 280, "1           Cloud Architecture Service    10      150.00     1500.00"),
        (60, 320, "2           MLOps Pipeline Engineering    20      200.00     4000.00"),
        (60, 360, "3           Data Warehouse Migration      15      120.00     1800.00"),
        # Totals
        (500, 440, "Subtotal: $7,300.00"),
        (500, 480, "Tax (10%): $730.00"),
        (500, 520, "Total Amount: $8,030.00"),
        # Footer
        (60, 680, "Thank you for your business. Please wire funds to Acme Corporate Treasury."),
    ]

    for x, y, text in lines:
        draw.text((x, y), text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_contract_image() -> bytes:
    """Generates an image of a contract agreement with sections, numbered clauses, and signatures."""
    img = Image.new("RGB", (950, 700), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    lines = [
        (80, 40, "MASTER SERVICES AGREEMENT"),
        (80, 100, "This Master Services Agreement is entered into by and between Provider and Client."),
        (80, 140, "1. Scope of Engagement. Provider will deliver enterprise engineering solutions."),
        (80, 180, "2. Confidentiality. Both parties agree to protect proprietary information."),
        (80, 220, "3. Governing Law. This agreement shall be governed by Delaware jurisdiction."),
        (80, 260, "4. Term and Termination. Either party may terminate with 30 days notice."),
        (80, 360, "Signed by Authorized Representative: Jane Smith"),
        (80, 400, "Date: 2026-09-28"),
        (80, 640, "Page 1 of 1 - Confidential Master Services Agreement"),
    ]

    for x, y, text in lines:
        draw.text((x, y), text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_form_image() -> bytes:
    """Generates an image of an enterprise onboarding form with key-value fields."""
    img = Image.new("RGB", (950, 650), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    lines = [
        (80, 40, "EMPLOYEE ONBOARDING FORM"),
        (80, 100, "Full Name: Alice Walker"),
        (550, 100, "Department: Engineering"),
        (80, 150, "Employee ID: EMP-5501"),
        (550, 150, "Email Address: alice@enterprise.com"),
        (80, 200, "Date of Birth: 1990-05-14"),
        (550, 200, "Phone: +1-555-0199"),
        (80, 300, "I certify that all information submitted above is complete and accurate."),
        (80, 350, "Signature: Alice Walker"),
        (550, 350, "Date: 2026-09-28"),
    ]

    for x, y, text in lines:
        draw.text((x, y), text, fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def main():
    print("=" * 70)
    print("STARTING PHASE 8 END-TO-END DOCUMENT LAYOUT ANALYSIS VERIFICATION")
    print("=" * 70)

    test_db_url = "sqlite:///:memory:"
    engine = create_engine(test_db_url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    fastapi_app.dependency_overrides[get_db] = override_db
    client = TestClient(fastapi_app)

    # -------------------------------------------------------------
    # Step 1: Authenticate operator
    # -------------------------------------------------------------
    print("\n[Step 1] Authenticating enterprise operator...")
    reg_payload = {
        "email": "layout_lead@enterprise.com",
        "username": "layout_lead",
        "password": "Password123!",
        "full_name": "Layout Platform Lead",
        "role": "ADMIN",
    }
    reg_resp = client.post("/api/v1/auth/register", json=reg_payload)
    assert reg_resp.status_code == 201, f"Registration failed: {reg_resp.text}"

    login_resp = client.post("/api/v1/auth/login", json={"username_or_email": "layout_lead", "password": "Password123!"})
    assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("[OK] User authenticated with JWT token.")

    # -------------------------------------------------------------
    # Step 2: Test INVOICE Document Pipeline
    # -------------------------------------------------------------
    print("\n[Step 2] Testing INVOICE Document Pipeline (OCR -> Layout)...")
    inv_bytes = generate_invoice_image()
    up_resp = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("commercial_invoice_p8.png", inv_bytes, "image/png")},
    )
    assert up_resp.status_code == 201, up_resp.text
    inv_doc_id = up_resp.json()["document_id"]
    print(f"[OK] Uploaded INVOICE document: {inv_doc_id}")

    # Run OCR
    ocr_resp = client.post(f"/api/documents/{inv_doc_id}/ocr", headers=headers)
    assert ocr_resp.status_code == 200, ocr_resp.text
    print(f"[OK] OCR extracted {ocr_resp.json()['elements_count']} text elements")

    # Run Layout Analysis
    layout_resp = client.post(f"/api/documents/{inv_doc_id}/layout", headers=headers)
    assert layout_resp.status_code == 200, layout_resp.text
    inv_layout = layout_resp.json()

    print(f"[OK] Layout Analysis completed: status='{inv_layout['status']}', latency={inv_layout['processing_time_ms']}ms")
    print(f"     Total Elements: {inv_layout['total_elements']}")
    print(f"     Detected Tables: {inv_layout['total_tables']}")
    print(f"     Key-Value Pairs: {inv_layout['total_key_values']}")
    print(f"     Reading Order Strategy: {inv_layout['reading_order_strategy']}")

    assert inv_layout["status"] == "LAYOUT_COMPLETED"
    assert inv_layout["total_elements"] > 5
    assert inv_layout["total_key_values"] >= 2
    assert len(inv_layout["pages"]) == 1

    # Verify Bounding Box Normalization
    page1 = inv_layout["pages"][0]
    first_el = page1["elements"][0]
    norm = first_el["normalized_bbox"]
    assert 0.0 <= norm["nx1"] <= 1.0 and 0.0 <= norm["ny1"] <= 1.0
    assert norm["width"] > 0 and norm["height"] > 0
    assert "-" in norm["page_position"]  # e.g. "top-left"
    print(f"[OK] Verified normalized coords: [{norm['nx1']}, {norm['ny1']}, {norm['nx2']}, {norm['ny2']}], quadrant='{norm['page_position']}'")

    # Verify GET /api/documents/{id}/layout
    get_resp = client.get(f"/api/documents/{inv_doc_id}/layout", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["document_id"] == inv_doc_id
    print("[OK] Verified GET /api/documents/{id}/layout returns matching structured layout.")

    # -------------------------------------------------------------
    # Step 3: Test CONTRACT Document Pipeline
    # -------------------------------------------------------------
    print("\n[Step 3] Testing CONTRACT Document Pipeline...")
    contract_bytes = generate_contract_image()
    c_up = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("contract_agreement_p8.png", contract_bytes, "image/png")},
    )
    assert c_up.status_code == 201
    c_doc_id = c_up.json()["document_id"]
    print(f"[OK] Uploaded CONTRACT document: {c_doc_id}")

    # OCR + Layout
    client.post(f"/api/documents/{c_doc_id}/ocr", headers=headers)
    c_layout_resp = client.post(f"/api/documents/{c_doc_id}/layout", headers=headers)
    assert c_layout_resp.status_code == 200
    c_layout = c_layout_resp.json()

    # Verify classified element types
    c_page = c_layout["pages"][0]
    elem_types = {e["element_type"] for e in c_page["elements"]}
    print(f"[OK] Contract element types detected: {sorted(list(elem_types))}")
    assert any(t in elem_types for t in ["HEADING", "PARAGRAPH", "TEXT_BLOCK", "LIST_ITEM"])

    # -------------------------------------------------------------
    # Step 4: Test FORM Document Pipeline
    # -------------------------------------------------------------
    print("\n[Step 4] Testing FORM Document Pipeline...")
    form_bytes = generate_form_image()
    f_up = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("onboarding_form_p8.png", form_bytes, "image/png")},
    )
    assert f_up.status_code == 201
    f_doc_id = f_up.json()["document_id"]
    print(f"[OK] Uploaded FORM document: {f_doc_id}")

    # OCR + Layout
    client.post(f"/api/documents/{f_doc_id}/ocr", headers=headers)
    f_layout_resp = client.post(f"/api/documents/{f_doc_id}/layout", headers=headers)
    assert f_layout_resp.status_code == 200
    f_layout = f_layout_resp.json()

    print(f"[OK] Form Layout: {f_layout['total_key_values']} Key-Value pairs detected")
    assert f_layout["total_key_values"] >= 2
    for kv in f_layout["pages"][0]["key_values"]:
        print(f"     * Key: '{kv['key_text']}' -> Value: '{kv['value_text']}' (dir: {kv['direction']})")

    # -------------------------------------------------------------
    # Step 5: Test Missing OCR Prerequisite Defense
    # -------------------------------------------------------------
    print("\n[Step 5] Testing Missing OCR Prerequisite Defense...")
    dummy_up = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("unprocessed_doc.png", inv_bytes, "image/png")},
    )
    dummy_id = dummy_up.json()["document_id"]
    no_ocr_layout = client.post(f"/api/documents/{dummy_id}/layout", headers=headers)
    assert no_ocr_layout.status_code == 400
    print(f"[OK] Successfully rejected layout before OCR: {no_ocr_layout.json()['detail']}")

    # -------------------------------------------------------------
    # Step 6: Verify Database Persistence
    # -------------------------------------------------------------
    print("\n[Step 6] Verifying Database Model Persistence...")
    db_session = TestingSession()
    db_layouts = db_session.query(DocumentLayout).all()
    db_elements = db_session.query(DocumentLayoutElement).all()
    print(f"[OK] Stored {len(db_layouts)} DocumentLayout records and {len(db_elements)} DocumentLayoutElement rows in DB.")
    assert len(db_layouts) >= 3
    assert len(db_elements) >= 15
    db_session.close()

    print("\n" + "=" * 70)
    print("ALL PHASE 8 END-TO-END VERIFICATIONS PASSED SUCCESSFULLY!")
    print("=" * 70)


if __name__ == "__main__":
    main()
