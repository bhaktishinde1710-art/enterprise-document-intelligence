import logging
import re
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.ap import FindingSeverity
from app.models.contract import ContractClause, ContractDetails
from app.models.multi_agent import AgentPersona
from app.services.multi_agent.agents.base import (
    AgentExecutionResult,
    AgentExecutionStatus,
    BaseSpecialistAgent,
    InvestigationContext,
)

logger = logging.getLogger("enterprise_document_intelligence.agents.contract_compliance")


class ContractComplianceAgent(BaseSpecialistAgent):
    """
    Contract Compliance Specialist Agent.
    Audits invoice billing, dates, and amounts against binding legal contracts,
    verifying expiration, commercial caps, early payment discounts, and SLA penalty clauses.
    """

    name = "Contract Compliance Agent"
    persona = AgentPersona.CONTRACT_COMPLIANCE_AGENT
    description = (
        "Validates invoice terms against active legal contracts, distinguishing confirmed mismatches "
        "(expired agreements, cap overruns) from advisory guidance (early payment discounts, SLA clauses)."
    )

    def run(self, ctx: InvestigationContext) -> AgentExecutionResult:
        findings: List[Dict[str, Any]] = []
        evidence_list: List[Dict[str, Any]] = []
        clauses_cited: List[Dict[str, Any]] = []

        invoice = ctx.invoice
        invoice_date = getattr(invoice, "invoice_date", None) or date.today()
        invoice_amount = Decimal(str(getattr(invoice, "total_amount", 0.0) or 0.0))

        # Look for contracts associated with this vendor or tenant
        contracts: List[ContractDetails] = []
        if ctx.active_contract:
            contracts = [ctx.active_contract]
        elif ctx.contracts:
            contracts = ctx.contracts
        else:
            # Query contracts for vendor name or document
            query = select(ContractDetails).options(joinedload(ContractDetails.clauses))
            vendor_name = getattr(ctx.vendor, "name", None) or getattr(invoice, "vendor_name", None)
            if vendor_name:
                query = query.where(ContractDetails.parties.ilike(f"%{vendor_name}%"))
            all_contracts = list(ctx.db.scalars(query).unique().all())
            contracts = all_contracts

        if not contracts:
            return AgentExecutionResult(
                agent_name=self.name,
                persona=self.persona.value,
                status=AgentExecutionStatus.SUCCESS,
                risk_score=10.0,
                summary="No active commercial contract found matching vendor or invoice record.",
                findings=[
                    {
                        "finding_type": "NO_CONTRACT_ON_FILE",
                        "severity": FindingSeverity.INFO.value,
                        "title": "No formal contract agreement registered on file",
                        "description": (
                            "Reconciliation is proceeding on standard Purchase Order terms. "
                            "No master services or supply agreement was identified."
                        ),
                        "confidence": 0.85,
                        "financial_impact": 0.0,
                        "evidence": {"vendor_name": getattr(ctx.vendor, "name", None)},
                    }
                ],
                evidence=[],
                metrics={"contracts_evaluated": 0},
                data_sufficiency="PARTIAL",
            )

        contract = contracts[0]
        ctx.active_contract = contract

        # 1. Contract Expiration Date Verification (Confirmed Mismatch -> ERROR)
        if contract.expiration_date:
            if invoice_date > contract.expiration_date:
                finding = {
                    "finding_type": "EXPIRED_CONTRACT_TERMS",
                    "severity": FindingSeverity.ERROR.value,
                    "title": f"Invoice billed under expired contract #{contract.contract_number or contract.id}",
                    "description": (
                        f"Invoice date {invoice_date.isoformat()} post-dates contract expiration "
                        f"date {contract.expiration_date.isoformat()}. Services/goods billed without valid contractual coverage."
                    ),
                    "confidence": 1.0,
                    "financial_impact": float(invoice_amount),
                    "evidence": {
                        "contract_id": contract.id,
                        "contract_number": contract.contract_number,
                        "contract_title": contract.contract_title,
                        "expiration_date": contract.expiration_date.isoformat(),
                        "invoice_date": invoice_date.isoformat(),
                        "status": "CONFIRMED_MISMATCH",
                    },
                }
                findings.append(finding)
                evidence_list.append(finding["evidence"])
        elif contract.is_expired:
            finding = {
                "finding_type": "EXPIRED_CONTRACT_TERMS",
                "severity": FindingSeverity.ERROR.value,
                "title": f"Contract #{contract.contract_number or contract.id} is flagged EXPIRED",
                "description": "Contract record is designated expired in legal metadata.",
                "confidence": 1.0,
                "financial_impact": float(invoice_amount),
                "evidence": {"contract_id": contract.id, "is_expired": True, "status": "CONFIRMED_MISMATCH"},
            }
            findings.append(finding)
            evidence_list.append(finding["evidence"])

        # 2. Commercial Cap Verification (Confirmed Mismatch -> ERROR)
        if contract.contract_value and contract.contract_value > 0:
            contract_cap = Decimal(str(contract.contract_value))
            if invoice_amount > contract_cap:
                overrun = invoice_amount - contract_cap
                finding = {
                    "finding_type": "CONTRACT_CAP_EXCEEDED",
                    "severity": FindingSeverity.ERROR.value,
                    "title": f"Invoice amount exceeds total contract monetary cap by {float(overrun):.2f}",
                    "description": (
                        f"Invoice total of {float(invoice_amount):.2f} {contract.currency or 'USD'} exceeds maximum authorized "
                        f"contract value of {float(contract_cap):.2f} {contract.currency or 'USD'}."
                    ),
                    "confidence": 1.0,
                    "financial_impact": float(overrun),
                    "evidence": {
                        "contract_id": contract.id,
                        "contract_cap": float(contract_cap),
                        "invoice_total": float(invoice_amount),
                        "overrun": float(overrun),
                        "status": "CONFIRMED_MISMATCH",
                    },
                }
                findings.append(finding)
                evidence_list.append(finding["evidence"])

        # 3. Early Payment Discount Opportunity (Advisory -> INFO)
        payment_terms_text = (contract.payment_terms or "") + " " + (getattr(invoice, "payment_terms", "") or "")
        discount_match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:in|within|\/)?\s*(\d+)\s*(?:days|d)?", payment_terms_text, re.IGNORECASE)
        discount_slash_match = re.search(r"\b(\d+(?:\.\d+)?)\/(\d+)\b", payment_terms_text)
        
        if discount_match:
            discount_pct = float(discount_match.group(1))
            discount_days = int(discount_match.group(2))
        elif discount_slash_match:
            discount_pct = float(discount_slash_match.group(1))
            discount_days = int(discount_slash_match.group(2))
        else:
            discount_pct = None
            discount_days = None

        if discount_pct is not None and discount_days is not None:
            potential_savings = round(float(invoice_amount) * (discount_pct / 100.0), 2)
            finding = {
                "finding_type": "EARLY_PAYMENT_DISCOUNT_AVAILABLE",
                "severity": FindingSeverity.INFO.value,
                "title": f"Early payment discount available: {discount_pct}% within {discount_days} days",
                "description": (
                    f"Contract clause terms provide a {discount_pct}% discount if paid within {discount_days} days. "
                    f"Potential savings realizable: {potential_savings:.2f}."
                ),
                "confidence": 0.95,
                "financial_impact": -potential_savings,  # Positive savings
                "evidence": {
                    "contract_id": contract.id,
                    "discount_percent": discount_pct,
                    "discount_days": discount_days,
                    "potential_savings": potential_savings,
                    "status": "ADVISORY_OPPORTUNITY",
                },
            }
            findings.append(finding)
            evidence_list.append(finding["evidence"])

        # 4. SLA & Penalty Clause Citations (Potential Issue -> WARNING)
        for clause in contract.clauses or []:
            clause_type_upper = (clause.clause_type or "").upper()
            clause_text = clause.clause_text or ""
            is_sla_or_penalty = any(term in clause_type_upper for term in ["SLA", "PENALTY", "LIABILITY", "TERMINATION"]) or any(
                term in clause_text.upper() for term in ["LIQUIDATED DAMAGES", "SERVICE LEVEL", "LATE DELIVERY PENALTY", "INDEMNITY"]
            )
            if is_sla_or_penalty:
                clauses_cited.append({
                    "clause_id": clause.id,
                    "clause_type": clause.clause_type,
                    "snippet": clause_text[:200] + ("..." if len(clause_text) > 200 else ""),
                    "page_number": clause.page_number,
                    "risk_level": clause.risk_level,
                })

                # Check if prior agent found supplier delivery delay
                prior_supplier = ctx.prior_results.get("Supplier Intelligence Agent")
                has_delivery_delay = False
                if prior_supplier:
                    has_delivery_delay = any(f.get("finding_type") == "SUPPLIER_DELIVERY_DELAY_RISK" for f in prior_supplier.findings)

                if has_delivery_delay or "PENALTY" in clause_type_upper or "LIQUIDATED DAMAGES" in clause_text.upper():
                    findings.append({
                        "finding_type": "CONTRACTUAL_SLA_PENALTY_CLAUSE_ACTIVE",
                        "severity": FindingSeverity.WARNING.value,
                        "title": f"Active SLA penalty clause identified: {clause.clause_type}",
                        "description": (
                            f"Contract clause establishes service level or penalty terms: '{clause_text[:150]}...'. "
                            "Assess for potential liquidated damage set-offs prior to payment release."
                        ),
                        "confidence": 0.90,
                        "financial_impact": 0.0,
                        "evidence": {
                            "clause_id": clause.id,
                            "contract_id": contract.id,
                            "clause_type": clause.clause_type,
                            "page_number": clause.page_number,
                            "text_snippet": clause_text[:250],
                            "status": "POTENTIAL_ISSUE",
                        },
                    })
                    evidence_list.append(findings[-1]["evidence"])

        # Empirical risk scoring
        risk_score = 0.0
        for f in findings:
            sev = f["severity"]
            if sev == FindingSeverity.ERROR.value:
                risk_score += 35.0
            elif sev == FindingSeverity.WARNING.value:
                risk_score += 15.0
            elif sev == FindingSeverity.INFO.value:
                risk_score += 0.0
        risk_score = min(100.0, max(0.0, risk_score))

        if not findings:
            findings.append({
                "finding_type": "CONTRACT_TERMS_COMPLIANT",
                "severity": FindingSeverity.INFO.value,
                "title": f"Invoice fully compliant with contract #{contract.contract_number or contract.id}",
                "description": "Invoice dates and monetary totals comply with contractual validity dates and caps.",
                "confidence": 0.95,
                "financial_impact": 0.0,
                "evidence": {"contract_id": contract.id},
            })

        summary = (
            f"Contract compliance evaluated against Contract #{contract.contract_number or contract.id} "
            f"('{contract.contract_title}'). Identified {len(findings)} finding(s) with {len(clauses_cited)} relevant legal clauses."
        )

        return AgentExecutionResult(
            agent_name=self.name,
            persona=self.persona.value,
            status=AgentExecutionStatus.SUCCESS,
            risk_score=round(risk_score, 1),
            findings=findings,
            summary=summary,
            evidence=evidence_list,
            metrics={
                "contract_id": contract.id,
                "contract_number": contract.contract_number,
                "clauses_evaluated": len(contract.clauses or []),
                "clauses_cited_count": len(clauses_cited),
                "is_expired": bool(contract.expiration_date and invoice_date > contract.expiration_date),
            },
            data_sufficiency="SUFFICIENT",
        )
