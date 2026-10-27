import json
from datetime import date, datetime, timezone
import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.classification import Classification
from app.models.document import Document, DocumentOCRResult, DocumentStatus, DocumentType
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.extraction import ExtractedField
from app.models.user import User, UserRole
from app.services.extraction.invoice.base import ExtractedFieldValue, ExtractedLineItem
from app.services.extraction.invoice.confidence import ExtractionConfidenceScorer
from app.services.extraction.invoice.field_extractors import FieldExtractors
from app.services.extraction.invoice.line_items import LineItemsExtractor
from app.services.extraction.invoice.preprocessing import (
    clean_text,
    detect_currency,
    parse_date_to_iso,
    parse_monetary_amount,
)
from app.services.layout.models import (
    DocumentLayoutResult,
    DocumentZoning,
    KeyValuePair,
    LayoutElement,
    NormalizedBBox,
    PageLayout,
    TableCell,
    TableRegion,
    TableRow,
)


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
# 1. PREPROCESSING TESTS
# ---------------------------------------------------------------------------

def test_detect_currency():
    assert detect_currency("$5,000.00") == "USD"
    assert detect_currency("€ 120.50") == "EUR"
    assert detect_currency("Total: £99.99") == "GBP"
    assert detect_currency("₹ 15,000") == "INR"
    assert detect_currency("INR 450.00") == "INR"
    assert detect_currency("1000.00 USD") == "USD"
    assert detect_currency("random text 12345") is None


def test_parse_monetary_amount():
    assert parse_monetary_amount("$8,030.00") == 8030.00
    assert parse_monetary_amount("1,500.50") == 1500.50
    assert parse_monetary_amount("1500.00") == 1500.00
    assert parse_monetary_amount("7.300,00") == 7300.00  # European style
    assert parse_monetary_amount("-250.00") == -250.00
    assert parse_monetary_amount("NotANumber") is None
    assert parse_monetary_amount("") is None


def test_parse_date_to_iso():
    res1 = parse_date_to_iso("2026-09-28")
    assert res1 is not None
    assert res1[0] == "2026-09-28"
    assert res1[1] == date(2026, 9, 28)

    res2 = parse_date_to_iso("28/09/2026")
    assert res2 is not None
    assert res2[0] == "2026-09-28"

    res3 = parse_date_to_iso("September 28, 2026")
    assert res3 is not None
    assert res3[0] == "2026-09-28"

    res4 = parse_date_to_iso("InvalidDate")
    assert res4 is None


# ---------------------------------------------------------------------------
# 2. FIELD EXTRACTORS TESTS
# ---------------------------------------------------------------------------

def test_extract_invoice_number():
    kv = KeyValuePair(
        id="kv1",
        page_number=1,
        key_text="Invoice Number:",
        value_text="INV-2026-7891",
        key_bbox=[60, 90, 150, 110],
        value_bbox=[160, 90, 260, 110],
        combined_bbox=[60, 90, 260, 110],
        confidence=0.95,
        direction="HORIZONTAL",
    )
    result = FieldExtractors.extract_invoice_number([kv], [], "")
    assert result is not None
    assert result.value == "INV-2026-7891"
    assert result.confidence >= 0.90
    assert result.source_method == "key_value_pair"


def test_extract_vendor_name_and_address():
    norm_box = NormalizedBBox(
        x1=60, y1=130, x2=300, y2=150,
        nx1=0.06, ny1=0.13, nx2=0.30, ny2=0.15,
        width=240, height=20, center_x=180, center_y=140, page_position="top-left"
    )
    el_name = LayoutElement(
        id="el_vname",
        page_number=1,
        element_type="TEXT_BLOCK",
        text="Acme Global Technologies Inc",
        confidence=0.96,
        bbox=[60, 130, 300, 150],
        normalized_bbox=norm_box,
        reading_order=1,
    )
    el_addr = LayoutElement(
        id="el_vaddr",
        page_number=1,
        element_type="TEXT_BLOCK",
        text="100 Silicon Way, Suite 400, San Jose, CA 95134",
        confidence=0.94,
        bbox=[60, 155, 380, 175],
        normalized_bbox=norm_box,
        reading_order=2,
    )
    vname = FieldExtractors.extract_vendor_name([], [el_name], ["el_vname"])
    assert vname is not None
    assert "Acme Global Technologies Inc" in vname.value

    vaddr = FieldExtractors.extract_vendor_address([el_addr], ["el_vaddr"], vname.bounding_box)
    assert vaddr is not None
    assert "San Jose" in vaddr.value


