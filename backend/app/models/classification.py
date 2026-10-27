from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Integer, Float, Boolean, DateTime, ForeignKey, Enum, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base
from app.models.document import DocumentType


class Classification(Base):
    __tablename__ = "classifications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    predicted_type: Mapped[DocumentType] = mapped_column(
        Enum(DocumentType), default=DocumentType.UNKNOWN, nullable=False, index=True
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), default="document-classifier-tfidf-lr", nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)
    probabilities: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON-serialized dict
    classification_status: Mapped[str] = mapped_column(String(50), default="CLASSIFIED", nullable=False)
    feature_type: Mapped[str] = mapped_column(String(50), default="TEXT_ONLY", nullable=False)
    is_overridden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    override_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    overridden_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    inference_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document", back_populates="classification")
    overridden_by: Mapped[Optional["User"]] = relationship("User")
