import pytest
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Generator
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base_class import Base
from app.database.session import get_db
from app.main import create_application
from app.models.user import User, UserRole
from app.core.security import get_password_hash, create_access_token
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.ap import (
    ApprovalStatus,
    FindingSeverity,
    GoodsReceipt,
    GoodsReceiptLine,
    GRNStatus,
    MatchMode,
    POStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationStatus,
    Vendor,
)
from app.schemas.ap import MatchingToleranceConfig
from app.services.ap.matcher import ThreeWayMatchingEngine
from app.services.ap.service import APService


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def test_admin_user(db_session: Session) -> User:
    user = User(
        email="ap_admin@enterprise.io",
        username="apadmin",
        hashed_password=get_password_hash("AdminPass123!"),
        full_name="AP Admin",
        role=UserRole.ADMIN,
        is_active=True,
        is_superuser=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def test_vendor(db_session: Session) -> Vendor:
    vendor = Vendor(
        vendor_code="VND-NORTHSTAR",
        name="Northstar Technology",
        tax_id="29ABCDE1234F1Z5",
        currency="INR",
        is_active=True,
    )
    db_session.add(vendor)
    db_session.commit()
    db_session.refresh(vendor)
    return vendor


@pytest.fixture
def sample_invoice_and_document(db_session: Session, test_vendor: Vendor) -> InvoiceDetails:
    doc = Document(
        document_id="doc_ap_test_001",
        filename="test_inv.pdf",
        original_filename="test_inv.pdf",
        file_path="/storage/test_inv.pdf",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash="testhash12345",
        status=DocumentStatus.PROCESSED,
    )
    db_session.add(doc)
    db_session.flush()

    inv = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-2026-001",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        vendor_tax_id="29ABCDE1234F1Z5",
        invoice_date=date(2026, 10, 15),
        due_date=date(2026, 11, 15),
        subtotal=72000.00,
        tax_amount=12960.00,
        freight_amount=0.00,
        discount_amount=0.00,
        total_amount=84960.00,
        currency="INR",
        po_reference="PO-2026-8800",
    )
    db_session.add(inv)
    db_session.flush()

    line1 = InvoiceLineItem(
        invoice_id=inv.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
        tax_rate=18.00,
    )
    line2 = InvoiceLineItem(
        invoice_id=inv.id,
        line_number=2,
        item_code="SKU-SRV-02",
        description="Managed Security Operations Center",
        quantity=1.00,
        unit_price=32000.00,
        line_total=32000.00,
        tax_rate=18.00,
    )
    db_session.add_all([line1, line2])
    db_session.commit()
    db_session.refresh(inv)
    return inv


# ============================================================
# 1. Exact Invoice/PO/Receipt 3-Way Match
# ============================================================
def test_exact_three_way_match(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        tax_amount=12960.00,
        total_amount=84960.00,
    )
    db_session.add(po)
    db_session.flush()

    po_l1 = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
    )
    po_l2 = PurchaseOrderLine(
        po_id=po.id,
        line_number=2,
        item_code="SKU-SRV-02",
        description="Managed Security Operations Center",
        quantity=1.00,
        unit_price=32000.00,
        line_total=32000.00,
    )
    db_session.add_all([po_l1, po_l2])
    db_session.flush()

    grn = GoodsReceipt(
        grn_number="GRN-2026-001",
        po_id=po.id,
        po_number=po.po_number,
        vendor_id=test_vendor.id,
        receipt_date=date(2026, 10, 10),
        status=GRNStatus.INSPECTED,
    )
    db_session.add(grn)
    db_session.flush()

    grn_l1 = GoodsReceiptLine(
        grn_id=grn.id,
        po_line_id=po_l1.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        received_quantity=2.00,
        accepted_quantity=2.00,
    )
    grn_l2 = GoodsReceiptLine(
        grn_id=grn.id,
        po_line_id=po_l2.id,
        line_number=2,
        item_code="SKU-SRV-02",
        description="Managed Security Operations Center",
        received_quantity=1.00,
        accepted_quantity=1.00,
    )
    db_session.add_all([grn_l1, grn_l2])
    db_session.commit()

    run = APService.run_reconciliation(
        db=db_session,
        invoice_id=inv.id,
        po_id=po.id,
        grn_id=grn.id,
        match_mode=MatchMode.THREE_WAY,
    )

    assert run.status == ReconciliationStatus.MATCHED
    assert run.match_mode == MatchMode.THREE_WAY
    assert len(run.findings) == 0
    assert inv.reconciliation_status == ReconciliationStatus.MATCHED.value


