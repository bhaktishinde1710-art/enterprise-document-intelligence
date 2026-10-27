from datetime import datetime, date, timezone
from typing import List, Optional
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    Text,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base


class ContractDetails(Base):
    __tablename__ = "contract_details"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    contract_title: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    contract_type: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    contract_number: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    parties: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded array of party names / objects
    effective_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    expiration_date: Mapped[Optional[date]] = mapped_column(Date, index=True, nullable=True)
    renewal_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notice_period: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notice_period_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    governing_law: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    jurisdiction: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Commercial Terms
    contract_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(10), default="USD", nullable=True)
    payment_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payment_frequency: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Core Clause Terms
    termination_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidentiality_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    liability_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    indemnification_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    intellectual_property_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    data_protection_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dispute_resolution_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    renewal_terms: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Operational Metadata
    signature_status: Mapped[Optional[str]] = mapped_column(String(50), default="UNKNOWN", nullable=True)
    contract_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_expired: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="contract_details")
    clauses: Mapped[List["ContractClause"]] = relationship(
        "ContractClause", back_populates="contract", cascade="all, delete-orphan"
    )


class ContractClause(Base):
    __tablename__ = "contract_clauses"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    contract_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("contract_details.id", ondelete="CASCADE"), index=True, nullable=False
    )
    clause_type: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    clause_text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    requires_human_attention: Mapped[bool] = mapped_column(
        Boolean, default=False, index=True, nullable=False
    )
    risk_level: Mapped[str] = mapped_column(String(20), default="LOW", nullable=False)
    page_number: Mapped[Optional[int]] = mapped_column(Integer, default=1, nullable=True)
    bounding_box: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_method: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    contract: Mapped["ContractDetails"] = relationship("ContractDetails", back_populates="clauses")
