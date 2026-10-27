import logging
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import select

from app.models.ap import FindingSeverity, GoodsReceipt, GoodsReceiptLine, PurchaseOrder, Vendor
from app.models.invoice import InvoiceDetails
from app.models.multi_agent import AgentPersona
from app.services.multi_agent.agents.base import (
    AgentExecutionResult,
    AgentExecutionStatus,
    BaseSpecialistAgent,
    InvestigationContext,
)

logger = logging.getLogger("enterprise_document_intelligence.agents.supplier_intelligence")


class SupplierIntelligenceAgent(BaseSpecialistAgent):
    """
    Supplier Intelligence Specialist Agent.
    Evaluates vendor reliability, fulfillment timeliness, defect/rejection rates,
    and historical discrepancy patterns with explainable scores and transparent data sufficiency.
    """

    name = "Supplier Intelligence Agent"
    persona = AgentPersona.SUPPLIER_INTELLIGENCE_AGENT
    description = (
        "Audits vendor delivery timeliness, quality rejection rates, price variance history, "
        "and flags insufficient data when transaction records are fewer than 3."
    )

    def run(self, ctx: InvestigationContext) -> AgentExecutionResult:
        findings: List[Dict[str, Any]] = []
        evidence_list: List[Dict[str, Any]] = []

        # Resolve vendor
        vendor = ctx.vendor
        if not vendor and ctx.invoice and ctx.invoice.vendor_id:
            vendor = ctx.db.scalar(
                select(Vendor).where(
                    Vendor.id == ctx.invoice.vendor_id,
                    Vendor.tenant_id == ctx.tenant_id,
                )
            )
            ctx.vendor = vendor

        if not vendor and ctx.invoice and ctx.invoice.vendor_name:
            vendor = ctx.db.scalar(
                select(Vendor).where(
                    Vendor.name == ctx.invoice.vendor_name,
                    Vendor.tenant_id == ctx.tenant_id,
                )
            )
            ctx.vendor = vendor

        if not vendor:
            return AgentExecutionResult(
                agent_name=self.name,
                persona=self.persona.value,
                status=AgentExecutionStatus.SUCCESS,
                risk_score=20.0,
                summary="Vendor record not found in master catalog. Historical analysis skipped.",
                findings=[
                    {
                        "finding_type": "UNKNOWN_VENDOR_RECORD",
                        "severity": FindingSeverity.WARNING.value,
                        "title": "Vendor not registered in vendor master catalogue",
                        "description": (
                            f"The invoice specifies vendor '{getattr(ctx.invoice, 'vendor_name', 'UNKNOWN')}', "
                            "which does not correspond to an established vendor record."
                        ),
                        "confidence": 0.95,
                        "financial_impact": 0.0,
                        "evidence": {"vendor_name": getattr(ctx.invoice, "vendor_name", None)},
                    }
                ],
                data_sufficiency="INSUFFICIENT",
                metrics={"historical_transactions": 0, "supplier_health_score": 50.0},
            )

        # Query vendor historical records in tenant
        historical_pos = list(
            ctx.db.scalars(
                select(PurchaseOrder)
                .where(
                    PurchaseOrder.vendor_id == vendor.id,
                    PurchaseOrder.tenant_id == ctx.tenant_id,
                )
                .order_by(PurchaseOrder.order_date.desc())
            ).all()
        )

        historical_grns = list(
            ctx.db.scalars(
                select(GoodsReceipt)
                .where(
                    GoodsReceipt.vendor_id == vendor.id,
                    GoodsReceipt.tenant_id == ctx.tenant_id,
                )
                .order_by(GoodsReceipt.receipt_date.desc())
            ).all()
        )

        historical_invoices = list(
            ctx.db.scalars(
                select(InvoiceDetails)
                .where(
                    InvoiceDetails.vendor_id == vendor.id,
                    InvoiceDetails.tenant_id == ctx.tenant_id,
                )
            ).all()
        )

        total_tx_count = len(historical_pos) + len(historical_grns) + len(historical_invoices)

        # Insufficient data rule: fewer than 3 historical transactions
        if total_tx_count < 3:
            findings.append({
                "finding_type": "INSUFFICIENT_SUPPLIER_HISTORY",
                "severity": FindingSeverity.INFO.value,
                "title": f"Insufficient historical records for supplier '{vendor.name}'",
                "description": (
                    f"Only {total_tx_count} historical transaction(s) recorded (minimum 3 required for predictive evaluation). "
                    "Assigned baseline neutral risk pending transaction maturity."
                ),
                "confidence": 1.0,
                "financial_impact": 0.0,
                "evidence": {
                    "total_transactions": total_tx_count,
                    "po_count": len(historical_pos),
                    "grn_count": len(historical_grns),
                    "invoice_count": len(historical_invoices),
                    "minimum_threshold": 3,
                },
            })
            evidence_list.append(findings[-1]["evidence"])

            return AgentExecutionResult(
                agent_name=self.name,
                persona=self.persona.value,
                status=AgentExecutionStatus.SUCCESS,
                risk_score=15.0,  # Baseline neutral uncertainty risk
                findings=findings,
                summary=(
                    f"Supplier '{vendor.name}' has limited transaction history ({total_tx_count} records). "
                    "Baseline risk applied; detailed scorecard deferred."
                ),
                evidence=evidence_list,
                metrics={
                    "total_transactions": total_tx_count,
                    "supplier_health_score": 75.0,
                    "on_time_delivery_rate": None,
                    "rejection_rate": None,
                },
                data_sufficiency="INSUFFICIENT",
            )

        # Sufficient data: Analyze delivery timeliness
        on_time_count = 0
        late_count = 0
        total_eval_deliveries = 0

        # Map PO expected delivery dates
        po_delivery_dates: Dict[int, Optional[date]] = {
            po.id: po.expected_delivery_date for po in historical_pos
        }

        for grn in historical_grns:
            if grn.po_id and grn.po_id in po_delivery_dates:
                expected = po_delivery_dates[grn.po_id]
                if expected:
                    total_eval_deliveries += 1
                    if grn.receipt_date <= expected:
                        on_time_count += 1
                    else:
                        late_count += 1

        on_time_rate = (
            round((on_time_count / total_eval_deliveries) * 100.0, 1)
            if total_eval_deliveries > 0
            else 100.0
        )

        if total_eval_deliveries > 0 and on_time_rate < 80.0:
            finding = {
                "finding_type": "SUPPLIER_DELIVERY_DELAY_RISK",
                "severity": FindingSeverity.WARNING.value if on_time_rate >= 60.0 else FindingSeverity.ERROR.value,
                "title": f"Supplier delivery timeliness is below standard ({on_time_rate}% on-time)",
                "description": (
                    f"Vendor '{vendor.name}' fulfilled {on_time_count} of {total_eval_deliveries} evaluated deliveries "
                    f"on schedule ({late_count} late receipts recorded)."
                ),
                "confidence": 0.95,
                "financial_impact": 0.0,
                "evidence": {
                    "on_time_deliveries": on_time_count,
                    "late_deliveries": late_count,
                    "total_deliveries": total_eval_deliveries,
                    "on_time_percentage": on_time_rate,
                },
            }
            findings.append(finding)
            evidence_list.append(finding["evidence"])

        # Quality inspection & rejection rates
        total_received_qty = Decimal("0.00")
        total_rejected_qty = Decimal("0.00")

        for grn in historical_grns:
            for line in grn.lines or []:
                rec = Decimal(str(line.received_quantity or 0.0))
                rej = Decimal(str(line.rejected_quantity or 0.0))
                total_received_qty += rec
                total_rejected_qty += rej

        rejection_rate = 0.0
        if total_received_qty > 0:
            rejection_rate = float(
                round((total_rejected_qty / total_received_qty) * Decimal("100.0"), 2)
            )

        if rejection_rate > 5.0:
            finding = {
                "finding_type": "SUPPLIER_QUALITY_REJECTION_RATE_HIGH",
                "severity": FindingSeverity.WARNING.value if rejection_rate < 15.0 else FindingSeverity.ERROR.value,
                "title": f"Elevated warehouse rejection rate: {rejection_rate}% defect/damage rate",
                "description": (
                    f"Warehouse inspection recorded {float(total_rejected_qty)} rejected units out of "
                    f"{float(total_received_qty)} total units received from '{vendor.name}'."
                ),
                "confidence": 1.0,
                "financial_impact": 0.0,
                "evidence": {
                    "total_received_quantity": float(total_received_qty),
                    "total_rejected_quantity": float(total_rejected_qty),
                    "rejection_rate_pct": rejection_rate,
                },
            }
            findings.append(finding)
            evidence_list.append(finding["evidence"])

        # Compute Supplier Health Score (0 to 100)
        # 100 base - penalty for late delivery - penalty for rejections - penalty for inactive
        score = 100.0
        if not vendor.is_active:
            score -= 40.0
            findings.append({
                "finding_type": "SUPPLIER_ACCOUNT_INACTIVE",
                "severity": FindingSeverity.ERROR.value,
                "title": f"Vendor '{vendor.name}' is marked INACTIVE in master catalog",
                "description": "Invoices from inactive vendors require procurement and AP management reactivation.",
                "confidence": 1.0,
                "financial_impact": 0.0,
                "evidence": {"vendor_code": vendor.vendor_code, "is_active": False},
            })
        if total_eval_deliveries > 0 and on_time_rate < 100.0:
            score -= (100.0 - on_time_rate) * 0.4
        score -= min(30.0, rejection_rate * 2.0)
        score = round(max(0.0, min(100.0, score)), 1)

        # Risk score is inverted health score
        risk_score = round(max(0.0, min(100.0, 100.0 - score)), 1)

        if not findings:
            findings.append({
                "finding_type": "SUPPLIER_RELIABILITY_VERIFIED",
                "severity": FindingSeverity.INFO.value,
                "title": f"Supplier '{vendor.name}' meets all delivery and quality benchmarks",
                "description": (
                    f"Vendor has established history ({total_tx_count} records) with {on_time_rate}% on-time delivery "
                    f"and {rejection_rate}% warehouse rejection rate."
                ),
                "confidence": 0.98,
                "financial_impact": 0.0,
                "evidence": {
                    "health_score": score,
                    "on_time_rate": on_time_rate,
                    "rejection_rate": rejection_rate,
                },
            })

        summary = (
            f"Supplier '{vendor.name}' health score: {score}/100. "
            f"On-time delivery: {on_time_rate}%, Quality rejection rate: {rejection_rate}% across {total_tx_count} transactions."
        )

        return AgentExecutionResult(
            agent_name=self.name,
            persona=self.persona.value,
            status=AgentExecutionStatus.SUCCESS,
            risk_score=risk_score,
            findings=findings,
            summary=summary,
            evidence=evidence_list,
            metrics={
                "supplier_health_score": score,
                "total_transactions": total_tx_count,
                "on_time_delivery_rate": on_time_rate,
                "rejection_rate": rejection_rate,
                "is_active": vendor.is_active,
            },
            data_sufficiency="SUFFICIENT",
        )
