import enum
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    String,
    Integer,
    Numeric,
    Boolean,
    Text,
    DateTime,
    Enum,
    ForeignKey,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base_class import Base
from app.models.user import User, UserRole
from app.models.ap import FindingSeverity


class WorkflowState(str, enum.Enum):
    RECEIVED = "RECEIVED"
    EXTRACTED = "EXTRACTED"
    RECONCILED = "RECONCILED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    READY_FOR_APPROVAL = "READY_FOR_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MISSING_INFO = "MISSING_INFO"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    DUPLICATE_SUSPECTED = "DUPLICATE_SUSPECTED"
    SYNC_PENDING = "SYNC_PENDING"
    SYNC_FAILED = "SYNC_FAILED"
    CLOSED = "CLOSED"


class OutboxStatus(str, enum.Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    DEAD_LETTER = "DEAD_LETTER"


class APApprovalPolicy(Base):
    """
    Configurable AP Approval Policy storing multi-tiered financial approval limits,
    discrepancy variance thresholds, required roles, and segregation of duties rules.
    """
    __tablename__ = "ap_approval_policies"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    policy_name: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tenant_id: Mapped[str] = mapped_column(String(64), default="default_tenant", index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)

    # Financial thresholds
    min_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)
    max_amount: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)

    # Discrepancy tolerances (percentages)
    max_price_variance_percentage: Mapped[float] = mapped_column(Numeric(7, 4), default=0.00, nullable=False)
    max_quantity_variance_percentage: Mapped[float] = mapped_column(Numeric(7, 4), default=0.00, nullable=False)

    # Matching prerequisites
    allow_non_po: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    require_grn_for_goods: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_vendor_verification: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Governance & Approval controls
    required_approver_role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.REVIEWER, nullable=False)
    required_approvals_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    prevent_self_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Escalation & Deadlines
    escalation_timeout_hours: Mapped[int] = mapped_column(Integer, default=48, nullable=False)
    auto_escalate_role: Mapped[Optional[UserRole]] = mapped_column(Enum(UserRole), default=UserRole.ADMIN, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )

    # Relationships
    workflow_cases: Mapped[List["APWorkflowCase"]] = relationship("APWorkflowCase", back_populates="policy")


class APWorkflowCase(Base):
    """
    Durable workflow case entity managing state progression, optimistic concurrency,
    review assignments, and multi-step human sign-off for accounts payable.
    """
    __tablename__ = "ap_workflow_cases"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    case_number: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(64), default="default_tenant", index=True, nullable=False)

    # Submitter / Owner for Segregation of Duties
    created_by_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )

    # Domain entity linkages
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("invoice_details.id", ondelete="CASCADE"), index=True, nullable=False
    )
    reconciliation_run_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("reconciliation_runs.id", ondelete="SET NULL"), index=True, nullable=True
    )
    policy_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("ap_approval_policies.id", ondelete="SET NULL"), index=True, nullable=True
    )

    # Validated state machine state
    current_state: Mapped[WorkflowState] = mapped_column(
        Enum(WorkflowState), default=WorkflowState.RECEIVED, index=True, nullable=False
    )
    previous_state: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Reviewer / Approver Assignee
    assigned_to_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )

    # Risk and priority
    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity), default=FindingSeverity.INFO, nullable=False
    )
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM", nullable=False)

    # Financial details snapshot
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    total_variance_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)

    # Multi-approval tracking
    required_approvals_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    approvals_received_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    required_role: Mapped[str] = mapped_column(String(50), default="REVIEWER", nullable=False)

    # Evidence and discrepancy references
    evidence_snapshot: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    discrepancy_refs: Mapped[Optional[List[Dict[str, Any]]]] = mapped_column(JSON, nullable=True)

    # Optimistic Concurrency Control Token
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Lifecycle Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), onupdate=lambda: datetime.now(timezone.utc), nullable=True
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    escalated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    created_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by_user_id])
    assigned_to: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_to_user_id])
    invoice: Mapped["InvoiceDetails"] = relationship("InvoiceDetails")
    reconciliation_run: Mapped[Optional["ReconciliationRun"]] = relationship("ReconciliationRun")
    policy: Mapped[Optional["APApprovalPolicy"]] = relationship("APApprovalPolicy", back_populates="workflow_cases")
    events: Mapped[List["APWorkflowEvent"]] = relationship(
        "APWorkflowEvent", back_populates="workflow_case", cascade="all, delete-orphan", order_by="APWorkflowEvent.created_at"
    )
    outbox_items: Mapped[List["WorkflowOutboxItem"]] = relationship(
        "WorkflowOutboxItem", back_populates="workflow_case", cascade="all, delete-orphan"
    )


class APWorkflowEvent(Base):
    """
    Immutable audit trail event recording state transitions, human decisions,
    rationales, and actor attribution.
    """
    __tablename__ = "ap_workflow_events"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    workflow_case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ap_workflow_cases.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    actor_type: Mapped[str] = mapped_column(String(50), default="USER", nullable=False)  # USER, AGENT, SYSTEM, INTEGRATION
    from_state: Mapped[str] = mapped_column(String(50), nullable=False)
    to_state: Mapped[str] = mapped_column(String(50), nullable=False)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    workflow_case: Mapped["APWorkflowCase"] = relationship("APWorkflowCase", back_populates="events")
    user: Mapped[Optional["User"]] = relationship("User", foreign_keys=[user_id])


class WorkflowOutboxItem(Base):
    """
    Durable transactional outbox item for reliable notifications with retry backoff,
    deduplication keys, and dead-letter queue handling.
    """
    __tablename__ = "workflow_outbox"

    id: Mapped[int] = mapped_column(primary_key=True, index=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("ap_workflow_cases.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(String(64), default="default_tenant", index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    recipient_role: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    recipient_user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Unique deduplication key prevents duplicate notifications upon worker retries
    deduplication_key: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)

    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[OutboxStatus] = mapped_column(
        Enum(OutboxStatus), default=OutboxStatus.PENDING, index=True, nullable=False
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    workflow_case: Mapped["APWorkflowCase"] = relationship("APWorkflowCase", back_populates="outbox_items")
