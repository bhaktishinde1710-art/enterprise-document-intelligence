import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Set, Tuple

from app.models.ap import (
    FindingSeverity,
    GRNStatus,
    MatchMode,
    POStatus,
    ReconciliationStatus,
)
from app.schemas.ap import MatchingToleranceConfig

logger = logging.getLogger("enterprise_document_intelligence.ap_matcher")

RULESET_VERSION = "v1.0.0"
ROUND_CENTS = Decimal("0.01")
ROUND_QTY = Decimal("0.0001")


def to_decimal(val: Any, default: Decimal = Decimal("0.00")) -> Decimal:
    """Safely converts numbers/floats/strings to Python Decimal without binary float imprecision."""
    if val is None:
        return default
    if isinstance(val, Decimal):
        return val
    try:
        # If float, convert to string representation first to avoid IEEE-754 precision noise
        return Decimal(str(val).strip().replace(",", ""))
    except Exception:
        return default


def normalize_str(s: Optional[str]) -> str:
    """Normalizes whitespace and converts to uppercase for reliable matching."""
    if not s:
        return ""
    return re.sub(r"\s+", " ", str(s)).strip().upper()


def tokenize_text(s: Optional[str]) -> Set[str]:
    """Extracts alphanumeric tokens from a description string."""
    if not s:
        return set()
    cleaned = re.sub(r"[^\w\s]", " ", str(s).lower())
    return {w for w in cleaned.split() if len(w) > 1}


def token_similarity(s1: str, s2: str) -> float:
    """Computes Jaccard similarity between alphanumeric token sets."""
    t1 = tokenize_text(s1)
    t2 = tokenize_text(s2)
    if not t1 or not t2:
        return 0.0
    intersection = t1.intersection(t2)
    union = t1.union(t2)
    return len(intersection) / float(len(union))


@dataclass
class FindingDTO:
    finding_code: str
    rule_id: str
    rule_version: str
    severity: FindingSeverity
    title: str
    description: str
    invoice_id: Optional[int] = None
    invoice_line_id: Optional[int] = None
    po_id: Optional[int] = None
    po_line_id: Optional[int] = None
    grn_id: Optional[int] = None
    grn_line_id: Optional[int] = None
    expected_value: Optional[str] = None
    actual_value: Optional[str] = None
    variance_amount: Optional[Decimal] = None
    variance_percentage: Optional[Decimal] = None
    tolerance_threshold: Optional[str] = None
    is_review_required: bool = True
    source_evidence: Optional[Dict[str, Any]] = None
    recommended_action: Optional[str] = None


@dataclass
class LineAllocationDTO:
    invoice_line_id: int
    po_line_id: Optional[int]
    grn_line_id: Optional[int]
    allocated_quantity: Decimal
    allocated_amount: Decimal
    match_type: str
    confidence_score: Decimal


@dataclass
class ReconciliationResult:
    status: ReconciliationStatus
    match_mode: MatchMode
    ruleset_version: str
    findings: List[FindingDTO]
    line_allocations: List[LineAllocationDTO]
    rules_applied_snapshot: Dict[str, Any]
    input_summary_snapshot: Dict[str, Any]
    total_variance_amount: Decimal
    summary: str