def test_extract_monetary_totals():
    kv_sub = KeyValuePair(
        id="kv_sub",
        page_number=1,
        key_text="Subtotal:",
        value_text="$7,300.00",
        key_bbox=[500, 440, 560, 460],
        value_bbox=[570, 440, 640, 460],
        combined_bbox=[500, 440, 640, 460],
        confidence=0.95,
        direction="HORIZONTAL",
    )
    kv_tax = KeyValuePair(
        id="kv_tax",
        page_number=1,
        key_text="Tax (10%):",
        value_text="$730.00",
        key_bbox=[500, 480, 560, 500],
        value_bbox=[570, 480, 640, 500],
        combined_bbox=[500, 480, 640, 500],
        confidence=0.95,
        direction="HORIZONTAL",
    )
    kv_tot = KeyValuePair(
        id="kv_tot",
        page_number=1,
        key_text="Total Amount:",
        value_text="$8,030.00",
        key_bbox=[500, 520, 580, 540],
        value_bbox=[590, 520, 670, 540],
        combined_bbox=[500, 520, 670, 540],
        confidence=0.96,
        direction="HORIZONTAL",
    )

    sub, tax, tot, curr = FieldExtractors.extract_monetary_totals([kv_sub, kv_tax, kv_tot], [], [])
    assert sub is not None and sub.value == 7300.00
    assert tax is not None and tax.value == 7300.00 * 0.10
    assert tot is not None and tot.value == 8030.00
    assert curr is not None and curr.value == "USD"


# ---------------------------------------------------------------------------
# 3. LINE ITEM EXTRACTION TESTS
# ---------------------------------------------------------------------------

def test_extract_line_items_from_table():
    table = TableRegion(
        id="tbl1",
        page_number=1,
        bbox=[60, 240, 800, 400],
        normalized_bbox=NormalizedBBox(
            x1=60, y1=240, x2=800, y2=400,
            nx1=0.06, ny1=0.24, nx2=0.80, ny2=0.40,
            width=740, height=160, center_x=430, center_y=320, page_position="middle-center"
        ),
        rows_count=4,
        cols_count=5,
        headers=["Item", "Description", "Qty", "Rate", "Amount"],
        rows=[
            TableRow(
                row_index=0,
                cells=[
                    TableCell(row_index=0, col_index=0, text="Item", bbox=[60, 240, 100, 260], confidence=0.99),
                    TableCell(row_index=0, col_index=1, text="Description", bbox=[100, 240, 400, 260], confidence=0.99),
                    TableCell(row_index=0, col_index=2, text="Qty", bbox=[400, 240, 450, 260], confidence=0.99),
                    TableCell(row_index=0, col_index=3, text="Rate", bbox=[450, 240, 520, 260], confidence=0.99),
                    TableCell(row_index=0, col_index=4, text="Amount", bbox=[520, 240, 600, 260], confidence=0.99),
                ],
                bbox=[60, 240, 600, 260],
            ),
            TableRow(
                row_index=1,
                cells=[
                    TableCell(row_index=1, col_index=0, text="1", bbox=[60, 280, 100, 300], confidence=0.95),
                    TableCell(row_index=1, col_index=1, text="Cloud Architecture Service", bbox=[100, 280, 400, 300], confidence=0.95),
                    TableCell(row_index=1, col_index=2, text="10", bbox=[400, 280, 450, 300], confidence=0.95),
                    TableCell(row_index=1, col_index=3, text="150.00", bbox=[450, 280, 520, 300], confidence=0.95),
                    TableCell(row_index=1, col_index=4, text="1500.00", bbox=[520, 280, 600, 300], confidence=0.95),
                ],
                bbox=[60, 280, 600, 300],
            ),
            TableRow(
                row_index=2,
                cells=[
                    TableCell(row_index=2, col_index=0, text="2", bbox=[60, 320, 100, 340], confidence=0.95),
                    TableCell(row_index=2, col_index=1, text="MLOps Pipeline Engineering", bbox=[100, 320, 400, 340], confidence=0.95),
                    TableCell(row_index=2, col_index=2, text="20", bbox=[400, 320, 450, 340], confidence=0.95),
                    TableCell(row_index=2, col_index=3, text="200.00", bbox=[450, 320, 520, 340], confidence=0.95),
                    TableCell(row_index=2, col_index=4, text="4000.00", bbox=[520, 320, 600, 340], confidence=0.95),
                ],
                bbox=[60, 320, 600, 340],
            ),
        ],
        confidence=0.95,
    )

    page = PageLayout(
        page_number=1,
        width=1000,
        height=1000,
        elements=[],
        reading_order_elements=[],
        tables=[table],
        key_values=[],
    )
    doc_layout = DocumentLayoutResult(
        document_id="doc_test",
        status="LAYOUT_COMPLETED",
        page_count=1,
        total_elements=0,
        total_tables=1,
        total_key_values=0,
        pages=[page],
    )

    items = LineItemsExtractor.extract_line_items(doc_layout, [], [])
    assert len(items) == 2
    assert items[0].description == "Cloud Architecture Service"
    assert items[0].quantity == 10.0
    assert items[0].unit_price == 150.00
    assert items[0].line_total == 1500.00
    assert items[0].confidence >= 0.95  # Math verification boost