# ============================================================
# 2. Price Variance Within Tolerance
# ============================================================
def test_price_variance_within_tolerance(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document
    # Change line 1 unit price slightly: from 20000.00 to 20015.00 (+15.00)
    inv.line_items[0].unit_price = 20015.00
    inv.line_items[0].line_total = 40030.00
    inv.subtotal = 72030.00
    inv.total_amount = 84990.00
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        tax_amount=12960.00,
        total_amount=84960.00,
    )
    db_session.add(po)
    db_session.flush()

    po_l1 = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
    )
    po_l2 = PurchaseOrderLine(
        po_id=po.id,
        line_number=2,
        item_code="SKU-SRV-02",
        description="Managed Security Operations Center",
        quantity=1.00,
        unit_price=32000.00,
        line_total=32000.00,
    )
    db_session.add_all([po_l1, po_l2])
    db_session.commit()

    tolerances = MatchingToleranceConfig(
        price_tolerance_absolute=Decimal("25.00"),
        total_amount_tolerance_absolute=Decimal("50.00"),
    )

    engine = ThreeWayMatchingEngine(tolerances=tolerances)
    result = engine.reconcile(invoice=inv, purchase_order=po, match_mode=MatchMode.TWO_WAY)

    assert result.status == ReconciliationStatus.MATCHED_WITHIN_TOLERANCE
    finding_codes = [f.finding_code for f in result.findings]
    assert "UNIT_PRICE_VARIANCE_TOLERATED" in finding_codes


# ============================================================
# 3. Price Variance Outside Tolerance
# ============================================================
def test_price_variance_outside_tolerance(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document
    # Change line 1 unit price by 80.00: from 20000.00 to 20080.00
    inv.line_items[0].unit_price = 20080.00
    inv.line_items[0].line_total = 40160.00
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        tax_amount=12960.00,
        total_amount=84960.00,
    )
    db_session.add(po)
    db_session.flush()

    po_l1 = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
    )
    po_l2 = PurchaseOrderLine(
        po_id=po.id,
        line_number=2,
        item_code="SKU-SRV-02",
        description="Managed Security Operations Center",
        quantity=1.00,
        unit_price=32000.00,
        line_total=32000.00,
    )
    db_session.add_all([po_l1, po_l2])
    db_session.commit()

    tolerances = MatchingToleranceConfig(
        price_tolerance_absolute=Decimal("25.00"),
        price_tolerance_percentage=Decimal("0.001"),
    )
    engine = ThreeWayMatchingEngine(tolerances=tolerances)
    result = engine.reconcile(invoice=inv, purchase_order=po, match_mode=MatchMode.TWO_WAY)

    assert result.status == ReconciliationStatus.REVIEW_REQUIRED
    variance_finding = next((f for f in result.findings if f.finding_code == "UNIT_PRICE_VARIANCE_EXCEEDED"), None)
    assert variance_finding is not None
    assert variance_finding.variance_amount == Decimal("80.00")
    assert variance_finding.is_review_required is True


# ============================================================
# 4. Quantity Mismatch
# ============================================================
def test_quantity_mismatch(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document
    # Invoiced quantity = 5 units, but PO ordered only 2 units
    inv.line_items[0].quantity = 5.00
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=40000.00,
        total_amount=40000.00,
    )
    db_session.add(po)
    db_session.flush()

    po_l1 = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
    )
    db_session.add(po_l1)
    db_session.commit()

    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(invoice=inv, purchase_order=po, match_mode=MatchMode.TWO_WAY)

    assert result.status == ReconciliationStatus.REVIEW_REQUIRED
    qty_finding = next((f for f in result.findings if f.finding_code == "QUANTITY_EXCEEDS_PO"), None)
    assert qty_finding is not None
    assert qty_finding.actual_value == "5.00"
    assert qty_finding.expected_value == "2.00"