class ThreeWayMatchingEngine:
    """
    Deterministic Accounts Payable (AP) Three-Way Matching Engine.
    Enforces strict mathematical verification and explainable discrepancy reporting
    between Vendor Invoices, Purchase Orders, and Goods Receipts.
    """

    def __init__(self, tolerances: Optional[MatchingToleranceConfig] = None):
        self.tolerances = tolerances or MatchingToleranceConfig()
        self.ruleset_version = RULESET_VERSION

    def reconcile(
        self,
        invoice: Any,
        purchase_order: Optional[Any] = None,
        goods_receipt: Optional[Any] = None,
        duplicate_candidates: Optional[List[Any]] = None,
        match_mode: Optional[MatchMode] = None,
    ) -> ReconciliationResult:
        """
        Executes deterministic multi-way reconciliation against provided financial records.
        """
        findings: List[FindingDTO] = []
        line_allocations: List[LineAllocationDTO] = []

        # Determine effective matching mode
        effective_mode = match_mode
        if not effective_mode:
            if purchase_order and goods_receipt:
                effective_mode = MatchMode.THREE_WAY
            elif purchase_order:
                effective_mode = MatchMode.TWO_WAY
            else:
                effective_mode = MatchMode.NON_PO

        # 1. Snapshot generation
        input_snapshot = self._build_input_snapshot(invoice, purchase_order, goods_receipt)
        rules_snapshot = self.tolerances.model_dump(mode="json")

        # 2. Duplicate Detection
        self._check_duplicate_invoices(invoice, duplicate_candidates, findings)

        # 3. Mode-specific reconciliation
        if effective_mode == MatchMode.NON_PO:
            self._reconcile_non_po(invoice, findings)
        else:
            if not purchase_order:
                findings.append(
                    FindingDTO(
                        finding_code="PURCHASE_ORDER_MISSING",
                        rule_id="RULE_PO_MANDATORY",
                        rule_version=self.ruleset_version,
                        severity=FindingSeverity.ERROR,
                        title="Missing Purchase Order",
                        description=f"Invoice #{invoice.invoice_number} is flagged for {effective_mode.value} match but no Purchase Order is linked.",
                        invoice_id=invoice.id,
                        expected_value=getattr(invoice, "po_reference", None) or "Linked Purchase Order",
                        actual_value="None",
                        is_review_required=True,
                        recommended_action="Link a valid purchase order or convert invoice to Non-PO policy.",
                    )
                )
            else:
                # 3.1 Header Reconciliation
                self._reconcile_headers(invoice, purchase_order, goods_receipt, effective_mode, findings)

                # 3.2 Line Item Reconciliation & Allocations
                self._reconcile_lines(invoice, purchase_order, goods_receipt, effective_mode, findings, line_allocations)

                # 3.3 Freight, Discounts, Taxes, and Invoice Totals
                self._reconcile_financial_totals(invoice, purchase_order, findings)

        # 4. Final Status Evaluation
        status, total_variance, summary = self._evaluate_outcome(findings)

        return ReconciliationResult(
            status=status,
            match_mode=effective_mode,
            ruleset_version=self.ruleset_version,
            findings=findings,
            line_allocations=line_allocations,
            rules_applied_snapshot=rules_snapshot,
            input_summary_snapshot=input_snapshot,
            total_variance_amount=total_variance,
            summary=summary,
        )

    # ============================================================
    # Rule Evaluation Helpers
    # ============================================================

    def _check_duplicate_invoices(
        self,
        invoice: Any,
        duplicates: Optional[List[Any]],
        findings: List[FindingDTO],
    ) -> None:
        """Flags potential duplicate invoice submissions for fraud/overpayment prevention."""
        if not duplicates:
            return

        for dup in duplicates:
            if dup.id != invoice.id:
                findings.append(
                    FindingDTO(
                        finding_code="DUPLICATE_INVOICE_DETECTED",
                        rule_id="RULE_DUP_001",
                        rule_version=self.ruleset_version,
                        severity=FindingSeverity.CRITICAL,
                        title="Duplicate Invoice Detected",
                        description=(
                            f"Invoice #{invoice.invoice_number} from vendor '{invoice.vendor_name}' matches "
                            f"previously registered Invoice ID {dup.id} (total amount {dup.total_amount} {dup.currency})."
                        ),
                        invoice_id=invoice.id,
                        expected_value="Unique invoice number per vendor",
                        actual_value=f"Matched existing Invoice #{dup.invoice_number} (ID {dup.id})",
                        is_review_required=True,
                        recommended_action="Reject invoice submission or verify credit note / replacement status.",
                    )
                )

    def _reconcile_headers(
        self,
        invoice: Any,
        po: Any,
        grn: Optional[Any],
        mode: MatchMode,
        findings: List[FindingDTO],
    ) -> None:
        """Validates vendor identity, currency, PO reference, and GRN readiness."""
        # 1. Currency Compatibility
        inv_curr = normalize_str(getattr(invoice, "currency", "INR"))
        po_curr = normalize_str(getattr(po, "currency", "INR"))
        if inv_curr != po_curr:
            findings.append(
                FindingDTO(
                    finding_code="CURRENCY_MISMATCH",
                    rule_id="RULE_HDR_CURRENCY",
                    rule_version=self.ruleset_version,
                    severity=FindingSeverity.CRITICAL,
                    title="Currency Mismatch",
                    description=f"Invoiced currency '{inv_curr}' does not match Purchase Order currency '{po_curr}'.",
                    invoice_id=invoice.id,
                    po_id=po.id,
                    expected_value=po_curr,
                    actual_value=inv_curr,
                    is_review_required=True,
                    recommended_action="Review vendor foreign exchange contract or reissue invoice in PO currency.",
                )
            )

        # 2. Vendor Identity
        inv_vendor = normalize_str(getattr(invoice, "vendor_name", ""))
        po_vendor = normalize_str(getattr(po, "vendor_name", ""))
        vendor_sim = token_similarity(inv_vendor, po_vendor)
        if vendor_sim < 0.35 and inv_vendor != po_vendor:
            findings.append(
                FindingDTO(
                    finding_code="VENDOR_IDENTITY_MISMATCH",
                    rule_id="RULE_HDR_VENDOR",
                    rule_version=self.ruleset_version,
                    severity=FindingSeverity.ERROR,
                    title="Vendor Identity Mismatch",
                    description=f"Invoiced vendor '{invoice.vendor_name}' differs significantly from PO vendor '{po.vendor_name}'.",
                    invoice_id=invoice.id,
                    po_id=po.id,
                    expected_value=po.vendor_name,
                    actual_value=invoice.vendor_name,
                    is_review_required=True,
                    recommended_action="Verify vendor master record and legal entity subsidiary name.",
                )
            )

        # 3. PO Reference Check (if invoice text specifies PO)
        inv_po_ref = normalize_str(getattr(invoice, "po_reference", ""))
        if inv_po_ref and inv_po_ref != normalize_str(po.po_number):
            findings.append(
                FindingDTO(
                    finding_code="PO_REFERENCE_MISMATCH",
                    rule_id="RULE_HDR_PO_REF",
                    rule_version=self.ruleset_version,
                    severity=FindingSeverity.WARNING,
                    title="PO Reference Discrepancy",
                    description=f"Invoiced PO reference '{invoice.po_reference}' does not match linked PO '{po.po_number}'.",
                    invoice_id=invoice.id,
                    po_id=po.id,
                    expected_value=po.po_number,
                    actual_value=invoice.po_reference,
                    is_review_required=True,
                    recommended_action="Confirm that the invoice is billed against the intended purchase order.",
                )
            )

        # 4. Three-Way Goods Receipt Checks
        if mode == MatchMode.THREE_WAY:
            if not grn:
                if self.tolerances.require_receipt_for_goods:
                    findings.append(
                        FindingDTO(
                            finding_code="MISSING_GOODS_RECEIPT",
                            rule_id="RULE_GRN_MANDATORY",
                            rule_version=self.ruleset_version,
                            severity=FindingSeverity.ERROR,
                            title="Missing Goods Receipt Note",
                            description=f"Three-way matching requires an accepted Goods Receipt Note for PO #{po.po_number}.",
                            invoice_id=invoice.id,
                            po_id=po.id,
                            expected_value="Accepted Goods Receipt",
                            actual_value="None",
                            is_review_required=True,
                            recommended_action="Ensure warehouse team enters Goods Receipt Note before payment authorization.",
                        )
                    )
            else:
                # Verify GRN Status
                grn_status = getattr(grn, "status", GRNStatus.RECEIVED)
                if grn_status == GRNStatus.REJECTED:
                    findings.append(
                        FindingDTO(
                            finding_code="GOODS_RECEIPT_REJECTED",
                            rule_id="RULE_GRN_STATUS",
                            rule_version=self.ruleset_version,
                            severity=FindingSeverity.CRITICAL,
                            title="Goods Receipt Rejected",
                            description=f"Goods Receipt #{grn.grn_number} was rejected during warehouse quality inspection.",
                            invoice_id=invoice.id,
                            grn_id=grn.id,
                            expected_value=f"{GRNStatus.RECEIVED.value} or {GRNStatus.INSPECTED.value}",
                            actual_value=grn_status.value,
                            is_review_required=True,
                            recommended_action="Hold invoice payment until replacement goods are delivered and accepted.",
                        )
                    )

    def _reconcile_lines(
        self,
        invoice: Any,
        po: Any,
        grn: Optional[Any],
        mode: MatchMode,
        findings: List[FindingDTO],
        line_allocations: List[LineAllocationDTO],
    ) -> None:
        """
        Matches line items deterministically using item codes and descriptions,
        reconciling quantities and unit prices against configured tolerances.
        """
        inv_lines = list(getattr(invoice, "line_items", []))
        po_lines = list(getattr(po, "lines", []))
        grn_lines = list(getattr(grn, "lines", [])) if grn else []

        matched_po_line_ids: Set[int] = set()
        matched_grn_line_ids: Set[int] = set()

        for inv_l in inv_lines:
            inv_code = normalize_str(getattr(inv_l, "item_code", ""))
            inv_desc = normalize_str(getattr(inv_l, "description", ""))
            inv_qty = to_decimal(getattr(inv_l, "quantity", Decimal("1.00")))
            inv_price = to_decimal(getattr(inv_l, "unit_price", Decimal("0.00")))
            inv_total = to_decimal(getattr(inv_l, "line_total", inv_qty * inv_price))

            # 1. Candidate PO line matching
            best_po_line = None
            best_match_type = "UNMATCHED"
            best_confidence = Decimal("0.00")

            # Pass A: Exact Item Code Match
            if inv_code:
                code_matches = [p for p in po_lines if normalize_str(getattr(p, "item_code", "")) == inv_code]
                if len(code_matches) == 1:
                    best_po_line = code_matches[0]
                    best_match_type = "EXACT_CODE"
                    best_confidence = Decimal("1.0000")

            # Pass B: Exact Description Match
            if not best_po_line and inv_desc:
                exact_desc_matches = [
                    p for p in po_lines
                    if normalize_str(getattr(p, "description", "")) == inv_desc
                    and p.id not in matched_po_line_ids
                ]
                if len(exact_desc_matches) == 1:
                    best_po_line = exact_desc_matches[0]
                    best_match_type = "EXACT_DESC"
                    best_confidence = Decimal("0.9500")

            # Pass C: Token Similarity Match with Strict Ambiguity Detection
            if not best_po_line and inv_desc:
                candidates: List[Tuple[Any, float]] = []
                for p in po_lines:
                    if p.id in matched_po_line_ids:
                        continue
                    p_desc = normalize_str(getattr(p, "description", ""))
                    sim = token_similarity(inv_desc, p_desc)
                    if sim >= 0.50:
                        candidates.append((p, sim))

                candidates.sort(key=lambda x: x[1], reverse=True)

                if candidates:
                    top_cand, top_score = candidates[0]
                    if len(candidates) > 1:
                        second_cand, second_score = candidates[1]
                        # If difference between top two candidates is small (< 0.15), it is AMBIGUOUS
                        if (top_score - second_score) < 0.15 and top_score < 0.90:
                            findings.append(
                                FindingDTO(
                                    finding_code="AMBIGUOUS_LINE_MATCH",
                                    rule_id="RULE_LINE_AMBIGUOUS",
                                    rule_version=self.ruleset_version,
                                    severity=FindingSeverity.WARNING,
                                    title="Ambiguous Line Item Match",
                                    description=(
                                        f"Invoice line #{inv_l.line_number} ('{inv_l.description}') ambiguously matches "
                                        f"multiple PO lines with similar descriptions (e.g. PO line #{top_cand.line_number} and #{second_cand.line_number}). "
                                        "Automated binding suppressed to prevent reconciliation errors."
                                    ),
                                    invoice_id=invoice.id,
                                    invoice_line_id=inv_l.id,
                                    is_review_required=True,
                                    recommended_action="Manually associate invoice line with the corresponding purchase order line.",
                                )
                            )
                        elif top_score >= 0.65:
                            best_po_line = top_cand
                            best_match_type = "FUZZY_DESC"
                            best_confidence = Decimal(str(round(top_score, 4)))
                    elif top_score >= 0.65:
                        best_po_line = top_cand
                        best_match_type = "FUZZY_DESC"
                        best_confidence = Decimal(str(round(top_score, 4)))

            # If PO line remains unmatched
            if not best_po_line:
                findings.append(
                    FindingDTO(
                        finding_code="LINE_NOT_IN_PO",
                        rule_id="RULE_LINE_PO_EXISTS",
                        rule_version=self.ruleset_version,
                        severity=FindingSeverity.ERROR,
                        title="Invoice Line Not in Purchase Order",
                        description=f"Line item '{inv_l.description}' (Line #{inv_l.line_number}, amount {inv_total}) does not correspond to any PO line.",
                        invoice_id=invoice.id,
                        invoice_line_id=inv_l.id,
                        expected_value="Valid PO Line",
                        actual_value=inv_l.description,
                        is_review_required=True,
                        recommended_action="Investigate additional charges or request revised invoice from vendor.",
                    )
                )
                continue

            matched_po_line_ids.add(best_po_line.id)

            # 2. Match corresponding Goods Receipt Line (if in 3-way mode)
            best_grn_line = None
            if mode == MatchMode.THREE_WAY and grn_lines:
                # Match by PO line foreign key or item code / description
                for gl in grn_lines:
                    if gl.id in matched_grn_line_ids:
                        continue
                    if getattr(gl, "po_line_id", None) == best_po_line.id:
                        best_grn_line = gl
                        break
                    if inv_code and normalize_str(getattr(gl, "item_code", "")) == inv_code:
                        best_grn_line = gl
                        break
                    if token_similarity(inv_desc, normalize_str(getattr(gl, "description", ""))) >= 0.70:
                        best_grn_line = gl
                        break

                if best_grn_line:
                    matched_grn_line_ids.add(best_grn_line.id)

            # Record allocation
            line_allocations.append(
                LineAllocationDTO(
                    invoice_line_id=inv_l.id,
                    po_line_id=best_po_line.id,
                    grn_line_id=best_grn_line.id if best_grn_line else None,
                    allocated_quantity=inv_qty,
                    allocated_amount=inv_total,
                    match_type=best_match_type,
                    confidence_score=best_confidence,
                )
            )

            # 3. Unit Price Reconciliation
            po_price = to_decimal(getattr(best_po_line, "unit_price", Decimal("0.00")))
            price_diff = (inv_price - po_price).quantize(ROUND_CENTS, rounding=ROUND_HALF_UP)

            if price_diff != Decimal("0.00"):
                abs_diff = abs(price_diff)
                pct_diff = (
                    (abs_diff / po_price).quantize(ROUND_QTY, rounding=ROUND_HALF_UP)
                    if po_price > 0
                    else Decimal("1.0000")
                )

                if price_diff > Decimal("0.00"):
                    # Price increase by vendor
                    within_abs = abs_diff <= self.tolerances.price_tolerance_absolute
                    within_pct = pct_diff <= self.tolerances.price_tolerance_percentage

                    if within_abs and within_pct:
                        findings.append(
                            FindingDTO(
                                finding_code="UNIT_PRICE_VARIANCE_TOLERATED",
                                rule_id="RULE_PRICE_TOLERANCE",
                                rule_version=self.ruleset_version,
                                severity=FindingSeverity.INFO,
                                title="Unit Price Variance (Within Tolerance)",
                                description=(
                                    f"Line #{inv_l.line_number} unit price {inv_price} exceeds PO price {po_price} by {abs_diff} "
                                    f"({pct_diff * 100:.2f}%), within configured tolerance ({self.tolerances.price_tolerance_absolute})."
                                ),
                                invoice_id=invoice.id,
                                invoice_line_id=inv_l.id,
                                po_id=po.id,
                                po_line_id=best_po_line.id,
                                expected_value=f"{po_price}",
                                actual_value=f"{inv_price}",
                                variance_amount=price_diff,
                                variance_percentage=pct_diff,
                                tolerance_threshold=f"abs: {self.tolerances.price_tolerance_absolute}, pct: {self.tolerances.price_tolerance_percentage * 100:.1f}%",
                                is_review_required=False,
                                recommended_action="Approve automatically under configured tolerance limits.",
                            )
                        )
                    else:
                        findings.append(
                            FindingDTO(
                                finding_code="UNIT_PRICE_VARIANCE_EXCEEDED",
                                rule_id="RULE_PRICE_TOLERANCE",
                                rule_version=self.ruleset_version,
                                severity=FindingSeverity.ERROR,
                                title="Unit Price Variance Exceeded",
                                description=(
                                    f"Line #{inv_l.line_number} unit price {inv_price} exceeds PO price {po_price} by {abs_diff} "
                                    f"({pct_diff * 100:.2f}%), exceeding configured tolerance ({self.tolerances.price_tolerance_absolute})."
                                ),
                                invoice_id=invoice.id,
                                invoice_line_id=inv_l.id,
                                po_id=po.id,
                                po_line_id=best_po_line.id,
                                expected_value=f"{po_price}",
                                actual_value=f"{inv_price}",
                                variance_amount=price_diff,
                                variance_percentage=pct_diff,
                                tolerance_threshold=f"abs: {self.tolerances.price_tolerance_absolute}, pct: {self.tolerances.price_tolerance_percentage * 100:.1f}%",
                                is_review_required=True,
                                recommended_action="Request credit note or obtain price escalation sign-off.",
                            )
                        )
                else:
                    # Invoiced price is lower than PO price (favorable variance)
                    findings.append(
                        FindingDTO(
                            finding_code="SUPPLIER_UNDERCHARGE",
                            rule_id="RULE_PRICE_UNDERCHARGE",
                            rule_version=self.ruleset_version,
                            severity=FindingSeverity.INFO,
                            title="Favorable Price Variance",
                            description=f"Vendor billed line #{inv_l.line_number} at {inv_price}, lower than contracted PO price {po_price}.",
                            invoice_id=invoice.id,
                            invoice_line_id=inv_l.id,
                            po_id=po.id,
                            po_line_id=best_po_line.id,
                            expected_value=f"{po_price}",
                            actual_value=f"{inv_price}",
                            variance_amount=price_diff,
                            variance_percentage=pct_diff,
                            is_review_required=False,
                            recommended_action="Accept favorable discount/rebate.",
                        )
                    )

            # 4. Quantity Reconciliation (2-way vs PO ordered, 3-way vs GRN accepted)
            po_qty = to_decimal(getattr(best_po_line, "quantity", Decimal("1.00")))

            if mode == MatchMode.THREE_WAY:
                if best_grn_line:
                    grn_accepted = to_decimal(getattr(best_grn_line, "accepted_quantity", Decimal("0.00")))
                    grn_rejected = to_decimal(getattr(best_grn_line, "rejected_quantity", Decimal("0.00")))

                    # Verify physical defect rejections
                    if grn_rejected > Decimal("0.00"):
                        findings.append(
                            FindingDTO(
                                finding_code="GRN_DEFECTS_REJECTED",
                                rule_id="RULE_GRN_DEFECT",
                                rule_version=self.ruleset_version,
                                severity=FindingSeverity.WARNING,
                                title="Goods Receipt Defective Items Rejected",
                                description=(
                                    f"GRN #{grn.grn_number} rejected {grn_rejected} units of '{best_grn_line.description}' "
                                    f"due to: {best_grn_line.rejection_reason or 'Inspection failure'}."
                                ),
                                invoice_id=invoice.id,
                                invoice_line_id=inv_l.id,
                                grn_id=grn.id,
                                grn_line_id=best_grn_line.id,
                                expected_value="0.00 rejected",
                                actual_value=f"{grn_rejected}",
                                is_review_required=True,
                                recommended_action="Ensure rejected quantity is not billed by vendor.",
                            )
                        )

                    qty_diff = (inv_qty - grn_accepted).quantize(ROUND_CENTS, rounding=ROUND_HALF_UP)
                    if qty_diff > Decimal("0.00"):
                        findings.append(
                            FindingDTO(
                                finding_code="QUANTITY_EXCEEDS_GOODS_RECEIPT",
                                rule_id="RULE_QTY_GRN",
                                rule_version=self.ruleset_version,
                                severity=FindingSeverity.ERROR,
                                title="Invoiced Quantity Exceeds Accepted Receipt",
                                description=(
                                    f"Line #{inv_l.line_number} invoiced {inv_qty} units, but warehouse only accepted {grn_accepted} units "
                                    f"(Shortfall: {qty_diff})."
                                ),
                                invoice_id=invoice.id,
                                invoice_line_id=inv_l.id,
                                grn_id=grn.id,
                                grn_line_id=best_grn_line.id,
                                expected_value=f"{grn_accepted}",
                                actual_value=f"{inv_qty}",
                                variance_amount=(qty_diff * inv_price).quantize(ROUND_CENTS, rounding=ROUND_HALF_UP),
                                is_review_required=True,
                                recommended_action="Hold payment for unreceived quantity or verify pending split shipment.",
                            )
                        )
                    elif qty_diff < Decimal("0.00"):
                        # Partial billing against received goods
                        findings.append(
                            FindingDTO(
                                finding_code="PARTIAL_INVOICING_AGAINST_RECEIPT",
                                rule_id="RULE_QTY_PARTIAL",
                                rule_version=self.ruleset_version,
                                severity=FindingSeverity.INFO,
                                title="Partial Invoicing Against Receipt",
                                description=f"Line #{inv_l.line_number} invoices {inv_qty} of {grn_accepted} physically received units.",
                                invoice_id=invoice.id,
                                invoice_line_id=inv_l.id,
                                is_review_required=False,
                                recommended_action="Record partial fulfillment allocation.",
                            )
                        )
                else:
                    findings.append(
                        FindingDTO(
                            finding_code="UNMATCHED_GRN_LINE",
                            rule_id="RULE_GRN_LINE_MISSING",
                            rule_version=self.ruleset_version,
                            severity=FindingSeverity.ERROR,
                            title="Receipt Line Not Found",
                            description=f"Line #{inv_l.line_number} has no corresponding Goods Receipt entry in GRN #{grn.grn_number}.",
                            invoice_id=invoice.id,
                            invoice_line_id=inv_l.id,
                            grn_id=grn.id,
                            is_review_required=True,
                            recommended_action="Verify if receipt note is complete or goods are in transit.",
                        )
                    )
            else:
                # Two-Way Matching against PO Ordered Quantity
                qty_diff = (inv_qty - po_qty).quantize(ROUND_CENTS, rounding=ROUND_HALF_UP)
                if qty_diff > Decimal("0.00"):
                    findings.append(
                        FindingDTO(
                            finding_code="QUANTITY_EXCEEDS_PO",
                            rule_id="RULE_QTY_PO",
                            rule_version=self.ruleset_version,
                            severity=FindingSeverity.ERROR,
                            title="Invoiced Quantity Exceeds Purchase Order",
                            description=f"Line #{inv_l.line_number} invoiced {inv_qty} units, exceeding PO ordered quantity {po_qty} by {qty_diff}.",
                            invoice_id=invoice.id,
                            invoice_line_id=inv_l.id,
                            po_id=po.id,
                            po_line_id=best_po_line.id,
                            expected_value=f"{po_qty}",
                            actual_value=f"{inv_qty}",
                            variance_amount=(qty_diff * inv_price).quantize(ROUND_CENTS, rounding=ROUND_HALF_UP),
                            is_review_required=True,
                            recommended_action="Reject over-billing or request PO quantity amendment.",
                        )
                    )
                elif qty_diff < Decimal("0.00"):
                    findings.append(
                        FindingDTO(
                            finding_code="PARTIAL_DELIVERY_INVOICED",
                            rule_id="RULE_QTY_PARTIAL_PO",
                            rule_version=self.ruleset_version,
                            severity=FindingSeverity.INFO,
                            title="Partial Delivery Invoiced",
                            description=f"Line #{inv_l.line_number} bills {inv_qty} of {po_qty} ordered units (remaining: {abs(qty_diff)}).",
                            invoice_id=invoice.id,
                            invoice_line_id=inv_l.id,
                            is_review_required=False,
                            recommended_action="Track remaining balance for future invoices.",
                        )
                    )

        # Check for unbilled PO lines
        for pl in po_lines:
            if pl.id not in matched_po_line_ids:
                findings.append(
                    FindingDTO(
                        finding_code="UNBILLED_PO_LINE",
                        rule_id="RULE_PO_UNBILLED",
                        rule_version=self.ruleset_version,
                        severity=FindingSeverity.INFO,
                        title="Unbilled Purchase Order Line",
                        description=f"PO Line #{pl.line_number} ('{pl.description}', ordered qty {pl.quantity}) is unbilled in this invoice.",
                        po_id=po.id,
                        po_line_id=pl.id,
                        expected_value=f"{pl.quantity}",
                        actual_value="0.00",
                        is_review_required=False,
                        recommended_action="Retain PO line for subsequent partial invoice matching.",
                    )
                )

    def _reconcile_financial_totals(
        self,
        invoice: Any,
        po: Any,
        findings: List[FindingDTO],
    ) -> None:
        """
        Reconciles freight, discounts, taxes, and mathematical consistency
        using deterministic decimal arithmetic.
        """
        inv_subtotal = to_decimal(getattr(invoice, "subtotal", None))
        inv_tax = to_decimal(getattr(invoice, "tax_amount", None))
        inv_freight = to_decimal(getattr(invoice, "freight_amount", Decimal("0.00")))
        inv_discount = to_decimal(getattr(invoice, "discount_amount", Decimal("0.00")))
        inv_total = to_decimal(getattr(invoice, "total_amount", None))

        po_freight = to_decimal(getattr(po, "freight_amount", Decimal("0.00")))
        po_total = to_decimal(getattr(po, "total_amount", Decimal("0.00")))

        # 1. Freight Reconciliation
        if inv_freight > po_freight:
            freight_diff = (inv_freight - po_freight).quantize(ROUND_CENTS, rounding=ROUND_HALF_UP)
            findings.append(
                FindingDTO(
                    finding_code="UNAUTHORIZED_FREIGHT_CHARGE",
                    rule_id="RULE_FIN_FREIGHT",
                    rule_version=self.ruleset_version,
                    severity=FindingSeverity.WARNING,
                    title="Freight Charge Exceeds PO Allowance",
                    description=f"Invoiced freight {inv_freight} exceeds PO authorized freight {po_freight} by {freight_diff}.",
                    invoice_id=invoice.id,
                    po_id=po.id,
                    expected_value=f"{po_freight}",
                    actual_value=f"{inv_freight}",
                    variance_amount=freight_diff,
                    is_review_required=True,
                    recommended_action="Verify shipping agreement or request carrier invoice documentation.",
                )
            )

        # 2. Line Items Sum vs Subtotal
        lines = list(getattr(invoice, "line_items", []))
        if lines and inv_subtotal > Decimal("0.00"):
            computed_subtotal = sum(
                (
                    to_decimal(getattr(l, "line_total", None))
                    or (to_decimal(l.quantity) * to_decimal(l.unit_price))
                )
                for l in lines
            ).quantize(ROUND_CENTS, rounding=ROUND_HALF_UP)

            subtotal_diff = abs(computed_subtotal - inv_subtotal)
            if subtotal_diff > self.tolerances.total_amount_tolerance_absolute:
                findings.append(
                    FindingDTO(
                        finding_code="SUBTOTAL_ARITHMETIC_MISMATCH",
                        rule_id="RULE_FIN_SUBTOTAL",
                        rule_version=self.ruleset_version,
                        severity=FindingSeverity.ERROR,
                        title="Line Items Sum Does Not Equal Subtotal",
                        description=f"Sum of extracted invoice lines ({computed_subtotal}) differs from stated subtotal ({inv_subtotal}) by {subtotal_diff}.",
                        invoice_id=invoice.id,
                        expected_value=f"{computed_subtotal}",
                        actual_value=f"{inv_subtotal}",
                        variance_amount=subtotal_diff,
                        tolerance_threshold=f"{self.tolerances.total_amount_tolerance_absolute}",
                        is_review_required=True,
                        recommended_action="Correct OCR line item totals or verify invoice rounding.",
                    )
                )

        # 3. Overall Total Math: Subtotal + Tax + Freight - Discount == Total Amount
        if inv_total > Decimal("0.00") and inv_subtotal > Decimal("0.00"):
            expected_total = (inv_subtotal + inv_tax + inv_freight - inv_discount).quantize(
                ROUND_CENTS, rounding=ROUND_HALF_UP
            )
            total_math_diff = abs(expected_total - inv_total)

            if total_math_diff > self.tolerances.total_amount_tolerance_absolute:
                findings.append(
                    FindingDTO(
                        finding_code="TOTAL_AMOUNT_ARITHMETIC_INCONSISTENCY",
                        rule_id="RULE_FIN_TOTAL_MATH",
                        rule_version=self.ruleset_version,
                        severity=FindingSeverity.ERROR,
                        title="Invoice Total Arithmetic Inconsistency",
                        description=(
                            f"Stated total ({inv_total}) does not balance with Subtotal ({inv_subtotal}) + "
                            f"Tax ({inv_tax}) + Freight ({inv_freight}) - Discount ({inv_discount}) = {expected_total} "
                            f"(Discrepancy: {total_math_diff})."
                        ),
                        invoice_id=invoice.id,
                        expected_value=f"{expected_total}",
                        actual_value=f"{inv_total}",
                        variance_amount=total_math_diff,
                        tolerance_threshold=f"{self.tolerances.total_amount_tolerance_absolute}",
                        is_review_required=True,
                        recommended_action="Reconcile tax breakdown and header arithmetic before payment release.",
                    )
                )

    def _reconcile_non_po(self, invoice: Any, findings: List[FindingDTO]) -> None:
        """Reconciliation policy for non-PO direct expense or utility invoices."""
        if not self.tolerances.allow_non_po_invoices:
            findings.append(
                FindingDTO(
                    finding_code="NON_PO_INVOICE_PROHIBITED",
                    rule_id="RULE_POLICY_NON_PO",
                    rule_version=self.ruleset_version,
                    severity=FindingSeverity.BLOCKED,
                    title="Non-PO Invoices Prohibited",
                    description="Enterprise policy mandates a Purchase Order for all incoming invoices.",
                    invoice_id=invoice.id,
                    is_review_required=True,
                    recommended_action="Obtain retroactive purchase order approval or contact procurement.",
                )
            )
            return

        inv_total = to_decimal(getattr(invoice, "total_amount", Decimal("0.00")))
        findings.append(
            FindingDTO(
                finding_code="NON_PO_INVOICE_ROUTED",
                rule_id="RULE_NON_PO_ROUTING",
                rule_version=self.ruleset_version,
                severity=FindingSeverity.INFO,
                title="Non-PO Invoice Workflow",
                description=f"Invoice #{invoice.invoice_number} (Amount: {inv_total} {getattr(invoice, 'currency', 'INR')}) processed under Non-PO policy.",
                invoice_id=invoice.id,
                is_review_required=True,
                recommended_action="Requires department manager approval before ERP payment posting.",
            )
        )

    def _evaluate_outcome(
        self,
        findings: List[FindingDTO],
    ) -> Tuple[ReconciliationStatus, Decimal, str]:
        """
        Determines the final reconciliation status based on findings severity.
        """
        critical_count = sum(1 for f in findings if f.severity == FindingSeverity.CRITICAL)
        error_count = sum(1 for f in findings if f.severity == FindingSeverity.ERROR)
        warning_count = sum(1 for f in findings if f.severity == FindingSeverity.WARNING)
        review_required_count = sum(1 for f in findings if f.is_review_required)

        total_variance = sum(
            (f.variance_amount for f in findings if f.variance_amount and f.variance_amount > 0),
            Decimal("0.00"),
        ).quantize(ROUND_CENTS, rounding=ROUND_HALF_UP)

        if critical_count > 0:
            status = ReconciliationStatus.BLOCKED
            summary = f"Reconciliation BLOCKED: {critical_count} critical issues detected (e.g. duplicate or currency mismatch)."
        elif error_count > 0 or review_required_count > 0:
            status = ReconciliationStatus.REVIEW_REQUIRED
            summary = (
                f"Review Required: {error_count} discrepancies and {warning_count} warnings detected. "
                f"Total variance: {total_variance}."
            )
        elif warning_count > 0 or total_variance > Decimal("0.00"):
            status = ReconciliationStatus.MATCHED_WITHIN_TOLERANCE
            summary = (
                f"MATCHED WITHIN TOLERANCE: All variances within approved threshold. "
                f"Total accepted variance: {total_variance}. Eligible for Straight-Through Processing (STP)."
            )
        else:
            status = ReconciliationStatus.MATCHED
            summary = "100% EXACT MATCH: Invoice, Purchase Order, and Goods Receipt reconciled without variance."

        return status, total_variance, summary

    def _build_input_snapshot(
        self,
        invoice: Any,
        po: Optional[Any],
        grn: Optional[Any],
    ) -> Dict[str, Any]:
        """Constructs an immutable JSON-serializable snapshot of the inputs used for reconciliation."""
        snapshot: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "invoice": {
                "id": getattr(invoice, "id", None),
                "invoice_number": getattr(invoice, "invoice_number", None),
                "vendor_name": getattr(invoice, "vendor_name", None),
                "currency": getattr(invoice, "currency", "INR"),
                "subtotal": str(getattr(invoice, "subtotal", "0.00")),
                "tax_amount": str(getattr(invoice, "tax_amount", "0.00")),
                "freight_amount": str(getattr(invoice, "freight_amount", "0.00")),
                "total_amount": str(getattr(invoice, "total_amount", "0.00")),
                "line_items_count": len(getattr(invoice, "line_items", [])),
            },
        }

        if po:
            snapshot["purchase_order"] = {
                "id": getattr(po, "id", None),
                "po_number": getattr(po, "po_number", None),
                "vendor_name": getattr(po, "vendor_name", None),
                "currency": getattr(po, "currency", "INR"),
                "subtotal": str(getattr(po, "subtotal", "0.00")),
                "total_amount": str(getattr(po, "total_amount", "0.00")),
                "lines_count": len(getattr(po, "lines", [])),
            }

        if grn:
            snapshot["goods_receipt"] = {
                "id": getattr(grn, "id", None),
                "grn_number": getattr(grn, "grn_number", None),
                "status": getattr(grn, "status", "RECEIVED"),
                "lines_count": len(getattr(grn, "lines", [])),
            }

        return snapshot
