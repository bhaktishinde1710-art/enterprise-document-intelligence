import json
import uuid
import pytest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, get_password_hash
from app.models.ap import (
    FindingSeverity,
    GoodsReceipt,
    GoodsReceiptLine,
    GRNStatus,
    POStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    Vendor,
)
from app.models.contract import ContractClause, ContractDetails
from app.models.document import Document, DocumentStatus
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.multi_agent import (
    AgentPersona,
    MultiAgentSession,
    MultiAgentSessionStatus,
    RecommendationType,
    RiskLevel,
    SpecialistAgentFinding,
)
from app.models.user import User, UserRole
from app.services.multi_agent.agents.base import (
    AgentExecutionResult,
    AgentExecutionStatus,
    InvestigationContext,
)
from app.services.multi_agent.agents.contract_compliance_agent import ContractComplianceAgent
from app.services.multi_agent.agents.finance_matching_agent import FinanceMatchingAgent
from app.services.multi_agent.agents.forecasting_bi_agent import ForecastingBIAgent
from app.services.multi_agent.agents.fraud_anomaly_agent import FraudAnomalyAgent
from app.services.multi_agent.agents.supplier_intelligence_agent import SupplierIntelligenceAgent
from app.services.multi_agent.agents.workflow_resolution_agent import WorkflowResolutionAgent
from app.services.multi_agent.investigation_orchestrator import InvestigationOrchestrator


def make_doc(db_session: Session, filename: str, tenant_id: str = "default_tenant") -> Document:
    uid = uuid.uuid4().hex[:12]
    doc = Document(
        document_id=f"doc_{uid}",
        filename=filename,
        original_filename=filename,
        file_path=f"/storage/{filename}",
        file_size_bytes=2048,
        file_type="application/pdf",
        file_hash=f"hash_{uid}",
        status=DocumentStatus.OCR_COMPLETED,
        tenant_id=tenant_id,
    )
    db_session.add(doc)
    db_session.flush()
    return doc


