import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_active_user, get_db, require_roles
from app.models.user import User, UserRole
from app.models.workflow import WorkflowState
from app.schemas.workflow import (
    ApprovalPolicyCreate,
    ApprovalPolicyResponse,
    OutboxDispatchResponse,
    WorkflowAssignRequest,
    WorkflowCaseListResponse,
    WorkflowCaseResponse,
    WorkflowDecisionRequest,
    WorkflowTransitionRequest,
)
from app.services.workflow.outbox import WorkflowOutboxDispatcher
from app.services.workflow.service import APWorkflowService

logger = logging.getLogger("enterprise_document_intelligence.workflow_api")
router = APIRouter()


@router.post(
    "/cases",
    response_model=WorkflowCaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Initialize or Advance AP Workflow Case for an Invoice",
)
def initialize_workflow_case(
    invoice_id: int = Query(..., description="Target InvoiceDetails ID"),
    reconciliation_run_id: Optional[int] = Query(None, description="Optional ReconciliationRun ID"),
    tenant_id: str = Query("default_tenant"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> WorkflowCaseResponse:
    case = APWorkflowService.create_or_initialize_case(
        db=db,
        invoice_id=invoice_id,
        submitter=current_user,
        tenant_id=tenant_id,
        reconciliation_run_id=reconciliation_run_id,
    )
    return WorkflowCaseResponse.model_validate(case)


@router.get(
    "/cases",
    response_model=WorkflowCaseListResponse,
    summary="List Workflow Cases with Filters & Pagination",
)
def list_workflow_cases(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    state: Optional[WorkflowState] = Query(None, description="Filter by WorkflowState"),
    tenant_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> WorkflowCaseListResponse:
    items, total = APWorkflowService.list_cases(
        db=db,
        skip=skip,
        limit=limit,
        state=state,
        tenant_id=tenant_id,
    )
    return WorkflowCaseListResponse(
        items=[WorkflowCaseResponse.model_validate(c) for c in items],
        total=total,
        page=(skip // limit) + 1,
        page_size=limit,
    )


@router.get(
    "/cases/{id}",
    response_model=WorkflowCaseResponse,
    summary="Get Detailed Workflow Case with Events & Audit Trail",
)
def get_workflow_case(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> WorkflowCaseResponse:
    case = APWorkflowService.get_case(db=db, case_id=id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Workflow case ID {id} not found.")
    return WorkflowCaseResponse.model_validate(case)


@router.post(
    "/cases/{id}/transition",
    response_model=WorkflowCaseResponse,
    summary="Advance Workflow Case State with Optimistic Concurrency",
)
def transition_workflow_case(
    id: int,
    transition_in: WorkflowTransitionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> WorkflowCaseResponse:
    case = APWorkflowService.transition_state(
        db=db,
        case_id=id,
        target_state=transition_in.target_state,
        expected_version=transition_in.expected_version,
        rationale=transition_in.rationale,
        current_user=current_user,
        evidence_refs=transition_in.evidence_refs,
    )
    return WorkflowCaseResponse.model_validate(case)


@router.post(
    "/cases/{id}/decision",
    response_model=WorkflowCaseResponse,
    summary="Execute Human Sign-Off with Segregation-of-Duties Enforcement",
)
def record_workflow_decision(
    id: int,
    decision_in: WorkflowDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> WorkflowCaseResponse:
    case = APWorkflowService.record_human_decision(
        db=db,
        case_id=id,
        action=decision_in.action,
        comment=decision_in.comment,
        expected_version=decision_in.expected_version,
        current_user=current_user,
        evidence_refs=decision_in.evidence_refs,
    )
    return WorkflowCaseResponse.model_validate(case)


@router.post(
    "/cases/{id}/assign",
    response_model=WorkflowCaseResponse,
    summary="Assign Workflow Case to Authorized Reviewer",
)
def assign_workflow_case(
    id: int,
    assign_in: WorkflowAssignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
) -> WorkflowCaseResponse:
    case = APWorkflowService.assign_case(
        db=db,
        case_id=id,
        assignee_id=assign_in.assigned_to_user_id,
        expected_version=assign_in.expected_version,
        current_user=current_user,
    )
    return WorkflowCaseResponse.model_validate(case)


# ============================================================
# Approval Policies Endpoints
# ============================================================

@router.get(
    "/policies",
    response_model=List[ApprovalPolicyResponse],
    summary="List Active Approval Policies",
)
def list_approval_policies(
    tenant_id: str = Query("default_tenant"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> List[ApprovalPolicyResponse]:
    policies = APWorkflowService.list_policies(db=db, tenant_id=tenant_id)
    return [ApprovalPolicyResponse.model_validate(p) for p in policies]


@router.post(
    "/policies",
    response_model=ApprovalPolicyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or Configure an Approval Policy (Admin Only)",
)
def create_approval_policy(
    policy_in: ApprovalPolicyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> ApprovalPolicyResponse:
    policy = APWorkflowService.create_policy(db=db, policy_data=policy_in.model_dump())
    return ApprovalPolicyResponse.model_validate(policy)


# ============================================================
# Outbox Dispatch Endpoint
# ============================================================

@router.post(
    "/outbox/dispatch",
    response_model=OutboxDispatchResponse,
    summary="Trigger Outbox Notification Worker Dispatch",
)
def trigger_outbox_dispatch(
    batch_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> OutboxDispatchResponse:
    results = WorkflowOutboxDispatcher.dispatch_pending(db=db, batch_size=batch_size)
    return OutboxDispatchResponse(**results)