# ---------------------------------------------------------------------------
# 4. CONFIDENCE & REVIEW EVALUATION TESTS
# ---------------------------------------------------------------------------

def test_confidence_scorer_consistent():
    fields = {
        "invoice_number": ExtractedFieldValue(field_name="invoice_number", value="INV-001", confidence=0.95),
        "vendor_name": ExtractedFieldValue(field_name="vendor_name", value="Acme Inc", confidence=0.92),
        "invoice_date": ExtractedFieldValue(field_name="invoice_date", value="2026-09-28", confidence=0.95),
        "due_date": ExtractedFieldValue(field_name="due_date", value="2026-10-28", confidence=0.90),
        "subtotal": ExtractedFieldValue(field_name="subtotal", value=1000.00, confidence=0.92),
        "tax_amount": ExtractedFieldValue(field_name="tax_amount", value=100.00, confidence=0.90),
        "total_amount": ExtractedFieldValue(field_name="total_amount", value=1100.00, confidence=0.94),
    }
    line_items = [
        ExtractedLineItem(line_number=1, description="Widget A", quantity=10, unit_price=100, line_total=1000, confidence=0.95)
    ]

    overall, field_confs, req_review, reasons = ExtractionConfidenceScorer.evaluate(fields, line_items)
    assert overall >= 0.85
    assert not req_review
    assert len(reasons) == 0


def test_confidence_scorer_totals_mismatch():
    fields = {
        "invoice_number": ExtractedFieldValue(field_name="invoice_number", value="INV-001", confidence=0.95),
        "vendor_name": ExtractedFieldValue(field_name="vendor_name", value="Acme Inc", confidence=0.92),
        "invoice_date": ExtractedFieldValue(field_name="invoice_date", value="2026-09-28", confidence=0.95),
        "subtotal": ExtractedFieldValue(field_name="subtotal", value=1000.00, confidence=0.90),
        "tax_amount": ExtractedFieldValue(field_name="tax_amount", value=100.00, confidence=0.90),
        # 1000 + 100 != 1500 (Mismatch!)
        "total_amount": ExtractedFieldValue(field_name="total_amount", value=1500.00, confidence=0.90),
    }
    overall, field_confs, req_review, reasons = ExtractionConfidenceScorer.evaluate(fields, [])
    assert req_review
    assert any("Totals mismatch" in r for r in reasons)


def test_confidence_scorer_missing_critical_field():
    fields = {
        "invoice_number": None,  # Missing critical field
        "total_amount": ExtractedFieldValue(field_name="total_amount", value=100.00, confidence=0.90),
        "invoice_date": ExtractedFieldValue(field_name="invoice_date", value="2026-09-28", confidence=0.90),
    }
    overall, field_confs, req_review, reasons = ExtractionConfidenceScorer.evaluate(fields, [])
    assert req_review
    assert any("invoice_number" in r for r in reasons)


# ---------------------------------------------------------------------------
# 5. API ENDPOINTS & DEFENSES TESTS
# ---------------------------------------------------------------------------

