import enum
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    String,
    Integer,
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


class PIIType(str, enum.Enum):
    NAME = "NAME"
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    ADDRESS = "ADDRESS"
    ID_NUMBER = "ID_NUMBER"
    FINANCIAL = "FINANCIAL"


class PIIStatus(str, enum.Enum):
    DETECTED = "DETECTED"
    UNCERTAIN = "UNCERTAIN"
    REVIEWED = "REVIEWED"
    CONFIRMED = "CONFIRMED"
    FALSE_POSITIVE = "FALSE_POSITIVE"


class PIIDetectionMethod(str, enum.Enum):
    PATTERN = "PATTERN"
    REGEX = "REGEX"
    PROVENANCE = "PROVENANCE"
    LAYOUT = "LAYOUT"
    HEURISTIC = "HEURISTIC"


class PIIDetection(Base):
    __tablename__ = "pii_detections"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    pii_type: Mapped[PIIType] = mapped_column(
        Enum(PIIType), default=PIIType.NAME, index=True, nullable=False
    )
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    redacted_text: Mapped[str] = mapped_column(Text, nullable=False)
    start_char: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    end_char: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    is_redacted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[PIIStatus] = mapped_column(
        Enum(PIIStatus), default=PIIStatus.DETECTED, index=True, nullable=False
    )
    detection_method: Mapped[str] = mapped_column(String(50), default="PATTERN", nullable=False)
    bounding_box: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded [x1, y1, x2, y2]
    field_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    mask_preview: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reviewed_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="pii_detections")
    reviewed_by: Mapped[Optional["User"]] = relationship("User")
