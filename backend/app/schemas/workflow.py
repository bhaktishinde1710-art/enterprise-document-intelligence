from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.models.ap import FindingSeverity
from app.models.user import UserRole
from app.models.workflow import OutboxStatus, WorkflowState


class WorkflowEventResponse(BaseModel):
    id: int
    workflow_case_id: int
    user_id: Optional[int] = None
    actor_type: str
    from_state: str
    to_state: str
    action: str
    rationale: str
    evidence_refs: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ApprovalPolicyResponse(BaseModel):
    id: int
    policy_name: str
    description: Optional[str] = None
    tenant_id: str
    is_active: bool
    min_amount: Decimal
    max_amount: Optional[Decimal] = None
    max_price_variance_percentage: Decimal
    max_quantity_variance_percentage: Decimal
    allow_non_po: bool
    require_grn_for_goods: bool
    require_vendor_verification: bool
    required_approver_role: UserRole
    required_approvals_count: int
    prevent_self_approval: bool
    escalation_timeout_hours: int
    auto_escalate_role: Optional[UserRole] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ApprovalPolicyCreate(BaseModel):
    policy_name: str = Field(..., min_length=3, max_length=100)
    description: Optional[str] = None
    tenant_id: str = "default_tenant"
    is_active: bool = True
    min_amount: Decimal = Decimal("0.00")
    max_amount: Optional[Decimal] = None
    max_price_variance_percentage: Decimal = Decimal("0.00")
    max_quantity_variance_percentage: Decimal = Decimal("0.00")
    allow_non_po: bool = False
    require_grn_for_goods: bool = True
    require_vendor_verification: bool = True
    required_approver_role: UserRole = UserRole.REVIEWER
    required_approvals_count: int = Field(default=1, ge=1, le=5)
    prevent_self_approval: bool = True
    escalation_timeout_hours: int = 48
    auto_escalate_role: Optional[UserRole] = UserRole.ADMIN


class WorkflowCaseResponse(BaseModel):
    id: int
    case_number: str
    tenant_id: str
    created_by_user_id: Optional[int] = None
    invoice_id: int
    reconciliation_run_id: Optional[int] = None
    policy_id: Optional[int] = None
    current_state: WorkflowState
    previous_state: Optional[str] = None
    assigned_to_user_id: Optional[int] = None
    severity: FindingSeverity
    priority: str
    total_amount: Decimal
    currency: str
    total_variance_amount: Decimal
    required_approvals_count: int
    approvals_received_count: int
    required_role: str
    evidence_snapshot: Optional[Dict[str, Any]] = None
    discrepancy_refs: Optional[List[Dict[str, Any]]] = None
    version: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    escalated_at: Optional[datetime] = None
    events: List[WorkflowEventResponse] = []

    class Config:
        from_attributes = True


class WorkflowCaseListResponse(BaseModel):
    items: List[WorkflowCaseResponse]
    total: int
    page: int
    page_size: int


class WorkflowTransitionRequest(BaseModel):
    target_state: WorkflowState
    expected_version: int = Field(..., ge=1, description="Optimistic locking version token")
    rationale: str = Field(..., min_length=3, description="Operational justification for state change")
    evidence_refs: Optional[Dict[str, Any]] = None


class WorkflowDecisionRequest(BaseModel):
    action: str = Field(..., description="Decision action: APPROVE, REJECT, REQUEST_INFO, ESCALATE")
    comment: str = Field(..., min_length=3, description="Managerial rationale and audit commentary")
    expected_version: int = Field(..., ge=1, description="Optimistic locking version token")
    evidence_refs: Optional[Dict[str, Any]] = None


class WorkflowAssignRequest(BaseModel):
    assigned_to_user_id: int
    expected_version: int = Field(..., ge=1, description="Optimistic locking version token")


class OutboxDispatchResponse(BaseModel):
    sent: int
    retried: int
    dead_letter: int
    total: int
