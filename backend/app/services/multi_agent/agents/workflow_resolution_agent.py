import logging
from typing import Any, Dict, List, Optional

from app.models.ap import FindingSeverity
from app.models.multi_agent import AgentPersona, RecommendationType, RiskLevel
from app.services.multi_agent.agents.base import (
    AgentExecutionResult,
    AgentExecutionStatus,
    BaseSpecialistAgent,
    InvestigationContext,
)

logger = logging.getLogger("enterprise_document_intelligence.agents.workflow_resolution")


class WorkflowResolutionAgent(BaseSpecialistAgent):
    """
    Workflow and Resolution Specialist Agent.
    Aggregates findings from all specialist agents, generates structured follow-up tasks,
    assigns recommended reviewer roles, and drafts communication messages (requiring human approval).
    """

    name = "Workflow & Resolution Agent"
    persona = AgentPersona.WORKFLOW_RESOLUTION_AGENT
    description = (
        "Synthesizes multi-agent investigation findings, creates targeted operational tasks, "
        "determines routing assignments, and prepares draft vendor/internal correspondence."
    )

    def run(self, ctx: InvestigationContext) -> AgentExecutionResult:
        tasks: List[Dict[str, Any]] = []
        draft_messages: List[Dict[str, Any]] = []
        findings: List[Dict[str, Any]] = []

        all_prior_findings: List[Dict[str, Any]] = []
        for agent_name, res in ctx.prior_results.items():
            for f in res.findings:
                f_copy = dict(f)
                f_copy["source_agent"] = agent_name
                all_prior_findings.append(f_copy)

        has_critical = any(f.get("severity") == FindingSeverity.CRITICAL.value for f in all_prior_findings)
        has_error = any(f.get("severity") == FindingSeverity.ERROR.value for f in all_prior_findings)
        has_warning = any(f.get("severity") == FindingSeverity.WARNING.value for f in all_prior_findings)

        # Check for specific conditions to formulate tasks and drafts
        price_variances = [f for f in all_prior_findings if "PRICE_VARIANCE" in f.get("finding_type", "") or "ARITHMETIC" in f.get("finding_type", "")]
        qty_variances = [f for f in all_prior_findings if "QUANTITY_SHORTFALL" in f.get("finding_type", "") or "MISSING_GOODS_RECEIPT" in f.get("finding_type", "")]
        contract_issues = [f for f in all_prior_findings if "EXPIRED_CONTRACT" in f.get("finding_type", "") or "CONTRACT_CAP" in f.get("finding_type", "")]
        fraud_issues = [f for f in all_prior_findings if "DUPLICATE" in f.get("finding_type", "") or "SPLITTING" in f.get("finding_type", "") or "BANK" in f.get("finding_type", "")]

        # Task 1: Price / Arithmetic Discrepancies
        if price_variances:
            tasks.append({
                "task_id": "TASK_PRICE_VARIANCE_APPROVAL",
                "title": "Resolve Price & Arithmetic Discrepancy",
                "assigned_role": "AP_SPECIALIST",
                "priority": "HIGH" if has_error else "MEDIUM",
                "status": "OPEN",
                "description": (
                    f"Investigate {len(price_variances)} unit price / arithmetic variance(s). "
                    "Request revised invoice or credit memo from vendor."
                ),
            })
            # Prepare draft credit note request
            vendor_name = getattr(ctx.vendor, "name", None) or getattr(ctx.invoice, "vendor_name", "Vendor")
            draft_messages.append({
                "message_id": "DRAFT_VENDOR_PRICE_INQUIRY",
                "recipient_type": "EXTERNAL_VENDOR",
                "recipient": getattr(ctx.vendor, "contact_email", None) or "accounts@supplier.com",
                "subject": f"Discrepancy Notice: Invoice #{getattr(ctx.invoice, 'invoice_number', 'N/A')}",
                "body": (
                    f"Dear {vendor_name} Billing Team,\n\n"
                    f"Our automated audit of invoice #{getattr(ctx.invoice, 'invoice_number', 'N/A')} "
                    f"identified a pricing variance against Purchase Order #{getattr(ctx.po, 'po_number', 'on file')}. "
                    "Please provide a revised invoice or issue a credit note for the variance balance.\n\n"
                    "Regards,\nAccounts Payable Department"
                ),
                "requires_human_authorization": True,
                "status": "DRAFT_PENDING_APPROVAL",
            })

        # Task 2: Missing GRN or Quantity Shortfalls
        if qty_variances:
            tasks.append({
                "task_id": "TASK_REQUEST_GRN_VERIFICATION",
                "title": "Warehouse Goods Receipt Verification",
                "assigned_role": "WAREHOUSE_MANAGER",
                "priority": "HIGH",
                "status": "OPEN",
                "description": "Confirm delivery receipt quantities against warehouse receiving logs.",
            })

        # Task 3: Contract Cap or Expiration
        if contract_issues:
            tasks.append({
                "task_id": "TASK_LEGAL_CONTRACT_REVIEW",
                "title": "Legal Contract Validity Review",
                "assigned_role": "LEGAL_COUNSEL",
                "priority": "CRITICAL",
                "status": "OPEN",
                "description": "Assess expired contract terms or contract cap overrun before authorizing payout.",
            })
            draft_messages.append({
                "message_id": "DRAFT_INTERNAL_LEGAL_MEMO",
                "recipient_type": "INTERNAL_LEGAL",
                "recipient": "legal-contracts@enterprise.internal",
                "subject": f"Contract Exception: Invoice #{getattr(ctx.invoice, 'invoice_number', 'N/A')} vs Agreement",
                "body": (
                    f"Legal Counsel,\n\n"
                    f"Invoice #{getattr(ctx.invoice, 'invoice_number', 'N/A')} has been flagged for contract non-compliance. "
                    "Please review the attached contract clauses and authorize extension or hold payment.\n\n"
                    "Internal AP Audit Team"
                ),
                "requires_human_authorization": True,
                "status": "DRAFT_PENDING_APPROVAL",
            })

        # Task 4: Forensic Fraud Escalation
        if fraud_issues:
            tasks.append({
                "task_id": "TASK_FRAUD_INVESTIGATION",
                "title": "Forensic Fraud & Risk Escalation",
                "assigned_role": "INTERNAL_AUDITOR",
                "priority": "CRITICAL",
                "status": "OPEN",
                "description": "High-risk fraud indicators detected (duplicate/splitting/bank mismatch). Hold all disbursements.",
            })

        # Determine Recommendation & Recommended Role
        if fraud_issues or has_critical:
            recommendation = RecommendationType.REJECT_FRAUD
            recommended_role = "INTERNAL_AUDITOR"
        elif contract_issues:
            recommendation = RecommendationType.ESCALATE_LEGAL
            recommended_role = "LEGAL_COUNSEL"
        elif price_variances or qty_variances or has_error or has_warning:
            recommendation = RecommendationType.HUMAN_REVIEW
            recommended_role = "AP_SUPERVISOR" if has_error else "AP_SPECIALIST"
        else:
            recommendation = RecommendationType.AUTO_APPROVE
            recommended_role = "AP_SPECIALIST"

        # Formulate finding
        findings.append({
            "finding_type": "WORKFLOW_RESOLUTION_PLAN",
            "severity": FindingSeverity.CRITICAL.value if fraud_issues else (
                FindingSeverity.ERROR.value if (has_error or contract_issues) else (
                    FindingSeverity.WARNING.value if has_warning else FindingSeverity.INFO.value
                )
            ),
            "title": f"Resolution Plan formulated: {recommendation.value} (Assigned: {recommended_role})",
            "description": (
                f"Generated {len(tasks)} targeted investigation task(s) and {len(draft_messages)} draft message(s). "
                f"Recommended disposition: {recommendation.value} with assignment to {recommended_role}."
            ),
            "confidence": 1.0,
            "financial_impact": 0.0,
            "evidence": {
                "recommendation": recommendation.value,
                "recommended_role": recommended_role,
                "task_count": len(tasks),
                "draft_count": len(draft_messages),
            },
        })

        summary = (
            f"Formulated {len(tasks)} resolution tasks and {len(draft_messages)} draft communication(s). "
            f"Recommended routing: {recommendation.value} -> {recommended_role}."
        )

        return AgentExecutionResult(
            agent_name=self.name,
            persona=self.persona.value,
            status=AgentExecutionStatus.SUCCESS,
            risk_score=0.0,  # Synthesis agent does not generate risk independently
            findings=findings,
            summary=summary,
            evidence=[findings[0]["evidence"]],
            metrics={
                "tasks_generated": len(tasks),
                "draft_messages_generated": len(draft_messages),
                "recommendation": recommendation.value,
                "recommended_role": recommended_role,
            },
            tasks=tasks,
            draft_messages=draft_messages,
            data_sufficiency="SUFFICIENT",
        )
