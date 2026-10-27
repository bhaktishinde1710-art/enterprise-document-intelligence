import json
import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ap import FindingSeverity, Vendor
from app.models.contract import ContractClause, ContractDetails
from app.models.invoice import InvoiceDetails
from app.models.multi_agent import AgentPersona
from app.models.workflow import APWorkflowCase

logger = logging.getLogger("enterprise_document_intelligence.procurement_specialist")


class ProcurementSpecialist:
    """
    Procurement & Contract Compliance Specialist Agent.
    Specializes in Master Services Agreement (MSA) term verification, contracted pricing ceilings,
    payment terms discount capture (e.g. 2/10 Net 30), contract expiration checks, and SLA penalty offsets.
    """

    PERSONA = AgentPersona.PROCUREMENT_SPECIALIST
    NAME = "Procurement & Contract Compliance Specialist"
    DESCRIPTION = "Validates contract alignment, master agreement pricing, early payment discounts, and SLA terms."

    def analyze(
        self,
        db: Session,
        case: Optional[APWorkflowCase] = None,
        invoice_id: Optional[int] = None,
        document_id: Optional[int] = None,
        tenant_id: str = "default_tenant",
        strictness: str = "STANDARD",
    ) -> Dict[str, Any]:
        """
        Executes procurement compliance and contract terms verification.
        """
        findings: List[Dict[str, Any]] = []
        total_financial_impact = 0.0

        # Resolve target invoice
        invoice: Optional[InvoiceDetails] = None
        if invoice_id:
            invoice = db.execute(select(InvoiceDetails).where(InvoiceDetails.id == invoice_id)).scalars().first()
        elif case and case.invoice_id:
            invoice = db.execute(select(InvoiceDetails).where(InvoiceDetails.id == case.invoice_id)).scalars().first()
        elif document_id:
            invoice = db.execute(select(InvoiceDetails).where(InvoiceDetails.document_id == document_id)).scalars().first()

        if not invoice:
            return {
                "persona": self.PERSONA.value,
                "name": self.NAME,
                "risk_score": 10.0,
                "summary": "No invoice found for procurement compliance analysis.",
                "findings": [],
                "details": {"status": "NO_INVOICE_RECORD"},
                "financial_impact": 0.0,
            }

        # Resolve Vendor
        vendor: Optional[Vendor] = None
        if invoice.vendor_id:
            vendor = db.execute(select(Vendor).where(Vendor.id == invoice.vendor_id)).scalars().first()
        elif invoice.vendor_name:
            vendor = db.execute(
                select(Vendor).where(Vendor.name.ilike(f"%{invoice.vendor_name.strip()}%"))
            ).scalars().first()

        vendor_name = vendor.name if vendor else (invoice.vendor_name or "Unknown Vendor")

        # Query relevant contract details for this vendor
        contracts = db.execute(
            select(ContractDetails)
            .where(
                (ContractDetails.parties.ilike(f"%{vendor_name}%"))
                | (ContractDetails.contract_title.ilike(f"%{vendor_name}%"))
            )
        ).scalars().all()

        active_contract: Optional[ContractDetails] = None
        invoice_date = invoice.invoice_date or date.today()

        for c in contracts:
            if c.effective_date and c.expiration_date:
                if c.effective_date <= invoice_date <= c.expiration_date:
                    active_contract = c
                    break
            elif not c.is_expired:
                active_contract = c

        contract_details_payload = {}
        if active_contract:
            contract_details_payload = {
                "contract_number": active_contract.contract_number or f"CTR-{active_contract.id}",
                "contract_title": active_contract.contract_title,
                "effective_date": str(active_contract.effective_date) if active_contract.effective_date else None,
                "expiration_date": str(active_contract.expiration_date) if active_contract.expiration_date else None,
                "contract_value": active_contract.contract_value,
                "payment_terms": active_contract.payment_terms,
            }

            # 1. Contract Value Exceeded Check
            if active_contract.contract_value and invoice.total_amount:
                inv_total = float(invoice.total_amount)
                ctr_val = float(active_contract.contract_value)
                if inv_total > ctr_val:
                    excess = inv_total - ctr_val
                    total_financial_impact += excess
                    findings.append({
                        "finding_type": "CONTRACT_CAP_EXCEEDED",
                        "severity": FindingSeverity.ERROR.value,
                        "title": f"Invoice exceeds total contract ceiling of {ctr_val:.2f}",
                        "description": (
                            f"Invoice total {inv_total:.2f} exceeds master contract value cap "
                            f"{ctr_val:.2f} by {excess:.2f}."
                        ),
                        "confidence": 0.95,
                        "financial_impact": excess,
                        "evidence_citations": [{
                            "contract_id": active_contract.id,
                            "field": "contract_value",
                            "snippet": f"Contract value ceiling: {ctr_val}",
                        }],
                    })

            # 2. Payment Terms & Early Payment Discount Capture Analysis
            contract_terms = (active_contract.payment_terms or "").upper()
            vendor_terms = (vendor.payment_terms or "").upper() if vendor else ""
            terms_text = f"{contract_terms} {vendor_terms}"

            if "2/10" in terms_text or "2% 10" in terms_text:
                # 2% discount if paid within 10 days
                potential_savings = float(invoice.total_amount or 0.0) * 0.02
                findings.append({
                    "finding_type": "EARLY_PAYMENT_DISCOUNT_AVAILABLE",
                    "severity": FindingSeverity.INFO.value,
                    "title": f"Early payment discount opportunity: save {potential_savings:.2f} (2/10 Net 30)",
                    "description": (
                        f"Master terms specify 2/10 Net 30. Processing payment within 10 days captures "
                        f"{potential_savings:.2f} in early settlement discounts."
                    ),
                    "confidence": 0.99,
                    "financial_impact": potential_savings,
                    "evidence_citations": [{
                        "contract_id": active_contract.id,
                        "field": "payment_terms",
                        "snippet": "2/10 Net 30 terms identified",
                    }],
                })

            # 3. Contract Clauses Audit (SLA & Penalties)
            clauses = db.execute(
                select(ContractClause).where(ContractClause.contract_id == active_contract.id)
            ).scalars().all()

            for clause in clauses:
                clause_text_lower = clause.clause_text.lower()
                if "sla penalty" in clause_text_lower or "late delivery" in clause_text_lower or "liquidated damages" in clause_text_lower:
                    findings.append({
                        "finding_type": "CONTRACTUAL_SLA_PENALTY_CLAUSE_ACTIVE",
                        "severity": FindingSeverity.WARNING.value,
                        "title": f"Active SLA penalty clause detected in contract: {clause.clause_type}",
                        "description": (
                            f"Contract {active_contract.contract_number} stipulates vendor penalty offsets for delivery "
                            f"delays or performance non-conformance: '{clause.clause_text[:120]}...'."
                        ),
                        "confidence": 0.90,
                        "financial_impact": 0.0,
                        "evidence_citations": [{
                            "contract_id": active_contract.id,
                            "clause_id": clause.id,
                            "clause_type": clause.clause_type,
                            "snippet": clause.clause_text[:200],
                        }],
                    })
        elif contracts:
            # We found contracts for the vendor, but all are expired or inactive
            expired_ctr = contracts[0]
            findings.append({
                "finding_type": "EXPIRED_CONTRACT_TERMS",
                "severity": FindingSeverity.ERROR.value,
                "title": f"Vendor contract {expired_ctr.contract_number or expired_ctr.contract_title} has expired",
                "description": (
                    f"Invoice dated {invoice_date} was submitted against expired contract terms "
                    f"(expired on {expired_ctr.expiration_date}). Master agreement renewal required."
                ),
                "confidence": 0.97,
                "financial_impact": float(invoice.total_amount or 0.0),
                "evidence_citations": [{
                    "contract_id": expired_ctr.id,
                    "field": "expiration_date",
                    "snippet": f"Expiration Date: {expired_ctr.expiration_date}",
                }],
            })
        else:
            # No contract on file
            findings.append({
                "finding_type": "OFF_CONTRACT_SPEND_DETECTED",
                "severity": FindingSeverity.WARNING.value,
                "title": f"No active master agreement on file for vendor '{vendor_name}'",
                "description": (
                    f"Vendor '{vendor_name}' has no active Master Services Agreement or contract registered. "
                    f"Invoice will be processed as off-contract spot procurement."
                ),
                "confidence": 0.92,
                "financial_impact": float(invoice.total_amount or 0.0),
            })

        # Calculate Procurement Risk Score
        risk_score = 10.0
        for f in findings:
            sev = f["severity"]
            if sev == FindingSeverity.CRITICAL.value:
                risk_score += 40.0
            elif sev == FindingSeverity.ERROR.value:
                risk_score += 30.0
            elif sev == FindingSeverity.WARNING.value:
                risk_score += 15.0
            elif sev == FindingSeverity.INFO.value:
                risk_score -= 5.0
        risk_score = min(100.0, max(0.0, risk_score))

        summary = (
            f"Procurement review completed with {len(findings)} findings. "
            f"Active contract: {active_contract.contract_number if active_contract else 'None'}. "
            f"Risk score: {risk_score:.1f}."
        )

        return {
            "persona": self.PERSONA.value,
            "name": self.NAME,
            "risk_score": round(risk_score, 1),
            "summary": summary,
            "findings": findings,
            "details": {
                "vendor_name": vendor_name,
                "has_active_contract": active_contract is not None,
                "contract_details": contract_details_payload,
            },
            "financial_impact": round(total_financial_impact, 2),
        }
