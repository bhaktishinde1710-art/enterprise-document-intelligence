import enum
from datetime import datetime, date, timezone
from typing import List, Optional, Any, Dict
from sqlalchemy import (
    String,
    Integer,
    Numeric,
    Float,
    Boolean,
    Text,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base
from app.models.user import UserRole


class POStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    ISSUED = "ISSUED"
    PARTIALLY_FULFILLED = "PARTIALLY_FULFILLED"
    FULFILLED = "FULFILLED"
    CANCELLED = "CANCELLED"


class GRNStatus(str, enum.Enum):
    RECEIVED = "RECEIVED"
    INSPECTED = "INSPECTED"
    PARTIALLY_ACCEPTED = "PARTIALLY_ACCEPTED"
    REJECTED = "REJECTED"


class MatchMode(str, enum.Enum):
    TWO_WAY = "TWO_WAY"        # Invoice <-> Purchase Order
    THREE_WAY = "THREE_WAY"    # Invoice <-> Purchase Order <-> Goods Receipt
    NON_PO = "NON_PO"          # Direct expense / Utility / Service invoice without PO
    SERVICE = "SERVICE"        # Service acceptance matching


class ReconciliationStatus(str, enum.Enum):
    PENDING_MATCH = "PENDING_MATCH"
    MATCHED = "MATCHED"                                   # 100% exact match
    MATCHED_WITHIN_TOLERANCE = "MATCHED_WITHIN_TOLERANCE" # Accepted within configured tolerances
    REVIEW_REQUIRED = "REVIEW_REQUIRED"                   # Variances exceed tolerance or need human check
    BLOCKED = "BLOCKED"                                   # Severe issues (e.g. duplicate invoice, vendor mismatch)
    FAILED = "FAILED"                                     # Processing failure / missing mandatory data


class FindingSeverity(str, enum.Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class ApprovalStatus(str, enum.Enum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ESCALATED = "ESCALATED"
    CANCELLED = "CANCELLED"


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    vendor_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    tax_id: Mapped[Optional[str]] = mapped_column(String(50), index=True, nullable=True)  # GSTIN, VAT, EIN
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    payment_terms: Mapped[Optional[str]] = mapped_column(String(100), default="NET30", nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    tenant_id: Mapped[Optional[str]] = mapped_column(String(64), default="default_tenant", index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    purchase_orders: Mapped[List["PurchaseOrder"]] = relationship("PurchaseOrder", back_populates="vendor")
    goods_receipts: Mapped[List["GoodsReceipt"]] = relationship("GoodsReceipt", back_populates="vendor")
    invoices: Mapped[List["InvoiceDetails"]] = relationship("InvoiceDetails", back_populates="vendor")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    po_number: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    vendor_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("vendors.id", ondelete="SET NULL"), index=True, nullable=True
    )
    vendor_name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    order_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    expected_delivery_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[POStatus] = mapped_column(
        Enum(POStatus), default=POStatus.ISSUED, index=True, nullable=False
    )
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    subtotal: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    tax_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0, nullable=False)
    freight_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0, nullable=False)
    discount_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0, nullable=False)
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), index=True, nullable=False)
    payment_terms: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tenant_id: Mapped[Optional[str]] = mapped_column(String(64), default="default_tenant", index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    vendor: Mapped[Optional["Vendor"]] = relationship("Vendor", back_populates="purchase_orders")
    lines: Mapped[List["PurchaseOrderLine"]] = relationship(
        "PurchaseOrderLine", back_populates="purchase_order", cascade="all, delete-orphan"
    )
    goods_receipts: Mapped[List["GoodsReceipt"]] = relationship("GoodsReceipt", back_populates="purchase_order")
    reconciliation_runs: Mapped[List["ReconciliationRun"]] = relationship("ReconciliationRun", back_populates="purchase_order")


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    po_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    item_code: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    uom: Mapped[str] = mapped_column(String(20), default="EA", nullable=False)
    line_total: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    tax_rate: Mapped[Optional[float]] = mapped_column(Numeric(5, 2), default=0.0, nullable=True)
    discount_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), default=0.0, nullable=True)
    received_quantity: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    invoiced_quantity: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    purchase_order: Mapped["PurchaseOrder"] = relationship("PurchaseOrder", back_populates="lines")
    receipt_lines: Mapped[List["GoodsReceiptLine"]] = relationship("GoodsReceiptLine", back_populates="po_line")


class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    grn_number: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    po_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("purchase_orders.id", ondelete="SET NULL"), index=True, nullable=True
    )
    po_number: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    vendor_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("vendors.id", ondelete="SET NULL"), index=True, nullable=True
    )
    vendor_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    receipt_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    carrier_tracking_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    delivery_note_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[GRNStatus] = mapped_column(
        Enum(GRNStatus), default=GRNStatus.RECEIVED, index=True, nullable=False
    )
    received_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tenant_id: Mapped[Optional[str]] = mapped_column(String(64), default="default_tenant", index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    purchase_order: Mapped[Optional["PurchaseOrder"]] = relationship("PurchaseOrder", back_populates="goods_receipts")
    vendor: Mapped[Optional["Vendor"]] = relationship("Vendor", back_populates="goods_receipts")
    received_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[received_by_user_id])
    lines: Mapped[List["GoodsReceiptLine"]] = relationship(
        "GoodsReceiptLine", back_populates="goods_receipt", cascade="all, delete-orphan"
    )
    reconciliation_runs: Mapped[List["ReconciliationRun"]] = relationship("ReconciliationRun", back_populates="goods_receipt")


