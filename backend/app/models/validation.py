import enum
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    Text,
    DateTime,
    Enum,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base


class ValidationStatus(str, enum.Enum):
    PASS = "PASS"
    WARNING = "WARNING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    ERROR = "ERROR"


class ValidationSeverity(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ValidationRun(Base):
    __tablename__ = "validation_runs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_type: Mapped[str] = mapped_column(String(50), nullable=False)
    overall_status: Mapped[str] = mapped_column(String(30), nullable=False)
    rule_set_version: Mapped[str] = mapped_column(String(20), default="1.0.0", nullable=False)
    total_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warning_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    review_required_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rules: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    requires_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="validation_runs")
    results: Mapped[List["ValidationResult"]] = relationship(
        "ValidationResult", back_populates="run", cascade="all, delete-orphan"
    )


class ValidationResult(Base):
    __tablename__ = "validation_results"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    run_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("validation_runs.run_id", ondelete="CASCADE"), index=True, nullable=True
    )
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rule_id: Mapped[str] = mapped_column(String(100), default="RULE_GENERIC", index=True, nullable=False)
    document_type: Mapped[str] = mapped_column(String(50), default="unknown", nullable=False)
    status: Mapped[ValidationStatus] = mapped_column(
        Enum(ValidationStatus), default=ValidationStatus.REVIEW_REQUIRED, index=True, nullable=False
    )
    validation_type: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    field_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    affected_fields: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded List[str]
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="WARNING", nullable=False)
    observed_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expected_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rule_set_version: Mapped[str] = mapped_column(String(20), default="1.0.0", nullable=False)
    requires_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="validation_results")
    run: Mapped[Optional["ValidationRun"]] = relationship("ValidationRun", back_populates="results")
