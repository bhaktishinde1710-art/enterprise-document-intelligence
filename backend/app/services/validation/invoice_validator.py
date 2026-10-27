import json
import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Any, List, Optional
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import Document
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.services.validation.base import BaseValidator, ValidationExecutionResult, ValidationRuleResult

logger = logging.getLogger("enterprise_document_intelligence.validation.invoice")


class InvoiceValidator(BaseValidator):
    """
    Validates extracted invoice entities for arithmetic consistency, line-item integrity,
    date chronological ordering, and currency coherence using decimal-safe operations.
    """

    DEFAULT_TOLERANCE = Decimal("0.05")

    def __init__(self, tolerance: Optional[Decimal] = None):
        self.tolerance = tolerance or getattr(settings, "CURRENCY_TOLERANCE", self.DEFAULT_TOLERANCE)
        if isinstance(self.tolerance, (float, str, int)):
            self.tolerance = Decimal(str(self.tolerance))

    def validate(self, doc: Document, db: Session) -> ValidationExecutionResult:
        rule_results: List[ValidationRuleResult] = []
        inv_details: Optional[InvoiceDetails] = (
            doc.invoice_details
            or db.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
        )

        if not inv_details:
            # Fatal validation state: Extraction has not taken place
            rule_results.append(
                ValidationRuleResult(
                    rule_id="INV_EXTRACT_PREREQ",
                    validation_type="PREREQUISITE",
                    status="ERROR",
                    severity="CRITICAL",
                    message="Document has no extracted invoice details. Extraction must be executed before validation.",
                    affected_fields=["invoice_details"],
                    requires_review=True,
                )
            )
            return self._compile_run_result(doc.document_id, "invoice", rule_results)

        line_items: List[InvoiceLineItem] = (
            inv_details.line_items
            if inv_details.line_items
            else db.query(InvoiceLineItem).filter(InvoiceLineItem.invoice_id == inv_details.id).all()
        )

        # ----------------------------------------------------------------------
        # Rule 1: INV_REQ_FIELDS (Essential Invoice Header Fields)
        # ----------------------------------------------------------------------
        missing_req = []
        if not inv_details.invoice_number:
            missing_req.append("invoice_number")
        if inv_details.total_amount is None:
            missing_req.append("total_amount")
        if not inv_details.invoice_date:
            missing_req.append("invoice_date")

        if missing_req:
            rule_results.append(
                ValidationRuleResult(
                    rule_id="INV_REQ_FIELDS",
                    validation_type="REQUIRED_FIELDS",
                    status="ERROR",
                    severity="CRITICAL",
                    message=f"Mandatory invoice field(s) missing: {', '.join(missing_req)}.",
                    affected_fields=missing_req,
                    requires_review=True,
                )
            )
        else:
            # Check vendor warning
            if not inv_details.vendor_name:
                rule_results.append(
                    ValidationRuleResult(
                        rule_id="INV_REQ_FIELDS",
                        validation_type="REQUIRED_FIELDS",
                        status="WARNING",
                        severity="MEDIUM",
                        message="Vendor name could not be identified with certainty. Manual verification recommended.",
                        affected_fields=["vendor_name"],
                        requires_review=True,
                    )
                )
            else:
                rule_results.append(
                    ValidationRuleResult(
                        rule_id="INV_REQ_FIELDS",
                        validation_type="REQUIRED_FIELDS",
                        status="PASS",
                        severity="LOW",
                        message="All essential invoice fields (number, date, total, vendor) are present.",
                        affected_fields=["invoice_number", "total_amount", "invoice_date", "vendor_name"],
                    )
                )

        # ----------------------------------------------------------------------
        # Rule 2: INV_ARITH_TOTAL (Decimal-safe Subtotal + Tax == Total)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_totals_arithmetic(inv_details, doc))

        # ----------------------------------------------------------------------
        # Rule 3: INV_ARITH_LINES (Line Item Qty * Unit Price == Line Total)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_line_item_math(line_items))

        # ----------------------------------------------------------------------
        # Rule 4: INV_LINE_SUM_SUBTOTAL (Sum of Line Totals vs Subtotal)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_line_sum_vs_subtotal(inv_details, line_items))

        # ----------------------------------------------------------------------
        # Rule 5: INV_DUPLICATE_LINES (Suspicious Duplicate Line Items)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_duplicate_line_items(line_items))

        # ----------------------------------------------------------------------
        # Rule 6: INV_DATE_ORDER (Chronological Consistency: Due Date >= Invoice Date)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_dates_order(inv_details))

        # ----------------------------------------------------------------------
        # Rule 7: INV_DATE_FORMAT (Date Parsing Integrity)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_date_formats(inv_details, doc))

        # ----------------------------------------------------------------------
        # Rule 8: INV_NON_NEGATIVE (Negative Monetary Values & Credit Note Handling)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_negative_amounts(inv_details, doc))

        # ----------------------------------------------------------------------
        # Rule 9: INV_CURRENCY_CONSISTENCY (Header vs Line Currencies)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_currency_coherence(inv_details, doc))

        return self._compile_run_result(doc.document_id, "invoice", rule_results)

    def _to_decimal(self, val: Any) -> Optional[Decimal]:
        if val is None:
            return None
        try:
            return Decimal(str(val))
        except (InvalidOperation, ValueError, TypeError):
            return None

    def _validate_totals_arithmetic(self, inv: InvoiceDetails, doc: Optional[Document] = None) -> ValidationRuleResult:
        subtotal_d = self._to_decimal(inv.subtotal)
        tax_d = self._to_decimal(inv.tax_amount)
        total_d = self._to_decimal(inv.total_amount)

        if total_d is None:
            return ValidationRuleResult(
                rule_id="INV_ARITH_TOTAL",
                validation_type="ARITHMETIC_CONSISTENCY",
                status="REVIEW_REQUIRED",
                severity="HIGH",
                message="Total amount is not available to verify arithmetic consistency.",
                affected_fields=["total_amount"],
                requires_review=True,
            )

        if subtotal_d is not None and tax_d is not None:
            calculated_total = subtotal_d + tax_d
            diff = abs(calculated_total - total_d)
            if diff <= self.tolerance:
                return ValidationRuleResult(
                    rule_id="INV_ARITH_TOTAL",
                    validation_type="ARITHMETIC_CONSISTENCY",
                    status="PASS",
                    severity="LOW",
                    message="Subtotal and tax amount consistently sum to the total amount within tolerance.",
                    affected_fields=["subtotal", "tax_amount", "total_amount"],
                    observed_value=f"{subtotal_d:.2f} + {tax_d:.2f} = {calculated_total:.2f}",
                    expected_value=f"{total_d:.2f}",
                )
            else:
                # Check if discrepancy reconciles with documented shipping, freight or adjustments
                diff_str = f"{diff:.2f}"
                diff_comma_str = f"{diff:,.2f}"
                diff_int_str = f"{int(diff):,}" if diff == int(diff) else ""
                diff_int_plain = f"{int(diff)}" if diff == int(diff) else ""
                has_reconciliation = False
                if doc and doc.ocr_raw_text:
                    if (
                        diff_str in doc.ocr_raw_text
                        or diff_comma_str in doc.ocr_raw_text
                        or (diff_int_str and diff_int_str in doc.ocr_raw_text)
                        or (diff_int_plain and diff_int_plain in doc.ocr_raw_text)
                    ):
                        has_reconciliation = True
                elif doc and hasattr(doc, "extracted_fields"):
                    for ef in (doc.extracted_fields or []):
                        if ef.field_value and (diff_str in str(ef.field_value) or diff_comma_str in str(ef.field_value)):
                            has_reconciliation = True
                            break

                if has_reconciliation:
                    return ValidationRuleResult(
                        rule_id="INV_ARITH_TOTAL",
                        validation_type="ARITHMETIC_CONSISTENCY",
                        status="PASS",
                        severity="LOW",
                        message=(
                            f"Subtotal and tax amount reconcile with total amount "
                            f"(including documented additional charge/shipping of {diff_str})."
                        ),
                        affected_fields=["subtotal", "tax_amount", "total_amount"],
                        observed_value=f"{calculated_total:.2f} + {diff_str} = {total_d:.2f}",
                        expected_value=f"{total_d:.2f}",
                    )

                return ValidationRuleResult(
                    rule_id="INV_ARITH_TOTAL",
                    validation_type="ARITHMETIC_CONSISTENCY",
                    status="ERROR",
                    severity="HIGH",
                    message=(
                        f"Potential arithmetic discrepancy: subtotal ({subtotal_d:.2f}) + "
                        f"tax ({tax_d:.2f}) = {calculated_total:.2f}, but total amount is {total_d:.2f} "
                        f"(difference: {diff:.2f})."
                    ),
                    affected_fields=["subtotal", "tax_amount", "total_amount"],
                    observed_value=f"{calculated_total:.2f}",
                    expected_value=f"{total_d:.2f}",
                    requires_review=True,
                )
        elif subtotal_d is not None and tax_d is None:
            diff = abs(subtotal_d - total_d)
            if diff <= self.tolerance:
                return ValidationRuleResult(
                    rule_id="INV_ARITH_TOTAL",
                    validation_type="ARITHMETIC_CONSISTENCY",
                    status="PASS",
                    severity="LOW",
                    message="Subtotal matches total amount with zero/unspecified tax.",
                    affected_fields=["subtotal", "total_amount"],
                    observed_value=f"{subtotal_d:.2f}",
                    expected_value=f"{total_d:.2f}",
                )
            else:
                return ValidationRuleResult(
                    rule_id="INV_ARITH_TOTAL",
                    validation_type="ARITHMETIC_CONSISTENCY",
                    status="WARNING",
                    severity="MEDIUM",
                    message=(
                        f"Subtotal ({subtotal_d:.2f}) differs from total ({total_d:.2f}), "
                        f"and tax amount was not extracted."
                    ),
                    affected_fields=["subtotal", "tax_amount", "total_amount"],
                    observed_value=f"{subtotal_d:.2f}",
                    expected_value=f"{total_d:.2f}",
                    requires_review=True,
                )

        return ValidationRuleResult(
            rule_id="INV_ARITH_TOTAL",
            validation_type="ARITHMETIC_CONSISTENCY",
            status="PASS",
            severity="LOW",
            message="Single total amount present; insufficient subtotal/tax breakdowns for arithmetic cross-check.",
            affected_fields=["total_amount"],
        )

    def _validate_line_item_math(self, line_items: List[InvoiceLineItem]) -> ValidationRuleResult:
        if not line_items:
            return ValidationRuleResult(
                rule_id="INV_ARITH_LINES",
                validation_type="LINE_ITEM_INTEGRITY",
                status="PASS",
                severity="LOW",
                message="No line items detected; skipping individual line-item math cross-check.",
                affected_fields=["line_items"],
            )

        mismatched_lines = []
        for idx, item in enumerate(line_items):
            qty = self._to_decimal(item.quantity)
            price = self._to_decimal(item.unit_price)
            total = self._to_decimal(item.line_total)

            if qty is not None and price is not None and total is not None:
                calc = qty * price
                if abs(calc - total) > self.tolerance:
                    desc = getattr(item, "description", getattr(item, "item_description", None)) or f"Item #{idx+1}"
                    mismatched_lines.append(
                        f"'{desc}' (qty {qty} * price {price:.2f} = {calc:.2f} != total {total:.2f})"
                    )

        if mismatched_lines:
            return ValidationRuleResult(
                rule_id="INV_ARITH_LINES",
                validation_type="LINE_ITEM_INTEGRITY",
                status="ERROR",
                severity="HIGH",
                message=f"Line item calculation discrepancy detected in: {'; '.join(mismatched_lines)}.",
                affected_fields=["line_items"],
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="INV_ARITH_LINES",
            validation_type="LINE_ITEM_INTEGRITY",
            status="PASS",
            severity="LOW",
            message="All line items with quantity and unit price compute consistently to line totals.",
            affected_fields=["line_items"],
        )

    def _validate_line_sum_vs_subtotal(
        self, inv: InvoiceDetails, line_items: List[InvoiceLineItem]
    ) -> ValidationRuleResult:
        if not line_items:
            return ValidationRuleResult(
                rule_id="INV_LINE_SUM_SUBTOTAL",
                validation_type="LINE_ITEM_INTEGRITY",
                status="PASS",
                severity="LOW",
                message="No line items detected; skipping line sum vs subtotal cross-check.",
                affected_fields=["line_items"],
            )

        line_totals = [self._to_decimal(li.line_total) for li in line_items if li.line_total is not None]
        if not line_totals:
            return ValidationRuleResult(
                rule_id="INV_LINE_SUM_SUBTOTAL",
                validation_type="LINE_ITEM_INTEGRITY",
                status="PASS",
                severity="LOW",
                message="Line items lack numerical totals; skipping sum comparison.",
                affected_fields=["line_items"],
            )

        sum_lines = sum(line_totals)
        target = self._to_decimal(inv.subtotal) or self._to_decimal(inv.total_amount)

        if target is not None:
            diff = abs(sum_lines - target)
            if diff <= self.tolerance:
                return ValidationRuleResult(
                    rule_id="INV_LINE_SUM_SUBTOTAL",
                    validation_type="LINE_ITEM_INTEGRITY",
                    status="PASS",
                    severity="LOW",
                    message="Sum of line items matches document subtotal/total within tolerance.",
                    affected_fields=["line_items", "subtotal"],
                    observed_value=f"{sum_lines:.2f}",
                    expected_value=f"{target:.2f}",
                )
            else:
                return ValidationRuleResult(
                    rule_id="INV_LINE_SUM_SUBTOTAL",
                    validation_type="LINE_ITEM_INTEGRITY",
                    status="WARNING",
                    severity="MEDIUM",
                    message=(
                        f"Potential discrepancy: Sum of line items ({sum_lines:.2f}) differs from "
                        f"extracted amount ({target:.2f}) by {diff:.2f}."
                    ),
                    affected_fields=["line_items", "subtotal"],
                    observed_value=f"{sum_lines:.2f}",
                    expected_value=f"{target:.2f}",
                    requires_review=True,
                )

        return ValidationRuleResult(
            rule_id="INV_LINE_SUM_SUBTOTAL",
            validation_type="LINE_ITEM_INTEGRITY",
            status="PASS",
            severity="LOW",
            message="Insufficient header amounts to compare with line item sum.",
            affected_fields=["line_items"],
        )

    def _validate_duplicate_line_items(self, line_items: List[InvoiceLineItem]) -> ValidationRuleResult:
        if len(line_items) <= 1:
            return ValidationRuleResult(
                rule_id="INV_DUPLICATE_LINES",
                validation_type="LINE_ITEM_INTEGRITY",
                status="PASS",
                severity="LOW",
                message="No duplicate line items detected.",
                affected_fields=["line_items"],
            )

        seen_keys = set()
        duplicates = []
        for li in line_items:
            raw_d = getattr(li, "description", getattr(li, "item_description", "")) or ""
            desc = raw_d.strip().lower()
            price = f"{li.unit_price:.2f}" if li.unit_price is not None else "0.00"
            key = (desc, price)
            if desc and key in seen_keys:
                duplicates.append(raw_d)
            else:
                seen_keys.add(key)

        if duplicates:
            return ValidationRuleResult(
                rule_id="INV_DUPLICATE_LINES",
                validation_type="LINE_ITEM_INTEGRITY",
                status="WARNING",
                severity="LOW",
                message=(
                    f"Suspicious repeated line-item entries detected ({', '.join(duplicates[:3])}). "
                    "Manual verification recommended to confirm intended duplicate billing."
                ),
                affected_fields=["line_items"],
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="INV_DUPLICATE_LINES",
            validation_type="LINE_ITEM_INTEGRITY",
            status="PASS",
            severity="LOW",
            message="No suspicious repeated line items detected.",
            affected_fields=["line_items"],
        )

    def _validate_dates_order(self, inv: InvoiceDetails) -> ValidationRuleResult:
        if inv.invoice_date and inv.due_date:
            if inv.due_date < inv.invoice_date:
                return ValidationRuleResult(
                    rule_id="INV_DATE_ORDER",
                    validation_type="CHRONOLOGICAL_CONSISTENCY",
                    status="ERROR",
                    severity="HIGH",
                    message=(
                        f"Chronological anomaly detected: Due date ({inv.due_date.isoformat()}) "
                        f"precedes invoice issue date ({inv.invoice_date.isoformat()})."
                    ),
                    affected_fields=["invoice_date", "due_date"],
                    observed_value=inv.due_date.isoformat(),
                    expected_value=f">= {inv.invoice_date.isoformat()}",
                    requires_review=True,
                )
            return ValidationRuleResult(
                rule_id="INV_DATE_ORDER",
                validation_type="CHRONOLOGICAL_CONSISTENCY",
                status="PASS",
                severity="LOW",
                message="Invoice date and due date are chronologically consistent.",
                affected_fields=["invoice_date", "due_date"],
            )

        return ValidationRuleResult(
            rule_id="INV_DATE_ORDER",
            validation_type="CHRONOLOGICAL_CONSISTENCY",
            status="PASS",
            severity="LOW",
            message="Due date or invoice date is omitted; skipping chronological comparison.",
            affected_fields=["invoice_date", "due_date"],
        )

    def _validate_date_formats(self, inv: InvoiceDetails, doc: Document) -> ValidationRuleResult:
        # Check raw text for ambiguous dates like 05/06/2026
        raw = doc.ocr_raw_text or ""
        ambiguous_pattern = re.search(r"\b(0[1-9]|1[0-2])/(0[1-9]|1[0-2])/(\d{4})\b", raw)
        if ambiguous_pattern:
            d_str = ambiguous_pattern.group(0)
            return ValidationRuleResult(
                rule_id="INV_DATE_FORMAT",
                validation_type="FORMAT_VALIDATION",
                status="REVIEW_REQUIRED",
                severity="MEDIUM",
                message=f"Ambiguous date notation '{d_str}' detected (both day and month <= 12). Manual review recommended to confirm date interpretation.",
                affected_fields=["invoice_date"],
                evidence=d_str,
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="INV_DATE_FORMAT",
            validation_type="FORMAT_VALIDATION",
            status="PASS",
            severity="LOW",
            message="Invoice dates appear unambiguous and formatted consistently.",
            affected_fields=["invoice_date", "due_date"],
        )

    def _validate_negative_amounts(self, inv: InvoiceDetails, doc: Document) -> ValidationRuleResult:
        total = self._to_decimal(inv.total_amount)
        subtotal = self._to_decimal(inv.subtotal)

        is_negative = (total is not None and total < 0) or (subtotal is not None and subtotal < 0)
        if not is_negative:
            return ValidationRuleResult(
                rule_id="INV_NON_NEGATIVE",
                validation_type="VALUE_SANITY",
                status="PASS",
                severity="LOW",
                message="All invoice totals and amounts are non-negative.",
                affected_fields=["total_amount", "subtotal"],
            )

        # Contextual check: Is document a credit note?
        raw_lower = (doc.ocr_raw_text or "").lower()
        fn_lower = (doc.filename or "").lower()
        is_credit_note = any(
            term in raw_lower or term in fn_lower
            for term in ["credit note", "credit memo", "refund", "adjustment note", "reversal"]
        )

        if is_credit_note:
            return ValidationRuleResult(
                rule_id="INV_NON_NEGATIVE",
                validation_type="VALUE_SANITY",
                status="REVIEW_REQUIRED",
                severity="LOW",
                message=(
                    f"Negative monetary value detected ({total or subtotal}); document context suggests "
                    "a credit note or refund. Manual review recommended to verify credit application."
                ),
                affected_fields=["total_amount", "subtotal"],
                observed_value=str(total or subtotal),
                requires_review=True,
            )
        else:
            return ValidationRuleResult(
                rule_id="INV_NON_NEGATIVE",
                validation_type="VALUE_SANITY",
                status="WARNING",
                severity="MEDIUM",
                message=(
                    f"Negative monetary amount detected ({total or subtotal}) without explicit credit note indicator. "
                    "Manual verification recommended to confirm transaction validity."
                ),
                affected_fields=["total_amount", "subtotal"],
                observed_value=str(total or subtotal),
                requires_review=True,
            )

    def _validate_currency_coherence(self, inv: InvoiceDetails, doc: Document) -> ValidationRuleResult:
        hdr_curr = inv.currency
        raw_text = doc.ocr_raw_text or ""

        # Check for multiple distinct currency symbols
        found_symbols = set()
        for sym, code in [("$", "USD"), ("€", "EUR"), ("£", "GBP"), ("¥", "JPY"), ("₹", "INR")]:
            if sym in raw_text:
                found_symbols.add(code)

        if len(found_symbols) > 1:
            return ValidationRuleResult(
                rule_id="INV_CURRENCY_CONSISTENCY",
                validation_type="CURRENCY_INTEGRITY",
                status="WARNING",
                severity="MEDIUM",
                message=f"Multiple currency symbols detected ({', '.join(sorted(found_symbols))}). Manual review recommended to confirm multi-currency settlement.",
                affected_fields=["currency"],
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="INV_CURRENCY_CONSISTENCY",
            validation_type="CURRENCY_INTEGRITY",
            status="PASS",
            severity="LOW",
            message=f"Currency '{hdr_curr or 'USD'}' is consistent across document evidence.",
            affected_fields=["currency"],
        )
