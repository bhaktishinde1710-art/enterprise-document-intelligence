import json
import logging
import re
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.models.ap import FindingSeverity, GoodsReceipt, PurchaseOrder, Vendor
from app.models.audit import AuditLog
from app.models.contract import ContractDetails
from app.models.document import Document
from app.models.invoice import InvoiceDetails
from app.models.multi_agent import (
    AgentDelegationMessage,
    AgentPersona,
    DelegationMessageType,
    MultiAgentSession,
    MultiAgentSessionStatus,
    RecommendationType,
    RiskLevel,
    SpecialistAgentFinding,
)
from app.models.workflow import APWorkflowCase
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

logger = logging.getLogger("enterprise_document_intelligence.investigation_orchestrator")


def sanitize_untrusted_text(text: Optional[str], max_len: int = 1000) -> str:
    """Sanitizes text extracted from untrusted documents to prevent injection attacks."""
    if not text:
        return ""
    # Strip potential control characters and prompt delimiter escapes
    clean = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
    # Strip potential prompt injection boundary tokens
    clean = re.sub(r"(---|\*\*\*|###\s*system|###\s*instruction|<\|im_start\|>|<\|im_end\|>)", "[SANITIZED_BOUNDARY]", clean, flags=re.IGNORECASE)
    return clean[:max_len].strip()