# ============================================================
# 5. Partial Delivery Reconciliation
# ============================================================
def test_partial_delivery_reconciliation(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document
    # Invoiced 1 unit out of 4 ordered
    inv.line_items[0].quantity = 1.00
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=80000.00,
        total_amount=80000.00,
    )
    db_session.add(po)
    db_session.flush()

    po_l1 = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        quantity=4.00,
        unit_price=20000.00,
        line_total=80000.00,
    )
    db_session.add(po_l1)
    db_session.commit()

    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(invoice=inv, purchase_order=po, match_mode=MatchMode.TWO_WAY)

    partial_finding = next((f for f in result.findings if f.finding_code == "PARTIAL_DELIVERY_INVOICED"), None)
    assert partial_finding is not None
    assert partial_finding.severity == FindingSeverity.INFO


# ============================================================
# 6. Multiple Receipts / Partial Invoicing Against GRN
# ============================================================
def test_grn_accepted_and_rejected_quantities(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        total_amount=72000.00,
    )
    db_session.add(po)
    db_session.flush()

    po_l1 = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
    )
    db_session.add(po_l1)
    db_session.flush()

    # Warehouse received 2 units, but rejected 1 due to physical defect
    grn = GoodsReceipt(
        grn_number="GRN-2026-999",
        po_id=po.id,
        po_number=po.po_number,
        receipt_date=date(2026, 10, 10),
        status=GRNStatus.PARTIALLY_ACCEPTED,
    )
    db_session.add(grn)
    db_session.flush()

    grn_l1 = GoodsReceiptLine(
        grn_id=grn.id,
        po_line_id=po_l1.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        received_quantity=2.00,
        accepted_quantity=1.00,
        rejected_quantity=1.00,
        rejection_reason="Failed QA check",
    )
    db_session.add(grn_l1)
    db_session.commit()

    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(invoice=inv, purchase_order=po, goods_receipt=grn, match_mode=MatchMode.THREE_WAY)

    assert result.status == ReconciliationStatus.REVIEW_REQUIRED
    codes = [f.finding_code for f in result.findings]
    assert "GRN_DEFECTS_REJECTED" in codes
    assert "QUANTITY_EXCEEDS_GOODS_RECEIPT" in codes


# ============================================================
# 7. Duplicate Invoice Candidate
# ============================================================
def test_duplicate_invoice_detection(db_session: Session, sample_invoice_and_document: InvoiceDetails):
    inv = sample_invoice_and_document

    # Create a duplicate invoice record with the same invoice number and vendor
    doc_dup = Document(
        document_id="doc_dup_002",
        filename="dup.pdf",
        original_filename="dup.pdf",
        file_path="/storage/dup.pdf",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash="duphash999",
        status=DocumentStatus.PROCESSED,
    )
    db_session.add(doc_dup)
    db_session.flush()

    dup_inv = InvoiceDetails(
        document_id=doc_dup.id,
        invoice_number=inv.invoice_number,
        vendor_name=inv.vendor_name,
        total_amount=inv.total_amount,
        currency=inv.currency,
    )
    db_session.add(dup_inv)
    db_session.commit()

    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(
        invoice=inv,
        duplicate_candidates=[dup_inv],
        match_mode=MatchMode.NON_PO,
    )

    assert result.status == ReconciliationStatus.BLOCKED
    dup_finding = next((f for f in result.findings if f.finding_code == "DUPLICATE_INVOICE_DETECTED"), None)
    assert dup_finding is not None
    assert dup_finding.severity == FindingSeverity.CRITICAL


# ============================================================
# 8. Missing Purchase Order / Non-PO Workflow
# ============================================================
def test_missing_po_and_non_po_handling(db_session: Session, sample_invoice_and_document: InvoiceDetails):
    inv = sample_invoice_and_document

    # In 2-way mode without PO -> error finding
    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(invoice=inv, purchase_order=None, match_mode=MatchMode.TWO_WAY)
    assert result.status == ReconciliationStatus.REVIEW_REQUIRED
    assert any(f.finding_code == "PURCHASE_ORDER_MISSING" for f in result.findings)

    # In NON_PO mode -> routed to manager approval
    result_non_po = engine.reconcile(invoice=inv, purchase_order=None, match_mode=MatchMode.NON_PO)
    assert any(f.finding_code == "NON_PO_INVOICE_ROUTED" for f in result_non_po.findings)


