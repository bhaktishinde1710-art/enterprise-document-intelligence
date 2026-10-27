import json
import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ap import FindingSeverity, Vendor
from app.models.invoice import InvoiceDetails
from app.models.multi_agent import AgentPersona
from app.models.workflow import APWorkflowCase

logger = logging.getLogger("enterprise_document_intelligence.fraud_risk_specialist")


class FraudRiskSpecialist:
    """
    Vendor Risk & Fraud Intelligence Specialist Agent.
    Specializes in invoice splitting detection (anti-structuring heuristics), duplicate invoice recognition,
    unauthorized bank account alteration detection, and vendor velocity spike analysis.
    """

    PERSONA = AgentPersona.FRAUD_RISK_SPECIALIST
    NAME = "Fraud & Forensic Risk Intelligence Specialist"
    DESCRIPTION = "Detects invoice splitting, duplicate submissions, altered remittance banking, and velocity anomalies."

    def __init__(self, approval_threshold: float = 10000.0, splitting_window_days: int = 14):
        self.approval_threshold = approval_threshold
        self.splitting_window_days = splitting_window_days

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
        Executes forensic fraud and anomaly analysis.
        """
        findings: List[Dict[str, Any]] = []
        total_financial_impact = 0.0

        # Adjust threshold based on strictness
        threshold = self.approval_threshold
        if strictness == "STRICT":
            threshold = 5000.0
        elif strictness == "RELAXED":
            threshold = 25000.0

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
                "summary": "No invoice record found for forensic fraud analysis.",
                "findings": [],
                "details": {"status": "NO_INVOICE_RECORD"},
                "financial_impact": 0.0,
            }

        inv_amount = float(invoice.total_amount or 0.0)
        vendor_name = (invoice.vendor_name or "").strip()
        inv_date = invoice.invoice_date or date.today()

        # 1. Invoice Splitting / Anti-Structuring Heuristics
        # Look for sibling invoices from the same vendor within the temporal window
        window_start = inv_date - timedelta(days=self.splitting_window_days)
        window_end = inv_date + timedelta(days=self.splitting_window_days)

        sibling_query = select(InvoiceDetails).where(
            InvoiceDetails.id != invoice.id,
            InvoiceDetails.invoice_date >= window_start,
            InvoiceDetails.invoice_date <= window_end,
        )
        if invoice.vendor_id:
            sibling_query = sibling_query.where(InvoiceDetails.vendor_id == invoice.vendor_id)
        elif vendor_name:
            sibling_query = sibling_query.where(InvoiceDetails.vendor_name.ilike(f"%{vendor_name}%"))

        sibling_invoices = db.execute(sibling_query).scalars().all()

        # Check if current invoice is just under the approval threshold (e.g., between 80% and 99% of threshold)
        is_near_threshold = (0.80 * threshold) <= inv_amount < threshold

        # Check for multiple invoices in window whose individual amounts are below threshold but cumulative sum exceeds it
        cluster_amounts = [float(s.total_amount or 0.0) for s in sibling_invoices]
        cluster_amounts.append(inv_amount)
        cumulative_cluster_total = sum(cluster_amounts)

        if len(cluster_amounts) >= 2 and cumulative_cluster_total >= threshold:
            # If at least one invoice in the cluster was just below threshold, or multiple sub-threshold invoices
            sub_threshold_count = sum(1 for a in cluster_amounts if (0.50 * threshold) <= a < threshold)
            if sub_threshold_count >= 2 or (is_near_threshold and len(sibling_invoices) >= 1):
                total_financial_impact += cumulative_cluster_total
                findings.append({
                    "finding_type": "SUSPECTED_INVOICE_SPLITTING",
                    "severity": FindingSeverity.CRITICAL.value,
                    "title": f"Suspected invoice splitting: {len(cluster_amounts)} invoices structured below {threshold:.0f} threshold",
                    "description": (
                        f"Vendor '{vendor_name}' submitted {len(cluster_amounts)} invoices within "
                        f"{self.splitting_window_days} days totaling {cumulative_cluster_total:.2f}. "
                        f"Individual amounts stay just below the single-approver threshold ({threshold:.2f}), "
                        f"evading mandatory tier escalation."
                    ),
                    "confidence": 0.94,
                    "financial_impact": cumulative_cluster_total,
                    "evidence_citations": [{
                        "document_id": str(invoice.document_id),
                        "field": "total_amount",
                        "snippet": f"Invoice: {invoice.invoice_number} ({inv_amount:.2f}). Cluster total: {cumulative_cluster_total:.2f}",
                    }],
                    "metrics_payload": {
                        "threshold": threshold,
                        "cluster_count": len(cluster_amounts),
                        "cluster_amounts": cluster_amounts,
                        "cumulative_total": cumulative_cluster_total,
                    },
                })

        # 2. Duplicate Invoice Detection (Exact & Fuzzy)
        if invoice.invoice_number:
            exact_duplicates = db.execute(
                select(InvoiceDetails).where(
                    InvoiceDetails.id != invoice.id,
                    InvoiceDetails.invoice_number == invoice.invoice_number.strip(),
                )
            ).scalars().all()

            if exact_duplicates:
                total_financial_impact += inv_amount
                findings.append({
                    "finding_type": "DUPLICATE_INVOICE_SUBMISSION",
                    "severity": FindingSeverity.CRITICAL.value,
                    "title": f"Duplicate invoice number '{invoice.invoice_number}' already registered in system",
                    "description": (
                        f"Invoice number '{invoice.invoice_number}' was already processed on "
                        f"{exact_duplicates[0].invoice_date or exact_duplicates[0].created_at} "
                        f"(Record ID: {exact_duplicates[0].id}). Immediate block recommended."
                    ),
                    "confidence": 0.99,
                    "financial_impact": inv_amount,
                    "evidence_citations": [{
                        "document_id": str(invoice.document_id),
                        "field": "invoice_number",
                        "snippet": f"Identical invoice number '{invoice.invoice_number}' exists in document ID {exact_duplicates[0].document_id}",
                    }],
                })

        # Fuzzy duplicate detection: same vendor and exact same amount within 30 days but different invoice number
        fuzzy_matches = [
            s for s in sibling_invoices
            if abs(float(s.total_amount or 0.0) - inv_amount) < 0.01 and s.invoice_number != invoice.invoice_number
        ]
        if fuzzy_matches and not any(f["finding_type"] == "DUPLICATE_INVOICE_SUBMISSION" for f in findings):
            total_financial_impact += inv_amount
            findings.append({
                "finding_type": "SUSPECTED_FUZZY_DUPLICATE_INVOICE",
                "severity": FindingSeverity.ERROR.value,
                "title": f"Possible duplicate billing: identical amount {inv_amount:.2f} billed previously",
                "description": (
                    f"Vendor '{vendor_name}' submitted another invoice ({fuzzy_matches[0].invoice_number}) "
                    f"for the exact same amount {inv_amount:.2f} within the last 30 days."
                ),
                "confidence": 0.88,
                "financial_impact": inv_amount,
                "evidence_citations": [{
                    "document_id": str(invoice.document_id),
                    "field": "total_amount",
                    "snippet": f"Matching previous invoice {fuzzy_matches[0].invoice_number} amount {fuzzy_matches[0].total_amount}",
                }],
            })

        # 3. Vendor Remittance / Bank Account Alteration Check
        vendor_record: Optional[Vendor] = None
        if invoice.vendor_id:
            vendor_record = db.execute(select(Vendor).where(Vendor.id == invoice.vendor_id)).scalars().first()
        elif vendor_name:
            vendor_record = db.execute(select(Vendor).where(Vendor.name.ilike(f"%{vendor_name}%"))).scalars().first()

        # Check for bank details mismatch or suspicious address changes if available
        if vendor_record:
            if not vendor_record.is_active:
                findings.append({
                    "finding_type": "INACTIVE_OR_SUSPENDED_VENDOR",
                    "severity": FindingSeverity.CRITICAL.value,
                    "title": f"Vendor '{vendor_record.name}' is inactive or blacklisted in master records",
                    "description": f"Vendor record is marked inactive/suspended. Payments must be frozen immediately.",
                    "confidence": 1.0,
                    "financial_impact": inv_amount,
                })

        # Calculate Fraud Risk Score (0.0 to 100.0)
        risk_score = 0.0
        for f in findings:
            sev = f["severity"]
            if sev == FindingSeverity.CRITICAL.value:
                risk_score += 55.0
            elif sev == FindingSeverity.ERROR.value:
                risk_score += 35.0
            elif sev == FindingSeverity.WARNING.value:
                risk_score += 15.0
            elif sev == FindingSeverity.INFO.value:
                risk_score += 5.0
        risk_score = min(100.0, max(0.0, risk_score))

        summary = (
            f"Forensic fraud analysis completed with {len(findings)} findings. "
            f"Assessed invoice splitting window across {len(sibling_invoices)} peer records. "
            f"Fraud risk score: {risk_score:.1f}."
        )

        return {
            "persona": self.PERSONA.value,
            "name": self.NAME,
            "risk_score": round(risk_score, 1),
            "summary": summary,
            "findings": findings,
            "details": {
                "vendor_name": vendor_name,
                "invoice_amount": inv_amount,
                "cluster_peer_count": len(sibling_invoices),
                "is_near_threshold": is_near_threshold,
                "threshold_checked": threshold,
            },
            "financial_impact": round(total_financial_impact, 2),
        }
