import enum
import uuid
from datetime import datetime, timezone
from typing import List, Optional, TYPE_CHECKING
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

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.document import Document


class CopilotMessageRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


def generate_copilot_conversation_uuid() -> str:
    return f"cconv_{uuid.uuid4().hex[:16]}"


def generate_copilot_message_uuid() -> str:
    return f"cmsg_{uuid.uuid4().hex[:16]}"


def generate_chunk_uuid() -> str:
    return f"chk_{uuid.uuid4().hex[:16]}"


class CopilotConversation(Base):
    __tablename__ = "copilot_conversations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    conversation_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_copilot_conversation_uuid
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="New Finance Chat")
    system_prompt_override: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=True,
    )

    # Relationships
    user: Mapped["User"] = relationship("User")
    messages: Mapped[List["CopilotMessage"]] = relationship(
        "CopilotMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="CopilotMessage.created_at",
    )


class CopilotMessage(Base):
    __tablename__ = "copilot_messages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    message_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_copilot_message_uuid
    )
    conversation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("copilot_conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[CopilotMessageRole] = mapped_column(
        Enum(CopilotMessageRole), default=CopilotMessageRole.USER, index=True, nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    thought_process: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    citations_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tool_calls_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tool_results_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    agent_executions_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tokens_used: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    conversation: Mapped["CopilotConversation"] = relationship("CopilotConversation", back_populates="messages")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    chunk_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_chunk_uuid
    )
    document_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    section_heading: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    document_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    source_record_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    embedding_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    document: Mapped["Document"] = relationship("Document")

    __table_args__ = (
        Index("ix_document_chunks_tenant_doc", "tenant_id", "document_id"),
        Index("ix_document_chunks_tenant_created", "tenant_id", "created_at"),
    )
