import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.ap import FindingSeverity, ReconciliationRun, Vendor
from app.models.audit import AuditLog
from app.models.invoice import InvoiceDetails
from app.models.user import User, UserRole
from app.models.workflow import (
    APApprovalPolicy,
    APWorkflowCase,
    APWorkflowEvent,
    WorkflowState,
)
from app.services.workflow.outbox import WorkflowOutboxDispatcher
from app.services.workflow.policy_engine import ApprovalPolicyEngine
from app.services.workflow.state_machine import (
    InvalidStateTransitionError,
    WorkflowStateMachine,
)

logger = logging.getLogger("enterprise_document_intelligence.workflow.service")


class ConcurrencyConflictError(HTTPException):
    """Raised when an optimistic concurrency conflict is detected upon updating a workflow case."""

    def __init__(self, message: str = "Workflow case was updated by another concurrent session. Please reload and retry."):
        super().__init__(status_code=status.HTTP_409_CONFLICT, detail=message)


class SegregationOfDutiesError(HTTPException):
    """Raised when an approval decision violates segregation-of-duties governance policies."""

    def __init__(self, message: str = "Segregation of duties violation: Cannot approve your own submission or reuse the same approver."):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=message)


class APWorkflowService:
    """
    Durable workflow and approval management service.
    Enforces state machine integrity, dynamic approval policies, optimistic concurrency,
    segregation of duties, audit logging, and transactional outbox notifications.
    """

    # ============================================================
    # Workflow Case Creation & Initialization
    # ============================================================

    @classmethod
    def create_or_initialize_case(
        cls,
        db: Session,
        invoice_id: int,
        submitter: Optional[User] = None,
        tenant_id: str = "default_tenant",
        reconciliation_run_id: Optional[int] = None,
    ) -> APWorkflowCase:
        """
        Creates or advances a workflow case for an authorized invoice entity.
        Evaluates dynamic policies to determine initial state and risk factors.
        """
        invoice = db.get(InvoiceDetails, invoice_id)
        if not invoice:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Invoice ID {invoice_id} not found.",
            )

        # Check existing case
        existing_case = db.execute(
            select(APWorkflowCase).where(APWorkflowCase.invoice_id == invoice_id)
        ).scalars().first()

        reconciliation: Optional[ReconciliationRun] = None
        if reconciliation_run_id:
            reconciliation = db.get(ReconciliationRun, reconciliation_run_id)
        elif invoice.reconciliation_runs:
            reconciliation = invoice.reconciliation_runs[-1]

        # Evaluate policy
        eval_result = ApprovalPolicyEngine.evaluate(
            db=db,
            invoice=invoice,
            reconciliation=reconciliation,
            tenant_id=tenant_id,
        )

        now = datetime.now(timezone.utc)

        if existing_case:
            # Advance or re-evaluate existing case if in an open state
            if existing_case.current_state in (
                WorkflowState.RECEIVED,
                WorkflowState.EXTRACTED,
                WorkflowState.RECONCILED,
            ):
                target = eval_result.target_state
                if target != existing_case.current_state:
                    cls.transition_state(
                        db=db,
                        case_id=existing_case.id,
                        target_state=target,
                        expected_version=existing_case.version,
                        rationale=f"Automated policy evaluation: {'; '.join(eval_result.risk_reasons) or 'All criteria passed.'}",
                        current_user=submitter,
                        actor_type="SYSTEM",
                    )
            return existing_case

        # Generate unique human-readable case number
        case_uuid = uuid.uuid4().hex[:8]
        case_number = f"WF-{now.strftime('%Y%m')}-{case_uuid.upper()}"

        new_case = APWorkflowCase(
            case_number=case_number,
            tenant_id=tenant_id,
            created_by_user_id=submitter.id if submitter else None,
            invoice_id=invoice.id,
            reconciliation_run_id=reconciliation.id if reconciliation else None,
            policy_id=eval_result.policy.id if eval_result.policy else None,
            current_state=eval_result.target_state,
            previous_state=WorkflowState.RECEIVED.value,
            severity=eval_result.severity,
            priority=eval_result.priority,
            total_amount=invoice.total_amount or 0.00,
            currency=invoice.currency or "INR",
            total_variance_amount=float(eval_result.total_variance),
            required_approvals_count=eval_result.required_approvals_count,
            approvals_received_count=0,
            required_role=eval_result.required_role.value,
            evidence_snapshot={
                "invoice_number": invoice.invoice_number,
                "vendor_name": invoice.vendor_name,
                "invoice_date": str(invoice.invoice_date) if invoice.invoice_date else None,
                "po_reference": invoice.po_reference,
                "risk_reasons": eval_result.risk_reasons,
            },
            discrepancy_refs=[
                {
                    "rule_id": f.rule_id,
                    "title": f.title,
                    "variance_amount": float(f.variance_amount or 0.0),
                    "severity": f.severity.value,
                }
                for f in (reconciliation.findings if reconciliation else [])
            ],
            version=1,
            created_at=now,
        )
        db.add(new_case)
        db.flush()

        # Log initial creation event
        event = APWorkflowEvent(
            workflow_case_id=new_case.id,
            user_id=submitter.id if submitter else None,
            actor_type="SYSTEM",
            from_state="NONE",
            to_state=new_case.current_state.value,
            action="INITIALIZE",
            rationale=f"Workflow case initialized. Policy: '{eval_result.policy.policy_name if eval_result.policy else 'Default'}'. Reasons: {'; '.join(eval_result.risk_reasons) or 'Clear'}",
            evidence_refs={"reasons": eval_result.risk_reasons},
            created_at=now,
        )
        db.add(event)

        # Enqueue transactional outbox notification
        dedup_key = f"wf_init_{new_case.id}_{new_case.current_state.value}"
        WorkflowOutboxDispatcher.enqueue(
            db=db,
            case_id=new_case.id,
            tenant_id=tenant_id,
            event_type=f"WORKFLOW_{new_case.current_state.value}",
            deduplication_key=dedup_key,
            payload={
                "case_number": new_case.case_number,
                "invoice_id": invoice.id,
                "amount": float(new_case.total_amount),
                "currency": new_case.currency,
                "state": new_case.current_state.value,
                "message": f"Workflow case {new_case.case_number} created with status {new_case.current_state.value}.",
            },
            recipient_role=new_case.required_role,
        )

        db.commit()
        db.refresh(new_case)
        return new_case

    # ============================================================
    # State Transition with Optimistic Concurrency
    # ============================================================

    @classmethod
    def transition_state(
        cls,
        db: Session,
        case_id: int,
        target_state: WorkflowState,
        expected_version: int,
        rationale: str,
        current_user: Optional[User] = None,
        actor_type: str = "USER",
        evidence_refs: Optional[Dict[str, Any]] = None,
    ) -> APWorkflowCase:
        """
        Executes a validated workflow state transition using optimistic concurrency.
        Prevents race conditions and arbitrary state bypasses.
        """
        case = db.get(APWorkflowCase, case_id)
        if not case:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Workflow case ID {case_id} not found.",
            )

        # 1. State machine validation
        WorkflowStateMachine.validate_transition(case.current_state, target_state)

        # 2. Optimistic Concurrency Lock
        old_state_val = case.current_state.value
        now = datetime.now(timezone.utc)

        update_values: Dict[str, Any] = {
            "current_state": target_state,
            "previous_state": old_state_val,
            "version": APWorkflowCase.version + 1,
            "updated_at": now,
        }

        if target_state in (WorkflowState.APPROVED, WorkflowState.REJECTED, WorkflowState.CLOSED, WorkflowState.CANCELLED):
            update_values["resolved_at"] = now

        stmt = (
            update(APWorkflowCase)
            .where(
                APWorkflowCase.id == case_id,
                APWorkflowCase.version == expected_version,
            )
            .values(**update_values)
        )
        result = db.execute(stmt)

        if result.rowcount == 0:
            raise ConcurrencyConflictError(
                f"Conflict: Workflow case {case.case_number} was modified concurrently "
                f"(expected version {expected_version}, current version is {case.version})."
            )

        # 3. Record Audit Event
        event = APWorkflowEvent(
            workflow_case_id=case.id,
            user_id=current_user.id if current_user else None,
            actor_type=actor_type,
            from_state=old_state_val,
            to_state=target_state.value,
            action="TRANSITION",
            rationale=rationale,
            evidence_refs=evidence_refs,
            created_at=now,
        )
        db.add(event)

        # 4. Enqueue Transactional Outbox Notification
        dedup_key = f"wf_trans_{case.id}_{target_state.value}_{expected_version + 1}"
        WorkflowOutboxDispatcher.enqueue(
            db=db,
            case_id=case.id,
            tenant_id=case.tenant_id,
            event_type=f"WORKFLOW_{target_state.value}",
            deduplication_key=dedup_key,
            payload={
                "case_number": case.case_number,
                "from_state": old_state_val,
                "to_state": target_state.value,
                "rationale": rationale,
                "actor_id": current_user.id if current_user else None,
            },
            recipient_role=case.required_role,
        )

        db.commit()
        db.refresh(case)
        return case

    # ============================================================
    # Human Decisions & Segregation of Duties
    # ============================================================

    @classmethod
    def record_human_decision(
        cls,
        db: Session,
        case_id: int,
        action: str,
        comment: str,
        expected_version: int,
        current_user: User,
        evidence_refs: Optional[Dict[str, Any]] = None,
    ) -> APWorkflowCase:
        """
        Executes an authoritative human review sign-off.
        Strictly enforces segregation of duties:
        - Prevents submitters from approving their own invoices.
        - Requires distinct approvers when multi-approval policy is active.
        - Verifies the user possesses the required role.
        """
        case = db.get(APWorkflowCase, case_id)
        if not case:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Workflow case ID {case_id} not found.",
            )

        action_upper = action.strip().upper()
        now = datetime.now(timezone.utc)

        # 1. Role Authorization Verification
        if action_upper in ("APPROVE", "REJECT"):
            if current_user.role not in (UserRole.REVIEWER, UserRole.ADMIN):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Insufficient privileges: Role '{current_user.role.value}' is not authorized to execute AP approvals.",
                )

        # 2. Segregation of Duties: Prevent Self-Approval
        policy = case.policy
        prevent_self = policy.prevent_self_approval if policy else True

        if action_upper == "APPROVE" and prevent_self:
            if case.created_by_user_id and case.created_by_user_id == current_user.id:
                raise SegregationOfDutiesError(
                    "Segregation of duties violation: The submitter of this invoice "
                    "is prohibited from approving their own submission."
                )

        # 3. Determine Target State and Multi-Approval Logic
        target_state = case.current_state
        new_approvals_count = case.approvals_received_count

        if action_upper == "APPROVE":
            # Multi-approval check
            if case.required_approvals_count > 1:
                # Check if current_user already approved in previous events
                prior_approvals = [
                    ev for ev in case.events
                    if ev.action in ("APPROVE", "PARTIAL_APPROVE") and ev.user_id == current_user.id
                ]
                if prior_approvals:
                    raise SegregationOfDutiesError(
                        "Segregation of duties violation: You have already provided an approval for this case. "
                        "A distinct second approver is required."
                    )

                new_approvals_count += 1
                if new_approvals_count >= case.required_approvals_count:
                    target_state = WorkflowState.APPROVED
                else:
                    target_state = WorkflowState.READY_FOR_APPROVAL
                    action_upper = "PARTIAL_APPROVE"
            else:
                new_approvals_count = 1
                target_state = WorkflowState.APPROVED

        elif action_upper == "REJECT":
            target_state = WorkflowState.REJECTED

        elif action_upper == "REQUEST_INFO":
            target_state = WorkflowState.MISSING_INFO

        elif action_upper == "ESCALATE":
            target_state = WorkflowState.REVIEW_REQUIRED
            case.priority = "CRITICAL"
            case.escalated_at = now

        # Validate transition
        if target_state != case.current_state:
            WorkflowStateMachine.validate_transition(case.current_state, target_state)

        # 4. Optimistic Concurrency Update
        update_values: Dict[str, Any] = {
            "current_state": target_state,
            "previous_state": case.current_state.value,
            "approvals_received_count": new_approvals_count,
            "version": APWorkflowCase.version + 1,
            "updated_at": now,
        }
        if target_state in (WorkflowState.APPROVED, WorkflowState.REJECTED):
            update_values["resolved_at"] = now

        stmt = (
            update(APWorkflowCase)
            .where(
                APWorkflowCase.id == case_id,
                APWorkflowCase.version == expected_version,
            )
            .values(**update_values)
        )
        result = db.execute(stmt)

        if result.rowcount == 0:
            raise ConcurrencyConflictError(
                f"Conflict: Workflow case {case.case_number} was modified by another reviewer. "
                "Please reload the case before submitting your decision."
            )

        # 5. Record Event
        event = APWorkflowEvent(
            workflow_case_id=case.id,
            user_id=current_user.id,
            actor_type="USER",
            from_state=case.current_state.value,
            to_state=target_state.value,
            action=action_upper,
            rationale=comment,
            evidence_refs=evidence_refs,
            created_at=now,
        )
        db.add(event)

        # 6. Compliance Audit Log
        audit = AuditLog(
            user_id=current_user.id,
            action=f"AP_WORKFLOW_{action_upper}",
            resource_type="ap_workflow_case",
            resource_id=str(case.id),
            details=json.dumps({
                "case_number": case.case_number,
                "from_state": case.current_state.value,
                "to_state": target_state.value,
                "comment": comment,
                "approvals_received": new_approvals_count,
                "required_approvals": case.required_approvals_count,
            }),
        )
        db.add(audit)

        # 7. Outbox Notification
        dedup_key = f"wf_dec_{case.id}_{action_upper}_{expected_version + 1}"
        WorkflowOutboxDispatcher.enqueue(
            db=db,
            case_id=case.id,
            tenant_id=case.tenant_id,
            event_type=f"WORKFLOW_DECISION_{action_upper}",
            deduplication_key=dedup_key,
            payload={
                "case_number": case.case_number,
                "action": action_upper,
                "decided_by": current_user.email,
                "comment": comment,
                "new_state": target_state.value,
            },
        )

        db.commit()
        db.refresh(case)
        return case

    # ============================================================
    # Case Assignment & Query Operations
    # ============================================================

    @classmethod
    def assign_case(
        cls,
        db: Session,
        case_id: int,
        assignee_id: int,
        expected_version: int,
        current_user: User,
    ) -> APWorkflowCase:
        """Assigns a workflow case to an authorized user."""
        case = db.get(APWorkflowCase, case_id)
        if not case:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case ID {case_id} not found.")

        assignee = db.get(User, assignee_id)
        if not assignee or not assignee.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Assignee user is invalid or inactive.")

        now = datetime.now(timezone.utc)
        stmt = (
            update(APWorkflowCase)
            .where(APWorkflowCase.id == case_id, APWorkflowCase.version == expected_version)
            .values(
                assigned_to_user_id=assignee.id,
                version=APWorkflowCase.version + 1,
                updated_at=now,
            )
        )
        result = db.execute(stmt)
        if result.rowcount == 0:
            raise ConcurrencyConflictError()

        event = APWorkflowEvent(
            workflow_case_id=case.id,
            user_id=current_user.id,
            actor_type="USER",
            from_state=case.current_state.value,
            to_state=case.current_state.value,
            action="ASSIGN",
            rationale=f"Case assigned to {assignee.full_name or assignee.username} ({assignee.email}).",
            created_at=now,
        )
        db.add(event)
        db.commit()
        db.refresh(case)
        return case

    @classmethod
    def get_case(cls, db: Session, case_id: int) -> Optional[APWorkflowCase]:
        return db.execute(
            select(APWorkflowCase)
            .options(
                joinedload(APWorkflowCase.events),
                joinedload(APWorkflowCase.policy),
                joinedload(APWorkflowCase.invoice),
                joinedload(APWorkflowCase.assigned_to),
            )
            .where(APWorkflowCase.id == case_id)
        ).unique().scalars().first()

    @classmethod
    def list_cases(
        cls,
        db: Session,
        skip: int = 0,
        limit: int = 50,
        state: Optional[WorkflowState] = None,
        tenant_id: Optional[str] = None,
    ) -> Tuple[List[APWorkflowCase], int]:
        query = select(APWorkflowCase).options(
            joinedload(APWorkflowCase.events),
            joinedload(APWorkflowCase.policy),
        )
        if state:
            query = query.where(APWorkflowCase.current_state == state)
        if tenant_id:
            query = query.where(APWorkflowCase.tenant_id == tenant_id)

        total = db.scalar(select(func.count()).select_from(APWorkflowCase)) or 0
        items = db.execute(
            query.order_by(desc(APWorkflowCase.created_at)).offset(skip).limit(limit)
        ).unique().scalars().all()
        return list(items), total

    # ============================================================
    # Policy Management
    # ============================================================

    @classmethod
    def list_policies(cls, db: Session, tenant_id: str = "default_tenant") -> List[APApprovalPolicy]:
        return list(
            db.execute(
                select(APApprovalPolicy)
                .where(APApprovalPolicy.tenant_id == tenant_id)
                .order_by(APApprovalPolicy.min_amount.asc())
            ).scalars().all()
        )

    @classmethod
    def create_policy(cls, db: Session, policy_data: Dict[str, Any]) -> APApprovalPolicy:
        policy = APApprovalPolicy(**policy_data)
        db.add(policy)
        db.commit()
        db.refresh(policy)
        return policy

    # ============================================================
    # Controlled Agent Action Handlers
    # ============================================================

    @classmethod
    def agent_prepare_case(
        cls,
        db: Session,
        invoice_id: int,
        agent_user: User,
        rationale: str,
    ) -> Dict[str, Any]:
        """
        Controlled Agent Action: Agent initiates or evaluates a workflow case.
        Agent cannot execute financial approval or bypass review gates.
        """
        case = cls.create_or_initialize_case(
            db=db,
            invoice_id=invoice_id,
            submitter=agent_user,
        )
        event = APWorkflowEvent(
            workflow_case_id=case.id,
            user_id=agent_user.id,
            actor_type="AGENT",
            from_state=case.previous_state or "NONE",
            to_state=case.current_state.value,
            action="AGENT_PREPARE",
            rationale=f"Agent Prepared: {rationale}",
            created_at=datetime.now(timezone.utc),
        )
        db.add(event)
        db.commit()
        db.refresh(case)
        return {
            "success": True,
            "case_id": case.id,
            "case_number": case.case_number,
            "current_state": case.current_state.value,
            "required_role": case.required_role,
            "required_approvals": case.required_approvals_count,
        }

    @classmethod
    def agent_recommend_decision(
        cls,
        db: Session,
        case_id: int,
        recommendation: str,
        justification: str,
        confidence: float,
        agent_user: User,
    ) -> Dict[str, Any]:
        """
        Controlled Agent Action: Logs an agent recommendation for human review.
        STRICT SECURITY INVARIANT: The agent CANNOT approve or reject the case.
        """
        case = db.get(APWorkflowCase, case_id)
        if not case:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Case ID {case_id} not found.")

        now = datetime.now(timezone.utc)
        rec_upper = recommendation.strip().upper()

        event = APWorkflowEvent(
            workflow_case_id=case.id,
            user_id=agent_user.id,
            actor_type="AGENT",
            from_state=case.current_state.value,
            to_state=case.current_state.value,
            action="AGENT_RECOMMENDATION",
            rationale=f"Agent Recommended [{rec_upper}] (Confidence: {confidence:.1%}): {justification}",
            evidence_refs={"recommendation": rec_upper, "confidence": confidence},
            created_at=now,
        )
        db.add(event)
        db.commit()

        return {
            "success": True,
            "case_id": case.id,
            "case_number": case.case_number,
            "current_state": case.current_state.value,
            "recorded_recommendation": rec_upper,
            "message": "Recommendation recorded for human manager sign-off. Agent cannot independently execute decisions.",
        }
