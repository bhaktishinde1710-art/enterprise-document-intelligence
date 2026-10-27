from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    Text,
    DateTime,
    Float,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base


class RetrainingJob(Base):
    __tablename__ = "retraining_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), default="document-classifier-tfidf-lr", index=True, nullable=False)
    base_version_tag: Mapped[str] = mapped_column(String(50), nullable=False)
    candidate_version_tag: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    dataset_version: Mapped[str] = mapped_column(String(100), default="v1.0.0-synthetic-base", nullable=False)
    include_review_corrections: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    corrections_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Workflow lifecycle status: PENDING, DATA_VALIDATION, TRAINING, EVALUATING, COMPLETED, FAILED, CANCELLED
    status: Mapped[str] = mapped_column(String(50), default="PENDING", index=True, nullable=False)
    current_step: Mapped[str] = mapped_column(String(200), default="Job queued", nullable=False)

    # Serialized telemetry and evaluation comparison
    parameters: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-encoded dict
    validation_report: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON dataset validation check
    evaluation_metrics: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON candidate metrics & confusion matrix
    baseline_comparison: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON comparison with active model

    # Governance evaluation and approval gates
    # acceptance_status: PENDING, MEETS_CRITERIA, INFERIOR_CANDIDATE, FAILED
    acceptance_status: Mapped[str] = mapped_column(String(50), default="PENDING", index=True, nullable=False)
    # approval_status: PENDING_REVIEW, APPROVED, REJECTED, NOT_APPLICABLE
    approval_status: Mapped[str] = mapped_column(String(50), default="PENDING_REVIEW", index=True, nullable=False)
    approval_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Error handling & MLflow linkage
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    mlflow_run_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    triggered_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    triggered_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[triggered_by_id])
    approved_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[approved_by_id])