def test_extraction_classification_gate_rejection(client: TestClient, db_session: Session):
    admin = _create_user(db_session, "admin_gate@example.com", UserRole.ADMIN)

    # Document classified as CONTRACT
    doc = Document(
        document_id="doc_contract_test",
        filename="contract.pdf",
        original_filename="contract.pdf",
        file_path="/storage/contract.pdf",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash="hash_contract",
        status=DocumentStatus.CLASSIFIED,
        uploader_id=admin.id,
        ocr_raw_text="This is a master services agreement...",
    )
    db_session.add(doc)
    db_session.commit()

    cls_record = Classification(
        document_id=doc.id,
        predicted_type=DocumentType.CONTRACT,
        confidence=0.95,
        probabilities=json.dumps({"CONTRACT": 0.95, "INVOICE": 0.05}),
        model_name="document-classifier-tfidf-lr",
        model_version="1.0.0",
        classification_status="CLASSIFIED",
    )
    db_session.add(cls_record)
    db_session.commit()

    # Attempt to extract invoice on contract document
    resp = client.post(
        f"/api/documents/{doc.document_id}/extract/invoice",
        headers=_auth_header(admin),
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    err_data = resp.json()
    msg = err_data.get("detail") or err_data.get("error", {}).get("message", "")
    assert "Document must be classified as 'INVOICE'" in msg


def test_extraction_missing_ocr_defense(client: TestClient, db_session: Session):
    admin = _create_user(db_session, "admin_ocr_gate@example.com", UserRole.ADMIN)

    # Document classified as INVOICE but with no OCR text
    doc = Document(
        document_id="doc_no_ocr_test",
        filename="invoice.pdf",
        original_filename="invoice.pdf",
        file_path="/storage/invoice.pdf",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash="hash_no_ocr",
        status=DocumentStatus.CLASSIFIED,
        uploader_id=admin.id,
        ocr_raw_text=None,
    )
    db_session.add(doc)
    db_session.commit()

    cls_record = Classification(
        document_id=doc.id,
        predicted_type=DocumentType.INVOICE,
        confidence=0.95,
        probabilities=json.dumps({"INVOICE": 0.95, "CONTRACT": 0.05}),
        model_name="document-classifier-tfidf-lr",
        model_version="1.0.0",
        classification_status="CLASSIFIED",
    )
    db_session.add(cls_record)
    db_session.commit()

    resp = client.post(
        f"/api/documents/{doc.document_id}/extract/invoice",
        headers=_auth_header(admin),
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    err_data = resp.json()
    msg = err_data.get("detail") or err_data.get("error", {}).get("message", "")
    assert "not undergone OCR processing" in msg


def test_invoice_extraction_success_and_persistence(client: TestClient, db_session: Session):
    admin = _create_user(db_session, "admin_extract@example.com", UserRole.ADMIN)

    # Create fully pre-processed invoice document
    doc = Document(
        document_id="doc_inv_success",
        filename="invoice_success.pdf",
        original_filename="invoice_success.pdf",
        file_path="/storage/invoice_success.pdf",
        file_size_bytes=2048,
        file_type="application/pdf",
        file_hash="hash_inv_success",
        status=DocumentStatus.LAYOUT_COMPLETED,
        uploader_id=admin.id,
        ocr_raw_text=(
            "COMMERCIAL TAX INVOICE\n"
            "Invoice Number: INV-2026-9999\n"
            "Invoice Date: 2026-09-28\n"
            "Vendor: Cyberdyne Technologies Corp\n"
            "Due Date: 2026-10-28\n"
            "Payment Terms: Net 30 Days\n"
            "Subtotal: $5,000.00\n"
            "Tax (10%): $500.00\n"
            "Total Amount: $5,500.00"
        ),
    )
    db_session.add(doc)
    db_session.commit()

    cls_record = Classification(
        document_id=doc.id,
        predicted_type=DocumentType.INVOICE,
        confidence=0.98,
        probabilities=json.dumps({"INVOICE": 0.98, "FORM": 0.02}),
        model_name="document-classifier-tfidf-lr",
        model_version="1.0.0",
        classification_status="CLASSIFIED",
    )
    db_session.add(cls_record)

    # Add OCR elements in DB
    lines = [
        ("Invoice Number: INV-2026-9999", [60, 90, 280, 110]),
        ("Invoice Date: 2026-09-28", [500, 90, 700, 110]),
        ("Vendor: Cyberdyne Technologies Corp", [60, 130, 350, 150]),
        ("Due Date: 2026-10-28", [500, 130, 680, 150]),
        ("Payment Terms: Net 30 Days", [500, 170, 720, 190]),
        ("Subtotal: $5,000.00", [500, 440, 680, 460]),
        ("Tax (10%): $500.00", [500, 480, 660, 500]),
        ("Total Amount: $5,500.00", [500, 520, 710, 540]),
    ]
    for txt, box in lines:
        ocr_elem = DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text=txt,
            confidence=0.96,
            bounding_box=json.dumps(box),
        )
        db_session.add(ocr_elem)
    db_session.commit()

    # 1. Execute extraction
    resp = client.post(
        f"/api/documents/{doc.document_id}/extract/invoice",
        headers=_auth_header(admin),
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert data["document_id"] == doc.document_id
    assert data["status"] == DocumentStatus.EXTRACTION_COMPLETED.value
    assert data["overall_confidence"] >= 0.75
    assert not data["requires_review"]

    inv_details = data["invoice_details"]
    assert inv_details is not None
    assert inv_details["invoice_number"] == "INV-2026-9999"
    assert "Cyberdyne Technologies" in inv_details["vendor_name"]
    assert inv_details["subtotal"] == 5000.00
    assert inv_details["tax_amount"] == 500.00
    assert inv_details["total_amount"] == 5500.00
    assert inv_details["currency"] == "USD"
    assert inv_details["invoice_date"] == "2026-09-28"
    assert inv_details["due_date"] == "2026-10-28"

    # Verify extracted_fields are populated
    ext_fields = data["extracted_fields"]
    field_names = [ef["field_name"] for ef in ext_fields]
    assert "invoice_number" in field_names
    assert "total_amount" in field_names
    assert "vendor_name" in field_names

    # 2. Verify Database Persistence
    db_details = db_session.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
    assert db_details is not None
    assert db_details.invoice_number == "INV-2026-9999"
    assert float(db_details.total_amount) == 5500.00

    db_efs = db_session.query(ExtractedField).filter(ExtractedField.document_id == doc.id).all()
    assert len(db_efs) >= 5

    # 3. Verify GET /api/documents/{id}/extraction
    get_resp = client.get(
        f"/api/documents/{doc.document_id}/extraction",
        headers=_auth_header(admin),
    )
    assert get_resp.status_code == status.HTTP_200_OK
    get_data = get_resp.json()
    assert get_data["invoice_details"]["invoice_number"] == "INV-2026-9999"


def test_invoice_extraction_rbac_scoping(client: TestClient, db_session: Session):
    admin = _create_user(db_session, "admin_owner@example.com", UserRole.ADMIN)
    other_emp = _create_user(db_session, "emp_unauthorized@example.com", UserRole.EMPLOYEE)

    doc = Document(
        document_id="doc_scoped_inv",
        filename="scoped.pdf",
        original_filename="scoped.pdf",
        file_path="/storage/scoped.pdf",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash="hash_scoped",
        status=DocumentStatus.CLASSIFIED,
        uploader_id=admin.id,
        ocr_raw_text="Commercial Invoice INV-001",
    )
    db_session.add(doc)
    db_session.commit()

    cls_record = Classification(
        document_id=doc.id,
        predicted_type=DocumentType.INVOICE,
        confidence=0.95,
        probabilities=json.dumps({"INVOICE": 0.95}),
        model_name="document-classifier-tfidf-lr",
        model_version="1.0.0",
        classification_status="CLASSIFIED",
    )
    db_session.add(cls_record)
    db_session.commit()

    # Unauthorized employee attempt to extract
    post_resp = client.post(
        f"/api/documents/{doc.document_id}/extract/invoice",
        headers=_auth_header(other_emp),
    )
    assert post_resp.status_code == status.HTTP_403_FORBIDDEN

    # Unauthorized employee attempt to get extraction
    get_resp = client.get(
        f"/api/documents/{doc.document_id}/extraction",
        headers=_auth_header(other_emp),
    )
    assert get_resp.status_code == status.HTTP_403_FORBIDDEN


def test_multi_layout_invoice_extraction_unit():
    """Verify multi-layout extraction: dynamic line item table without keyword headers, payment reference, and dates."""
    from app.services.extraction.invoice.extractor import InvoiceExtractor
    from app.services.ocr.models import OCRDocumentResult, OCRPageResult, OCRTextElement
    from app.services.layout.models import (
        DocumentLayoutResult, PageLayout, LayoutElement, TableRegion, TableRow, TableCell, KeyValuePair, NormalizedBBox,
    )

    def _make_el(el_id: str, text: str, bbox: list, order: int):
        norm = NormalizedBBox(
            x1=bbox[0], y1=bbox[1], x2=bbox[2], y2=bbox[3],
            nx1=bbox[0] / 1000.0, ny1=bbox[1] / 1400.0, nx2=bbox[2] / 1000.0, ny2=bbox[3] / 1400.0,
            width=bbox[2] - bbox[0], height=bbox[3] - bbox[1],
            center_x=(bbox[0] + bbox[2]) / 2, center_y=(bbox[1] + bbox[3]) / 2,
            page_position="top-left"
        )
        return LayoutElement(
            id=el_id,
            page_number=1,
            element_type="TEXT_BLOCK",
            text=text,
            confidence=0.95,
            bbox=bbox,
            normalized_bbox=norm,
            reading_order=order,
        )

    def _make_kv(kv_id: str, k: str, v: str, conf: float = 0.95):
        return KeyValuePair(
            id=kv_id,
            page_number=1,
            key_text=k,
            value_text=v,
            key_bbox=[100, 100, 200, 120],
            value_bbox=[210, 100, 350, 120],
            combined_bbox=[100, 100, 350, 120],
            confidence=conf,
            direction="HORIZONTAL",
        )

    page_elements = [
        _make_el("e1", "Northstar Technology", [150, 100, 400, 130], 1),
        _make_el("e2", "Issued: 22 Oct 2026", [700, 100, 900, 130], 2),
        _make_el("e3", "Payment due: 06 Nov 2026", [700, 140, 900, 170], 3),
        _make_el("e4", "BILL TO", [150, 200, 250, 220], 4),
        _make_el("e5", "Customer: Cedar Grove Academy", [150, 230, 450, 250], 5),
        _make_el("e6", "12 College Link Road", [150, 260, 400, 280], 6),
        _make_el("e7", "Payment reference: NST/26-27/0784", [150, 600, 450, 620], 7),
        _make_el("e8", "ubtotal: 72,000.00", [600, 600, 900, 620], 8),
        _make_el("e9", "TOTAL PAYABLE (INR): 86,160.00", [600, 700, 900, 720], 9),
        _make_el("e10", "Fictional test invoice only.", [100, 800, 900, 820], 10),
    ]

    kvs = [
        _make_kv("kv1", "Issued", "22 Oct 2026", 0.95),
        _make_kv("kv2", "Payment due", "06 Nov 2026", 0.95),
        _make_kv("kv3", "Customer", "Cedar Grove Academy", 0.96),
        _make_kv("kv4", "Payment reference", "NST/26-27/0784", 0.96),
        _make_kv("kv5", "ubtotal", "72,000.00", 0.94),
        _make_kv("kv6", "GST (18%)", "meme", 0.80),
        _make_kv("kv7", "TOTAL PAYABLE (INR)", "86,160.00", 0.97),
        _make_kv("kv8", "Terms", "Net 15", 0.95),
    ]

    # Table without keyword headers (Column_1 to Column_4)
    table_rows = [
        TableRow(row_index=0, bbox=[150, 300, 900, 330], cells=[
            TableCell(row_index=0, col_index=0, text="01 Wi-Fi 6 access point", bbox=[150, 300, 400, 330], confidence=0.95),
            TableCell(row_index=0, col_index=1, text="6", bbox=[550, 300, 600, 330], confidence=0.95),
            TableCell(row_index=0, col_index=2, text="4,250.00", bbox=[700, 300, 800, 330], confidence=0.95),
            TableCell(row_index=0, col_index=3, text="25,500.00", bbox=[820, 300, 900, 330], confidence=0.95),
        ]),
        TableRow(row_index=1, bbox=[150, 340, 900, 370], cells=[
            TableCell(row_index=1, col_index=0, text="02 24-port managed network switch", bbox=[150, 340, 400, 370], confidence=0.95),
            TableCell(row_index=1, col_index=1, text="2", bbox=[550, 340, 600, 370], confidence=0.95),
            TableCell(row_index=1, col_index=2, text="18,750.00", bbox=[700, 340, 800, 370], confidence=0.95),
            TableCell(row_index=1, col_index=3, text="37,500.00", bbox=[820, 340, 900, 370], confidence=0.95),
        ]),
        TableRow(row_index=2, bbox=[150, 380, 900, 410], cells=[
            TableCell(row_index=2, col_index=0, text="03 Cat6 patch cable, 2m", bbox=[150, 380, 400, 410], confidence=0.95),
            TableCell(row_index=2, col_index=1, text="30", bbox=[550, 380, 600, 410], confidence=0.95),
            TableCell(row_index=2, col_index=2, text="185.00", bbox=[700, 380, 800, 410], confidence=0.95),
            TableCell(row_index=2, col_index=3, text="5,550.00", bbox=[820, 380, 900, 410], confidence=0.95),
        ]),
        TableRow(row_index=3, bbox=[150, 420, 900, 450], cells=[
            TableCell(row_index=3, col_index=0, text="04 Rack-mount cable manager", bbox=[150, 420, 400, 450], confidence=0.95),
            TableCell(row_index=3, col_index=1, text="3", bbox=[550, 420, 600, 450], confidence=0.95),
            TableCell(row_index=3, col_index=2, text="1,150.00", bbox=[700, 420, 800, 450], confidence=0.95),
            TableCell(row_index=3, col_index=3, text="3,450.00", bbox=[820, 420, 900, 450], confidence=0.95),
        ]),
    ]
    norm_table = NormalizedBBox(
        x1=150, y1=300, x2=900, y2=450,
        nx1=0.15, ny1=0.21, nx2=0.90, ny2=0.32,
        width=750, height=150, center_x=525, center_y=375, page_position="middle-center"
    )
    table = TableRegion(
        id="t1",
        page_number=1,
        bbox=[150, 300, 900, 450],
        normalized_bbox=norm_table,
        rows_count=4,
        cols_count=4,
        headers=["Column_1", "Column_2", "Column_3", "Column_4"],
        rows=table_rows,
        confidence=0.95,
    )

    page_layout = PageLayout(
        page_number=1,
        width=1000,
        height=1400,
        elements=page_elements,
        tables=[table],
        key_values=kvs,
    )
    layout_result = DocumentLayoutResult(
        document_id="doc_test_ml",
        status="LAYOUT_COMPLETED",
        page_count=1,
        total_elements=len(page_elements),
        total_tables=1,
        total_key_values=len(kvs),
        reading_order_strategy="top_to_bottom",
        layout_approach="spatial",
        processing_time_ms=10.0,
        pages=[page_layout],
    )

    ocr_page = OCRPageResult(page_number=1, width=1000, height=1400, page_text="Northstar Technology\nPayment reference: NST/26-27/0784\nFictional test invoice only.", elements=[], average_confidence=0.95)
    ocr_result = OCRDocumentResult(document_id="doc_test_ml", status="OCR_COMPLETED", page_count=1, full_text=ocr_page.page_text, pages=[ocr_page], average_confidence=0.95, processing_time_ms=10.0)

    extractor = InvoiceExtractor()
    res = extractor.extract(ocr_result=ocr_result, layout_result=layout_result)

    assert res.invoice_number is not None
    assert res.invoice_number.value == "NST/26-27/0784"
    assert res.invoice_date is not None
    assert str(res.invoice_date.value) == "2026-10-22"
    assert res.due_date is not None
    assert str(res.due_date.value) == "2026-11-06"
    assert res.customer_name is not None
    assert res.customer_name.value == "Cedar Grove Academy"
    assert res.subtotal is not None
    assert float(res.subtotal.value) == 72000.00
    assert res.tax_amount is not None
    assert float(res.tax_amount.value) == 12960.00
    assert res.total_amount is not None
    assert float(res.total_amount.value) == 86160.00
    assert len(res.line_items) == 4
    assert res.line_items[0].description == "Wi-Fi 6 access point"
    assert res.line_items[0].quantity == 6.0
    assert res.line_items[0].unit_price == 4250.00
    assert res.line_items[0].line_total == 25500.00
    assert res.payment_terms is not None
    assert res.payment_terms.value == "Net 15"


