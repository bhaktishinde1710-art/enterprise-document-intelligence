from datetime import datetime, date, timezone
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import (
    String,
    Integer,
    Numeric,
    Boolean,
    Text,
    Date,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.ap import Vendor, ReconciliationRun, APApprovalCase


class InvoiceDetails(Base):
    __tablename__ = "invoice_details"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    invoice_number: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    vendor_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("vendors.id", ondelete="SET NULL"), index=True, nullable=True
    )
    vendor_name: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    vendor_tax_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    vendor_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    customer_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    customer_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    po_reference: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, index=True, nullable=True)
    subtotal: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    tax_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    freight_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), default=0.0, nullable=True)
    discount_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), default=0.0, nullable=True)
    total_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), index=True, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    payment_terms: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_overdue: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    reconciliation_status: Mapped[Optional[str]] = mapped_column(
        String(50), default="PENDING_MATCH", index=True, nullable=True
    )
    tenant_id: Mapped[Optional[str]] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="invoice_details")
    vendor: Mapped[Optional["Vendor"]] = relationship("Vendor", back_populates="invoices")
    line_items: Mapped[List["InvoiceLineItem"]] = relationship(
        "InvoiceLineItem", back_populates="invoice", cascade="all, delete-orphan"
    )
    reconciliation_runs: Mapped[List["ReconciliationRun"]] = relationship(
        "ReconciliationRun", back_populates="invoice", cascade="all, delete-orphan"
    )
    approval_cases: Mapped[List["APApprovalCase"]] = relationship(
        "APApprovalCase", back_populates="invoice", cascade="all, delete-orphan"
    )


class InvoiceLineItem(Base):
    __tablename__ = "invoice_line_items"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice_details.id", ondelete="CASCADE"), index=True, nullable=False
    )
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    item_code: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[float] = mapped_column(Numeric(10, 2), default=1.0, nullable=False)
    unit_price: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    line_total: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    tax_rate: Mapped[Optional[float]] = mapped_column(Numeric(5, 2), nullable=True)
    discount_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), default=0.0, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    invoice: Mapped["InvoiceDetails"] = relationship("InvoiceDetails", back_populates="line_items")