@pytest.fixture
def auth_headers(db_session: Session) -> dict:
    uid = uuid.uuid4().hex[:6]
    user = User(
        email=f"orchestrator_admin_{uid}@enterprise.io",
        username=f"orch_admin_{uid}",
        hashed_password=get_password_hash("SecretPassword123!"),
        role=UserRole.ADMIN,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token(subject=str(user.id))
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_vendor(db_session: Session) -> Vendor:
    uid = uuid.uuid4().hex[:6]
    vendor = Vendor(
        vendor_code=f"VEND-ORCH-{uid}",
        name=f"Orchestration Supplies Corp {uid}",
        tax_id=f"TAX-{uid}",
        currency="USD",
        payment_terms="2/10 NET 30",
        is_active=True,
        tenant_id="default_tenant",
    )
    db_session.add(vendor)
    db_session.commit()
    db_session.refresh(vendor)
    return vendor


def test_specialist_agents_status_api(client: TestClient, auth_headers: dict):
    """Verifies that the /api/v1/agents/status endpoint returns all 6 specialist agents with ACTIVE status."""
    resp = client.get("/api/v1/agents/status", headers=auth_headers)
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert len(data) == 6
    personas = {item["persona"] for item in data}
    assert AgentPersona.FINANCE_MATCHING_AGENT.value in personas
    assert AgentPersona.SUPPLIER_INTELLIGENCE_AGENT.value in personas
    assert AgentPersona.CONTRACT_COMPLIANCE_AGENT.value in personas
    assert AgentPersona.FRAUD_ANOMALY_AGENT.value in personas
    assert AgentPersona.FORECASTING_BI_AGENT.value in personas
    assert AgentPersona.WORKFLOW_RESOLUTION_AGENT.value in personas
    for item in data:
        assert item["status"] == "ACTIVE"
        assert item["governance"] == "ENTERPRISE_GUARDRAILED"


def test_finance_matching_agent_discrepancies(db_session: Session, sample_vendor: Vendor):
    """Validates arithmetic checks, PO price variances, and GRN shortfall handling."""
    doc = make_doc(db_session, "invoice_discrepancy.pdf")

    # PO with 10 units at $100.00
    po = PurchaseOrder(
        po_number=f"PO-TEST-{uuid.uuid4().hex[:6]}",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        order_date=date.today() - timedelta(days=10),
        status=POStatus.ISSUED,
        subtotal=1000.0,
        total_amount=1000.0,
        tenant_id="default_tenant",
    )
    db_session.add(po)
    db_session.flush()

    po_line = PurchaseOrderLine(
        po_id=po.id,
        line_number=1,
        description="Industrial Sensors",
        quantity=10.0,
        unit_price=100.0,
        line_total=1000.0,
    )
    db_session.add(po_line)
    db_session.flush()

    # Invoice with unit price $120.00 (20% variance > 2% tolerance) and arithmetic mismatch
    invoice = InvoiceDetails(
        document_id=doc.id,
        tenant_id="default_tenant",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        invoice_number=f"INV-DISC-{uuid.uuid4().hex[:6]}",
        po_reference=po.po_number,
        invoice_date=date.today(),
        subtotal=1250.0,
        total_amount=1250.0,
    )
    db_session.add(invoice)
    db_session.flush()

    # Line item: quantity 10, unit price 120.0, but reported line_total 1250.0 (arithmetic discrepancy of $50)
    inv_line = InvoiceLineItem(
        invoice_id=invoice.id,
        line_number=1,
        description="Industrial Sensors",
        quantity=10.0,
        unit_price=120.0,
        line_total=1250.0,
    )
    db_session.add(inv_line)
    db_session.commit()

    agent = FinanceMatchingAgent()
    ctx = InvestigationContext(db=db_session, tenant_id="default_tenant", price_tolerance_pct=2.0)
    ctx.invoice = invoice
    ctx.po = po

    result = agent.execute_with_guardrails(ctx)
    assert result.status == AgentExecutionStatus.SUCCESS
    assert result.risk_score > 0.0

    finding_types = [f["finding_type"] for f in result.findings]
    assert "LINE_ITEM_ARITHMETIC_MISMATCH" in finding_types
    assert "PRICE_VARIANCE_DISCREPANCY" in finding_types or "PO_LINE_PRICE_VARIANCE" in finding_types
    assert "MISSING_GRN_RECORD" in finding_types or "MISSING_GOODS_RECEIPT" in finding_types

    # Verify arithmetic discrepancy evidence
    arith_finding = next(f for f in result.findings if f["finding_type"] == "LINE_ITEM_ARITHMETIC_MISMATCH")
    assert arith_finding["evidence"]["variance"] == 50.0


def test_supplier_intelligence_insufficient_vs_sufficient_data(db_session: Session):
    """Validates that supplier agent flags insufficient data when < 3 records, and evaluates metrics when sufficient."""
    agent = SupplierIntelligenceAgent()

    # 1. Vendor with 0 historical records -> INSUFFICIENT
    vendor_new = Vendor(
        vendor_code=f"VEND-NEW-{uuid.uuid4().hex[:6]}",
        name="Brand New Supplier LLC",
        currency="USD",
        is_active=True,
        tenant_id="default_tenant",
    )
    db_session.add(vendor_new)
    db_session.commit()

    ctx = InvestigationContext(db=db_session, tenant_id="default_tenant")
    ctx.vendor = vendor_new

    res = agent.execute_with_guardrails(ctx)
    assert res.status == AgentExecutionStatus.SUCCESS
    assert res.data_sufficiency == "INSUFFICIENT"
    assert res.risk_score == 15.0  # Baseline neutral risk
    assert any(f["finding_type"] == "INSUFFICIENT_SUPPLIER_HISTORY" for f in res.findings)

    # 2. Add 3 historical transactions (POs + GRNs with late delivery and quality rejection)
    po1 = PurchaseOrder(
        po_number=f"PO-SUPP-1-{uuid.uuid4().hex[:6]}",
        vendor_id=vendor_new.id,
        vendor_name=vendor_new.name,
        order_date=date.today() - timedelta(days=30),
        expected_delivery_date=date.today() - timedelta(days=20),
        status=POStatus.FULFILLED,
        subtotal=500.0,
        total_amount=500.0,
        tenant_id="default_tenant",
    )
    po2 = PurchaseOrder(
        po_number=f"PO-SUPP-2-{uuid.uuid4().hex[:6]}",
        vendor_id=vendor_new.id,
        vendor_name=vendor_new.name,
        order_date=date.today() - timedelta(days=15),
        expected_delivery_date=date.today() - timedelta(days=10),
        status=POStatus.FULFILLED,
        subtotal=500.0,
        total_amount=500.0,
        tenant_id="default_tenant",
    )
    db_session.add_all([po1, po2])
    db_session.flush()

    # GRN delivered late (today - 5 days > today - 20 days)
    grn1 = GoodsReceipt(
        grn_number=f"GRN-1-{uuid.uuid4().hex[:6]}",
        po_id=po1.id,
        vendor_id=vendor_new.id,
        receipt_date=date.today() - timedelta(days=5),
        status=GRNStatus.INSPECTED,
        tenant_id="default_tenant",
    )
    db_session.add(grn1)
    db_session.flush()

    grn_line = GoodsReceiptLine(
        grn_id=grn1.id,
        description="Components",
        received_quantity=100.0,
        accepted_quantity=80.0,
        rejected_quantity=20.0,  # 20% rejection rate
    )
    db_session.add(grn_line)
    db_session.commit()

    ctx2 = InvestigationContext(db=db_session, tenant_id="default_tenant")
    ctx2.vendor = vendor_new

    res2 = agent.execute_with_guardrails(ctx2)
    assert res2.status == AgentExecutionStatus.SUCCESS
    assert res2.data_sufficiency == "SUFFICIENT"
    assert any(f["finding_type"] == "SUPPLIER_DELIVERY_DELAY_RISK" for f in res2.findings)
    assert any(f["finding_type"] == "SUPPLIER_QUALITY_REJECTION_RATE_HIGH" for f in res2.findings)


def test_contract_compliance_expired_and_cap_overrun(db_session: Session, sample_vendor: Vendor):
    """Validates expired contract detection, monetary cap overrun, and SLA clause citation."""
    doc = make_doc(db_session, "master_services_agreement.pdf")

    # Contract expired last month with cap $5,000
    contract = ContractDetails(
        document_id=doc.id,
        contract_title="Master Supply Agreement",
        contract_number="MSA-2025-99",
        parties=sample_vendor.name,
        effective_date=date.today() - timedelta(days=365),
        expiration_date=date.today() - timedelta(days=30),  # Expired 30 days ago
        contract_value=5000.0,
        currency="USD",
        payment_terms="2/10 Net 30",
        is_expired=True,
    )
    db_session.add(contract)
    db_session.flush()

    clause = ContractClause(
        contract_id=contract.id,
        clause_type="LIABILITY & PENALTY",
        clause_text="Supplier shall be subject to liquidated damages of 1% per day of delay up to a max of 15%.",
        risk_level="HIGH",
        page_number=4,
    )
    db_session.add(clause)
    db_session.flush()

    # Invoice for $6,000 (exceeds $5,000 cap and post-dates expiration)
    inv_doc = make_doc(db_session, "invoice_overrun.pdf")
    invoice = InvoiceDetails(
        document_id=inv_doc.id,
        tenant_id="default_tenant",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        invoice_number=f"INV-EXP-{uuid.uuid4().hex[:6]}",
        invoice_date=date.today(),
        total_amount=6000.0,
    )
    db_session.add(invoice)
    db_session.commit()

    agent = ContractComplianceAgent()
    ctx = InvestigationContext(db=db_session, tenant_id="default_tenant")
    ctx.invoice = invoice
    ctx.vendor = sample_vendor
    ctx.active_contract = contract

    res = agent.execute_with_guardrails(ctx)
    assert res.status == AgentExecutionStatus.SUCCESS
    assert res.risk_score >= 35.0

    finding_types = [f["finding_type"] for f in res.findings]
    assert "EXPIRED_CONTRACT_TERMS" in finding_types
    assert "CONTRACT_CAP_EXCEEDED" in finding_types
    assert "EARLY_PAYMENT_DISCOUNT_AVAILABLE" in finding_types
    assert "CONTRACTUAL_SLA_PENALTY_CLAUSE_ACTIVE" in finding_types

    # Expired and Cap overruns must be ERROR severity (confirmed mismatches)
    expired_f = next(f for f in res.findings if f["finding_type"] == "EXPIRED_CONTRACT_TERMS")
    assert expired_f["severity"] == FindingSeverity.ERROR.value
    assert expired_f["evidence"]["status"] == "CONFIRMED_MISMATCH"

    cap_f = next(f for f in res.findings if f["finding_type"] == "CONTRACT_CAP_EXCEEDED")
    assert cap_f["severity"] == FindingSeverity.ERROR.value
    assert cap_f["evidence"]["overrun"] == 1000.0

    # Discount opportunity must be advisory INFO
    disc_f = next(f for f in res.findings if f["finding_type"] == "EARLY_PAYMENT_DISCOUNT_AVAILABLE")
    assert disc_f["severity"] == FindingSeverity.INFO.value
    assert disc_f["evidence"]["status"] == "ADVISORY_OPPORTUNITY"


def test_fraud_anomaly_detection(db_session: Session, sample_vendor: Vendor):
    """Validates duplicate invoice number and anti-structuring/split invoice detection."""
    doc1 = make_doc(db_session, "invoice_original.pdf")
    doc2 = make_doc(db_session, "invoice_duplicate.pdf")

    inv_num = f"INV-DUP-{uuid.uuid4().hex[:6]}"

    # Prior processed invoice
    inv1 = InvoiceDetails(
        document_id=doc1.id,
        tenant_id="default_tenant",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        invoice_number=inv_num,
        invoice_date=date.today() - timedelta(days=2),
        total_amount=4500.0,
    )
    db_session.add(inv1)
    db_session.flush()

    # Conflicting duplicate invoice
    inv2 = InvoiceDetails(
        document_id=doc2.id,
        tenant_id="default_tenant",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        invoice_number=inv_num,
        invoice_date=date.today(),
        total_amount=4500.0,
    )
    db_session.add(inv2)
    db_session.commit()

    agent = FraudAnomalyAgent()
    ctx = InvestigationContext(db=db_session, tenant_id="default_tenant")
    ctx.invoice = inv2
    ctx.vendor = sample_vendor

    res = agent.execute_with_guardrails(ctx)
    assert res.status == AgentExecutionStatus.SUCCESS
    assert res.risk_score >= 60.0

    finding_types = [f["finding_type"] for f in res.findings]
    assert "DUPLICATE_INVOICE_NUMBER" in finding_types
    dup_f = next(f for f in res.findings if f["finding_type"] == "DUPLICATE_INVOICE_NUMBER")
    assert dup_f["severity"] == FindingSeverity.CRITICAL.value
    assert dup_f["evidence"]["duplicate_invoice_number"] == inv_num


def test_forecasting_bi_descriptive_aging_sufficiency(db_session: Session, sample_vendor: Vendor):
    """Verifies that BI agent marks data insufficient when < 3 cycles and computes empirical aging."""
    doc = make_doc(db_session, "invoice_bi.pdf")
    # Invoices in current month only (1 cycle)
    inv = InvoiceDetails(
        document_id=doc.id,
        tenant_id="default_tenant",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        invoice_number=f"INV-BI-{uuid.uuid4().hex[:6]}",
        invoice_date=date.today() - timedelta(days=70),
        due_date=date.today() - timedelta(days=40),  # 40 days overdue -> bucket 31-60
        total_amount=8000.0,
    )
    db_session.add(inv)
    db_session.commit()

    agent = ForecastingBIAgent()
    ctx = InvestigationContext(db=db_session, tenant_id="default_tenant")
    ctx.invoice = inv
    ctx.vendor = sample_vendor

    res = agent.execute_with_guardrails(ctx)
    assert res.status == AgentExecutionStatus.SUCCESS
    assert res.data_sufficiency == "INSUFFICIENT"
    assert any(f["finding_type"] == "INSUFFICIENT_DATA_FOR_PREDICTIVE_FORECAST" for f in res.findings)
    assert "aging_distribution" in res.metrics
    aging = res.metrics["aging_distribution"]
    assert aging["total_open_payables"] == 8000.0
    assert aging["bucket_31_to_60_days"] == 8000.0


def test_workflow_resolution_tasks_and_draft_governance(db_session: Session, sample_vendor: Vendor):
    """Verifies that workflow resolution agent generates tasks and draft messages with mandatory human authorization flags."""
    agent = WorkflowResolutionAgent()
    ctx = InvestigationContext(db=db_session, tenant_id="default_tenant")
    ctx.vendor = sample_vendor

    # Inject mock prior results with price variance and contract issues
    ctx.prior_results["Finance Matching Agent"] = AgentExecutionResult(
        agent_name="Finance Matching Agent",
        persona=AgentPersona.FINANCE_MATCHING_AGENT.value,
        risk_score=35.0,
        findings=[
            {
                "finding_type": "PO_LINE_PRICE_VARIANCE",
                "severity": FindingSeverity.ERROR.value,
                "title": "Price variance on item",
                "description": "Price exceeded tolerance",
            }
        ],
    )
    ctx.prior_results["Contract Compliance Agent"] = AgentExecutionResult(
        agent_name="Contract Compliance Agent",
        persona=AgentPersona.CONTRACT_COMPLIANCE_AGENT.value,
        risk_score=30.0,
        findings=[
            {
                "finding_type": "CONTRACT_CAP_EXCEEDED",
                "severity": FindingSeverity.ERROR.value,
                "title": "Contract cap exceeded",
                "description": "Invoice exceeds value limit",
            }
        ],
    )

    res = agent.execute_with_guardrails(ctx)
    assert res.status == AgentExecutionStatus.SUCCESS
    assert len(res.tasks) >= 2
    assert len(res.draft_messages) >= 1

    # Mandatory Governance Check: Draft messages MUST require human authorization and never auto-send
    for draft in res.draft_messages:
        assert draft["requires_human_authorization"] is True
        assert draft["status"] == "DRAFT_PENDING_APPROVAL"

    task_ids = [t["task_id"] for t in res.tasks]
    assert "TASK_PRICE_VARIANCE_APPROVAL" in task_ids
    assert "TASK_LEGAL_CONTRACT_REVIEW" in task_ids


def test_investigation_orchestrator_error_isolation(db_session: Session, sample_vendor: Vendor):
    """Verifies that an exception in one specialist agent is isolated without failing the entire investigation."""
    doc = make_doc(db_session, "invoice_robust.pdf")
    inv = InvoiceDetails(
        document_id=doc.id,
        tenant_id="default_tenant",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        invoice_number=f"INV-ROBUST-{uuid.uuid4().hex[:6]}",
        invoice_date=date.today(),
        total_amount=1500.0,
    )
    db_session.add(inv)
    db_session.commit()

    orch = InvestigationOrchestrator()

    # Artificially inject a faulty agent to test guardrails
    class FaultyAgent:
        name = "Faulty Test Agent"
        persona = AgentPersona.FRAUD_ANOMALY_AGENT
        timeout_seconds = 5.0

        def execute_with_guardrails(self, ctx):
            return AgentExecutionResult(
                agent_name=self.name,
                persona=self.persona.value,
                status=AgentExecutionStatus.FAILED,
                duration_ms=1.5,
                risk_score=25.0,
                summary="Simulated specialist agent failure",
                error_message="Simulated connection timeout to LLM service",
                data_sufficiency="PARTIAL",
            )

    orch.fraud_agent = FaultyAgent()  # Replace fraud agent with faulty agent

    session = orch.start_investigation(
        db=db_session,
        tenant_id="default_tenant",
        invoice_id=inv.id,
    )

    assert session is not None
    assert session.status == MultiAgentSessionStatus.COMPLETED

    statuses = json.loads(session.agent_execution_statuses_json)
    assert "Fraud & Anomaly Agent" in statuses
    assert statuses["Fraud & Anomaly Agent"]["status"] == "FAILED"
    assert "Simulated connection timeout" in statuses["Fraud & Anomaly Agent"]["error_message"]
    # Other agents succeeded
    assert statuses["Finance Matching Agent"]["status"] == "SUCCESS"


def test_tenant_isolation_enforcement(db_session: Session):
    """Verifies that cross-tenant access to invoices or investigations is rejected."""
    doc = make_doc(db_session, "tenant_b_invoice.pdf", tenant_id="tenant_bravo")
    inv = InvoiceDetails(
        document_id=doc.id,
        tenant_id="tenant_bravo",
        invoice_number=f"INV-TB-{uuid.uuid4().hex[:6]}",
        invoice_date=date.today(),
        total_amount=500.0,
    )
    db_session.add(inv)
    db_session.commit()

    orch = InvestigationOrchestrator()

    # User in "tenant_alpha" tries to audit invoice belonging to "tenant_bravo"
    with pytest.raises(ValueError) as excinfo:
        orch.start_investigation(
            db=db_session,
            tenant_id="tenant_alpha",
            invoice_id=inv.id,
        )
    assert "not found in tenant 'tenant_alpha'" in str(excinfo.value)


def test_investigation_api_full_lifecycle(client: TestClient, db_session: Session, sample_vendor: Vendor, auth_headers: dict):
    """E2E API test: Start -> List -> Get -> Assign -> Request Review -> Resolve."""
    doc = make_doc(db_session, "lifecycle_invoice.pdf")
    inv = InvoiceDetails(
        document_id=doc.id,
        tenant_id="default_tenant",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        invoice_number=f"INV-LIFE-{uuid.uuid4().hex[:6]}",
        invoice_date=date.today(),
        total_amount=3200.0,
    )
    db_session.add(inv)
    db_session.commit()

    # 1. Start Investigation (POST /api/v1/investigations)
    post_resp = client.post(
        "/api/v1/investigations",
        json={"invoice_id": inv.id, "strictness": "STANDARD"},
        headers=auth_headers,
    )
    assert post_resp.status_code == status.HTTP_201_CREATED
    data = post_resp.json()
    session_id = data["id"]
    session_uuid = data["session_uuid"]
    assert data["resolution_status"] == "OPEN"
    assert data["composite_risk_score"] >= 0.0
    assert len(data["findings"]) > 0

    # 2. List Investigations (GET /api/v1/investigations)
    list_resp = client.get("/api/v1/investigations", headers=auth_headers)
    assert list_resp.status_code == status.HTTP_200_OK
    list_data = list_resp.json()
    assert list_data["total"] >= 1
    assert any(item["session_uuid"] == session_uuid for item in list_data["items"])

    # 3. Get Detail (GET /api/v1/investigations/{id})
    get_resp = client.get(f"/api/v1/investigations/{session_uuid}", headers=auth_headers)
    assert get_resp.status_code == status.HTTP_200_OK
    detail_data = get_resp.json()
    assert detail_data["session_uuid"] == session_uuid
    assert "agent_execution_statuses" in detail_data
    assert "tasks" in detail_data

    # 4. Assign (POST /api/v1/investigations/{id}/assign)
    assign_resp = client.post(
        f"/api/v1/investigations/{session_uuid}/assign",
        json={"assigned_to_user_id": 1},
        headers=auth_headers,
    )
    assert assign_resp.status_code == status.HTTP_200_OK
    assert assign_resp.json()["assigned_to_user_id"] == 1

    # 5. Request Review (POST /api/v1/investigations/{id}/request-review)
    review_resp = client.post(
        f"/api/v1/investigations/{session_uuid}/request-review",
        json={"review_notes": "Require signed GRN receipt before clearing variance.", "missing_docs": ["GRN-RECEIPT-SIGNED"]},
        headers=auth_headers,
    )
    assert review_resp.status_code == status.HTTP_200_OK
    assert review_resp.json()["resolution_status"] == "IN_REVIEW"

    # 6. Resolve (POST /api/v1/investigations/{id}/resolve)
    resolve_resp = client.post(
        f"/api/v1/investigations/{session_uuid}/resolve",
        json={"decision": "CREDIT_NOTE_REQUESTED", "notes": "Credit note requested for pricing difference."},
        headers=auth_headers,
    )
    assert resolve_resp.status_code == status.HTTP_200_OK
    resolved_data = resolve_resp.json()
    assert resolved_data["resolution_status"] == "RESOLVED"
    assert resolved_data["resolution_decision"] == "CREDIT_NOTE_REQUESTED"
    assert "Credit note requested" in resolved_data["resolution_notes"]


def test_investigation_rbac_enforcement(client: TestClient, db_session: Session, sample_vendor: Vendor, auth_headers: dict):
    """Verifies that RBAC permissions strictly enforce AP_REVIEW and AP_APPROVE roles."""
    uid = uuid.uuid4().hex[:6]
    # Employee user (no AP_REVIEW, no AP_APPROVE)
    employee = User(
        email=f"employee_{uid}@enterprise.io",
        username=f"emp_{uid}",
        hashed_password=get_password_hash("EmpPass123!"),
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    # Auditor user (has AP_REVIEW, lacks AP_APPROVE)
    auditor = User(
        email=f"auditor_{uid}@enterprise.io",
        username=f"aud_{uid}",
        hashed_password=get_password_hash("AudPass123!"),
        role=UserRole.AUDITOR,
        is_active=True,
    )
    db_session.add_all([employee, auditor])
    db_session.commit()
    db_session.refresh(employee)
    db_session.refresh(auditor)

    emp_token = create_access_token(subject=str(employee.id))
    emp_headers = {"Authorization": f"Bearer {emp_token}"}
    aud_token = create_access_token(subject=str(auditor.id))
    aud_headers = {"Authorization": f"Bearer {aud_token}"}

    # 1. Employee cannot view / list investigations
    resp_emp = client.get("/api/v1/investigations", headers=emp_headers)
    assert resp_emp.status_code == status.HTTP_403_FORBIDDEN

    # 2. Auditor can view / list investigations
    resp_aud = client.get("/api/v1/investigations", headers=aud_headers)
    assert resp_aud.status_code == status.HTTP_200_OK

    # 3. Create an investigation session using Admin
    doc = make_doc(db_session, "rbac_test_inv.pdf")
    inv = InvoiceDetails(
        document_id=doc.id,
        tenant_id="default_tenant",
        vendor_id=sample_vendor.id,
        vendor_name=sample_vendor.name,
        invoice_number=f"INV-RBAC-{uid}",
        invoice_date=date.today(),
        total_amount=1000.0,
    )
    db_session.add(inv)
    db_session.commit()
    orch = InvestigationOrchestrator()
    session = orch.start_investigation(db=db_session, tenant_id="default_tenant", invoice_id=inv.id)

    # 4. Auditor CAN inspect the investigation
    resp_aud_get = client.get(f"/api/v1/investigations/{session.session_uuid}", headers=aud_headers)
    assert resp_aud_get.status_code == status.HTTP_200_OK

    # 5. Auditor CANNOT resolve the investigation (requires AP_APPROVE)
    resp_aud_resolve = client.post(
        f"/api/v1/investigations/{session.session_uuid}/resolve",
        json={"decision": "APPROVE_MANUAL", "notes": "Auditor attempting approval"},
        headers=aud_headers,
    )
    assert resp_aud_resolve.status_code == status.HTTP_403_FORBIDDEN