# ============================================================
# 9. Currency Mismatch
# ============================================================
def test_currency_mismatch(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document
    inv.currency = "USD"
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        total_amount=72000.00,
    )
    db_session.add(po)
    db_session.commit()

    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(invoice=inv, purchase_order=po, match_mode=MatchMode.TWO_WAY)

    assert result.status == ReconciliationStatus.BLOCKED
    curr_finding = next((f for f in result.findings if f.finding_code == "CURRENCY_MISMATCH"), None)
    assert curr_finding is not None
    assert curr_finding.severity == FindingSeverity.CRITICAL


# ============================================================
# 10. Arithmetic Inconsistency Reconciled
# ============================================================
def test_arithmetic_inconsistency(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document
    # Introduce header total mismatch: subtotal (72000) + tax (12960) = 84960, but total is stated as 95000
    inv.total_amount = 95000.00
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        total_amount=95000.00,
    )
    db_session.add(po)
    db_session.commit()

    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(invoice=inv, purchase_order=po, match_mode=MatchMode.TWO_WAY)

    assert result.status == ReconciliationStatus.REVIEW_REQUIRED
    math_finding = next((f for f in result.findings if f.finding_code == "TOTAL_AMOUNT_ARITHMETIC_INCONSISTENCY"), None)
    assert math_finding is not None
    assert math_finding.severity == FindingSeverity.ERROR


# ============================================================
# 11. Unauthorized Freight Charge
# ============================================================
def test_unauthorized_freight_charge(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document
    inv.freight_amount = 1500.00
    inv.total_amount = 87660.00
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        freight_amount=0.00,
        total_amount=86160.00,
    )
    db_session.add(po)
    db_session.commit()

    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(invoice=inv, purchase_order=po, match_mode=MatchMode.TWO_WAY)

    freight_finding = next((f for f in result.findings if f.finding_code == "UNAUTHORIZED_FREIGHT_CHARGE"), None)
    assert freight_finding is not None
    assert freight_finding.variance_amount == Decimal("1500.00")


# ============================================================
# 12. Ambiguous Line Matching
# ============================================================
def test_ambiguous_line_matching_protection(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document
    # Line without SKU code: "Server Maintenance Gold"
    inv.line_items[0].item_code = None
    inv.line_items[0].description = "Server Maintenance Service Agreement"
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        total_amount=72000.00,
    )
    db_session.add(po)
    db_session.flush()

    # Two PO lines with very similar token overlap
    po_l1 = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        item_code=None,
        description="Server Maintenance Agreement North Region",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
    )
    po_l2 = PurchaseOrderLine(
        po_id=po.id,
        line_number=2,
        item_code=None,
        description="Server Maintenance Agreement South Region",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
    )
    db_session.add_all([po_l1, po_l2])
    db_session.commit()

    engine = ThreeWayMatchingEngine()
    result = engine.reconcile(invoice=inv, purchase_order=po, match_mode=MatchMode.TWO_WAY)

    ambig_finding = next((f for f in result.findings if f.finding_code == "AMBIGUOUS_LINE_MATCH"), None)
    assert ambig_finding is not None
    assert ambig_finding.is_review_required is True


# ============================================================
# 13. Idempotent Repeated Reconciliation Reruns
# ============================================================
def test_idempotent_reconciliation_rerun(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_vendor: Vendor):
    inv = sample_invoice_and_document

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        total_amount=72000.00,
    )
    db_session.add(po)
    db_session.commit()

    # First run
    run1 = APService.run_reconciliation(db=db_session, invoice_id=inv.id, po_id=po.id)
    run1_id = run1.id

    # Second run for same invoice and PO
    run2 = APService.run_reconciliation(db=db_session, invoice_id=inv.id, po_id=po.id)
    assert run2.id == run1_id
    assert run2.run_number == run1.run_number