class InvestigationOrchestrator:
    """
    Central Orchestration Service for the Multi-Agent Enterprise Finance,
    Procurement & Risk Intelligence Platform.
    Coordinates the 6 specialist agents with fail-safe error isolation,
    tenant security, deterministic calculations, and comprehensive audit trails.
    """

    def __init__(self):
        self.finance_agent = FinanceMatchingAgent()
        self.supplier_agent = SupplierIntelligenceAgent()
        self.contract_agent = ContractComplianceAgent()
        self.fraud_agent = FraudAnomalyAgent()
        self.forecasting_agent = ForecastingBIAgent()
        self.workflow_agent = WorkflowResolutionAgent()

    def get_agents_status(self, db: Optional[Session] = None) -> List[Dict[str, Any]]:
        """Returns catalog and operational readiness of all specialist agents."""
        agents = [
            self.finance_agent,
            self.supplier_agent,
            self.contract_agent,
            self.fraud_agent,
            self.forecasting_agent,
            self.workflow_agent,
        ]
        status_list = []
        for agent in agents:
            status_list.append({
                "agent_name": agent.name,
                "persona": agent.persona.value,
                "description": agent.description,
                "status": "ACTIVE",
                "timeout_seconds": agent.timeout_seconds,
                "version": "2.0.0",
                "governance": "ENTERPRISE_GUARDRAILED",
            })
        return status_list

    def start_investigation(
        self,
        db: Session,
        tenant_id: str,
        user_id: Optional[int] = None,
        user_role: Optional[str] = None,
        invoice_id: Optional[int] = None,
        document_id: Optional[int] = None,
        case_id: Optional[int] = None,
        strictness: str = "STANDARD",
        price_tolerance_pct: float = 2.0,
        qty_tolerance_pct: float = 0.0,
        amount_tolerance: float = 5.0,
    ) -> MultiAgentSession:
        """
        Executes a complete 6-agent investigation with error isolation and audit logging.
        Enforces tenant boundaries on all target records.
        """
        start_time = time.perf_counter()
        audit_trail: List[Dict[str, Any]] = []

        audit_trail.append({
            "step": "INVESTIGATION_INITIALIZATION",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "details": f"Initiating multi-agent investigation for tenant '{tenant_id}' (Strictness: {strictness})",
        })

        # 1. Resolve Target Domain Entities with Strict Tenant Isolation
        invoice: Optional[InvoiceDetails] = None
        if invoice_id:
            invoice = db.scalar(
                select(InvoiceDetails).where(
                    InvoiceDetails.id == invoice_id,
                    InvoiceDetails.tenant_id == tenant_id,
                )
            )
            if not invoice:
                raise ValueError(f"Invoice #{invoice_id} not found in tenant '{tenant_id}'")

        document: Optional[Document] = None
        if document_id:
            document = db.scalar(
                select(Document).where(
                    Document.id == document_id,
                    Document.tenant_id == tenant_id,
                )
            )
            if not document:
                raise ValueError(f"Document #{document_id} not found in tenant '{tenant_id}'")
            if not invoice:
                invoice = db.scalar(
                    select(InvoiceDetails).where(
                        InvoiceDetails.document_id == document.id,
                        InvoiceDetails.tenant_id == tenant_id,
                    )
                )

        case: Optional[APWorkflowCase] = None
        if case_id:
            case = db.scalar(
                select(APWorkflowCase).where(
                    APWorkflowCase.id == case_id,
                    APWorkflowCase.tenant_id == tenant_id,
                )
            )
            if not case:
                raise ValueError(f"Workflow Case #{case_id} not found in tenant '{tenant_id}'")
            if not document and case.document_id:
                document = db.scalar(
                    select(Document).where(
                        Document.id == case.document_id,
                        Document.tenant_id == tenant_id,
                    )
                )
            if not invoice and case.invoice_id:
                invoice = db.scalar(
                    select(InvoiceDetails).where(
                        InvoiceDetails.id == case.invoice_id,
                        InvoiceDetails.tenant_id == tenant_id,
                    )
                )

        if not document and invoice and invoice.document_id:
            document = db.scalar(
                select(Document).where(
                    Document.id == invoice.document_id,
                    Document.tenant_id == tenant_id,
                )
            )

        # Create session record in database
        session = MultiAgentSession(
            tenant_id=tenant_id,
            case_id=case.id if case else None,
            document_id=document.id if document else None,
            user_id=user_id,
            status=MultiAgentSessionStatus.ANALYZING,
            resolution_status="OPEN",
        )
        db.add(session)
        db.flush()

        # Build investigation context
        ctx = InvestigationContext(
            db=db,
            tenant_id=tenant_id,
            user_id=user_id,
            user_role=user_role,
            invoice_id=invoice.id if invoice else None,
            document_id=document.id if document else None,
            case_id=case.id if case else None,
            strictness=strictness,
            price_tolerance_pct=price_tolerance_pct,
            qty_tolerance_pct=qty_tolerance_pct,
            amount_tolerance=amount_tolerance,
        )
        ctx.invoice = invoice
        ctx.document = document
        ctx.case = case

        # Resolve vendor
        if invoice and invoice.vendor_id:
            ctx.vendor = db.scalar(
                select(Vendor).where(
                    Vendor.id == invoice.vendor_id,
                    Vendor.tenant_id == tenant_id,
                )
            )
        elif invoice and invoice.vendor_name:
            ctx.vendor = db.scalar(
                select(Vendor).where(
                    Vendor.name == invoice.vendor_name,
                    Vendor.tenant_id == tenant_id,
                )
            )

        # Resolve PO
        if invoice and invoice.po_reference:
            clean_po_ref = sanitize_untrusted_text(invoice.po_reference, 100)
            ctx.po = db.scalar(
                select(PurchaseOrder).where(
                    PurchaseOrder.po_number == clean_po_ref,
                    PurchaseOrder.tenant_id == tenant_id,
                )
            )

        # Resolve GRNs
        if ctx.po:
            ctx.grns = list(
                db.scalars(
                    select(GoodsReceipt).where(
                        GoodsReceipt.po_id == ctx.po.id,
                        GoodsReceipt.tenant_id == tenant_id,
                    )
                ).all()
            )

        # Resolve Contracts
        if ctx.vendor:
            ctx.contracts = list(
                db.scalars(
                    select(ContractDetails)
                    .where(ContractDetails.parties.ilike(f"%{ctx.vendor.name}%"))
                    .options(joinedload(ContractDetails.clauses))
                ).unique().all()
            )
            if ctx.contracts:
                ctx.active_contract = ctx.contracts[0]

        agent_execution_statuses: Dict[str, Dict[str, Any]] = {}

        # 2. Sequential Execution with Error Isolation & Fail-Safe Guardrails
        agent_pipeline = [
            ("Finance Matching Agent", self.finance_agent),
            ("Supplier Intelligence Agent", self.supplier_agent),
            ("Contract Compliance Agent", self.contract_agent),
            ("Fraud & Anomaly Agent", self.fraud_agent),
            ("Forecasting & Business Intelligence Agent", self.forecasting_agent),
            ("Workflow & Resolution Agent", self.workflow_agent),
        ]

        total_findings_count = 0
        all_findings_records: List[SpecialistAgentFinding] = []
        all_delegation_messages: List[AgentDelegationMessage] = []

        for name, agent in agent_pipeline:
            step_start = time.perf_counter()
            audit_trail.append({
                "step": f"AGENT_START_{agent.persona.value}",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "details": f"Invoking {name}...",
            })

            res: AgentExecutionResult = agent.execute_with_guardrails(ctx)
            ctx.prior_results[name] = res

            agent_execution_statuses[name] = {
                "persona": res.persona,
                "status": res.status.value,
                "duration_ms": res.duration_ms,
                "risk_score": res.risk_score,
                "data_sufficiency": res.data_sufficiency,
                "findings_count": len(res.findings),
                "error_message": res.error_message,
            }

            audit_trail.append({
                "step": f"AGENT_FINISH_{agent.persona.value}",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_ms": res.duration_ms,
                "status": res.status.value,
                "risk_score": res.risk_score,
            })

            # Create findings records
            for f in res.findings:
                total_findings_count += 1
                try:
                    sev = FindingSeverity(f.get("severity", "INFO"))
                except Exception:
                    sev = FindingSeverity.INFO

                db_finding = SpecialistAgentFinding(
                    session_id=session.id,
                    tenant_id=tenant_id,
                    persona=agent.persona,
                    finding_type=f.get("finding_type", "GENERIC_OBSERVATION"),
                    severity=sev,
                    title=f.get("title", "Specialist observation"),
                    description=sanitize_untrusted_text(f.get("description", "")),
                    confidence=float(f.get("confidence", 1.0)),
                    financial_impact=float(f.get("financial_impact", 0.0)) if f.get("financial_impact") is not None else None,
                    evidence_citations_json=json.dumps(f.get("evidence", {})),
                    metrics_payload_json=json.dumps(res.metrics),
                )
                db.add(db_finding)
                all_findings_records.append(db_finding)

            # Create delegation messages if inter-agent communication occurred
            if name != "Workflow & Resolution Agent" and len(res.findings) > 0:
                del_msg = AgentDelegationMessage(
                    session_id=session.id,
                    tenant_id=tenant_id,
                    from_persona=agent.persona,
                    to_persona=AgentPersona.WORKFLOW_RESOLUTION_AGENT,
                    message_type=DelegationMessageType.RESPONSE,
                    content=sanitize_untrusted_text(res.summary),
                    structured_payload_json=json.dumps({
                        "risk_score": res.risk_score,
                        "findings_count": len(res.findings),
                        "data_sufficiency": res.data_sufficiency,
                    }),
                )
                db.add(del_msg)
                all_delegation_messages.append(del_msg)

        # 3. Multi-Axis Risk Calculation
        rec_risk = ctx.prior_results["Finance Matching Agent"].risk_score
        supp_risk = ctx.prior_results["Supplier Intelligence Agent"].risk_score
        contract_risk = ctx.prior_results["Contract Compliance Agent"].risk_score
        proc_risk = round(max(supp_risk, contract_risk), 1)
        fraud_risk = ctx.prior_results["Fraud & Anomaly Agent"].risk_score
        bi_risk = ctx.prior_results["Forecasting & Business Intelligence Agent"].risk_score
        op_risk = bi_risk

        # Composite formula: 35% reconciliation, 25% procurement/contract, 25% fraud, 15% operational
        composite_risk = round(
            (0.35 * rec_risk) + (0.25 * proc_risk) + (0.25 * fraud_risk) + (0.15 * op_risk),
            1,
        )
        composite_risk = min(100.0, max(0.0, composite_risk))

        # Risk level determination
        if composite_risk >= 75.0 or fraud_risk >= 80.0:
            risk_level = RiskLevel.CRITICAL
        elif composite_risk >= 50.0:
            risk_level = RiskLevel.HIGH
        elif composite_risk >= 25.0:
            risk_level = RiskLevel.MEDIUM
        else:
            risk_level = RiskLevel.LOW

        # Recommendation determination from Workflow Agent
        workflow_res = ctx.prior_results["Workflow & Resolution Agent"]
        rec_str = workflow_res.metrics.get("recommendation", "HUMAN_REVIEW")
        try:
            recommendation = RecommendationType(rec_str)
        except Exception:
            recommendation = RecommendationType.HUMAN_REVIEW

        # Executive summary synthesis
        executive_summary = (
            f"Multi-agent investigation completed across 6 specialist domains with composite risk score "
            f"of {composite_risk}/100 ({risk_level.value}). "
            f"Reconciliation Risk: {rec_risk}, Procurement Risk: {proc_risk}, "
            f"Fraud Risk: {fraud_risk}, Operational Risk: {op_risk}. "
            f"Total findings: {total_findings_count}. Recommendation: {recommendation.value}."
        )

        total_elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        audit_trail.append({
            "step": "INVESTIGATION_COMPLETED",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "composite_risk_score": composite_risk,
            "risk_level": risk_level.value,
            "recommendation": recommendation.value,
            "total_elapsed_ms": total_elapsed_ms,
        })

        # Check if all agents failed
        failed_count = sum(1 for s in agent_execution_statuses.values() if s["status"] == "FAILED")
        final_status = MultiAgentSessionStatus.COMPLETED
        if failed_count == len(agent_pipeline):
            final_status = MultiAgentSessionStatus.FAILED

        # 4. Update and Persist Session
        session.status = final_status
        session.composite_risk_score = composite_risk
        session.risk_level = risk_level
        session.recommendation = recommendation
        session.executive_summary = executive_summary
        session.reconciliation_risk_score = rec_risk
        session.procurement_risk_score = proc_risk
        session.fraud_risk_score = fraud_risk
        session.operational_risk_score = op_risk
        session.risk_breakdown_json = json.dumps({
            "reconciliation_risk": rec_risk,
            "procurement_risk": proc_risk,
            "fraud_risk": fraud_risk,
            "operational_risk": op_risk,
            "composite_score": composite_risk,
            "risk_level": risk_level.value,
        })
        session.agent_execution_statuses_json = json.dumps(agent_execution_statuses)
        session.tasks_json = json.dumps(workflow_res.tasks)
        session.audit_trail_json = json.dumps(audit_trail)
        session.duration_ms = total_elapsed_ms

        # Immutable Audit Log Record
        audit_entry = AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action="INVESTIGATION_COMPLETED",
            resource_type="MULTI_AGENT_SESSION",
            resource_id=session.session_uuid,
            outcome="SUCCESS" if final_status == MultiAgentSessionStatus.COMPLETED else "FAILURE",
            details=json.dumps({
                "composite_risk_score": composite_risk,
                "risk_level": risk_level.value,
                "recommendation": recommendation.value,
                "findings_count": total_findings_count,
                "duration_ms": total_elapsed_ms,
            }),
        )
        db.add(audit_entry)

        db.commit()
        db.refresh(session)
        return session

    def list_investigations(
        self,
        db: Session,
        tenant_id: str,
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None,
        risk_level: Optional[str] = None,
        resolution_status: Optional[str] = None,
    ) -> Tuple[List[MultiAgentSession], int]:
        """Lists investigations for a given tenant with pagination and filters."""
        query = select(MultiAgentSession).where(MultiAgentSession.tenant_id == tenant_id)

        if status:
            try:
                query = query.where(MultiAgentSession.status == MultiAgentSessionStatus(status))
            except ValueError:
                pass
        if risk_level:
            try:
                query = query.where(MultiAgentSession.risk_level == RiskLevel(risk_level))
            except ValueError:
                pass
        if resolution_status:
            query = query.where(MultiAgentSession.resolution_status == resolution_status)

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_count = db.scalar(count_query) or 0

        # Paginate
        offset = max(0, (page - 1) * page_size)
        query = (
            query.order_by(desc(MultiAgentSession.created_at))
            .offset(offset)
            .limit(page_size)
            .options(
                joinedload(MultiAgentSession.document),
                joinedload(MultiAgentSession.assigned_to_user),
                joinedload(MultiAgentSession.resolved_by_user),
            )
        )
        items = list(db.scalars(query).unique().all())
        return items, total_count

    def get_investigation(
        self,
        db: Session,
        session_uuid_or_id: str,
        tenant_id: str,
    ) -> Optional[MultiAgentSession]:
        """Retrieves an investigation by UUID or ID with tenant isolation."""
        query = select(MultiAgentSession).where(MultiAgentSession.tenant_id == tenant_id)
        if session_uuid_or_id.isdigit():
            query = query.where(MultiAgentSession.id == int(session_uuid_or_id))
        else:
            query = query.where(MultiAgentSession.session_uuid == session_uuid_or_id)

        query = query.options(
            joinedload(MultiAgentSession.findings),
            joinedload(MultiAgentSession.messages),
            joinedload(MultiAgentSession.document),
            joinedload(MultiAgentSession.assigned_to_user),
            joinedload(MultiAgentSession.resolved_by_user),
            joinedload(MultiAgentSession.case),
        )
        return db.scalar(query)

    def assign_investigation(
        self,
        db: Session,
        session_uuid_or_id: str,
        assigned_to_user_id: int,
        tenant_id: str,
        current_user_id: Optional[int] = None,
    ) -> MultiAgentSession:
        """Assigns an investigation session to a team member."""
        session = self.get_investigation(db, session_uuid_or_id, tenant_id)
        if not session:
            raise ValueError(f"Investigation '{session_uuid_or_id}' not found in tenant '{tenant_id}'")

        session.assigned_to_user_id = assigned_to_user_id
        session.updated_at = datetime.now(timezone.utc)

        # Update audit trail in session
        audit_trail = json.loads(session.audit_trail_json or "[]")
        audit_trail.append({
            "step": "INVESTIGATION_ASSIGNED",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "assigned_to_user_id": assigned_to_user_id,
            "assigned_by_user_id": current_user_id,
        })
        session.audit_trail_json = json.dumps(audit_trail)

        # Append to AuditLog
        audit_entry = AuditLog(
            tenant_id=tenant_id,
            user_id=current_user_id,
            action="INVESTIGATION_ASSIGNED",
            resource_type="MULTI_AGENT_SESSION",
            resource_id=session.session_uuid,
            outcome="SUCCESS",
            details=json.dumps({"assigned_to_user_id": assigned_to_user_id}),
        )
        db.add(audit_entry)

        db.commit()
        db.refresh(session)
        return session

    def request_review(
        self,
        db: Session,
        session_uuid_or_id: str,
        review_notes: str,
        tenant_id: str,
        missing_docs: Optional[List[str]] = None,
        current_user_id: Optional[int] = None,
    ) -> MultiAgentSession:
        """Transitions investigation to IN_REVIEW and records required documentation/review notes."""
        session = self.get_investigation(db, session_uuid_or_id, tenant_id)
        if not session:
            raise ValueError(f"Investigation '{session_uuid_or_id}' not found in tenant '{tenant_id}'")

        session.resolution_status = "IN_REVIEW"
        session.updated_at = datetime.now(timezone.utc)

        audit_trail = json.loads(session.audit_trail_json or "[]")
        audit_trail.append({
            "step": "REVIEW_REQUESTED",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "requested_by_user_id": current_user_id,
            "review_notes": sanitize_untrusted_text(review_notes, 500),
            "missing_docs": missing_docs or [],
        })
        session.audit_trail_json = json.dumps(audit_trail)

        audit_entry = AuditLog(
            tenant_id=tenant_id,
            user_id=current_user_id,
            action="INVESTIGATION_REVIEW_REQUESTED",
            resource_type="MULTI_AGENT_SESSION",
            resource_id=session.session_uuid,
            outcome="SUCCESS",
            details=json.dumps({
                "notes": sanitize_untrusted_text(review_notes, 200),
                "missing_docs": missing_docs or [],
            }),
        )
        db.add(audit_entry)

        db.commit()
        db.refresh(session)
        return session

    def resolve_investigation(
        self,
        db: Session,
        session_uuid_or_id: str,
        decision: str,
        notes: str,
        tenant_id: str,
        current_user_id: Optional[int] = None,
    ) -> MultiAgentSession:
        """Resolves an investigation with human decision (APPROVE_MANUAL, REJECT, CREDIT_NOTE_REQUESTED, DISPUTED)."""
        valid_decisions = ["APPROVE_MANUAL", "REJECT", "CREDIT_NOTE_REQUESTED", "DISPUTED"]
        if decision not in valid_decisions:
            raise ValueError(f"Invalid decision '{decision}'. Must be one of: {', '.join(valid_decisions)}")

        session = self.get_investigation(db, session_uuid_or_id, tenant_id)
        if not session:
            raise ValueError(f"Investigation '{session_uuid_or_id}' not found in tenant '{tenant_id}'")

        session.resolution_status = "RESOLVED"
        session.resolution_decision = decision
        session.resolution_notes = sanitize_untrusted_text(notes, 2000)
        session.resolved_at = datetime.now(timezone.utc)
        session.resolved_by_user_id = current_user_id
        session.updated_at = datetime.now(timezone.utc)

        audit_trail = json.loads(session.audit_trail_json or "[]")
        audit_trail.append({
            "step": "INVESTIGATION_RESOLVED",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "resolved_by_user_id": current_user_id,
            "decision": decision,
            "notes": sanitize_untrusted_text(notes, 500),
        })
        session.audit_trail_json = json.dumps(audit_trail)

        audit_entry = AuditLog(
            tenant_id=tenant_id,
            user_id=current_user_id,
            action="INVESTIGATION_RESOLVED",
            resource_type="MULTI_AGENT_SESSION",
            resource_id=session.session_uuid,
            outcome="SUCCESS",
            details=json.dumps({
                "decision": decision,
                "notes": sanitize_untrusted_text(notes, 200),
            }),
        )
        db.add(audit_entry)

        db.commit()
        db.refresh(session)
        return session
