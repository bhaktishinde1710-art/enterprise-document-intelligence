import logging
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.ap import (
    FindingSeverity,
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseOrder,
    PurchaseOrderLine,
)
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.models.multi_agent import AgentPersona
from app.services.multi_agent.agents.base import (
    AgentExecutionResult,
    AgentExecutionStatus,
    BaseSpecialistAgent,
    InvestigationContext,
)

logger = logging.getLogger("enterprise_document_intelligence.agents.finance_matching")


class FinanceMatchingAgent(BaseSpecialistAgent):
    """
    Finance Matching Specialist Agent.
    Executes deterministic 3-way matching rules against invoices, purchase orders,
    and goods receipts notes with auditable arithmetic and configurable tolerances.
    """

    name = "Finance Matching Agent"
    persona = AgentPersona.FINANCE_MATCHING_AGENT
    description = (
        "Reconciles invoice line-items against POs and GRNs, auditing unit prices, quantities, "
        "totals, and missing receipt records using deterministic financial rules."
    )

    def run(self, ctx: InvestigationContext) -> AgentExecutionResult:
        findings: List[Dict[str, Any]] = []
        evidence_list: List[Dict[str, Any]] = []
        financial_impact_total = Decimal("0.00")

        invoice = ctx.invoice
        if not invoice:
            return AgentExecutionResult(
                agent_name=self.name,
                persona=self.persona.value,
                status=AgentExecutionStatus.SKIPPED,
                risk_score=10.0,
                summary="No invoice record provided for finance matching.",
                data_sufficiency="INSUFFICIENT",
            )

        # 1. Line-item Arithmetic Verification (Quantity * Unit Price = Line Total)
        line_items = invoice.line_items or []
        sum_of_lines = Decimal("0.00")

        for line in line_items:
            qty = Decimal(str(line.quantity or 0.0))
            unit_price = Decimal(str(line.unit_price or 0.0))
            raw_total = getattr(line, "line_total", None) if getattr(line, "line_total", None) is not None else getattr(line, "total_amount", None)
            reported_total = Decimal(str(raw_total or 0.0))
            sum_of_lines += reported_total

            if qty > 0 and unit_price > 0:
                expected_total = (qty * unit_price).quantize(Decimal("0.01"))
                arithmetic_diff = abs(reported_total - expected_total)

                if arithmetic_diff > Decimal("0.05"):
                    financial_impact_total += arithmetic_diff
                    finding = {
                        "finding_type": "LINE_ITEM_ARITHMETIC_MISMATCH",
                        "severity": FindingSeverity.ERROR.value,
                        "title": f"Arithmetic discrepancy on line item #{line.line_number}: {line.description}",
                        "description": (
                            f"Billed total {float(reported_total):.2f} deviates from deterministic calculation "
                            f"(Quantity {float(qty)} * Unit Price {float(unit_price):.2f} = {float(expected_total):.2f}). "
                            f"Variance amount: {float(arithmetic_diff):.2f}."
                        ),
                        "confidence": 1.0,
                        "financial_impact": float(arithmetic_diff),
                        "evidence": {
                            "formula": "Quantity * Unit_Price = Expected_Total",
                            "quantity": float(qty),
                            "unit_price": float(unit_price),
                            "expected_total": float(expected_total),
                            "reported_total": float(reported_total),
                            "variance": float(arithmetic_diff),
                        },
                    }
                    findings.append(finding)
                    evidence_list.append(finding["evidence"])

        # 2. Invoice Header vs Line Items Sum Reconciliation
        header_total = Decimal(str(invoice.total_amount or 0.0))
        tax_amount = Decimal(str(invoice.tax_amount or 0.0))
        freight_amount = Decimal(str(invoice.freight_amount or 0.0))
        discount_amount = Decimal(str(invoice.discount_amount or 0.0))

        expected_header_total = (sum_of_lines + tax_amount + freight_amount - discount_amount).quantize(Decimal("0.01"))
        if line_items and abs(header_total - expected_header_total) > Decimal("0.50"):
            header_diff = abs(header_total - expected_header_total)
            financial_impact_total += header_diff
            finding = {
                "finding_type": "HEADER_SUM_DISCREPANCY",
                "severity": FindingSeverity.ERROR.value if header_diff > Decimal("50.00") else FindingSeverity.WARNING.value,
                "title": f"Header total discrepancy: {float(header_total):.2f} vs line sum {float(expected_header_total):.2f}",
                "description": (
                    f"Invoice reported total of {float(header_total):.2f} does not match computed sum of lines "
                    f"plus tax/freight/discounts ({float(sum_of_lines):.2f} + {float(tax_amount):.2f} + {float(freight_amount):.2f} - {float(discount_amount):.2f} = {float(expected_header_total):.2f})."
                ),
                "confidence": 1.0,
                "financial_impact": float(header_diff),
                "evidence": {
                    "reported_header": float(header_total),
                    "sum_of_lines": float(sum_of_lines),
                    "tax": float(tax_amount),
                    "freight": float(freight_amount),
                    "discount": float(discount_amount),
                    "expected_header": float(expected_header_total),
                    "variance": float(header_diff),
                },
            }
            findings.append(finding)
            evidence_list.append(finding["evidence"])

        # 3. Purchase Order Matching & Price Variance Validation
        po = ctx.po
        po_ref = getattr(invoice, "po_reference", None) or getattr(invoice, "purchase_order_number", None)

        if not po and po_ref:
            finding = {
                "finding_type": "MISSING_PO_RECORD",
                "severity": FindingSeverity.WARNING.value,
                "title": f"Referenced PO '{po_ref}' not found in enterprise records",
                "description": (
                    f"Invoice references Purchase Order '{po_ref}', but no matching issued PO was found in the database. "
                    f"Requires procurement team confirmation."
                ),
                "confidence": 1.0,
                "financial_impact": float(header_total),
                "evidence": {"referenced_po": po_ref, "status": "PO_NOT_FOUND"},
            }
            findings.append(finding)
            evidence_list.append(finding["evidence"])
        elif po:
            po_total = Decimal(str(po.total_amount or 0.0))
            if po_total > 0:
                total_variance_amt = header_total - po_total
                total_variance_pct = (float(total_variance_amt) / float(po_total)) * 100.0

                if total_variance_pct > ctx.price_tolerance_pct and total_variance_amt > Decimal(str(ctx.amount_tolerance)):
                    financial_impact_total += total_variance_amt
                    finding = {
                        "finding_type": "PO_TOTAL_TOLERANCE_EXCEEDED",
                        "severity": FindingSeverity.ERROR.value if total_variance_pct > 10.0 else FindingSeverity.WARNING.value,
                        "title": f"Invoice exceeds PO {po.po_number} total by {total_variance_pct:.2f}%",
                        "description": (
                            f"Invoice total ({float(header_total):.2f}) exceeds Purchase Order total "
                            f"({float(po_total):.2f}) by {float(total_variance_amt):.2f} ({total_variance_pct:.2f}%), "
                            f"exceeding the allowed tolerance of {ctx.price_tolerance_pct:.1f}%."
                        ),
                        "confidence": 1.0,
                        "financial_impact": float(total_variance_amt),
                        "evidence": {
                            "po_number": po.po_number,
                            "po_total": float(po_total),
                            "invoice_total": float(header_total),
                            "tolerance_pct": ctx.price_tolerance_pct,
                            "variance_pct": round(total_variance_pct, 2),
                            "variance_amount": float(total_variance_amt),
                        },
                    }
                    findings.append(finding)
                    evidence_list.append(finding["evidence"])

            # Map PO Lines for Item-Level Matching
            po_lines_by_code = {
                (p.item_code or "").strip().lower(): p for p in (po.lines or []) if p.item_code
            }
            po_lines_by_desc = {
                (p.description or "").strip().lower(): p for p in (po.lines or [])
            }

            for line in line_items:
                matched_po_line: Optional[PurchaseOrderLine] = None
                code_key = (line.item_code or "").strip().lower()
                desc_key = (line.description or "").strip().lower()

                if code_key and code_key in po_lines_by_code:
                    matched_po_line = po_lines_by_code[code_key]
                elif desc_key and desc_key in po_lines_by_desc:
                    matched_po_line = po_lines_by_desc[desc_key]

                if not matched_po_line:
                    finding = {
                        "finding_type": "UNORDERED_LINE_ITEM",
                        "severity": FindingSeverity.WARNING.value,
                        "title": f"Unordered item on invoice: '{line.description}'",
                        "description": (
                            f"Item '{line.description}' billed on invoice was not found on Purchase Order {po.po_number}."
                        ),
                        "confidence": 0.95,
                        "financial_impact": float(line.line_total or 0.0),
                        "evidence": {
                            "item_code": line.item_code,
                            "description": line.description,
                            "line_total": float(line.line_total or 0.0),
                            "po_number": po.po_number,
                        },
                    }
                    findings.append(finding)
                    evidence_list.append(finding["evidence"])
                else:
                    po_price = Decimal(str(matched_po_line.unit_price or 0.0))
                    inv_price = Decimal(str(line.unit_price or 0.0))

                    if po_price > 0 and inv_price > po_price:
                        price_diff = inv_price - po_price
                        price_pct = (float(price_diff) / float(po_price)) * 100.0

                        if price_pct > ctx.price_tolerance_pct:
                            line_impact = price_diff * Decimal(str(line.quantity or 1.0))
                            financial_impact_total += line_impact
                            finding = {
                                "finding_type": "PRICE_VARIANCE_DISCREPANCY",
                                "severity": FindingSeverity.ERROR.value if price_pct > 15.0 else FindingSeverity.WARNING.value,
                                "title": f"Unit price variance on '{line.description}': +{price_pct:.1f}%",
                                "description": (
                                    f"Billed unit price {float(inv_price):.2f} exceeds PO agreed unit price "
                                    f"{float(po_price):.2f} by {price_pct:.1f}%. Impact: {float(line_impact):.2f}."
                                ),
                                "confidence": 1.0,
                                "financial_impact": float(line_impact),
                                "evidence": {
                                    "item_description": line.description,
                                    "invoice_unit_price": float(inv_price),
                                    "po_unit_price": float(po_price),
                                    "tolerance_pct": ctx.price_tolerance_pct,
                                    "variance_pct": round(price_pct, 2),
                                    "variance_amount": float(line_impact),
                                },
                            }
                            findings.append(finding)
                            evidence_list.append(finding["evidence"])

        # 4. Goods Receipt Notes (GRN) Quantity Matching (3-Way Match)
        grns = ctx.grns
        if po and not grns and getattr(po, "requires_grn", True):
            finding = {
                "finding_type": "MISSING_GRN_RECORD",
                "severity": FindingSeverity.ERROR.value,
                "title": f"Missing Goods Receipt Note (GRN) for PO {po.po_number}",
                "description": (
                    f"Purchase Order {po.po_number} requires 3-way matching, but no warehouse Goods Receipt Note (GRN) "
                    f"has been recorded as received. Billed items cannot be confirmed delivered."
                ),
                "confidence": 1.0,
                "financial_impact": float(header_total),
                "evidence": {
                    "po_number": po.po_number,
                    "grn_count": 0,
                    "requires_grn": True,
                },
            }
            findings.append(finding)
            evidence_list.append(finding["evidence"])
        elif grns and po:
            # Aggregate received/accepted quantities across GRN lines
            grn_quantities_by_po_line: Dict[int, Decimal] = {}
            for grn in grns:
                for g_line in (grn.lines or []):
                    if g_line.po_line_id:
                        acc_qty = Decimal(str(g_line.accepted_quantity or g_line.received_quantity or 0.0))
                        grn_quantities_by_po_line[g_line.po_line_id] = (
                            grn_quantities_by_po_line.get(g_line.po_line_id, Decimal("0.00")) + acc_qty
                        )

            for line in line_items:
                billed_qty = Decimal(str(line.quantity or 0.0))
                # Match to PO line ID if available
                matching_po_lines = [
                    p for p in (po.lines or [])
                    if (p.item_code and p.item_code == line.item_code)
                    or (p.description and p.description.strip().lower() == (line.description or "").strip().lower())
                ]
                if matching_po_lines:
                    po_line_target = matching_po_lines[0]
                    received_qty = grn_quantities_by_po_line.get(po_line_target.id, Decimal("0.00"))

                    if billed_qty > received_qty:
                        qty_diff = billed_qty - received_qty
                        qty_impact = qty_diff * Decimal(str(line.unit_price or 0.0))
                        financial_impact_total += qty_impact
                        finding = {
                            "finding_type": "QUANTITY_OVERBILLING_DISCREPANCY",
                            "severity": FindingSeverity.ERROR.value,
                            "title": f"Quantity mismatch on '{line.description}': billed {float(billed_qty)}, received {float(received_qty)}",
                            "description": (
                                f"Invoice bills for quantity {float(billed_qty)}, but warehouse receipts only confirm "
                                f"{float(received_qty)} units accepted. Excess billed: {float(qty_diff)} units ({float(qty_impact):.2f})."
                            ),
                            "confidence": 1.0,
                            "financial_impact": float(qty_impact),
                            "evidence": {
                                "item_description": line.description,
                                "billed_quantity": float(billed_qty),
                                "received_quantity": float(received_qty),
                                "overbilled_quantity": float(qty_diff),
                                "financial_exposure": float(qty_impact),
                            },
                        }
                        findings.append(finding)
                        evidence_list.append(finding["evidence"])

        # Compute empirical risk score
        risk_score = 0.0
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
            f"Finance matching executed with {len(findings)} findings. "
            f"Total financial variance exposure: {float(financial_impact_total):.2f}."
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
                "line_items_evaluated": len(line_items),
                "total_variance_exposure": float(financial_impact_total),
                "has_po_match": po is not None,
                "grn_count": len(grns),
            },
            data_sufficiency="SUFFICIENT" if (po and (grns or not getattr(po, "requires_grn", True))) else "PARTIAL",
        )
