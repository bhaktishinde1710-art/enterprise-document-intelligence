import enum
from datetime import datetime, timezone
from typing import Optional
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


class NotificationType(str, enum.Enum):
    INVOICE_OVERDUE = "INVOICE_OVERDUE"
    INVOICE_DUE_REMINDER = "INVOICE_DUE_REMINDER"
    CONTRACT_EXPIRATION = "CONTRACT_EXPIRATION"
    CONTRACT_EXPIRATION_REMINDER = "CONTRACT_EXPIRATION_REMINDER"
    CONTRACT_RENEWAL = "CONTRACT_RENEWAL"
    CONTRACT_NOTICE_PERIOD = "CONTRACT_NOTICE_PERIOD"
    FORM_DEADLINE = "FORM_DEADLINE"
    FORM_DEADLINE_REMINDER = "FORM_DEADLINE_REMINDER"
    DEADLINE_OVERDUE = "DEADLINE_OVERDUE"
    DEADLINE_REMINDER = "DEADLINE_REMINDER"
    DEADLINE_COMPLETED = "DEADLINE_COMPLETED"
    REVIEW_ASSIGNED = "REVIEW_ASSIGNED"
    MODEL_DRIFT = "MODEL_DRIFT"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    SYSTEM = "SYSTEM"


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    notification_type: Mapped[NotificationType] = mapped_column(
        Enum(NotificationType), default=NotificationType.SYSTEM, index=True, nullable=False
    )
    reference_document_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    trigger_days_remaining: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    channel: Mapped[str] = mapped_column(String(50), default="IN_APP", nullable=False)
    link_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User", back_populates="notifications")
    document: Mapped[Optional["Document"]] = relationship("Document", back_populates="notifications")
