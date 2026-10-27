import enum
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import (
    String,
    Integer,
    BigInteger,
    Float,
    Boolean,
    Text,
    DateTime,
    Enum,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base


class DocumentStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    OCR_PROCESSING = "OCR_PROCESSING"
    OCR_COMPLETED = "OCR_COMPLETED"
    OCR_FAILED = "OCR_FAILED"
    CLASSIFICATION_PROCESSING = "CLASSIFICATION_PROCESSING"
    CLASSIFIED = "CLASSIFIED"
    CLASSIFICATION_REVIEW_REQUIRED = "CLASSIFICATION_REVIEW_REQUIRED"
    CLASSIFICATION_FAILED = "CLASSIFICATION_FAILED"
    LAYOUT_PROCESSING = "LAYOUT_PROCESSING"
    LAYOUT_COMPLETED = "LAYOUT_COMPLETED"
    LAYOUT_FAILED = "LAYOUT_FAILED"
    EXTRACTION_PROCESSING = "EXTRACTION_PROCESSING"
    EXTRACTION_COMPLETED = "EXTRACTION_COMPLETED"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"
    PROCESSING = "PROCESSING"
    PROCESSED = "PROCESSED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class DocumentType(str, enum.Enum):
    INVOICE = "invoice"
    CONTRACT = "contract"
    FORM = "form"
    UNKNOWN = "unknown"


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus), default=DocumentStatus.UPLOADED, index=True, nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    uploader_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    ocr_raw_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ocr_page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ocr_processing_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    processing_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    has_pii: Mapped[Optional[bool]] = mapped_column(Boolean, default=False, nullable=True)
    pii_detected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pii_status: Mapped[Optional[str]] = mapped_column(String(50), default="NOT_SCANNED", nullable=True)
    redacted_file_path: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    redaction_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    uploader: Mapped[Optional["User"]] = relationship(
        "User", back_populates="uploaded_documents", foreign_keys=[uploader_id]
    )
    versions: Mapped[List["DocumentVersion"]] = relationship(
        "DocumentVersion", back_populates="document", cascade="all, delete-orphan"
    )
    classification: Mapped[Optional["Classification"]] = relationship(
        "Classification", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    extracted_fields: Mapped[List["ExtractedField"]] = relationship(
        "ExtractedField", back_populates="document", cascade="all, delete-orphan"
    )
    invoice_details: Mapped[Optional["InvoiceDetails"]] = relationship(
        "InvoiceDetails", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    contract_details: Mapped[Optional["ContractDetails"]] = relationship(
        "ContractDetails", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    form_details: Mapped[Optional["FormDetails"]] = relationship(
        "FormDetails", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    validation_results: Mapped[List["ValidationResult"]] = relationship(
        "ValidationResult", back_populates="document", cascade="all, delete-orphan"
    )
    validation_runs: Mapped[List["ValidationRun"]] = relationship(
        "ValidationRun", back_populates="document", cascade="all, delete-orphan"
    )
    review_item: Mapped[Optional["ReviewQueue"]] = relationship(
        "ReviewQueue", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    review_corrections: Mapped[List["ReviewCorrection"]] = relationship(
        "ReviewCorrection", back_populates="document", cascade="all, delete-orphan"
    )
    pii_detections: Mapped[List["PIIDetection"]] = relationship(
        "PIIDetection", back_populates="document", cascade="all, delete-orphan"
    )
    notifications: Mapped[List["Notification"]] = relationship(
        "Notification", back_populates="document", cascade="all, delete-orphan"
    )
    ocr_results: Mapped[List["DocumentOCRResult"]] = relationship(
        "DocumentOCRResult", back_populates="document", cascade="all, delete-orphan"
    )
    layout: Mapped[Optional["DocumentLayout"]] = relationship(
        "DocumentLayout", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    layout_elements: Mapped[List["DocumentLayoutElement"]] = relationship(
        "DocumentLayoutElement", back_populates="document", cascade="all, delete-orphan"
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    change_summary: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="versions")
    created_by: Mapped[Optional["User"]] = relationship("User")


class DocumentOCRResult(Base):
    __tablename__ = "document_ocr_results"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    bounding_box: Mapped[str] = mapped_column(Text, nullable=False)  # JSON-encoded [x1, y1, x2, y2]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="ocr_results")


class DocumentLayout(Base):
    __tablename__ = "document_layouts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    total_elements: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tables: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_key_values: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reading_order_strategy: Mapped[str] = mapped_column(
        String(100), default="top_to_bottom_multi_column", nullable=False
    )
    layout_approach: Mapped[str] = mapped_column(
        String(100), default="spatial_geometric_heuristics", nullable=False
    )
    processing_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    layout_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded full structured layout
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="layout")


class DocumentLayoutElement(Base):
    __tablename__ = "document_layout_elements"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    element_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    detection_type: Mapped[str] = mapped_column(String(50), default="DETECTED", nullable=False)  # DETECTED or INFERRED
    text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    bounding_box: Mapped[str] = mapped_column(Text, nullable=False)  # JSON [x1, y1, x2, y2]
    normalized_coordinates: Mapped[str] = mapped_column(Text, nullable=False)  # JSON [nx1, ny1, nx2, ny2]
    reading_order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    relationships: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON string
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="layout_elements")

