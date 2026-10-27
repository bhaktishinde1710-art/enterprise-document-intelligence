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


class AgentMessageRole(str, enum.Enum):
    USER = "USER"
    ASSISTANT = "ASSISTANT"
    SYSTEM = "SYSTEM"
    TOOL = "TOOL"


class AgentTaskStatus(str, enum.Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


def generate_conversation_uuid() -> str:
    return f"conv_{uuid.uuid4().hex[:16]}"


def generate_message_uuid() -> str:
    return f"msg_{uuid.uuid4().hex[:16]}"


def generate_task_uuid() -> str:
    return f"task_{uuid.uuid4().hex[:16]}"


class AgentConversation(Base):
    __tablename__ = "agent_conversations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    conversation_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_conversation_uuid
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="New Conversation")
    system_prompt_override: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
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
    messages: Mapped[List["AgentMessage"]] = relationship(
        "AgentMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="AgentMessage.created_at",
    )
    tasks: Mapped[List["AgentTask"]] = relationship(
        "AgentTask",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )


class AgentMessage(Base):
    __tablename__ = "agent_messages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    message_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_message_uuid
    )
    conversation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("agent_conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[AgentMessageRole] = mapped_column(
        Enum(AgentMessageRole), default=AgentMessageRole.USER, index=True, nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    thought_process: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    citations_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tool_calls_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tool_results_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tokens_used: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    conversation: Mapped["AgentConversation"] = relationship("AgentConversation", back_populates="messages")


class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    task_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_task_uuid
    )
    conversation_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("agent_conversations.id", ondelete="SET NULL"), index=True, nullable=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    task_type: Mapped[str] = mapped_column(
        String(100), default="OPERATIONAL_INVESTIGATION", index=True, nullable=False
    )
    status: Mapped[AgentTaskStatus] = mapped_column(
        Enum(AgentTaskStatus), default=AgentTaskStatus.PENDING, index=True, nullable=False
    )
    input_payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    iterations_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    conversation: Mapped[Optional["AgentConversation"]] = relationship("AgentConversation", back_populates="tasks")
    user: Mapped["User"] = relationship("User")
