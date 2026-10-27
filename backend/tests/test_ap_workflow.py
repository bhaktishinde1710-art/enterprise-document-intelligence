import pytest
from datetime import date, datetime, timezone
from decimal import Decimal
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, get_password_hash
from app.models.ap import (
    FindingSeverity,
    MatchMode,
    PurchaseOrder,
    ReconciliationFinding,
    ReconciliationRun,
    ReconciliationStatus,
    Vendor,
)
from app.models.document import Document, DocumentStatus
from app.models.invoice import InvoiceDetails
from app.models.user import User, UserRole
from app.models.workflow import (
    APApprovalPolicy,
    APWorkflowCase,
    APWorkflowEvent,
    OutboxStatus,
    WorkflowOutboxItem,
    WorkflowState,
)
from app.services.workflow.outbox import WorkflowOutboxDispatcher
from app.services.workflow.policy_engine import ApprovalPolicyEngine
from app.services.workflow.service import (
    APWorkflowService,
    ConcurrencyConflictError,
    SegregationOfDutiesError,
)
from app.services.workflow.state_machine import (
    InvalidStateTransitionError,
    WorkflowStateMachine,
)
from app.services.agent.tools import tool_registry


@pytest.fixture
def workflow_users(db_session: Session):
    """Creates submitter, reviewer 1, reviewer 2, admin, and an employee."""
    submitter = User(
        email="submitter_wf@enterprise.io",
        username="submitter_wf",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.REVIEWER,
        is_active=True,
    )
    approver1 = User(
        email="approver1_wf@enterprise.io",
        username="approver1_wf",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.REVIEWER,
        is_active=True,
    )
    approver2 = User(
        email="approver2_wf@enterprise.io",
        username="approver2_wf",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.ADMIN,
        is_active=True,
        is_superuser=True,
    )
    employee = User(
        email="employee_wf@enterprise.io",
        username="employee_wf",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    db_session.add_all([submitter, approver1, approver2, employee])
    db_session.commit()
    db_session.refresh(submitter)
    db_session.refresh(approver1)
    db_session.refresh(approver2)
    db_session.refresh(employee)
    return {
        "submitter": submitter,
        "approver1": approver1,
        "approver2": approver2,
        "employee": employee,
    }


@pytest.fixture
def workflow_entities(db_session: Session, workflow_users):
    """Creates active vendor, PO, invoice, and default policies."""
    vendor = Vendor(
        vendor_code="VEND-WF-001",
        name="Global Tech Logistics",
        tax_id="GSTIN-987654",
        is_active=True,
    )
    db_session.add(vendor)
    db_session.flush()

    po = PurchaseOrder(
        po_number="PO-WF-2026-001",
        vendor_id=vendor.id,
        vendor_name=vendor.name,
        order_date=date(2026, 10, 1),
        subtotal=10000.0,
        tax_amount=1800.0,
        total_amount=11800.0,
        currency="INR",
    )
    db_session.add(po)
    db_session.flush()

    doc = Document(
        document_id="doc_wf_001",
        filename="invoice_wf.pdf",
        original_filename="invoice_wf.pdf",
        file_path="/app/storage/uploads/invoice_wf.pdf",
        file_type="application/pdf",
        file_hash="hash_wf_001",
        file_size_bytes=1024,
        status=DocumentStatus.PROCESSED,
        uploader_id=workflow_users["submitter"].id,
        ocr_page_count=1,
    )
    db_session.add(doc)
    db_session.flush()

    invoice = InvoiceDetails(
        document_id=doc.id,
        vendor_id=vendor.id,
        vendor_name=vendor.name,
        invoice_number="INV-WF-2026-999",
        invoice_date=date(2026, 10, 15),
        po_reference=po.po_number,
        subtotal=10000.0,
        tax_amount=1800.0,
        total_amount=11800.0,
        currency="INR",
    )
    db_session.add(invoice)
    db_session.flush()

    # Standard Policy (Tier 1: <= 50,000 INR, 1 approval, 5% price variance)
    policy_standard = APApprovalPolicy(
        policy_name="Test Standard Tier 1 Policy",
        description="Standard approval limits",
        tenant_id="default_tenant",
        is_active=True,
        min_amount=0.00,
        max_amount=50000.00,
        max_price_variance_percentage=5.00,
        max_quantity_variance_percentage=0.00,
        allow_non_po=False,
        require_grn_for_goods=False,
        require_vendor_verification=True,
        required_approver_role=UserRole.REVIEWER,
        required_approvals_count=1,
        prevent_self_approval=True,
        escalation_timeout_hours=48,
    )
    # High-Value Policy (Tier 2: > 50,000 INR, 2 approvals required, Admin role)
    policy_high = APApprovalPolicy(
        policy_name="Test High-Value Policy",
        description="High value approval limits",
        tenant_id="default_tenant",
        is_active=True,
        min_amount=50000.01,
        max_amount=None,
        max_price_variance_percentage=0.00,
        max_quantity_variance_percentage=0.00,
        allow_non_po=False,
        require_grn_for_goods=True,
        require_vendor_verification=True,
        required_approver_role=UserRole.ADMIN,
        required_approvals_count=2,
        prevent_self_approval=True,
        escalation_timeout_hours=24,
    )
    db_session.add_all([policy_standard, policy_high])
    db_session.commit()
    db_session.refresh(vendor)
    db_session.refresh(po)
    db_session.refresh(invoice)
    return {
        "vendor": vendor,
        "po": po,
        "invoice": invoice,
        "policy_standard": policy_standard,
        "policy_high": policy_high,
    }


# ============================================================
# 1. State Machine Transition Tests
# ============================================================

def test_state_machine_valid_progression():
    """Verifies that allowed deterministic forward and review transitions succeed."""
    # Progression: RECEIVED -> EXTRACTED -> RECONCILED -> READY_FOR_APPROVAL -> APPROVED -> SYNC_PENDING -> CLOSED
    WorkflowStateMachine.validate_transition(WorkflowState.RECEIVED, WorkflowState.EXTRACTED)
    WorkflowStateMachine.validate_transition(WorkflowState.EXTRACTED, WorkflowState.RECONCILED)
    WorkflowStateMachine.validate_transition(WorkflowState.RECONCILED, WorkflowState.READY_FOR_APPROVAL)
    WorkflowStateMachine.validate_transition(WorkflowState.READY_FOR_APPROVAL, WorkflowState.APPROVED)
    WorkflowStateMachine.validate_transition(WorkflowState.APPROVED, WorkflowState.SYNC_PENDING)
    WorkflowStateMachine.validate_transition(WorkflowState.SYNC_PENDING, WorkflowState.CLOSED)


def test_state_machine_invalid_transitions():
    """Verifies that illegal state jumps are strictly rejected."""
    # Illegal jump: Direct from RECEIVED to APPROVED
    with pytest.raises(InvalidStateTransitionError):
        WorkflowStateMachine.validate_transition(WorkflowState.RECEIVED, WorkflowState.APPROVED)

    # Illegal jump: Direct from READY_FOR_APPROVAL to SYNC_PENDING (without human approval)
    with pytest.raises(InvalidStateTransitionError):
        WorkflowStateMachine.validate_transition(WorkflowState.READY_FOR_APPROVAL, WorkflowState.SYNC_PENDING)

    # Terminal state: Cannot transition out of CLOSED
    with pytest.raises(InvalidStateTransitionError):
        WorkflowStateMachine.validate_transition(WorkflowState.CLOSED, WorkflowState.APPROVED)


# ============================================================
# 2. Optimistic Concurrency Control Tests
# ============================================================

def test_optimistic_concurrency_conflict(db_session: Session, workflow_users, workflow_entities):
    """Verifies that concurrent conflicting modifications are blocked via version tokens."""
    inv = workflow_entities["invoice"]
    case = APWorkflowService.create_or_initialize_case(
        db=db_session,
        invoice_id=inv.id,
        submitter=workflow_users["submitter"],
    )
    assert case.version == 1

    # First update succeeds and increments version to 2
    APWorkflowService.transition_state(
        db=db_session,
        case_id=case.id,
        target_state=WorkflowState.REVIEW_REQUIRED,
        expected_version=1,
        rationale="Initial manual review required",
        current_user=workflow_users["submitter"],
    )
    db_session.refresh(case)
    assert case.version == 2
    assert case.current_state == WorkflowState.REVIEW_REQUIRED

    # Concurrent session attempting update with stale version 1 must fail with 409 Conflict
    with pytest.raises(ConcurrencyConflictError):
        APWorkflowService.transition_state(
            db=db_session,
            case_id=case.id,
            target_state=WorkflowState.READY_FOR_APPROVAL,
            expected_version=1,  # Stale version!
            rationale="Concurrent stale update",
            current_user=workflow_users["approver1"],
        )


# ============================================================
# 3. Segregation of Duties & Self-Approval Prevention
# ============================================================

def test_segregation_of_duties_self_approval_prohibited(db_session: Session, workflow_users, workflow_entities):
    """Verifies that an invoice submitter is barred from approving their own submission."""
    inv = workflow_entities["invoice"]
    submitter = workflow_users["submitter"]
    approver = workflow_users["approver1"]

    case = APWorkflowService.create_or_initialize_case(
        db=db_session,
        invoice_id=inv.id,
        submitter=submitter,
    )
    assert case.created_by_user_id == submitter.id

    # Advance to READY_FOR_APPROVAL
    if case.current_state != WorkflowState.READY_FOR_APPROVAL:
        APWorkflowService.transition_state(
            db=db_session,
            case_id=case.id,
            target_state=WorkflowState.READY_FOR_APPROVAL,
            expected_version=case.version,
            rationale="Ready for sign-off",
            current_user=submitter,
        )

    # Submitter tries to approve their own invoice -> FORBIDDEN
    with pytest.raises(SegregationOfDutiesError):
        APWorkflowService.record_human_decision(
            db=db_session,
            case_id=case.id,
            action="APPROVE",
            comment="Self-approving my own invoice",
            expected_version=case.version,
            current_user=submitter,
        )

    # Independent authorized approver approves -> SUCCESS
    approved_case = APWorkflowService.record_human_decision(
        db=db_session,
        case_id=case.id,
        action="APPROVE",
        comment="Authorized independent sign-off",
        expected_version=case.version,
        current_user=approver,
    )
    assert approved_case.current_state == WorkflowState.APPROVED


def test_unauthorized_role_approval_blocked(db_session: Session, workflow_users, workflow_entities):
    """Verifies that an employee lacks privileges to approve an AP workflow case."""
    inv = workflow_entities["invoice"]
    case = APWorkflowService.create_or_initialize_case(
        db=db_session,
        invoice_id=inv.id,
        submitter=workflow_users["submitter"],
    )
    if case.current_state != WorkflowState.READY_FOR_APPROVAL:
        APWorkflowService.transition_state(
            db=db_session,
            case_id=case.id,
            target_state=WorkflowState.READY_FOR_APPROVAL,
            expected_version=case.version,
            rationale="Advance for test",
            current_user=workflow_users["submitter"],
        )

    # Employee attempt
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        APWorkflowService.record_human_decision(
            db=db_session,
            case_id=case.id,
            action="APPROVE",
            comment="Employee attempting sign-off",
            expected_version=case.version,
            current_user=workflow_users["employee"],
        )
    assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN


# ============================================================
# 4. Multi-Approval (Dual Sign-Off) Policy Enforcement
# ============================================================

def test_multi_approval_dual_signoff_policy(db_session: Session, workflow_users, workflow_entities):
    """Verifies that a high-value invoice requires two distinct approvers."""
    doc_high = Document(
        document_id="doc_wf_high_001",
        filename="invoice_high.pdf",
        original_filename="invoice_high.pdf",
        file_path="/app/storage/uploads/invoice_high.pdf",
        file_type="application/pdf",
        file_hash="hash_wf_high_001",
        file_size_bytes=2048,
        status=DocumentStatus.PROCESSED,
        uploader_id=workflow_users["submitter"].id,
        ocr_page_count=1,
    )
    db_session.add(doc_high)
    db_session.flush()

    # Create high-value invoice > 50,000 INR
    inv_high = InvoiceDetails(
        document_id=doc_high.id,
        vendor_id=workflow_entities["vendor"].id,
        vendor_name=workflow_entities["vendor"].name,
        invoice_number="INV-CAPEX-2026",
        invoice_date=date(2026, 10, 20),
        po_reference=workflow_entities["po"].po_number,
        subtotal=60000.0,
        tax_amount=10800.0,
        total_amount=70800.0,
        currency="INR",
    )
    db_session.add(inv_high)
    db_session.commit()
    db_session.refresh(inv_high)

    case = APWorkflowService.create_or_initialize_case(
        db=db_session,
        invoice_id=inv_high.id,
        submitter=workflow_users["submitter"],
    )
    assert case.required_approvals_count == 2
    assert case.approvals_received_count == 0

    if case.current_state != WorkflowState.READY_FOR_APPROVAL:
        APWorkflowService.transition_state(
            db=db_session,
            case_id=case.id,
            target_state=WorkflowState.READY_FOR_APPROVAL,
            expected_version=case.version,
            rationale="High value case ready",
            current_user=workflow_users["submitter"],
        )

    # 1st Approval by approver1
    case = APWorkflowService.record_human_decision(
        db=db_session,
        case_id=case.id,
        action="APPROVE",
        comment="First approval for high-value expenditure",
        expected_version=case.version,
        current_user=workflow_users["approver1"],
    )
    assert case.approvals_received_count == 1
    # State remains READY_FOR_APPROVAL until 2nd approval
    assert case.current_state == WorkflowState.READY_FOR_APPROVAL

    # Approver1 tries to approve again -> Rejected (Segregation of Duties)
    with pytest.raises(SegregationOfDutiesError):
        APWorkflowService.record_human_decision(
            db=db_session,
            case_id=case.id,
            action="APPROVE",
            comment="Duplicate approval attempt by same user",
            expected_version=case.version,
            current_user=workflow_users["approver1"],
        )

    # 2nd Distinct Approval by approver2 (Admin)
    case = APWorkflowService.record_human_decision(
        db=db_session,
        case_id=case.id,
        action="APPROVE",
        comment="Second final sign-off authorized",
        expected_version=case.version,
        current_user=workflow_users["approver2"],
    )
    assert case.approvals_received_count == 2
    assert case.current_state == WorkflowState.APPROVED


# ============================================================
# 5. Policy Engine Risk Evaluation Tests
# ============================================================

def test_policy_engine_evaluations(db_session: Session, workflow_users, workflow_entities):
    """Verifies discrepancy variances, missing POs, and duplicate risks."""
    inv = workflow_entities["invoice"]

    doc_no_po = Document(
        document_id="doc_wf_no_po_001",
        filename="invoice_no_po.pdf",
        original_filename="invoice_no_po.pdf",
        file_path="/app/storage/uploads/invoice_no_po.pdf",
        file_type="application/pdf",
        file_hash="hash_wf_no_po_001",
        file_size_bytes=1024,
        status=DocumentStatus.PROCESSED,
        uploader_id=workflow_users["submitter"].id,
        ocr_page_count=1,
    )
    db_session.add(doc_no_po)
    db_session.flush()

    # 1. Missing PO scenario
    inv_no_po = InvoiceDetails(
        document_id=doc_no_po.id,
        vendor_id=inv.vendor_id,
        invoice_number="INV-NO-PO",
        po_reference=None,  # Missing PO!
        subtotal=5000.0,
        total_amount=5000.0,
        currency="INR",
    )
    db_session.add(inv_no_po)
    db_session.flush()

    res_no_po = ApprovalPolicyEngine.evaluate(db=db_session, invoice=inv_no_po)
    assert res_no_po.target_state == WorkflowState.MISSING_INFO
    assert any("Missing Purchase Order" in r for r in res_no_po.risk_reasons)

    doc_dup = Document(
        document_id="doc_wf_dup_001",
        filename="invoice_dup.pdf",
        original_filename="invoice_dup.pdf",
        file_path="/app/storage/uploads/invoice_dup.pdf",
        file_type="application/pdf",
        file_hash="hash_wf_dup_001",
        file_size_bytes=1024,
        status=DocumentStatus.PROCESSED,
        uploader_id=workflow_users["submitter"].id,
        ocr_page_count=1,
    )
    db_session.add(doc_dup)
    db_session.flush()

    # 2. Duplicate invoice scenario
    inv_dup = InvoiceDetails(
        document_id=doc_dup.id,
        vendor_id=inv.vendor_id,
        invoice_number=inv.invoice_number,  # Same vendor and same number!
        po_reference=inv.po_reference,
        subtotal=10000.0,
        total_amount=11800.0,
        currency="INR",
    )
    db_session.add(inv_dup)
    db_session.flush()

    res_dup = ApprovalPolicyEngine.evaluate(db=db_session, invoice=inv_dup)
    assert res_dup.target_state == WorkflowState.DUPLICATE_SUSPECTED
    assert any("Duplicate invoice detected" in r for r in res_dup.risk_reasons)


# ============================================================
# 6. Transactional Outbox & Notification Worker Tests
# ============================================================

def test_transactional_outbox_deduplication_and_worker(db_session: Session, workflow_entities):
    """Verifies that outbox items deduplicate properly and workers retry with exponential backoff."""
    inv = workflow_entities["invoice"]
    case = APWorkflowService.create_or_initialize_case(db=db_session, invoice_id=inv.id)

    dedup_key = f"test_outbox_dedup_{case.id}"

    # 1. First enqueue
    item1 = WorkflowOutboxDispatcher.enqueue(
        db=db_session,
        case_id=case.id,
        tenant_id="default_tenant",
        event_type="WORKFLOW_TEST_EVENT",
        deduplication_key=dedup_key,
        payload={"message": "Test notification payload"},
    )
    db_session.commit()
    assert item1.status == OutboxStatus.PENDING

    # 2. Duplicate enqueue with identical key returns same item (no duplicate insert)
    item2 = WorkflowOutboxDispatcher.enqueue(
        db=db_session,
        case_id=case.id,
        tenant_id="default_tenant",
        event_type="WORKFLOW_TEST_EVENT",
        deduplication_key=dedup_key,
        payload={"message": "Test duplicate payload"},
    )
    assert item1.id == item2.id

    # 3. Dispatch worker with simulated network failure -> increment retry
    res_fail = WorkflowOutboxDispatcher.dispatch_pending(
        db=db_session,
        batch_size=10,
        simulated_failure=True,
    )
    assert res_fail["retried"] >= 1
    db_session.refresh(item1)
    assert item1.status == OutboxStatus.FAILED
    assert item1.retry_count == 1
    assert item1.next_retry_at is not None

    # Force item next_retry_at to past for immediate delivery
    item1.next_retry_at = datetime.now(timezone.utc)
    db_session.commit()

    # 4. Dispatch worker without failure -> SENT
    res_success = WorkflowOutboxDispatcher.dispatch_pending(db=db_session, batch_size=10)
    assert res_success["sent"] >= 1
    db_session.refresh(item1)
    assert item1.status == OutboxStatus.SENT
    assert item1.sent_at is not None


# ============================================================
# 7. Controlled Agent Action Tests
# ============================================================

def test_agent_action_controls(db_session: Session, workflow_users, workflow_entities):
    """Verifies that the operational agent can prepare and recommend, but cannot execute approval."""
    inv = workflow_entities["invoice"]
    agent_user = workflow_users["approver2"]  # Admin user acting as agent executor

    # 1. Agent prepares workflow case
    prep_res = APWorkflowService.agent_prepare_case(
        db=db_session,
        invoice_id=inv.id,
        agent_user=agent_user,
        rationale="Agent automated risk screening",
    )
    assert prep_res["success"] is True
    case_id = prep_res["case_id"]

    # 2. Agent recommends decision (APPROVE)
    rec_res = APWorkflowService.agent_recommend_decision(
        db=db_session,
        case_id=case_id,
        recommendation="APPROVE",
        justification="3-Way match variance is 0.00%. All line items verified.",
        confidence=0.98,
        agent_user=agent_user,
    )
    assert rec_res["success"] is True
    assert rec_res["recorded_recommendation"] == "APPROVE"

    # CRITICAL INVARIANT: The case must NOT be approved autonomously!
    case = db_session.get(APWorkflowCase, case_id)
    assert case.current_state != WorkflowState.APPROVED
    assert case.approvals_received_count == 0


# ============================================================
# 8. REST API Endpoints Verification
# ============================================================

def test_workflow_api_endpoints(client: TestClient, db_session: Session, workflow_users, workflow_entities):
    """Tests the REST API endpoints: cases list, case detail, transitions, and decisions."""
    inv = workflow_entities["invoice"]
    admin = workflow_users["approver2"]
    token = create_access_token(subject=str(admin.id))
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Initialize case via API
    resp_create = client.post(
        f"/api/v1/workflow/cases?invoice_id={inv.id}",
        headers=headers,
    )
    assert resp_create.status_code in (status.HTTP_201_CREATED, status.HTTP_200_OK)
    case_data = resp_create.json()
    case_id = case_data["id"]
    version = case_data["version"]

    # 2. Get case detail
    resp_get = client.get(f"/api/v1/workflow/cases/{case_id}", headers=headers)
    assert resp_get.status_code == status.HTTP_200_OK
    assert resp_get.json()["case_number"] == case_data["case_number"]

    # 3. List cases
    resp_list = client.get("/api/v1/workflow/cases", headers=headers)
    assert resp_list.status_code == status.HTTP_200_OK
    assert resp_list.json()["total"] >= 1

    # 4. List approval policies
    resp_policies = client.get("/api/v1/workflow/policies", headers=headers)
    assert resp_policies.status_code == status.HTTP_200_OK
    assert len(resp_policies.json()) >= 1

    # 5. Outbox dispatch
    resp_dispatch = client.post("/api/v1/workflow/outbox/dispatch", headers=headers)
    assert resp_dispatch.status_code == status.HTTP_200_OK
    assert "sent" in resp_dispatch.json()
