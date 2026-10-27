from datetime import datetime, timezone, date
from typing import Optional, List
from sqlalchemy import (
    String,
    Integer,
    Float,
    Boolean,
    Date,
    Text,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base


class FormDetails(Base):
    """
    Master model for structured form extraction results.
    Captures form metadata, identified individual and corporate entities,
    completion analysis, and relationships to discrete structured fields.
    """
    __tablename__ = "form_details"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )

    # Form Metadata
    form_name: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    form_type: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    form_number: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    organization_name: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    form_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    submission_deadline: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    reference_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Person and Organization Fields
    person_name: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    department: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    designation: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)

    # Completion Analysis & Review Metrics
    completion_status: Mapped[str] = mapped_column(
        String(50), default="COMPLETE", index=True, nullable=False
    )  # COMPLETE, INCOMPLETE, NEEDS_REVIEW, UNREADABLE
    overall_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    field_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_field_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dates: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded dates dictionary
    raw_form_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON key-value mapping
    structured_fields: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array of field records
    missing_fields: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array of missing field labels
    unreadable_fields: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array of unreadable labels
    unmapped_fields: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array of unmapped tokens
    extraction_warnings: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array of warning strings

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="form_details")
    fields: Mapped[List["FormField"]] = relationship(
        "FormField", back_populates="form_details", cascade="all, delete-orphan"
    )


class FormField(Base):
    """
    Granular relational model for structured form fields.
    Records field label, value, type, required status, completion state,
    spatial coordinates, confidence, and extraction method.
    """
    __tablename__ = "form_fields"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    form_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("form_details.id", ondelete="CASCADE"), index=True, nullable=False
    )
    field_label: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    field_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    field_type: Mapped[str] = mapped_column(String(50), default="text", nullable=False)  # text, email, phone, date, number, checkbox, address
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    completion_status: Mapped[str] = mapped_column(
        String(50), default="FILLED", nullable=False
    )  # FILLED, EMPTY, UNREADABLE, AMBIGUOUS
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    bounding_box: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded [ymin, xmin, ymax, xmax]
    extraction_method: Mapped[str] = mapped_column(
        String(50), default="spatial_proximity", nullable=False
    )  # colon_delimiter, adjacent_line, checkbox_marker, regex_pattern, etc.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    form_details: Mapped["FormDetails"] = relationship("FormDetails", back_populates="fields")