class GoodsReceiptLine(Base):
    __tablename__ = "goods_receipt_lines"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    grn_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("goods_receipts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    po_line_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("purchase_order_lines.id", ondelete="SET NULL"), index=True, nullable=True
    )
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    item_code: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    received_quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    accepted_quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    rejected_quantity: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    uom: Mapped[str] = mapped_column(String(20), default="EA", nullable=False)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    goods_receipt: Mapped["GoodsReceipt"] = relationship("GoodsReceipt", back_populates="lines")
    po_line: Mapped[Optional["PurchaseOrderLine"]] = relationship("PurchaseOrderLine", back_populates="receipt_lines")


class InvoicePOAllocation(Base):
    __tablename__ = "invoice_po_allocations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice_details.id", ondelete="CASCADE"), index=True, nullable=False
    )
    po_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("purchase_orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    allocated_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class InvoiceLineAllocation(Base):
    __tablename__ = "invoice_line_allocations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    invoice_line_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice_line_items.id", ondelete="CASCADE"), index=True, nullable=False
    )
    po_line_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("purchase_order_lines.id", ondelete="SET NULL"), index=True, nullable=True
    )
    grn_line_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("goods_receipt_lines.id", ondelete="SET NULL"), index=True, nullable=True
    )
    allocated_quantity: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    allocated_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    match_type: Mapped[str] = mapped_column(String(50), default="EXACT_CODE", nullable=False)  # EXACT_CODE, EXACT_DESC, FUZZY_DESC, MANUAL
    confidence_score: Mapped[float] = mapped_column(Numeric(5, 4), default=1.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    run_number: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice_details.id", ondelete="CASCADE"), index=True, nullable=False
    )
    po_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("purchase_orders.id", ondelete="SET NULL"), index=True, nullable=True
    )
    grn_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("goods_receipts.id", ondelete="SET NULL"), index=True, nullable=True
    )
    match_mode: Mapped[MatchMode] = mapped_column(
        Enum(MatchMode), default=MatchMode.THREE_WAY, index=True, nullable=False
    )
    status: Mapped[ReconciliationStatus] = mapped_column(
        Enum(ReconciliationStatus), default=ReconciliationStatus.PENDING_MATCH, index=True, nullable=False
    )
    ruleset_version: Mapped[str] = mapped_column(String(50), default="v1.0.0", nullable=False)
    rules_applied_snapshot: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    input_summary_snapshot: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    executed_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    execution_duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tenant_id: Mapped[Optional[str]] = mapped_column(String(64), default="default_tenant", index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    invoice: Mapped["InvoiceDetails"] = relationship("InvoiceDetails", back_populates="reconciliation_runs")
    purchase_order: Mapped[Optional["PurchaseOrder"]] = relationship("PurchaseOrder", back_populates="reconciliation_runs")
    goods_receipt: Mapped[Optional["GoodsReceipt"]] = relationship("GoodsReceipt", back_populates="reconciliation_runs")
    executed_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[executed_by_user_id])
    findings: Mapped[List["ReconciliationFinding"]] = relationship(
        "ReconciliationFinding", back_populates="reconciliation_run", cascade="all, delete-orphan"
    )
    approval_case: Mapped[Optional["APApprovalCase"]] = relationship(
        "APApprovalCase", back_populates="reconciliation_run", uselist=False, cascade="all, delete-orphan"
    )


class ReconciliationFinding(Base):
    __tablename__ = "reconciliation_findings"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    reconciliation_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    finding_code: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    rule_id: Mapped[str] = mapped_column(String(100), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(50), default="1.0", nullable=False)
    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity), default=FindingSeverity.ERROR, index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Associated entity IDs
    invoice_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    invoice_line_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    po_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    po_line_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    grn_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    grn_line_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Values for discrepancy inspection
    expected_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    actual_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    variance_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    variance_percentage: Mapped[Optional[float]] = mapped_column(Numeric(7, 4), nullable=True)
    tolerance_threshold: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    is_review_required: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    source_evidence: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    recommended_action: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    reconciliation_run: Mapped["ReconciliationRun"] = relationship("ReconciliationRun", back_populates="findings")


class APApprovalCase(Base):
    __tablename__ = "ap_approval_cases"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    case_number: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice_details.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reconciliation_run_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reconciliation_runs.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus), default=ApprovalStatus.PENDING_APPROVAL, index=True, nullable=False
    )
    approval_tier: Mapped[str] = mapped_column(String(50), default="TIER_1_AP_CLERK", nullable=False)
    required_approver_role: Mapped[UserRole] = mapped_column(
        Enum(UserRole), default=UserRole.REVIEWER, nullable=False
    )
    total_variance_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0, nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM", nullable=False)
    assigned_to_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    final_decision: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    final_decision_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    final_decided_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    tenant_id: Mapped[Optional[str]] = mapped_column(String(64), default="default_tenant", index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    invoice: Mapped["InvoiceDetails"] = relationship("InvoiceDetails", back_populates="approval_cases")
    reconciliation_run: Mapped["ReconciliationRun"] = relationship("ReconciliationRun", back_populates="approval_case")
    assigned_to: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_to_user_id])
    final_decided_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[final_decided_by_id])
    decision_history: Mapped[List["APDecisionHistory"]] = relationship(
        "APDecisionHistory", back_populates="approval_case", cascade="all, delete-orphan"
    )


class APDecisionHistory(Base):
    __tablename__ = "ap_decision_history"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    approval_case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ap_approval_cases.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)  # APPROVED, REJECTED, ESCALATED, OVERRIDDEN, COMMENT_ADDED
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    justification_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    previous_status: Mapped[str] = mapped_column(String(50), nullable=False)
    new_status: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    approval_case: Mapped["APApprovalCase"] = relationship("APApprovalCase", back_populates="decision_history")
    user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[user_id])
