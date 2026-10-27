import enum
import uuid
from datetime import datetime, timezone
from typing import List, Optional, TYPE_CHECKING
from sqlalchemy import (
    String,
    Integer,
    Float,
    Text,
    DateTime,
    Enum,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base
from app.models.ap import FindingSeverity

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.document import Document
    from app.models.workflow import APWorkflowCase


class AgentPersona(str, enum.Enum):
    CHIEF_CONTROLLER = "CHIEF_CONTROLLER"
    RECONCILIATION_SPECIALIST = "RECONCILIATION_SPECIALIST"
    PROCUREMENT_SPECIALIST = "PROCUREMENT_SPECIALIST"
    FRAUD_RISK_SPECIALIST = "FRAUD_RISK_SPECIALIST"
    FINANCE_MATCHING_AGENT = "FINANCE_MATCHING_AGENT"
    SUPPLIER_INTELLIGENCE_AGENT = "SUPPLIER_INTELLIGENCE_AGENT"
    CONTRACT_COMPLIANCE_AGENT = "CONTRACT_COMPLIANCE_AGENT"
    FRAUD_ANOMALY_AGENT = "FRAUD_ANOMALY_AGENT"
    FORECASTING_BI_AGENT = "FORECASTING_BI_AGENT"
    WORKFLOW_RESOLUTION_AGENT = "WORKFLOW_RESOLUTION_AGENT"


class MultiAgentSessionStatus(str, enum.Enum):
    INITIATED = "INITIATED"
    ANALYZING = "ANALYZING"
    SYNTHESIZING = "SYNTHESIZING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class RiskLevel(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class RecommendationType(str, enum.Enum):
    AUTO_APPROVE = "AUTO_APPROVE"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    ESCALATE_LEGAL = "ESCALATE_LEGAL"
    REJECT_FRAUD = "REJECT_FRAUD"


class DelegationMessageType(str, enum.Enum):
    DELEGATION = "DELEGATION"
    RESPONSE = "RESPONSE"
    CHALLENGE = "CHALLENGE"
    CONSENSUS = "CONSENSUS"


def generate_multi_agent_session_uuid() -> str:
    return f"mas_{uuid.uuid4().hex[:16]}"


def generate_finding_uuid() -> str:
    return f"saf_{uuid.uuid4().hex[:16]}"


def generate_delegation_uuid() -> str:
    return f"adm_{uuid.uuid4().hex[:16]}"


class MultiAgentSession(Base):
    __tablename__ = "multi_agent_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    session_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_multi_agent_session_uuid
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    case_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("ap_workflow_cases.id", ondelete="SET NULL"), index=True, nullable=True
    )
    document_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("documents.id", ondelete="SET NULL"), index=True, nullable=True
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    status: Mapped[MultiAgentSessionStatus] = mapped_column(
        Enum(MultiAgentSessionStatus), default=MultiAgentSessionStatus.INITIATED, index=True, nullable=False
    )
    composite_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    risk_level: Mapped[RiskLevel] = mapped_column(
        Enum(RiskLevel), default=RiskLevel.LOW, index=True, nullable=False
    )
    confidence_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    recommendation: Mapped[RecommendationType] = mapped_column(
        Enum(RecommendationType), default=RecommendationType.HUMAN_REVIEW, index=True, nullable=False
    )
    executive_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # 4-axis risk breakdown scores (0.0 to 100.0)
    reconciliation_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    procurement_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    fraud_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    operational_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    risk_breakdown_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    consensus_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    iterations_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Investigation & Workflow Resolution Tracking
    assigned_to_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    resolution_status: Mapped[str] = mapped_column(
        String(50), default="OPEN", index=True, nullable=False
    )
    resolution_decision: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    agent_execution_statuses_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tasks_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    audit_trail_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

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
    case: Mapped[Optional["APWorkflowCase"]] = relationship("APWorkflowCase")
    document: Mapped[Optional["Document"]] = relationship("Document")
    user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[user_id])
    assigned_to_user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_to_user_id])
    resolved_by_user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[resolved_by_user_id])
    findings: Mapped[List["SpecialistAgentFinding"]] = relationship(
        "SpecialistAgentFinding",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="SpecialistAgentFinding.created_at",
    )
    messages: Mapped[List["AgentDelegationMessage"]] = relationship(
        "AgentDelegationMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="AgentDelegationMessage.created_at",
    )


class SpecialistAgentFinding(Base):
    __tablename__ = "specialist_agent_findings"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    finding_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_finding_uuid
    )
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("multi_agent_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    persona: Mapped[AgentPersona] = mapped_column(
        Enum(AgentPersona), index=True, nullable=False
    )
    finding_type: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity), default=FindingSeverity.INFO, index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    financial_impact: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evidence_citations_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metrics_payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    session: Mapped["MultiAgentSession"] = relationship("MultiAgentSession", back_populates="findings")


class AgentDelegationMessage(Base):
    __tablename__ = "agent_delegation_messages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    message_uuid: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False, default=generate_delegation_uuid
    )
    session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("multi_agent_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        String(64), default="default_tenant", index=True, nullable=False
    )
    from_persona: Mapped[AgentPersona] = mapped_column(
        Enum(AgentPersona), index=True, nullable=False
    )
    to_persona: Mapped[AgentPersona] = mapped_column(
        Enum(AgentPersona), index=True, nullable=False
    )
    message_type: Mapped[DelegationMessageType] = mapped_column(
        Enum(DelegationMessageType), default=DelegationMessageType.DELEGATION, index=True, nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    # Relationships
    session: Mapped["MultiAgentSession"] = relationship("MultiAgentSession", back_populates="messages")
