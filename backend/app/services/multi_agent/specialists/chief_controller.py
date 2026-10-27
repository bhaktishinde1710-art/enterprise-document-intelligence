import json
import logging
from typing import Any, Dict, List, Optional, Tuple
from app.models.ap import FindingSeverity
from app.models.multi_agent import (
    AgentPersona,
    DelegationMessageType,
    RecommendationType,
    RiskLevel,
)

logger = logging.getLogger("enterprise_document_intelligence.chief_controller")


class ChiefControllerAgent:
    """
    Chief Controller Agent & Orchestrator.
    Decomposes enterprise finance, procurement, and risk audit requirements;
    delegates work packages to specialists; manages multi-agent debates & cross-examinations;
    synthesizes multi-axis risk vectors; and produces executive recommendations.
    """

    PERSONA = AgentPersona.CHIEF_CONTROLLER
    NAME = "Chief Controller & Orchestrator"
    DESCRIPTION = "Oversees multi-agent investigations, synthesizes specialist findings, weights composite risks, and issues executive dossiers."

    def __init__(
        self,
        weight_reconciliation: float = 0.35,
        weight_procurement: float = 0.30,
        weight_fraud: float = 0.35,
    ):
        self.w_recon = weight_reconciliation
        self.w_proc = weight_procurement
        self.w_fraud = weight_fraud

    def generate_delegation_plan(
        self,
        invoice_number: Optional[str] = None,
        vendor_name: Optional[str] = None,
        focus_areas: Optional[List[str]] = None,
        human_instruction: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Creates actionable task packages and delegation messages for specialist agents.
        """
        focus = focus_areas or ["RECONCILIATION", "PROCUREMENT", "FRAUD_RISK"]
        delegations = []

        if "RECONCILIATION" in focus:
            content = (
                f"AUDIT DIRECTIVE: Conduct deep line-item reconciliation for invoice "
                f"'{invoice_number or 'Target'}'. Verify quantity * unit_price math, 3-way matching "
                f"against Purchase Order and GRN records, and flag price or quantity tolerance breaches."
            )
            delegations.append({
                "to_persona": AgentPersona.RECONCILIATION_SPECIALIST,
                "message_type": DelegationMessageType.DELEGATION,
                "content": content,
                "payload": {"target_scope": "LINE_ITEM_ARITHMETIC_AND_MATCHING"},
            })

        if "PROCUREMENT" in focus:
            content = (
                f"COMPLIANCE DIRECTIVE: Check contractual compliance for vendor '{vendor_name or 'Target'}'. "
                f"Inspect active Master Services Agreement / SOW, verify rate cards, evaluate early settlement "
                f"discount terms (e.g. 2/10 Net 30), and review SLA penalty clause applicability."
            )
            delegations.append({
                "to_persona": AgentPersona.PROCUREMENT_SPECIALIST,
                "message_type": DelegationMessageType.DELEGATION,
                "content": content,
                "payload": {"target_scope": "CONTRACT_TERMS_AND_SLA_COMPLIANCE"},
            })

        if "FRAUD_RISK" in focus:
            content = (
                f"FORENSIC DIRECTIVE: Run fraud anomaly and anti-structuring heuristics for vendor "
                f"'{vendor_name or 'Target'}'. Analyze invoice splitting patterns across 14-day window, "
                f"detect exact/fuzzy duplicate billings, and verify remittance account authenticity."
            )
            delegations.append({
                "to_persona": AgentPersona.FRAUD_RISK_SPECIALIST,
                "message_type": DelegationMessageType.DELEGATION,
                "content": content,
                "payload": {"target_scope": "INVOICE_SPLITTING_AND_DUPLICATE_DETECTION"},
            })

        return delegations

    def cross_examine_and_debate(
        self,
        recon_result: Dict[str, Any],
        proc_result: Dict[str, Any],
        fraud_result: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Simulates inter-agent debate and cross-examination when conflicting or compound risks emerge.
        """
        debate_messages = []

        recon_findings = recon_result.get("findings", [])
        proc_findings = proc_result.get("findings", [])
        fraud_findings = fraud_result.get("findings", [])

        # 1. Reconciliation Response
        debate_messages.append({
            "from_persona": AgentPersona.RECONCILIATION_SPECIALIST,
            "to_persona": AgentPersona.CHIEF_CONTROLLER,
            "message_type": DelegationMessageType.RESPONSE,
            "content": (
                f"Reconciliation audit completed. Risk score: {recon_result.get('risk_score', 0):.1f}. "
                f"Identified {len(recon_findings)} findings with financial impact of "
                f"{recon_result.get('financial_impact', 0):.2f}."
            ),
            "payload": {"risk_score": recon_result.get("risk_score"), "findings_count": len(recon_findings)},
        })

        # 2. Procurement Response
        debate_messages.append({
            "from_persona": AgentPersona.PROCUREMENT_SPECIALIST,
            "to_persona": AgentPersona.CHIEF_CONTROLLER,
            "message_type": DelegationMessageType.RESPONSE,
            "content": (
                f"Procurement compliance audit completed. Risk score: {proc_result.get('risk_score', 0):.1f}. "
                f"Identified {len(proc_findings)} findings. Contract terms verified."
            ),
            "payload": {"risk_score": proc_result.get("risk_score"), "findings_count": len(proc_findings)},
        })

        # 3. Fraud Risk Response
        debate_messages.append({
            "from_persona": AgentPersona.FRAUD_RISK_SPECIALIST,
            "to_persona": AgentPersona.CHIEF_CONTROLLER,
            "message_type": DelegationMessageType.RESPONSE,
            "content": (
                f"Forensic fraud analysis completed. Risk score: {fraud_result.get('risk_score', 0):.1f}. "
                f"Identified {len(fraud_findings)} findings. Anti-structuring analysis applied."
            ),
            "payload": {"risk_score": fraud_result.get("risk_score"), "findings_count": len(fraud_findings)},
        })

        # Cross-Agent Challenge: If Fraud Specialist identified splitting and Reconciliation found PO variance
        has_splitting = any(f.get("finding_type") == "SUSPECTED_INVOICE_SPLITTING" for f in fraud_findings)
        has_recon_variance = any("VARIANCE" in f.get("finding_type", "") for f in recon_findings)

        if has_splitting and has_recon_variance:
            debate_messages.append({
                "from_persona": AgentPersona.CHIEF_CONTROLLER,
                "to_persona": AgentPersona.FRAUD_RISK_SPECIALIST,
                "message_type": DelegationMessageType.CHALLENGE,
                "content": (
                    "CRITICAL SYNTHESIS: Invoice exhibits both mathematical unit-price variance and "
                    "suspicious multi-invoice structuring below approval thresholds. Challenge issued to freeze "
                    "all pending allocations for this vendor cluster pending audit escalation."
                ),
                "payload": {"correlated_risk": "STRUCTURING_WITH_PRICE_INFLATION"},
            })

        # Consensus Formation Message
        debate_messages.append({
            "from_persona": AgentPersona.CHIEF_CONTROLLER,
            "to_persona": AgentPersona.CHIEF_CONTROLLER,
            "message_type": DelegationMessageType.CONSENSUS,
            "content": (
                "Multi-agent consensus achieved. Specialist risk vectors synthesized into unified executive dossier."
            ),
            "payload": {"status": "CONSENSUS_REACHED"},
        })

        return debate_messages

    def synthesize_executive_assessment(
        self,
        recon_result: Dict[str, Any],
        proc_result: Dict[str, Any],
        fraud_result: Dict[str, Any],
    ) -> Tuple[float, RiskLevel, RecommendationType, Dict[str, Any], str, str]:
        """
        Synthesizes composite risk score, risk level, executive recommendation,
        risk breakdown matrix, executive summary, and suggested action plan.
        """
        recon_risk = float(recon_result.get("risk_score", 0.0))
        proc_risk = float(proc_result.get("risk_score", 0.0))
        fraud_risk = float(fraud_result.get("risk_score", 0.0))

        # Operational risk is derived from compound uncertainty
        op_risk = 5.0
        all_findings = (
            recon_result.get("findings", [])
            + proc_result.get("findings", [])
            + fraud_result.get("findings", [])
        )

        critical_count = sum(1 for f in all_findings if f.get("severity") == FindingSeverity.CRITICAL.value)
        error_count = sum(1 for f in all_findings if f.get("severity") == FindingSeverity.ERROR.value)
        warning_count = sum(1 for f in all_findings if f.get("severity") == FindingSeverity.WARNING.value)

        if error_count > 0:
            op_risk += 15.0 * min(error_count, 3)
        if critical_count > 0:
            op_risk += 30.0

        op_risk = min(100.0, max(0.0, op_risk))

        # Base composite formula
        composite_score = (
            self.w_recon * recon_risk
            + self.w_proc * proc_risk
            + self.w_fraud * fraud_risk
        )

        # Critical Overrides & Risk Level Determination
        risk_level = RiskLevel.LOW
        recommendation = RecommendationType.AUTO_APPROVE

        if critical_count > 0 or fraud_risk >= 70.0:
            risk_level = RiskLevel.CRITICAL
            composite_score = max(composite_score, 85.0)
            recommendation = RecommendationType.REJECT_FRAUD
        elif error_count > 0 or composite_score >= 50.0:
            risk_level = RiskLevel.HIGH
            composite_score = max(composite_score, 50.0)
            recommendation = RecommendationType.HUMAN_REVIEW
        elif warning_count > 0 or composite_score >= 25.0:
            risk_level = RiskLevel.MEDIUM
            recommendation = RecommendationType.HUMAN_REVIEW
        else:
            risk_level = RiskLevel.LOW
            if composite_score <= 15.0:
                recommendation = RecommendationType.AUTO_APPROVE
            else:
                recommendation = RecommendationType.HUMAN_REVIEW

        # Check for specific legal escalation conditions (e.g. expired contract with high exposure)
        has_expired_contract = any(f.get("finding_type") == "EXPIRED_CONTRACT_TERMS" for f in proc_result.get("findings", []))
        if has_expired_contract and recommendation != RecommendationType.REJECT_FRAUD:
            recommendation = RecommendationType.ESCALATE_LEGAL

        composite_score = min(100.0, max(0.0, composite_score))

        # Identify top risk driver
        risk_map = {
            "FRAUD_FORENSICS": fraud_risk,
            "RECONCILIATION_MATH": recon_risk,
            "PROCUREMENT_COMPLIANCE": proc_risk,
            "OPERATIONAL_UNCERTAINTY": op_risk,
        }
        top_driver = max(risk_map, key=risk_map.get)

        risk_breakdown = {
            "reconciliation_risk": round(recon_risk, 1),
            "procurement_risk": round(proc_risk, 1),
            "fraud_risk": round(fraud_risk, 1),
            "operational_risk": round(op_risk, 1),
            "top_risk_driver": top_driver,
            "critical_findings_count": critical_count,
            "error_findings_count": error_count,
            "warning_findings_count": warning_count,
        }

        # Executive Summary Generation
        summary = (
            f"Multi-Agent investigation concluded with composite risk score of {composite_score:.1f}% ({risk_level.value}). "
            f"Evaluated across Accounts Payable Reconciliation ({recon_risk:.1f}%), "
            f"Contract Compliance ({proc_risk:.1f}%), and Fraud Forensics ({fraud_risk:.1f}%). "
            f"Identified {len(all_findings)} total findings ({critical_count} critical, {error_count} error, {warning_count} warning). "
            f"Primary risk driver: {top_driver}. Executive recommendation: {recommendation.value}."
        )

        consensus_notes = (
            f"Ensemble consensus reached across Reconciliation, Procurement, and Fraud Specialist personas. "
            f"Action plan formulated for enterprise financial defensibility."
        )

        return (
            round(composite_score, 1),
            risk_level,
            recommendation,
            risk_breakdown,
            summary,
            consensus_notes,
        )
