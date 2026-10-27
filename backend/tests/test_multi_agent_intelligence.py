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
    ApprovalStatus,
    FindingSeverity,
    MatchMode,
    POStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    Vendor,
)
from app.models.contract import ContractClause, ContractDetails
from app.models.document import Document, DocumentStatus, DocumentType
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.multi_agent import (
    AgentPersona,
    DelegationMessageType,
    MultiAgentSession,
    MultiAgentSessionStatus,
    RecommendationType,
    RiskLevel,
    SpecialistAgentFinding,
)
from app.models.user import User, UserRole
from app.models.workflow import APWorkflowCase, WorkflowState
from app.schemas.multi_agent import MultiAgentInvestigationRequest
from app.services.multi_agent.orchestrator import MultiAgentOrchestrator
from app.services.multi_agent.specialists.chief_controller import ChiefControllerAgent
from app.services.multi_agent.specialists.fraud_risk_specialist import FraudRiskSpecialist
from app.services.multi_agent.specialists.procurement_specialist import ProcurementSpecialist
from app.services.multi_agent.specialists.reconciliation_specialist import ReconciliationSpecialist


def make_test_document(db_session: Session, filename: str, doc_type: str = "INVOICE") -> Document:
    uid = uuid.uuid4().hex[:12]
    doc = Document(
        document_id=f"doc_{uid}",
        filename=filename,
        original_filename=filename,
        file_path=f"/storage/{filename}",
        file_size_bytes=1024,
        file_type="application/pdf",
        file_hash=f"hash_{uid}",
        status=DocumentStatus.OCR_COMPLETED,
        tenant_id="default_tenant",
    )
    db_session.add(doc)
    db_session.flush()
    return doc


@pytest.fixture
def auth_headers(db_session: Session) -> dict:
    user = User(
        email="multiagent_admin@enterprise.io",
        username="multiagent_admin",
        hashed_password=get_password_hash("AdminPass123!"),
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
    vendor = Vendor(
        vendor_code="VEND-INTEL-01",
        name="Apex Industrial Logistics",
        tax_id="US987654321",
        currency="USD",
        payment_terms="2/10 NET 30",
        is_active=True,
        tenant_id="default_tenant",
    )
    db_session.add(vendor)
    db_session.commit()
    return vendor


def test_specialists_catalog_endpoint(client: TestClient):
    """Verifies that all 4 specialist personas are exposed in the catalog."""
    resp = client.get("/api/v1/multi-agent/specialists")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert len(data) == 4
    personas = {item["persona"] for item in data}
    assert AgentPersona.CHIEF_CONTROLLER.value in personas
    assert AgentPersona.RECONCILIATION_SPECIALIST.value in personas
    assert AgentPersona.PROCUREMENT_SPECIALIST.value in personas
    assert AgentPersona.FRAUD_RISK_SPECIALIST.value in personas


def test_reconciliation_specialist_line_math_variance(db_session: Session, sample_vendor: Vendor):
    """Verifies line-item arithmetic mismatch detection (qty * price != total)."""
    doc = make_test_document(db_session, "test_inv_math.pdf")

    invoice = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-MATH-ERR-01",
        vendor_name=sample_vendor.name,
        vendor_id=sample_vendor.id,
        invoice_date=date.today(),
        total_amount=1500.0,
        subtotal=1500.0,
    )
    db_session.add(invoice)
    db_session.flush()

    # Broken line item: 10 * 50.0 should be 500.0, but reported as 1500.0
    line_item = InvoiceLineItem(
        invoice_id=invoice.id,
        line_number=1,
        description="Industrial Turbine Valve",
        quantity=10.0,
        unit_price=50.0,
        line_total=1500.0,
    )
    db_session.add(line_item)
    db_session.commit()

    specialist = ReconciliationSpecialist()
    result = specialist.analyze(db=db_session, invoice_id=invoice.id)

    assert result["persona"] == AgentPersona.RECONCILIATION_SPECIALIST.value
    assert result["risk_score"] > 20.0
    finding_types = [f["finding_type"] for f in result["findings"]]
    assert "LINE_ITEM_ARITHMETIC_MISMATCH" in finding_types
    assert result["financial_impact"] == 1000.0


