import io
import json
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.document import Document, DocumentLayout, DocumentLayoutElement, DocumentOCRResult, DocumentStatus, DocumentType
from app.models.user import User, UserRole
from app.services.layout.analysis import SpatialLayoutAnalyzer
from app.services.layout.models import DetectionType, ElementType
from app.services.layout.preprocessing import (
    horizontal_overlap,
    iou,
    merge_bboxes,
    normalize_bbox,
    vertical_overlap,
)
from app.services.ocr.models import OCRPageResult, OCRTextElement


def _create_user(db: Session, email: str, role: UserRole) -> User:
    """Helper to create a test user."""
    user = User(
        email=email,
        username=email.split("@")[0],
        hashed_password="hashed_test_password",
        full_name=f"Test {role.value}",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_headers(user: User) -> dict:
    """Generates Authorization Bearer headers for a user."""
    token = create_access_token(
        subject=user.id,
        claims={"role": user.role.value, "username": user.username, "email": user.email},
    )
    return {"Authorization": f"Bearer {token}"}


# =============================================================================
# 1. PREPROCESSING & SPATIAL GEOMETRY TESTS
# =============================================================================

def test_normalize_bbox():
    """Verifies bounding box normalization, relative positioning, and dimension calculations."""
    bbox = [50.0, 100.0, 250.0, 150.0]
    norm = normalize_bbox(bbox, page_width=1000, page_height=1000)

    assert norm.x1 == 50.0
    assert norm.y1 == 100.0
    assert norm.x2 == 250.0
    assert norm.y2 == 150.0
    assert norm.nx1 == 0.05
    assert norm.ny1 == 0.10
    assert norm.nx2 == 0.25
    assert norm.ny2 == 0.15
    assert norm.width == 200.0
    assert norm.height == 50.0
    assert norm.center_x == 150.0
    assert norm.center_y == 125.0
    assert norm.page_position == "top-left"


def test_normalize_bbox_edge_cases():
    """Verifies graceful handling of zero page dimensions and inverted coordinates."""
    # Inverted box [x2, y2, x1, y1]
    inverted_box = [300.0, 400.0, 100.0, 200.0]
    norm = normalize_bbox(inverted_box, page_width=0, page_height=0)

    assert norm.x1 == 100.0
    assert norm.y1 == 200.0
    assert norm.x2 == 300.0
    assert norm.y2 == 400.0
    assert norm.width == 200.0
    assert norm.height == 200.0


def test_spatial_overlap_and_merge():
    """Verifies horizontal/vertical overlap, IoU, and bounding box merging."""
    box_a = [10.0, 10.0, 50.0, 50.0]
    box_b = [30.0, 10.0, 70.0, 50.0]

    h_ov = horizontal_overlap(box_a, box_b)
    v_ov = vertical_overlap(box_a, box_b)
    assert h_ov == 20.0
    assert v_ov == 40.0

    iou_val = iou(box_a, box_b)
    assert iou_val > 0.0 and iou_val < 1.0

    merged = merge_bboxes([box_a, box_b])
    assert merged == [10.0, 10.0, 70.0, 50.0]


# =============================================================================
# 2. LOGICAL READING ORDER TESTS
# =============================================================================

def test_reading_order_single_column():
    """Verifies top-to-bottom and left-to-right reading order in a single-column document."""
    analyzer = SpatialLayoutAnalyzer()

    # Three lines of text: line 1 has 2 elements, line 2 has 1 element, line 3 has 2 elements
    elements = [
        OCRTextElement(text="Line 1 Right", confidence=0.95, bbox=[300.0, 50.0, 500.0, 70.0], page=1),
        OCRTextElement(text="Line 1 Left", confidence=0.96, bbox=[50.0, 50.0, 200.0, 70.0], page=1),
        OCRTextElement(text="Line 2 Middle", confidence=0.94, bbox=[100.0, 120.0, 400.0, 140.0], page=1),
        OCRTextElement(text="Line 3 Left", confidence=0.98, bbox=[50.0, 200.0, 200.0, 220.0], page=1),
        OCRTextElement(text="Line 3 Right", confidence=0.92, bbox=[300.0, 200.0, 500.0, 220.0], page=1),
    ]

    page_layout = analyzer.analyze_page(
        page_elements=elements,
        page_width=1000,
        page_height=1000,
        page_number=1,
    )

    ordered_texts = [e.text for e in page_layout.reading_order_elements]
    assert ordered_texts == [
        "Line 1 Left",
        "Line 1 Right",
        "Line 2 Middle",
        "Line 3 Left",
        "Line 3 Right",
    ]
    # Check sequence indexing
    for idx, el in enumerate(page_layout.reading_order_elements):
        assert el.reading_order == idx + 1


def test_reading_order_multi_column():
    """Verifies that multi-column layouts read Column 1 top-to-bottom before Column 2."""
    analyzer = SpatialLayoutAnalyzer()

    # Column 1 (left: x < 400) vs Column 2 (right: x > 600)
    elements = [
        OCRTextElement(text="Col 1 Row 1", confidence=0.95, bbox=[50.0, 100.0, 250.0, 120.0], page=1),
        OCRTextElement(text="Col 2 Row 1", confidence=0.95, bbox=[650.0, 100.0, 850.0, 120.0], page=1),
        OCRTextElement(text="Col 1 Row 2", confidence=0.95, bbox=[50.0, 150.0, 250.0, 170.0], page=1),
        OCRTextElement(text="Col 2 Row 2", confidence=0.95, bbox=[650.0, 150.0, 850.0, 170.0], page=1),
        OCRTextElement(text="Col 1 Row 3", confidence=0.95, bbox=[50.0, 200.0, 250.0, 220.0], page=1),
        OCRTextElement(text="Col 2 Row 3", confidence=0.95, bbox=[650.0, 200.0, 850.0, 220.0], page=1),
    ]

    page_layout = analyzer.analyze_page(
        page_elements=elements,
        page_width=1000,
        page_height=1000,
        page_number=1,
    )

    ordered_texts = [e.text for e in page_layout.reading_order_elements]
    # Column 1 should precede Column 2
    assert ordered_texts == [
        "Col 1 Row 1",
        "Col 1 Row 2",
        "Col 1 Row 3",
        "Col 2 Row 1",
        "Col 2 Row 2",
        "Col 2 Row 3",
    ]


# =============================================================================
# 3. ELEMENT CLASSIFICATION TESTS
# =============================================================================

def test_element_classification_types():
    """Verifies classification of headings, headers, footers, list items, and paragraphs."""
    analyzer = SpatialLayoutAnalyzer()

    elements = [
        OCRTextElement(text="ACME CORP INTRANET", confidence=0.99, bbox=[50.0, 20.0, 300.0, 40.0], page=1),
        OCRTextElement(text="MASTER SERVICES AGREEMENT", confidence=0.98, bbox=[200.0, 100.0, 800.0, 140.0], page=1),
        OCRTextElement(text="1. Scope of Services under the agreement shall encompass software development.", confidence=0.95, bbox=[50.0, 180.0, 900.0, 205.0], page=1),
        OCRTextElement(text="This Agreement is entered into by and between the parties on the date set forth below.", confidence=0.95, bbox=[50.0, 230.0, 920.0, 255.0], page=1),
        OCRTextElement(text="Page 1 of 5 - Confidential", confidence=0.97, bbox=[400.0, 940.0, 600.0, 960.0], page=1),
    ]

    page_layout = analyzer.analyze_page(
        page_elements=elements,
        page_width=1000,
        page_height=1000,
        page_number=1,
        doc_type="CONTRACT",
    )

    types = {e.text: (e.element_type, e.detection_type) for e in page_layout.elements}

    assert types["ACME CORP INTRANET"][0] == ElementType.HEADER.value
    assert types["MASTER SERVICES AGREEMENT"][0] == ElementType.HEADING.value
    assert types["1. Scope of Services under the agreement shall encompass software development."][0] == ElementType.LIST_ITEM.value
    assert types["This Agreement is entered into by and between the parties on the date set forth below."][0] == ElementType.PARAGRAPH.value
    assert types["Page 1 of 5 - Confidential"][0] == ElementType.FOOTER.value

    # Semantic classification is INFERRED
    assert types["MASTER SERVICES AGREEMENT"][1] == DetectionType.INFERRED.value


# =============================================================================
# 4. TABLE DETECTION TESTS
# =============================================================================

def test_table_detection_with_headers():
    """Verifies detection of tabular line-item region with rows, columns, and headers."""
    analyzer = SpatialLayoutAnalyzer()

    # Invoice line item table
    elements = [
        # Table Header
        OCRTextElement(text="Item", confidence=0.99, bbox=[50.0, 300.0, 150.0, 320.0], page=1),
        OCRTextElement(text="Description", confidence=0.99, bbox=[180.0, 300.0, 450.0, 320.0], page=1),
        OCRTextElement(text="Qty", confidence=0.99, bbox=[480.0, 300.0, 550.0, 320.0], page=1),
        OCRTextElement(text="Rate", confidence=0.99, bbox=[580.0, 300.0, 680.0, 320.0], page=1),
        OCRTextElement(text="Amount", confidence=0.99, bbox=[720.0, 300.0, 850.0, 320.0], page=1),
        # Row 1
        OCRTextElement(text="1", confidence=0.98, bbox=[50.0, 335.0, 150.0, 355.0], page=1),
        OCRTextElement(text="Cloud Architecture", confidence=0.97, bbox=[180.0, 335.0, 450.0, 355.0], page=1),
        OCRTextElement(text="40", confidence=0.98, bbox=[480.0, 335.0, 550.0, 355.0], page=1),
        OCRTextElement(text="150.00", confidence=0.98, bbox=[580.0, 335.0, 680.0, 355.0], page=1),
        OCRTextElement(text="6000.00", confidence=0.98, bbox=[720.0, 335.0, 850.0, 355.0], page=1),
        # Row 2
        OCRTextElement(text="2", confidence=0.98, bbox=[50.0, 370.0, 150.0, 390.0], page=1),
        OCRTextElement(text="DevOps Pipeline", confidence=0.97, bbox=[180.0, 370.0, 450.0, 390.0], page=1),
        OCRTextElement(text="20", confidence=0.98, bbox=[480.0, 370.0, 550.0, 390.0], page=1),
        OCRTextElement(text="125.00", confidence=0.98, bbox=[580.0, 370.0, 680.0, 390.0], page=1),
        OCRTextElement(text="2500.00", confidence=0.98, bbox=[720.0, 370.0, 850.0, 390.0], page=1),
    ]

    page_layout = analyzer.analyze_page(
        page_elements=elements,
        page_width=1000,
        page_height=1000,
        page_number=1,
        doc_type="INVOICE",
    )

    assert len(page_layout.tables) == 1
    table = page_layout.tables[0]
    assert table.rows_count == 3
    assert table.cols_count == 5
    assert table.headers == ["Item", "Description", "Qty", "Rate", "Amount"]
    assert table.detection_type == DetectionType.INFERRED.value
    assert table.bbox[0] == 50.0
    assert table.bbox[2] == 850.0


def test_table_detection_no_fabrication():
    """Verifies that unstructured prose or paragraphs do not trigger false positive tables."""
    analyzer = SpatialLayoutAnalyzer()

    elements = [
        OCRTextElement(text="CONTRACT CLAUSE 1", confidence=0.95, bbox=[50.0, 100.0, 300.0, 120.0], page=1),
        OCRTextElement(text="The vendor shall provide services in accordance with the specifications.", confidence=0.95, bbox=[50.0, 140.0, 750.0, 160.0], page=1),
        OCRTextElement(text="All payments shall be made within 30 days of receiving valid invoices.", confidence=0.95, bbox=[50.0, 180.0, 720.0, 200.0], page=1),
        OCRTextElement(text="Either party may terminate this agreement upon 30 days written notice.", confidence=0.95, bbox=[50.0, 220.0, 740.0, 240.0], page=1),
    ]

    page_layout = analyzer.analyze_page(
        page_elements=elements,
        page_width=1000,
        page_height=1000,
        page_number=1,
        doc_type="CONTRACT",
    )

    # Must NOT fabricate a table
    assert len(page_layout.tables) == 0


# =============================================================================
# 5. KEY-VALUE PAIR DETECTION TESTS
# =============================================================================

def test_key_value_detection_horizontal_and_inline():
    """Verifies horizontal proximity pairing and inline key-value parsing."""
    analyzer = SpatialLayoutAnalyzer()

    elements = [
        # Horizontal pair: Label on left, Value on right
        OCRTextElement(text="Invoice Number:", confidence=0.98, bbox=[50.0, 100.0, 180.0, 120.0], page=1),
        OCRTextElement(text="INV-2026-0042", confidence=0.99, bbox=[200.0, 100.0, 350.0, 120.0], page=1),

        # Inline pair in a single OCR token
        OCRTextElement(text="Due Date: 2026-10-31", confidence=0.97, bbox=[50.0, 140.0, 280.0, 160.0], page=1),

        # Vertical pair: Label on top, Value below
        OCRTextElement(text="Bill To:", confidence=0.96, bbox=[50.0, 200.0, 150.0, 220.0], page=1),
        OCRTextElement(text="Acme Global Industries", confidence=0.98, bbox=[50.0, 225.0, 250.0, 245.0], page=1),
    ]

    page_layout = analyzer.analyze_page(
        page_elements=elements,
        page_width=1000,
        page_height=1000,
        page_number=1,
        doc_type="INVOICE",
    )

    kvs = {kv.key_text.strip(): (kv.value_text.strip(), kv.direction) for kv in page_layout.key_values}

    assert "Invoice Number" in kvs or "Invoice Number:" in kvs
    key_name = "Invoice Number" if "Invoice Number" in kvs else "Invoice Number:"
    assert kvs[key_name][0] == "INV-2026-0042"
    assert kvs[key_name][1] == "HORIZONTAL"

    assert "Due Date" in kvs
    assert kvs["Due Date"][0] == "2026-10-31"
    assert kvs["Due Date"][1] == "INLINE"

    assert "Bill To" in kvs or "Bill To:" in kvs
    bill_key = "Bill To" if "Bill To" in kvs else "Bill To:"
    assert kvs[bill_key][0] == "Acme Global Industries"
    assert kvs[bill_key][1] == "VERTICAL"


# =============================================================================
# 6. DOCUMENT-SPECIFIC ZONING TESTS
# =============================================================================

def test_document_zoning():
    """Verifies that document-specific zoning partitions page elements according to document type."""
    analyzer = SpatialLayoutAnalyzer()

    elements = [
        OCRTextElement(text="ACME INVOICE", confidence=0.98, bbox=[50.0, 40.0, 300.0, 80.0], page=1),
        OCRTextElement(text="Vendor: Cloud Services Ltd", confidence=0.95, bbox=[50.0, 120.0, 300.0, 140.0], page=1),
        OCRTextElement(text="Invoice #: INV-99", confidence=0.96, bbox=[600.0, 120.0, 800.0, 140.0], page=1),
        OCRTextElement(text="Subtotal: $5,000.00", confidence=0.97, bbox=[600.0, 800.0, 850.0, 820.0], page=1),
    ]

    page_layout = analyzer.analyze_page(
        page_elements=elements,
        page_width=1000,
        page_height=1000,
        page_number=1,
        doc_type="INVOICE",
    )

    assert page_layout.zoning is not None
    assert page_layout.zoning.document_type == "INVOICE"
    assert "header_zone" in page_layout.zoning.zones
    assert "totals_zone" in page_layout.zoning.zones


# =============================================================================
# 7. API ENDPOINT & PERSISTENCE TESTS
# =============================================================================

def test_layout_api_prerequisite_defense(client: TestClient, db_session: Session):
    """Verifies that calling POST /api/documents/{id}/layout on a document without OCR returns 400."""
    admin = _create_user(db_session, "admin_layout_test@example.com", UserRole.ADMIN)
    headers = _auth_headers(admin)

    # Document in UPLOADED state (OCR not yet run)
    doc = Document(
        document_id="doc_no_ocr_test",
        filename="test_no_ocr.png",
        original_filename="test_no_ocr.png",
        file_path="storage/documents/test_no_ocr.png",
        file_size_bytes=1024,
        file_type="image/png",
        file_hash="hash_no_ocr",
        status=DocumentStatus.UPLOADED,
        uploader_id=admin.id,
    )
    db_session.add(doc)
    db_session.commit()

    resp = client.post(f"/api/documents/{doc.document_id}/layout", headers=headers)
    assert resp.status_code == 400
    assert "has not undergone OCR processing" in resp.json()["detail"]


def test_layout_api_success_and_persistence(client: TestClient, db_session: Session):
    """Verifies execution of POST layout, DB persistence, status transition, and GET retrieval."""
    admin = _create_user(db_session, "admin_layout_flow@example.com", UserRole.ADMIN)
    headers = _auth_headers(admin)

    # Create document with completed OCR
    doc = Document(
        document_id="doc_layout_flow_test",
        filename="invoice_flow.png",
        original_filename="invoice_flow.png",
        file_path="storage/documents/invoice_flow.png",
        file_size_bytes=4096,
        file_type="image/png",
        file_hash="hash_layout_flow",
        status=DocumentStatus.OCR_COMPLETED,
        uploader_id=admin.id,
        ocr_raw_text="TAX INVOICE\nInvoice Number: INV-2026-888\nDate: 2026-09-28\nItem Description Qty Rate Amount\n1 Consulting 10 100 1000",
        ocr_page_count=1,
        ocr_confidence=0.96,
    )
    db_session.add(doc)
    db_session.commit()

    # Add mock OCR element rows in database
    ocr_rows = [
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="TAX INVOICE",
            confidence=0.98,
            bounding_box=json.dumps([100.0, 40.0, 400.0, 80.0]),
        ),
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="Invoice Number:",
            confidence=0.97,
            bounding_box=json.dumps([50.0, 120.0, 200.0, 140.0]),
        ),
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="INV-2026-888",
            confidence=0.99,
            bounding_box=json.dumps([220.0, 120.0, 380.0, 140.0]),
        ),
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="Item",
            confidence=0.99,
            bounding_box=json.dumps([50.0, 250.0, 120.0, 270.0]),
        ),
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="Description",
            confidence=0.99,
            bounding_box=json.dumps([150.0, 250.0, 350.0, 270.0]),
        ),
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="Amount",
            confidence=0.99,
            bounding_box=json.dumps([380.0, 250.0, 500.0, 270.0]),
        ),
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="1",
            confidence=0.98,
            bounding_box=json.dumps([50.0, 280.0, 120.0, 300.0]),
        ),
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="Consulting",
            confidence=0.98,
            bounding_box=json.dumps([150.0, 280.0, 350.0, 300.0]),
        ),
        DocumentOCRResult(
            document_id=doc.id,
            page_number=1,
            text="1000",
            confidence=0.98,
            bounding_box=json.dumps([380.0, 280.0, 500.0, 300.0]),
        ),
    ]
    for r in ocr_rows:
        db_session.add(r)
    db_session.commit()

    # 1. Execute Layout Analysis
    post_resp = client.post(f"/api/documents/{doc.document_id}/layout", headers=headers)
    assert post_resp.status_code == 200, post_resp.text
    data = post_resp.json()

    assert data["document_id"] == doc.document_id
    assert data["status"] == "LAYOUT_COMPLETED"
    assert data["total_elements"] == 9
    assert data["total_key_values"] >= 1
    assert data["total_tables"] >= 1
    assert len(data["pages"]) == 1

    # Verify DB persistence
    db_session.refresh(doc)
    assert doc.status == DocumentStatus.LAYOUT_COMPLETED

    db_layout = db_session.query(DocumentLayout).filter(DocumentLayout.document_id == doc.id).first()
    assert db_layout is not None
    assert db_layout.total_elements == 9

    layout_elems = db_session.query(DocumentLayoutElement).filter(DocumentLayoutElement.document_id == doc.id).all()
    assert len(layout_elems) == 9

    # 2. Retrieve Layout via GET endpoint
    get_resp = client.get(f"/api/documents/{doc.document_id}/layout", headers=headers)
    assert get_resp.status_code == 200
    get_data = get_resp.json()
    assert get_data["document_id"] == doc.document_id
    assert get_data["total_elements"] == 9
    assert len(get_data["pages"][0]["tables"]) >= 1


def test_layout_rbac_scoping(client: TestClient, db_session: Session):
    """Verifies that EMPLOYEE users cannot view layout for other users' documents."""
    user1 = _create_user(db_session, "emp1_layout@example.com", UserRole.EMPLOYEE)
    user2 = _create_user(db_session, "emp2_layout@example.com", UserRole.EMPLOYEE)

    doc_user2 = Document(
        document_id="doc_owned_by_user2",
        filename="user2.png",
        original_filename="user2.png",
        file_path="storage/documents/user2.png",
        file_size_bytes=1000,
        file_type="image/png",
        file_hash="hash_user2",
        status=DocumentStatus.OCR_COMPLETED,
        uploader_id=user2.id,
        ocr_raw_text="Sample text",
    )
    db_session.add(doc_user2)
    db_session.commit()

    # User 1 attempts to analyze user 2's document
    headers_user1 = _auth_headers(user1)
    resp = client.post(f"/api/documents/{doc_user2.document_id}/layout", headers=headers_user1)
    assert resp.status_code == 403
    assert "You do not have permission" in resp.json()["detail"]