# ============================================================
# 14. Human Review Approval Decision Recording
# ============================================================
def test_human_approval_decision_workflow(
    db_session: Session,
    sample_invoice_and_document: InvoiceDetails,
    test_vendor: Vendor,
    test_admin_user: User,
):
    inv = sample_invoice_and_document
    # Exceed price tolerance to generate approval case
    inv.line_items[0].unit_price = 20500.00
    inv.line_items[0].line_total = 41000.00
    inv.subtotal = 73000.00
    inv.total_amount = 85960.00
    db_session.commit()

    po = PurchaseOrder(
        po_number="PO-2026-8800",
        vendor_id=test_vendor.id,
        vendor_name="Northstar Technology",
        order_date=date(2026, 10, 1),
        status=POStatus.ISSUED,
        currency="INR",
        subtotal=72000.00,
        tax_amount=12960.00,
        total_amount=84960.00,
    )
    db_session.add(po)
    db_session.flush()

    po_l1 = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        item_code="SKU-SRV-01",
        description="Cloud Hosting Enterprise Tier",
        quantity=2.00,
        unit_price=20000.00,
        line_total=40000.00,
    )
    po_l2 = PurchaseOrderLine(
        po_id=po.id,
        line_number=2,
        item_code="SKU-SRV-02",
        description="Managed Security Operations Center",
        quantity=1.00,
        unit_price=32000.00,
        line_total=32000.00,
    )
    db_session.add_all([po_l1, po_l2])
    db_session.commit()

    run = APService.run_reconciliation(db=db_session, invoice_id=inv.id, po_id=po.id)
    assert run.approval_case is not None
    assert run.approval_case.status == ApprovalStatus.PENDING_APPROVAL

    case_id = run.approval_case.id

    # Record decision to approve with override justification
    from app.schemas.ap import APDecisionCreate
    decision = APDecisionCreate(
        action="APPROVED",
        comment="Approved following vendor annual price adjustment notice.",
        justification_category="SUPPLIER_PRICE_SURCHARGE_AUTHORIZED",
    )

    updated_case = APService.record_decision(
        db=db_session,
        case_id=case_id,
        decision_in=decision,
        current_user=test_admin_user,
    )

    assert updated_case.status == ApprovalStatus.APPROVED
    assert updated_case.final_decision == "APPROVED"
    assert updated_case.final_decided_by_id == test_admin_user.id
    assert len(updated_case.decision_history) >= 2


# ============================================================
# 15. End-to-End REST API Integration
# ============================================================
def test_ap_rest_api_lifecycle(db_session: Session, sample_invoice_and_document: InvoiceDetails, test_admin_user: User):
    app = create_application()
    app.dependency_overrides[get_db] = lambda: db_session

    client = TestClient(app)
    token = create_access_token(subject=str(test_admin_user.id))
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create Purchase Order via API
    po_payload = {
        "po_number": "PO-API-2026-99",
        "vendor_name": "Northstar Technology",
        "order_date": "2026-10-01",
        "currency": "INR",
        "lines": [
            {
                "line_number": 1,
                "item_code": "SKU-SRV-01",
                "description": "Cloud Hosting Enterprise Tier",
                "quantity": 2.0,
                "unit_price": 20000.0,
                "uom": "EA",
            }
        ],
    }
    po_resp = client.post("/api/v1/ap/purchase-orders", json=po_payload, headers=headers)
    assert po_resp.status_code == 201
    po_data = po_resp.json()
    assert po_data["po_number"] == "PO-API-2026-99"
    po_id = po_data["id"]

    # 2. Create Goods Receipt via API
    grn_payload = {
        "grn_number": "GRN-API-2026-99",
        "po_id": po_id,
        "po_number": "PO-API-2026-99",
        "receipt_date": "2026-10-10",
        "lines": [
            {
                "line_number": 1,
                "po_line_id": po_data["lines"][0]["id"],
                "item_code": "SKU-SRV-01",
                "description": "Cloud Hosting Enterprise Tier",
                "received_quantity": 2.0,
                "accepted_quantity": 2.0,
            }
        ],
    }
    grn_resp = client.post("/api/v1/ap/goods-receipts", json=grn_payload, headers=headers)
    assert grn_resp.status_code == 201
    grn_data = grn_resp.json()
    assert grn_data["grn_number"] == "GRN-API-2026-99"

    # 3. Link Invoice
    link_resp = client.post(
        "/api/v1/ap/reconciliation/link",
        json={"invoice_id": sample_invoice_and_document.id, "po_id": po_id, "grn_id": grn_data["id"]},
        headers=headers,
    )
    assert link_resp.status_code == 200

    # 4. Execute Reconciliation via API
    run_resp = client.post(
        "/api/v1/ap/reconciliation/run",
        json={"invoice_id": sample_invoice_and_document.id, "po_id": po_id, "grn_id": grn_data["id"]},
        headers=headers,
    )
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    assert "status" in run_data
    assert "findings" in run_data

    # 5. List Reconciliation History
    hist_resp = client.get("/api/v1/ap/reconciliation/history", headers=headers)
    assert hist_resp.status_code == 200
    assert hist_resp.json()["total"] >= 1