def test_procurement_specialist_expired_contract(db_session: Session, sample_vendor: Vendor):
    """Verifies detection of expired contract terms."""
    doc_ctr = make_test_document(db_session, "contract_apex.pdf")

    # Expired 60 days ago
    past_date = date.today() - timedelta(days=60)
    contract = ContractDetails(
        document_id=doc_ctr.id,
        contract_title="Apex Master Logistics Agreement",
        contract_number="CTR-APEX-2024",
        parties=json.dumps([sample_vendor.name, "Enterprise Corp"]),
        effective_date=date.today() - timedelta(days=400),
        expiration_date=past_date,
        contract_value=50000.0,
        payment_terms="NET30",
        is_expired=True,
    )
    db_session.add(contract)
    db_session.flush()

    # Invoice submitted today
    doc_inv = make_test_document(db_session, "inv_apex_expired.pdf")

    invoice = InvoiceDetails(
        document_id=doc_inv.id,
        invoice_number="INV-APEX-EXP-01",
        vendor_name=sample_vendor.name,
        vendor_id=sample_vendor.id,
        invoice_date=date.today(),
        total_amount=12000.0,
    )
    db_session.add(invoice)
    db_session.commit()

    specialist = ProcurementSpecialist()
    result = specialist.analyze(db=db_session, invoice_id=invoice.id)

    assert result["persona"] == AgentPersona.PROCUREMENT_SPECIALIST.value
    assert result["risk_score"] >= 30.0
    finding_types = [f["finding_type"] for f in result["findings"]]
    assert "EXPIRED_CONTRACT_TERMS" in finding_types


def test_fraud_risk_specialist_invoice_splitting(db_session: Session, sample_vendor: Vendor):
    """
    Verifies detection of invoice splitting (anti-structuring heuristics):
    Multiple invoices submitted within 14 days just below $10,000 approval limit.
    """
    today = date.today()
    doc1 = make_test_document(db_session, "inv_split_1.pdf")
    doc2 = make_test_document(db_session, "inv_split_2.pdf")
    doc3 = make_test_document(db_session, "inv_split_3.pdf")

    # Invoice 1: $9,800 (below $10,000 threshold)
    inv1 = InvoiceDetails(
        document_id=doc1.id,
        invoice_number="INV-SPLIT-01",
        vendor_name=sample_vendor.name,
        vendor_id=sample_vendor.id,
        invoice_date=today - timedelta(days=3),
        total_amount=9800.0,
    )
    # Invoice 2: $9,750 (below $10,000 threshold)
    inv2 = InvoiceDetails(
        document_id=doc2.id,
        invoice_number="INV-SPLIT-02",
        vendor_name=sample_vendor.name,
        vendor_id=sample_vendor.id,
        invoice_date=today - timedelta(days=1),
        total_amount=9750.0,
    )
    # Invoice 3: $9,900 (current invoice)
    inv3 = InvoiceDetails(
        document_id=doc3.id,
        invoice_number="INV-SPLIT-03",
        vendor_name=sample_vendor.name,
        vendor_id=sample_vendor.id,
        invoice_date=today,
        total_amount=9900.0,
    )
    db_session.add_all([inv1, inv2, inv3])
    db_session.commit()

    specialist = FraudRiskSpecialist(approval_threshold=10000.0, splitting_window_days=14)
    result = specialist.analyze(db=db_session, invoice_id=inv3.id)

    assert result["persona"] == AgentPersona.FRAUD_RISK_SPECIALIST.value
    assert result["risk_score"] >= 50.0
    finding_types = [f["finding_type"] for f in result["findings"]]
    assert "SUSPECTED_INVOICE_SPLITTING" in finding_types
    # Cumulative cluster impact should be $9800 + $9750 + $9900 = $29450
    assert result["financial_impact"] == 29450.0


