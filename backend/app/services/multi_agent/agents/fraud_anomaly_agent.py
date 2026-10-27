import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import select

from app.models.ap import FindingSeverity, Vendor
from app.models.invoice import InvoiceDetails
from app.models.multi_agent import AgentPersona
from app.services.multi_agent.agents.base import (
    AgentExecutionResult,
    AgentExecutionStatus,
    BaseSpecialistAgent,
    InvestigationContext,
)

logger = logging.getLogger("enterprise_document_intelligence.agents.fraud_anomaly")


class FraudAnomalyAgent(BaseSpecialistAgent):
    """
    Fraud and Anomaly Detection Specialist Agent.
    Applies deterministic forensic auditing rules and anomaly checks to identify duplicate invoices,
    repeated transaction clustering, split invoicing (anti-structuring), and bank remittance alterations.
    """

    name = "Fraud & Anomaly Agent"
    persona = AgentPersona.FRAUD_ANOMALY_AGENT
    description = (
        "Detects duplicate invoice numbers, repeated identical billing clusters, invoice structuring "
        "designed to evade managerial approval thresholds, and suspicious bank account variations."
    )

    def run(self, ctx: InvestigationContext) -> AgentExecutionResult:
        findings: List[Dict[str, Any]] = []
        evidence_list: List[Dict[str, Any]] = []

        invoice = ctx.invoice
        if not invoice:
            return AgentExecutionResult(
                agent_name=self.name,
                persona=self.persona.value,
                status=AgentExecutionStatus.SKIPPED,
                risk_score=0.0,
                summary="No invoice record provided for forensic anomaly auditing.",
                data_sufficiency="INSUFFICIENT",
            )

        invoice_num = invoice.invoice_number
        vendor_id = invoice.vendor_id
        vendor_name = invoice.vendor_name or (ctx.vendor.name if ctx.vendor else None)
        invoice_date = getattr(invoice, "invoice_date", None) or date.today()
        invoice_total = Decimal(str(invoice.total_amount or 0.0))

        # 1. Exact Duplicate Invoice Number Detection (CRITICAL)
        if invoice_num:
            query = select(InvoiceDetails).where(
                InvoiceDetails.invoice_number == invoice_num,
                InvoiceDetails.tenant_id == ctx.tenant_id,
            )
            if invoice.id:
                query = query.where(InvoiceDetails.id != invoice.id)

            duplicates = list(ctx.db.scalars(query).all())
            if duplicates:
                dup_ids = [d.id for d in duplicates]
                finding = {
                    "finding_type": "DUPLICATE_INVOICE_NUMBER",
                    "severity": FindingSeverity.CRITICAL.value,
                    "title": f"Duplicate invoice identifier detected: '{invoice_num}'",
                    "description": (
                        f"Invoice number '{invoice_num}' has already been processed in the system "
                        f"(Conflicting record ID(s): {dup_ids}). Potential double billing risk."
                    ),
                    "confidence": 1.0,
                    "financial_impact": float(invoice_total),
                    "evidence": {
                        "duplicate_invoice_number": invoice_num,
                        "conflicting_invoice_ids": dup_ids,
                        "conflict_count": len(duplicates),
                        "financial_exposure": float(invoice_total),
                    },
                }
                findings.append(finding)
                evidence_list.append(finding["evidence"])

        # 2. Suspicious Repeated Billing Amounts Within 30 Days (WARNING)
        if vendor_id and invoice_total > Decimal("0.0"):
            start_window_30d = invoice_date - timedelta(days=30)
            end_window_30d = invoice_date + timedelta(days=30)

            repeated_query = select(InvoiceDetails).where(
                InvoiceDetails.vendor_id == vendor_id,
                InvoiceDetails.tenant_id == ctx.tenant_id,
                InvoiceDetails.total_amount == float(invoice_total),
                InvoiceDetails.invoice_date >= start_window_30d,
                InvoiceDetails.invoice_date <= end_window_30d,
            )
            if invoice.id:
                repeated_query = repeated_query.where(InvoiceDetails.id != invoice.id)

            repeated_invoices = list(ctx.db.scalars(repeated_query).all())
            if repeated_invoices:
                rep_numbers = [r.invoice_number for r in repeated_invoices]
                finding = {
                    "finding_type": "REPEATED_IDENTICAL_AMOUNT",
                    "severity": FindingSeverity.WARNING.value,
                    "title": f"Identical billing amount ({float(invoice_total):.2f}) repeated within 30-day window",
                    "description": (
                        f"Vendor has {len(repeated_invoices)} other invoice(s) for identical total "
                        f"{float(invoice_total):.2f} within +/- 30 days ({', '.join(rep_numbers[:3])}). "
                        "Verify whether recurring subscription or erroneous duplicate bill."
                    ),
                    "confidence": 0.85,
                    "financial_impact": float(invoice_total),
                    "evidence": {
                        "repeated_total": float(invoice_total),
                        "matching_invoice_numbers": rep_numbers,
                        "matching_count": len(repeated_invoices),
                        "window_days": 30,
                    },
                }
                findings.append(finding)
                evidence_list.append(finding["evidence"])

        # 3. Anti-Structuring / Split Invoice Detection (WARNING / ERROR)
        # Check for multiple invoices from same vendor in 14-day window below managerial threshold (e.g. 10,000)
        # whose aggregate exceeds the threshold.
        managerial_approval_threshold = Decimal("10000.00")
        if vendor_id and invoice_total < managerial_approval_threshold and invoice_total > Decimal("1000.00"):
            window_14d_start = invoice_date - timedelta(days=14)
            window_14d_end = invoice_date + timedelta(days=14)

            split_query = select(InvoiceDetails).where(
                InvoiceDetails.vendor_id == vendor_id,
                InvoiceDetails.tenant_id == ctx.tenant_id,
                InvoiceDetails.invoice_date >= window_14d_start,
                InvoiceDetails.invoice_date <= window_14d_end,
            )
            recent_invoices = list(ctx.db.scalars(split_query).all())

            # Sum amounts
            cluster_invoices = [inv for inv in recent_invoices if Decimal(str(inv.total_amount or 0.0)) < managerial_approval_threshold]
            cluster_sum = sum((Decimal(str(inv.total_amount or 0.0)) for inv in cluster_invoices), Decimal("0.0"))

            if len(cluster_invoices) >= 2 and cluster_sum >= managerial_approval_threshold:
                finding = {
                    "finding_type": "SUSPECTED_INVOICE_SPLITTING",
                    "severity": FindingSeverity.WARNING.value,
                    "title": f"Potential invoice structuring: {len(cluster_invoices)} sub-threshold invoices sum to {float(cluster_sum):.2f}",
                    "description": (
                        f"Detected {len(cluster_invoices)} separate invoices from vendor '{vendor_name}' within a 14-day window, "
                        f"each individually beneath the standard ${float(managerial_approval_threshold):.0f} dual-authorization limit, "
                        f"aggregating to {float(cluster_sum):.2f}. Review to confirm invoices are not split to circumvent approval controls."
                    ),
                    "confidence": 0.80,
                    "financial_impact": float(cluster_sum),
                    "evidence": {
                        "cluster_invoice_count": len(cluster_invoices),
                        "cluster_total_amount": float(cluster_sum),
                        "threshold": float(managerial_approval_threshold),
                        "cluster_invoice_numbers": [i.invoice_number for i in cluster_invoices],
                    },
                }
                findings.append(finding)
                evidence_list.append(finding["evidence"])

        # 4. Vendor Bank Remittance Detail Alteration (ERROR)
        # Check bank account mentioned in invoice vs registered vendor or notes
        invoice_bank = getattr(invoice, "bank_account_number", None) or getattr(invoice, "remittance_bank_account", None)
        if ctx.vendor and invoice_bank:
            vendor_contact = ctx.vendor.address or ""
            # If vendor record has an explicit bank reference or address doesn't match
            if hasattr(ctx.vendor, "bank_account") and ctx.vendor.bank_account and ctx.vendor.bank_account != invoice_bank:
                finding = {
                    "finding_type": "VENDOR_BANK_DETAIL_ALTERATION",
                    "severity": FindingSeverity.ERROR.value,
                    "title": "Remittance bank account differs from vendor master catalog",
                    "description": (
                        f"Invoice designates payment destination '{invoice_bank}', which contradicts "
                        f"registered bank account '{ctx.vendor.bank_account}' in vendor profile. "
                        "Strict out-of-band vendor verification required before disbursement."
                    ),
                    "confidence": 1.0,
                    "financial_impact": float(invoice_total),
                    "evidence": {
                        "invoice_bank_account": invoice_bank,
                        "master_catalog_bank_account": ctx.vendor.bank_account,
                    },
                }
                findings.append(finding)
                evidence_list.append(finding["evidence"])

        # Risk score calculation
        risk_score = 0.0
        for f in findings:
            sev = f["severity"]
            if sev == FindingSeverity.CRITICAL.value:
                risk_score += 60.0
            elif sev == FindingSeverity.ERROR.value:
                risk_score += 35.0
            elif sev == FindingSeverity.WARNING.value:
                risk_score += 15.0
            elif sev == FindingSeverity.INFO.value:
                risk_score += 2.0
        risk_score = min(100.0, max(0.0, risk_score))

        if not findings:
            findings.append({
                "finding_type": "FORENSIC_INTEGRITY_VERIFIED",
                "severity": FindingSeverity.INFO.value,
                "title": "No forensic fraud indicators or duplicate billing anomalies detected",
                "description": "Invoice number uniqueness confirmed, no clustered sub-threshold structuring, and amounts are consistent.",
                "confidence": 0.98,
                "financial_impact": 0.0,
                "evidence": {"invoice_number": invoice_num},
            })

        summary = (
            f"Fraud & anomaly screening completed with {len(findings)} indicator(s). "
            f"Overall fraud risk score: {round(risk_score, 1)}/100."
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
                "duplicate_found": any(f["finding_type"] == "DUPLICATE_INVOICE_NUMBER" for f in findings),
                "splitting_suspected": any(f["finding_type"] == "SUSPECTED_INVOICE_SPLITTING" for f in findings),
                "repeated_amount_found": any(f["finding_type"] == "REPEATED_IDENTICAL_AMOUNT" for f in findings),
                "fraud_risk_score": round(risk_score, 1),
            },
            data_sufficiency="SUFFICIENT",
        )
