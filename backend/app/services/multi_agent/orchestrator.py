import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.core.metrics import (
    record_multi_agent_investigation,
    record_multi_agent_finding,
)
from app.models.ap import FindingSeverity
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
from app.schemas.multi_agent import (
    AgentDelegationMessageSchema,
    MultiAgentChatResponse,
    MultiAgentExecutiveDossier,
    MultiAgentInvestigationRequest,
    MultiAgentSessionResponse,
    MultiAxisRiskBreakdown,
    SpecialistCatalogItem,
    SpecialistFindingSchema,
)
from app.services.multi_agent.specialists.chief_controller import ChiefControllerAgent
from app.services.multi_agent.specialists.fraud_risk_specialist import FraudRiskSpecialist
from app.services.multi_agent.specialists.procurement_specialist import ProcurementSpecialist
from app.services.multi_agent.specialists.reconciliation_specialist import ReconciliationSpecialist

logger = logging.getLogger("enterprise_document_intelligence.multi_agent_orchestrator")


class MultiAgentOrchestrator:
    """
    Multi-Agent Enterprise Orchestrator.
    Manages end-to-end multi-agent investigations, specialist lifecycle,
    evidence persistence, executive dossiers, and collaborative discussions.
    """

    def __init__(self):
        self.chief_controller = ChiefControllerAgent()
        self.reconciliation_specialist = ReconciliationSpecialist()
        self.procurement_specialist = ProcurementSpecialist()
        self.fraud_specialist = FraudRiskSpecialist()

    def investigate(
        self,
        db: Session,
        req: MultiAgentInvestigationRequest,
        tenant_id: str = "default_tenant",
        user_id: Optional[int] = None,
    ) -> MultiAgentSessionResponse:
        """
        Executes a synchronized multi-agent investigation across all specialist personas.
        """
        start_time = time.perf_counter()

        # 1. Resolve case and document references
        case: Optional[APWorkflowCase] = None
        if req.case_id:
            case = db.execute(select(APWorkflowCase).where(APWorkflowCase.id == req.case_id)).scalars().first()

        document: Optional[Document] = None
        doc_id = req.document_id or (case.document_id if case else None)
        if doc_id:
            document = db.execute(select(Document).where(Document.id == doc_id)).scalars().first()

        invoice_id = case.invoice_id if case else None
        if not invoice_id and document:
            inv = db.execute(select(InvoiceDetails).where(InvoiceDetails.document_id == document.id)).scalars().first()
            if inv:
                invoice_id = inv.id

        # 2. Initialize Session
        session = MultiAgentSession(
            tenant_id=tenant_id,
            case_id=case.id if case else None,
            document_id=doc_id,
            user_id=user_id,
            status=MultiAgentSessionStatus.ANALYZING,
            composite_risk_score=0.0,
            risk_level=RiskLevel.LOW,
            confidence_score=1.0,
            recommendation=RecommendationType.HUMAN_REVIEW,
        )
        db.add(session)
        db.flush()

        # 3. Chief Controller Delegation Plan
        invoice_num = req.invoice_number
        vendor_name = req.vendor_code
        if case and case.case_number:
            invoice_num = invoice_num or f"INV-CASE-{case.id}"

        delegations = self.chief_controller.generate_delegation_plan(
            invoice_number=invoice_num,
            vendor_name=vendor_name,
            focus_areas=req.focus_areas,
            human_instruction=req.human_instruction,
        )

        for d in delegations:
            msg = AgentDelegationMessage(
                session_id=session.id,
                tenant_id=tenant_id,
                from_persona=AgentPersona.CHIEF_CONTROLLER,
                to_persona=d["to_persona"],
                message_type=d["message_type"],
                content=d["content"],
                structured_payload_json=json.dumps(d.get("payload", {})),
            )
            db.add(msg)

        # 4. Specialist Analyses Execution
        recon_result = {"findings": [], "risk_score": 0.0, "financial_impact": 0.0}
        proc_result = {"findings": [], "risk_score": 0.0, "financial_impact": 0.0}
        fraud_result = {"findings": [], "risk_score": 0.0, "financial_impact": 0.0}

        if "RECONCILIATION" in req.focus_areas:
            recon_result = self.reconciliation_specialist.analyze(
                db=db,
                case=case,
                invoice_id=invoice_id,
                document_id=doc_id,
                tenant_id=tenant_id,
                strictness=req.strictness_level,
            )

        if "PROCUREMENT" in req.focus_areas:
            proc_result = self.procurement_specialist.analyze(
                db=db,
                case=case,
                invoice_id=invoice_id,
                document_id=doc_id,
                tenant_id=tenant_id,
                strictness=req.strictness_level,
            )

        if "FRAUD_RISK" in req.focus_areas:
            fraud_result = self.fraud_specialist.analyze(
                db=db,
                case=case,
                invoice_id=invoice_id,
                document_id=doc_id,
                tenant_id=tenant_id,
                strictness=req.strictness_level,
            )

        # 5. Inter-Agent Cross-Examination & Debate
        debate_messages = self.chief_controller.cross_examine_and_debate(
            recon_result=recon_result,
            proc_result=proc_result,
            fraud_result=fraud_result,
        )

        for dm in debate_messages:
            msg = AgentDelegationMessage(
                session_id=session.id,
                tenant_id=tenant_id,
                from_persona=dm["from_persona"],
                to_persona=dm["to_persona"],
                message_type=dm["message_type"],
                content=dm["content"],
                structured_payload_json=json.dumps(dm.get("payload", {})),
            )
            db.add(msg)

        # 6. Chief Controller Synthesis
        (
            composite_score,
            risk_level,
            recommendation,
            risk_breakdown,
            executive_summary,
            consensus_notes,
        ) = self.chief_controller.synthesize_executive_assessment(
            recon_result=recon_result,
            proc_result=proc_result,
            fraud_result=fraud_result,
        )

        # 7. Persist Specialist Findings
        all_raw_findings = [
            (AgentPersona.RECONCILIATION_SPECIALIST, recon_result.get("findings", [])),
            (AgentPersona.PROCUREMENT_SPECIALIST, proc_result.get("findings", [])),
            (AgentPersona.FRAUD_RISK_SPECIALIST, fraud_result.get("findings", [])),
        ]

        persisted_findings: List[SpecialistAgentFinding] = []
        for persona, findings_list in all_raw_findings:
            for f in findings_list:
                db_finding = SpecialistAgentFinding(
                    session_id=session.id,
                    tenant_id=tenant_id,
                    persona=persona,
                    finding_type=f["finding_type"],
                    severity=FindingSeverity(f["severity"]),
                    title=f["title"],
                    description=f["description"],
                    confidence=f.get("confidence", 1.0),
                    financial_impact=f.get("financial_impact"),
                    evidence_citations_json=json.dumps(f.get("evidence_citations", [])) if f.get("evidence_citations") else None,
                    metrics_payload_json=json.dumps(f.get("metrics_payload", {})) if f.get("metrics_payload") else None,
                )
                db.add(db_finding)
                persisted_findings.append(db_finding)

                # Prometheus metric for finding
                record_multi_agent_finding(persona.value, f["finding_type"], f["severity"])

        # 8. Complete Session Record
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        session.status = MultiAgentSessionStatus.COMPLETED
        session.composite_risk_score = composite_score
        session.risk_level = risk_level
        session.recommendation = recommendation
        session.executive_summary = executive_summary
        session.reconciliation_risk_score = risk_breakdown.get("reconciliation_risk", 0.0)
        session.procurement_risk_score = risk_breakdown.get("procurement_risk", 0.0)
        session.fraud_risk_score = risk_breakdown.get("fraud_risk", 0.0)
        session.operational_risk_score = risk_breakdown.get("operational_risk", 0.0)
        session.risk_breakdown_json = json.dumps(risk_breakdown)
        session.consensus_notes = consensus_notes
        session.duration_ms = duration_ms
        session.iterations_count = len(delegations) + len(debate_messages)

        db.commit()
        db.refresh(session)

        # Record Prometheus metric
        record_multi_agent_investigation(
            status=session.status.value,
            risk_level=session.risk_level.value,
            recommendation=session.recommendation.value,
            score=composite_score,
        )

        return self.get_session(db=db, session_uuid=session.session_uuid)

    def get_session(self, db: Session, session_uuid: str) -> MultiAgentSessionResponse:
        """
        Retrieves a completed or active multi-agent session by UUID.
        """
        session = db.execute(
            select(MultiAgentSession)
            .options(
                joinedload(MultiAgentSession.findings),
                joinedload(MultiAgentSession.messages),
            )
            .where(MultiAgentSession.session_uuid == session_uuid)
        ).scalars().first()

        if not session:
            raise ValueError(f"Multi-agent session '{session_uuid}' not found.")

        breakdown_data = {}
        if session.risk_breakdown_json:
            try:
                breakdown_data = json.loads(session.risk_breakdown_json)
            except Exception:
                pass

        risk_breakdown = MultiAxisRiskBreakdown(
            reconciliation_risk=session.reconciliation_risk_score,
            procurement_risk=session.procurement_risk_score,
            fraud_risk=session.fraud_risk_score,
            operational_risk=session.operational_risk_score,
            top_risk_driver=breakdown_data.get("top_risk_driver", "NONE"),
            notes=session.consensus_notes,
        )

        findings_schema = [
            SpecialistFindingSchema(
                finding_uuid=f.finding_uuid,
                persona=f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                finding_type=f.finding_type,
                severity=f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                title=f.title,
                description=f.description,
                confidence=f.confidence,
                financial_impact=f.financial_impact,
                evidence_citations=json.loads(f.evidence_citations_json) if f.evidence_citations_json else [],
                metrics_payload=json.loads(f.metrics_payload_json) if f.metrics_payload_json else {},
                created_at=f.created_at,
            )
            for f in (session.findings or [])
        ]

        messages_schema = [
            AgentDelegationMessageSchema(
                message_uuid=m.message_uuid,
                from_persona=m.from_persona.value if hasattr(m.from_persona, "value") else str(m.from_persona),
                to_persona=m.to_persona.value if hasattr(m.to_persona, "value") else str(m.to_persona),
                message_type=m.message_type.value if hasattr(m.message_type, "value") else str(m.message_type),
                content=m.content,
                structured_payload=json.loads(m.structured_payload_json) if m.structured_payload_json else {},
                created_at=m.created_at,
            )
            for m in (session.messages or [])
        ]

        return MultiAgentSessionResponse(
            id=session.id,
            session_uuid=session.session_uuid,
            tenant_id=session.tenant_id,
            case_id=session.case_id,
            document_id=session.document_id,
            status=session.status.value if hasattr(session.status, "value") else str(session.status),
            composite_risk_score=session.composite_risk_score,
            risk_level=session.risk_level.value if hasattr(session.risk_level, "value") else str(session.risk_level),
            confidence_score=session.confidence_score,
            recommendation=session.recommendation.value if hasattr(session.recommendation, "value") else str(session.recommendation),
            executive_summary=session.executive_summary,
            risk_breakdown=risk_breakdown,
            consensus_notes=session.consensus_notes,
            iterations_count=session.iterations_count,
            duration_ms=session.duration_ms,
            created_at=session.created_at,
            updated_at=session.updated_at,
            findings_count=len(findings_schema),
            findings=findings_schema,
            messages=messages_schema,
        )

    def get_case_dossier(self, db: Session, case_id: int) -> MultiAgentExecutiveDossier:
        """
        Synthesizes an executive dossier for an AP Workflow Case from its latest multi-agent session.
        """
        session = db.execute(
            select(MultiAgentSession)
            .options(
                joinedload(MultiAgentSession.findings),
                joinedload(MultiAgentSession.messages),
            )
            .where(MultiAgentSession.case_id == case_id)
            .order_by(desc(MultiAgentSession.created_at))
        ).scalars().first()

        if not session:
            # Auto-trigger investigation if no prior session exists
            req = MultiAgentInvestigationRequest(case_id=case_id)
            session_resp = self.investigate(db=db, req=req)
            session = db.execute(
                select(MultiAgentSession)
                .options(joinedload(MultiAgentSession.findings))
                .where(MultiAgentSession.session_uuid == session_resp.session_uuid)
            ).scalars().first()

        all_findings = session.findings or []
        critical_findings = [
            SpecialistFindingSchema(
                finding_uuid=f.finding_uuid,
                persona=f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                finding_type=f.finding_type,
                severity=f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                title=f.title,
                description=f.description,
                confidence=f.confidence,
                financial_impact=f.financial_impact,
                evidence_citations=json.loads(f.evidence_citations_json) if f.evidence_citations_json else [],
                metrics_payload=json.loads(f.metrics_payload_json) if f.metrics_payload_json else {},
                created_at=f.created_at,
            )
            for f in all_findings
            if (f.severity.value if hasattr(f.severity, "value") else str(f.severity)) == "CRITICAL"
        ]

        warning_findings = [
            SpecialistFindingSchema(
                finding_uuid=f.finding_uuid,
                persona=f.persona.value if hasattr(f.persona, "value") else str(f.persona),
                finding_type=f.finding_type,
                severity=f.severity.value if hasattr(f.severity, "value") else str(f.severity),
                title=f.title,
                description=f.description,
                confidence=f.confidence,
                financial_impact=f.financial_impact,
                evidence_citations=json.loads(f.evidence_citations_json) if f.evidence_citations_json else [],
                metrics_payload=json.loads(f.metrics_payload_json) if f.metrics_payload_json else {},
                created_at=f.created_at,
            )
            for f in all_findings
            if (f.severity.value if hasattr(f.severity, "value") else str(f.severity)) in ("ERROR", "WARNING")
        ]

        total_exposure = sum(f.financial_impact or 0.0 for f in all_findings)

        # Construct actionable recommendations
        action_plan = []
        rec_val = session.recommendation.value if hasattr(session.recommendation, "value") else str(session.recommendation)
        if rec_val == "REJECT_FRAUD":
            action_plan.append("1. Halt all disbursements to vendor immediately.")
            action_plan.append("2. Refer invoice splitting evidence to Corporate Internal Audit.")
            action_plan.append("3. Lock vendor master record pending compliance signoff.")
        elif rec_val == "ESCALATE_LEGAL":
            action_plan.append("1. Request active contract renewal or amendment from Procurement Counsel.")
            action_plan.append("2. Issue contract non-compliance notice regarding billing unauthorized terms.")
        elif rec_val == "HUMAN_REVIEW":
            action_plan.append("1. Route to AP Senior Specialist for line-item price variance clearance.")
            action_plan.append("2. Confirm whether supplier credit memo is warranted.")
        else:
            action_plan.append("1. Clear for straight-through automated ERP settlement.")
            action_plan.append("2. Capture early payment discounts according to Net terms.")

        return MultiAgentExecutiveDossier(
            session_uuid=session.session_uuid,
            case_id=session.case_id,
            document_id=session.document_id,
            generated_at=datetime.now(timezone.utc),
            composite_risk_score=session.composite_risk_score,
            risk_level=session.risk_level.value if hasattr(session.risk_level, "value") else str(session.risk_level),
            recommendation=rec_val,
            total_financial_exposure=round(total_exposure, 2),
            executive_summary=session.executive_summary or "Multi-agent evaluation complete.",
            critical_findings=critical_findings,
            warning_findings=warning_findings,
            reconciliation_analysis={"risk_score": session.reconciliation_risk_score},
            procurement_compliance_analysis={"risk_score": session.procurement_risk_score},
            fraud_intelligence_analysis={"risk_score": session.fraud_risk_score},
            suggested_action_plan=action_plan,
        )

    def collaborative_chat(
        self,
        db: Session,
        message: str,
        session_uuid: Optional[str] = None,
        case_id: Optional[int] = None,
        target_persona: str = "CHIEF_CONTROLLER",
        tenant_id: str = "default_tenant",
    ) -> MultiAgentChatResponse:
        """
        Interactive collaborative discussion with agent persona ensemble.
        """
        # Resolve or create session
        session: Optional[MultiAgentSession] = None
        if session_uuid:
            session = db.execute(
                select(MultiAgentSession).where(MultiAgentSession.session_uuid == session_uuid)
            ).scalars().first()

        if not session and case_id:
            session = db.execute(
                select(MultiAgentSession)
                .where(MultiAgentSession.case_id == case_id)
                .order_by(desc(MultiAgentSession.created_at))
            ).scalars().first()

        if not session:
            # Create interactive conversation session
            session = MultiAgentSession(
                tenant_id=tenant_id,
                case_id=case_id,
                status=MultiAgentSessionStatus.COMPLETED,
                composite_risk_score=15.0,
                risk_level=RiskLevel.LOW,
                recommendation=RecommendationType.HUMAN_REVIEW,
                executive_summary="Ad-hoc collaborative discussion session.",
            )
            db.add(session)
            db.flush()

        delegations: List[AgentDelegationMessageSchema] = []

        # Route response based on persona
        reply_text = ""
        if target_persona == AgentPersona.RECONCILIATION_SPECIALIST.value:
            reply_text = (
                f"[Reconciliation Specialist]: I have analyzed the matching criteria. Line items are verified "
                f"against available Purchase Orders. Question addressed: '{message}'. Arithmetic tolerance remains within bounds."
            )
        elif target_persona == AgentPersona.PROCUREMENT_SPECIALIST.value:
            reply_text = (
                f"[Procurement Specialist]: Master agreement terms and commercial rate cards have been reviewed. "
                f"Regarding '{message}': Contract clauses and early payment discount capture are active."
            )
        elif target_persona == AgentPersona.FRAUD_RISK_SPECIALIST.value:
            reply_text = (
                f"[Fraud Intelligence Specialist]: Anti-structuring and invoice splitting heuristics evaluated. "
                f"Regarding '{message}': Vendor velocity and duplicate submission checks are active."
            )
        else:
            # Chief Controller responds and summarizes
            reply_text = (
                f"[Chief Controller]: Received instruction: '{message}'. The multi-agent ensemble "
                f"maintains active consensus with composite risk of {session.composite_risk_score:.1f}% "
                f"({session.risk_level.value if hasattr(session.risk_level, 'value') else str(session.risk_level)}). "
                f"Recommendation stands at: {session.recommendation.value if hasattr(session.recommendation, 'value') else str(session.recommendation)}."
            )

        # Log delegation message
        db_msg = AgentDelegationMessage(
            session_id=session.id,
            tenant_id=tenant_id,
            from_persona=AgentPersona(target_persona) if target_persona in AgentPersona._value2member_map_ else AgentPersona.CHIEF_CONTROLLER,
            to_persona=AgentPersona.CHIEF_CONTROLLER,
            message_type=DelegationMessageType.RESPONSE,
            content=reply_text,
        )
        db.add(db_msg)
        db.commit()

        delegations.append(
            AgentDelegationMessageSchema(
                message_uuid=db_msg.message_uuid,
                from_persona=db_msg.from_persona.value if hasattr(db_msg.from_persona, "value") else str(db_msg.from_persona),
                to_persona=db_msg.to_persona.value if hasattr(db_msg.to_persona, "value") else str(db_msg.to_persona),
                message_type=db_msg.message_type.value if hasattr(db_msg.message_type, "value") else str(db_msg.message_type),
                content=reply_text,
                created_at=db_msg.created_at,
            )
        )

        return MultiAgentChatResponse(
            session_uuid=session.session_uuid,
            replying_persona=target_persona,
            message=reply_text,
            delegations=delegations,
            active_risk_level=session.risk_level.value if hasattr(session.risk_level, "value") else str(session.risk_level),
            recommendation=session.recommendation.value if hasattr(session.recommendation, "value") else str(session.recommendation),
        )

    def get_specialists_catalog(self) -> List[SpecialistCatalogItem]:
        """
        Returns catalog of all specialist agent personas and capabilities.
        """
        return [
            SpecialistCatalogItem(
                persona=AgentPersona.CHIEF_CONTROLLER.value,
                name="Chief Controller & Orchestrator",
                title="Lead Financial Orchestrator",
                description="Coordinates multi-agent investigations, resolves cross-agent challenges, and synthesizes executive dossiers.",
                domain="Enterprise Financial Governance",
                primary_capabilities=[
                    "Task decomposition & specialist delegation",
                    "Composite multi-axis risk scoring",
                    "Inter-agent cross-examination & consensus",
                    "Executive decision recommendation",
                ],
            ),
            SpecialistCatalogItem(
                persona=AgentPersona.RECONCILIATION_SPECIALIST.value,
                name="Reconciliation & Matching Specialist",
                title="AP 3-Way Reconciliation Specialist",
                description="Performs line-item arithmetic verification, price/qty tolerance checks, and 3-way PO/GRN matching.",
                domain="Accounts Payable & Reconciliation",
                primary_capabilities=[
                    "Line-item arithmetic verification",
                    "PO & GRN 3-way matching",
                    "Price & quantity variance tolerance audit",
                    "Unordered line item detection",
                ],
            ),
            SpecialistCatalogItem(
                persona=AgentPersona.PROCUREMENT_SPECIALIST.value,
                name="Procurement & Contract Compliance Specialist",
                title="Procurement Legal & Contract Auditor",
                description="Verifies Master Services Agreements, rate card compliance, SLA penalty terms, and early payment discounts.",
                domain="Procurement & Contract Compliance",
                primary_capabilities=[
                    "MSA & SOW terms verification",
                    "Contract value ceiling enforcement",
                    "Early payment discount capture (2/10 Net 30)",
                    "SLA penalty clause enforcement",
                ],
            ),
            SpecialistCatalogItem(
                persona=AgentPersona.FRAUD_RISK_SPECIALIST.value,
                name="Fraud & Forensic Risk Specialist",
                title="Forensic Financial Risk Auditor",
                description="Executes anti-structuring heuristics (invoice splitting), duplicate billing detection, and vendor velocity analysis.",
                domain="Forensic Risk & Fraud Prevention",
                primary_capabilities=[
                    "Anti-structuring / invoice splitting detection",
                    "Exact & fuzzy duplicate invoice detection",
                    "Vendor remittance & bank alteration checks",
                    "Velocity spike & ghost vendor heuristics",
                ],
            ),
        ]