def test_chief_controller_synthesis(db_session: Session):
    """Verifies Chief Controller weighted risk score and recommendation determination."""
    controller = ChiefControllerAgent()

    # 1. Clean results -> AUTO_APPROVE
    recon_clean = {"findings": [], "risk_score": 5.0, "financial_impact": 0.0}
    proc_clean = {"findings": [], "risk_score": 5.0, "financial_impact": 0.0}
    fraud_clean = {"findings": [], "risk_score": 0.0, "financial_impact": 0.0}

    score, r_level, rec, breakdown, summary, notes = controller.synthesize_executive_assessment(
        recon_clean, proc_clean, fraud_clean
    )
    assert score <= 15.0
    assert r_level == RiskLevel.LOW
    assert rec == RecommendationType.AUTO_APPROVE

    # 2. Fraud splitting detected -> Override to CRITICAL and REJECT_FRAUD
    fraud_critical = {
        "findings": [{
            "finding_type": "SUSPECTED_INVOICE_SPLITTING",
            "severity": "CRITICAL",
            "title": "Invoice Splitting",
            "financial_impact": 25000.0,
        }],
        "risk_score": 75.0,
        "financial_impact": 25000.0,
    }

    score, r_level, rec, breakdown, summary, notes = controller.synthesize_executive_assessment(
        recon_clean, proc_clean, fraud_critical
    )
    assert score >= 85.0
    assert r_level == RiskLevel.CRITICAL
    assert rec == RecommendationType.REJECT_FRAUD


def test_multi_agent_investigate_api(client: TestClient, db_session: Session, auth_headers: dict, sample_vendor: Vendor):
    """End-to-end REST API test for POST /api/v1/multi-agent/investigate."""
    doc = make_test_document(db_session, "test_api_inv.pdf")

    invoice = InvoiceDetails(
        document_id=doc.id,
        invoice_number="INV-API-TEST-01",
        vendor_name=sample_vendor.name,
        vendor_id=sample_vendor.id,
        invoice_date=date.today(),
        total_amount=4500.0,
        po_reference="PO-NOT-EXIST",
    )
    db_session.add(invoice)
    db_session.flush()

    case = APWorkflowCase(
        case_number="CASE-API-TEST-01",
        invoice_id=invoice.id,
        current_state=WorkflowState.RECEIVED,
        total_amount=4500.0,
        currency="USD",
    )
    db_session.add(case)
    db_session.commit()

    payload = {
        "case_id": case.id,
        "document_id": doc.id,
        "invoice_number": invoice.invoice_number,
        "focus_areas": ["RECONCILIATION", "PROCUREMENT", "FRAUD_RISK"],
        "strictness_level": "STANDARD",
    }

    resp = client.post("/api/v1/multi-agent/investigate", json=payload, headers=auth_headers)
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert "session_uuid" in data
    assert data["status"] == "COMPLETED"
    assert data["risk_breakdown"]["reconciliation_risk"] >= 0.0
    assert len(data["findings"]) > 0
    assert len(data["messages"]) > 0

    # Verify session retrieval endpoint
    sess_resp = client.get(f"/api/v1/multi-agent/sessions/{data['session_uuid']}", headers=auth_headers)
    assert sess_resp.status_code == status.HTTP_200_OK
    assert sess_resp.json()["session_uuid"] == data["session_uuid"]

    # Verify case dossier endpoint
    dossier_resp = client.get(f"/api/v1/multi-agent/cases/{case.id}/dossier", headers=auth_headers)
    assert dossier_resp.status_code == status.HTTP_200_OK
    dossier = dossier_resp.json()
    assert dossier["case_id"] == case.id
    assert len(dossier["suggested_action_plan"]) > 0


def test_multi_agent_collaborative_chat(client: TestClient, db_session: Session, auth_headers: dict):
    """Tests interactive multi-agent chat endpoint."""
    chat_payload = {
        "message": "What is the status of invoice splitting on Apex Logistics?",
        "target_persona": "FRAUD_RISK_SPECIALIST",
    }
    resp = client.post("/api/v1/multi-agent/chat", json=chat_payload, headers=auth_headers)
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert data["replying_persona"] == "FRAUD_RISK_SPECIALIST"
    assert "Fraud Intelligence Specialist" in data["message"]
    assert len(data["delegations"]) >= 1
