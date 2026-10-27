import enum
from datetime import datetime, timezone
from typing import List, Optional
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


class ReviewStatus(str, enum.Enum):
    PENDING = "PENDING"
    IN_REVIEW = "IN_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ReviewPriority(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ReviewActionType(str, enum.Enum):
    QUEUED = "QUEUED"
    ASSIGNED = "ASSIGNED"
    UNASSIGNED = "UNASSIGNED"
    STATUS_CHANGED = "STATUS_CHANGED"
    CORRECTION_SUBMITTED = "CORRECTION_SUBMITTED"
    COMMENT_ADDED = "COMMENT_ADDED"
    APPROVED = "APPROVED"
    APPROVED_WITH_OVERRIDE = "APPROVED_WITH_OVERRIDE"
    REJECTED = "REJECTED"


class ReviewQueue(Base):
    __tablename__ = "review_queue"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    priority: Mapped[ReviewPriority] = mapped_column(
        Enum(ReviewPriority), default=ReviewPriority.MEDIUM, index=True, nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus), default=ReviewStatus.PENDING, index=True, nullable=False
    )
    trigger_type: Mapped[str] = mapped_column(
        String(50), default="CONFIDENCE_OR_VALIDATION", nullable=False
    )
    document_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    assigned_to_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reviewed_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reviewer_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="review_item")
    assigned_to: Mapped[Optional["User"]] = relationship(
        "User", back_populates="assigned_reviews", foreign_keys=[assigned_to_id]
    )
    reviewed_by: Mapped[Optional["User"]] = relationship(
        "User", back_populates="completed_reviews", foreign_keys=[reviewed_by_id]
    )
    corrections: Mapped[List["ReviewCorrection"]] = relationship(
        "ReviewCorrection", back_populates="review", cascade="all, delete-orphan", order_by="ReviewCorrection.created_at.desc()"
    )
    history: Mapped[List["ReviewHistory"]] = relationship(
        "ReviewHistory", back_populates="review", cascade="all, delete-orphan", order_by="ReviewHistory.created_at.desc()"
    )


class ReviewCorrection(Base):
    __tablename__ = "review_corrections"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    review_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("review_queue.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    field_name: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    original_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    corrected_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    is_training_candidate: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    exported_to_dataset: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    review: Mapped["ReviewQueue"] = relationship("ReviewQueue", back_populates="corrections")
    document: Mapped["Document"] = relationship("Document", back_populates="review_corrections")
    reviewer: Mapped["User"] = relationship("User")


class ReviewHistory(Base):
    __tablename__ = "review_history"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    review_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("review_queue.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    action: Mapped[ReviewActionType] = mapped_column(
        Enum(ReviewActionType), index=True, nullable=False
    )
    actor_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    previous_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    new_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    review: Mapped["ReviewQueue"] = relationship("ReviewQueue", back_populates="history")
    actor: Mapped[Optional["User"]] = relationship("User")
