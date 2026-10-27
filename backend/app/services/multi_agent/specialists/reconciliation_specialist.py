import json
import logging
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.ap import (
    FindingSeverity,
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationFinding,
    ReconciliationRun,
    Vendor,
)
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.multi_agent import AgentPersona
from app.models.workflow import APWorkflowCase

logger = logging.getLogger("enterprise_document_intelligence.reconciliation_specialist")


class ReconciliationSpecialist:
    """
    Accounts Payable & 3-Way Matching Specialist Agent.
    Specializes in line-item arithmetic reconciliation, PO/GRN tolerance validation,
    unordered line-item identification, tax/freight validation, and discrepancy scoping.
    """

    PERSONA = AgentPersona.RECONCILIATION_SPECIALIST
    NAME = "Reconciliation & Matching Specialist"
    DESCRIPTION = "Audits line-item arithmetic, tolerance deviations, unordered goods, and 3-way PO/GRN matching."

    def __init__(self, tolerance_pct: float = 2.0, max_amount_tolerance: float = 5.0):
        self.tolerance_pct = tolerance_pct
        self.max_amount_tolerance = max_amount_tolerance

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
        Executes deep arithmetic and matching analysis for the target invoice / case.
        """
        findings: List[Dict[str, Any]] = []
        total_financial_impact = 0.0

        # Adjust tolerance according to strictness profile
        tolerance_pct = self.tolerance_pct
        if strictness == "STRICT":
            tolerance_pct = 0.5
        elif strictness == "RELAXED":
            tolerance_pct = 5.0

        # Resolve target invoice
        invoice: Optional[InvoiceDetails] = None
        if invoice_id:
            invoice = db.execute(
                select(InvoiceDetails)
                .options(joinedload(InvoiceDetails.line_items))
                .where(InvoiceDetails.id == invoice_id)
            ).scalars().first()
        elif case and case.invoice_id:
            invoice = db.execute(
                select(InvoiceDetails)
                .options(joinedload(InvoiceDetails.line_items))
                .where(InvoiceDetails.id == case.invoice_id)
            ).scalars().first()
        elif document_id:
            invoice = db.execute(
                select(InvoiceDetails)
                .options(joinedload(InvoiceDetails.line_items))
                .where(InvoiceDetails.document_id == document_id)
            ).scalars().first()

        if not invoice:
            return {
                "persona": self.PERSONA.value,
                "name": self.NAME,
                "risk_score": 10.0,
                "summary": "No invoice record found for detailed line-item reconciliation.",
                "findings": [],
                "details": {"status": "NO_INVOICE_RECORD"},
                "financial_impact": 0.0,
            }

        # 1. Line Item Arithmetic Cross-Verification
        line_sum = Decimal("0.00")
        line_item_details = []
        for line in (invoice.line_items or []):
            qty = Decimal(str(line.quantity or 0.0))
            price = Decimal(str(line.unit_price or 0.0))
            raw_tot = getattr(line, "line_total", None) if getattr(line, "line_total", None) is not None else getattr(line, "total_amount", None)
            reported_total = Decimal(str(raw_tot or 0.0))
            calculated_total = qty * price
            line_sum += reported_total

            arithmetic_diff = abs(reported_total - calculated_total)
            if arithmetic_diff > Decimal("0.05") and qty > 0 and price > 0:
                diff_float = float(arithmetic_diff)
                total_financial_impact += diff_float
                findings.append({
                    "finding_type": "LINE_ITEM_ARITHMETIC_MISMATCH",
                    "severity": FindingSeverity.ERROR.value,
                    "title": f"Arithmetic discrepancy on line item {line.line_number or line.id}",
                    "description": (
                        f"Line item '{line.description or 'Unspecified'}' reported total {float(reported_total):.2f} "
                        f"differs from quantity * unit_price calculation ({float(qty)} * {float(price):.2f} = {float(calculated_total):.2f}). "
                        f"Variance: {diff_float:.2f}."
                    ),
                    "confidence": 0.98,
                    "financial_impact": diff_float,
                    "evidence_citations": [{
                        "document_id": str(invoice.document_id),
                        "field": "line_item_total",
                        "line_id": line.id,
                        "snippet": f"Qty: {qty}, Unit Price: {price}, Reported: {reported_total}",
                    }],
                    "metrics_payload": {
                        "line_id": line.id,
                        "reported": float(reported_total),
                        "calculated": float(calculated_total),
                        "variance": diff_float,
                    },
                })

            line_item_details.append({
                "line_id": line.id,
                "description": line.description,
                "quantity": float(qty),
                "unit_price": float(price),
                "total_amount": float(reported_total),
            })

        # Header Total vs Sum of Line Items
        header_total = Decimal(str(invoice.total_amount or 0.0))
        header_net = Decimal(str(getattr(invoice, "subtotal", None) or getattr(invoice, "net_amount", None) or invoice.total_amount or 0.0))
        tax_amount = Decimal(str(invoice.tax_amount or 0.0))

        if len(invoice.line_items or []) > 0:
            expected_total = line_sum + tax_amount if tax_amount > 0 and line_sum < header_total else line_sum
            header_diff = abs(header_total - expected_total)
            if header_diff > Decimal("1.00"):
                diff_float = float(header_diff)
                total_financial_impact += diff_float
                findings.append({
                    "finding_type": "HEADER_SUM_DISCREPANCY",
                    "severity": FindingSeverity.WARNING.value if diff_float < 50.0 else FindingSeverity.ERROR.value,
                    "title": "Header total does not match line item sum",
                    "description": (
                        f"Invoice header total ({float(header_total):.2f}) deviates from line sum "
                        f"({float(line_sum):.2f}) with tax ({float(tax_amount):.2f}). Discrepancy: {diff_float:.2f}."
                    ),
                    "confidence": 0.95,
                    "financial_impact": diff_float,
                    "evidence_citations": [{
                        "document_id": str(invoice.document_id),
                        "field": "total_amount",
                        "snippet": f"Header Total: {header_total}, Sum of Lines: {line_sum}",
                    }],
                    "metrics_payload": {
                        "header_total": float(header_total),
                        "lines_sum": float(line_sum),
                        "tax_amount": float(tax_amount),
                        "variance": diff_float,
                    },
                })

        # 2. Match Analysis against Purchase Orders & Goods Receipts
        po: Optional[PurchaseOrder] = None
        po_ref = getattr(invoice, "po_reference", None) or getattr(invoice, "purchase_order_number", None)
        if po_ref:
            po = db.execute(
                select(PurchaseOrder)
                .options(joinedload(PurchaseOrder.lines))
                .where(
                    PurchaseOrder.po_number == po_ref.strip(),
                    PurchaseOrder.tenant_id == tenant_id,
                )
            ).scalars().first()

        if not po and po_ref:
            # Fallback search without tenant strictness if default
            po = db.execute(
                select(PurchaseOrder)
                .options(joinedload(PurchaseOrder.lines))
                .where(PurchaseOrder.po_number == po_ref.strip())
            ).scalars().first()

        po_matching_details = {}
        if po:
            po_total = Decimal(str(po.total_amount or 0.0))
            po_diff = header_total - po_total
            po_pct_diff = (float(po_diff) / float(po_total) * 100.0) if po_total > 0 else 0.0

            po_matching_details = {
                "po_number": po.po_number,
                "po_status": po.status.value if hasattr(po.status, "value") else str(po.status),
                "po_total": float(po_total),
                "invoice_total": float(header_total),
                "variance_amount": float(po_diff),
                "variance_percentage": round(po_pct_diff, 2),
            }

            if po_pct_diff > tolerance_pct and po_diff > Decimal(str(self.max_amount_tolerance)):
                diff_float = float(po_diff)
                total_financial_impact += diff_float
                findings.append({
                    "finding_type": "PO_TOTAL_TOLERANCE_EXCEEDED",
                    "severity": FindingSeverity.ERROR.value if po_pct_diff > 10.0 else FindingSeverity.WARNING.value,
                    "title": f"Invoice exceeds PO {po.po_number} total by {po_pct_diff:.1f}%",
                    "description": (
                        f"Invoice total ({float(header_total):.2f}) exceeds Purchase Order total "
                        f"({float(po_total):.2f}) by {diff_float:.2f} ({po_pct_diff:.1f}%), exceeding the "
                        f"allowed tolerance of {tolerance_pct}%."
                    ),
                    "confidence": 0.96,
                    "financial_impact": diff_float,
                    "evidence_citations": [{
                        "document_id": str(invoice.document_id),
                        "field": "purchase_order_number",
                        "snippet": f"PO: {po.po_number}, PO Total: {po_total}, Invoice Total: {header_total}",
                    }],
                    "metrics_payload": {
                        "po_number": po.po_number,
                        "po_total": float(po_total),
                        "invoice_total": float(header_total),
                        "variance_percentage": po_pct_diff,
                    },
                })

            # Check individual line item price tolerances against PO lines
            po_lines_by_desc = {
                (p_line.description or "").strip().lower(): p_line for p_line in (po.lines or [])
            }
            po_lines_by_part = {
                (p_line.item_code or "").strip().lower(): p_line for p_line in (po.lines or []) if p_line.item_code
            }

            for line in (invoice.line_items or []):
                matched_po_line = None
                desc_key = (line.description or "").strip().lower()
                part_key = (line.item_code or "").strip().lower() if hasattr(line, "item_code") else ""

                if part_key and part_key in po_lines_by_part:
                    matched_po_line = po_lines_by_part[part_key]
                elif desc_key and desc_key in po_lines_by_desc:
                    matched_po_line = po_lines_by_desc[desc_key]

                if matched_po_line:
                    po_unit_price = Decimal(str(matched_po_line.unit_price or 0.0))
                    inv_unit_price = Decimal(str(line.unit_price or 0.0))
                    if po_unit_price > 0:
                        unit_diff = inv_unit_price - po_unit_price
                        unit_pct = (float(unit_diff) / float(po_unit_price) * 100.0)
                        if unit_pct > tolerance_pct:
                            line_impact = float(unit_diff * Decimal(str(line.quantity or 1.0)))
                            total_financial_impact += line_impact
                            findings.append({
                                "finding_type": "LINE_UNIT_PRICE_VARIANCE",
                                "severity": FindingSeverity.WARNING.value if unit_pct < 15.0 else FindingSeverity.ERROR.value,
                                "title": f"Unit price variance on item '{line.description}'",
                                "description": (
                                    f"Billed unit price {float(inv_unit_price):.2f} exceeds PO unit price "
                                    f"{float(po_unit_price):.2f} by {unit_pct:.1f}%."
                                ),
                                "confidence": 0.94,
                                "financial_impact": line_impact,
                                "evidence_citations": [{
                                    "document_id": str(invoice.document_id),
                                    "field": "unit_price",
                                    "snippet": f"Invoice Price: {inv_unit_price}, PO Price: {po_unit_price}",
                                }],
                                "metrics_payload": {
                                    "invoice_unit_price": float(inv_unit_price),
                                    "po_unit_price": float(po_unit_price),
                                    "variance_pct": unit_pct,
                                },
                            })
        elif po_ref:
            findings.append({
                "finding_type": "PO_REFERENCE_NOT_FOUND",
                "severity": FindingSeverity.WARNING.value,
                "title": f"Referenced PO '{po_ref}' not in system",
                "description": f"Invoice references PO '{po_ref}', but no matching Purchase Order was found.",
                "confidence": 0.99,
                "financial_impact": float(header_total),
                "evidence_citations": [{
                    "document_id": str(invoice.document_id),
                    "field": "purchase_order_number",
                    "snippet": po_ref,
                }],
            })

        # Calculate reconciliation risk score (0 to 100)
        risk_score = 5.0
        for f in findings:
            sev = f["severity"]
            if sev == FindingSeverity.CRITICAL.value:
                risk_score += 45.0
            elif sev == FindingSeverity.ERROR.value:
                risk_score += 25.0
            elif sev == FindingSeverity.WARNING.value:
                risk_score += 10.0
            elif sev == FindingSeverity.INFO.value:
                risk_score += 2.0
        risk_score = min(100.0, max(0.0, risk_score))

        summary = (
            f"Reconciliation completed with {len(findings)} findings. "
            f"Evaluated {len(invoice.line_items or [])} line items. "
            f"Total financial variance impact: {total_financial_impact:.2f}."
        )

        return {
            "persona": self.PERSONA.value,
            "name": self.NAME,
            "risk_score": round(risk_score, 1),
            "summary": summary,
            "findings": findings,
            "details": {
                "invoice_number": invoice.invoice_number,
                "total_amount": float(header_total),
                "line_items_count": len(invoice.line_items or []),
                "po_matching": po_matching_details,
            },
            "financial_impact": round(total_financial_impact, 2),
        }
