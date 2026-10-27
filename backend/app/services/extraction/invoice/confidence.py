from typing import Dict, List, Optional, Tuple
from app.core.config import settings
from app.services.extraction.invoice.base import ExtractedFieldValue, ExtractedLineItem

FIELD_WEIGHTS = {
    "invoice_number": 0.20,
    "total_amount": 0.20,
    "invoice_date": 0.15,
    "vendor_name": 0.15,
    "subtotal": 0.10,
    "tax_amount": 0.05,
    "line_items": 0.15,
}


class ExtractionConfidenceScorer:
    """Evaluates mathematical consistency, field evidence, and overall document extraction confidence."""

    @classmethod
    def evaluate(
        cls,
        fields: Dict[str, Optional[ExtractedFieldValue]],
        line_items: List[ExtractedLineItem],
        raw_text: str = "",
    ) -> Tuple[float, Dict[str, float], bool, List[str]]:
        field_confidences: Dict[str, float] = {}
        review_reasons: List[str] = []
        requires_review = False
        threshold = getattr(settings, "EXTRACTION_CONFIDENCE_THRESHOLD", 0.75)

        # 1. Base field confidences
        for name, fld in fields.items():
            if fld and fld.value is not None:
                field_confidences[name] = round(fld.confidence, 4)
            else:
                field_confidences[name] = 0.0

        # Line items aggregate confidence
        if line_items:
            li_conf = sum(li.confidence for li in line_items) / len(line_items)
            field_confidences["line_items"] = round(li_conf, 4)
        else:
            field_confidences["line_items"] = 0.0

        # 2. Mathematical Consistency Checks
        subtotal_fld = fields.get("subtotal")
        tax_fld = fields.get("tax_amount")
        total_fld = fields.get("total_amount")

        subtotal_val = subtotal_fld.value if subtotal_fld and isinstance(subtotal_fld.value, (int, float)) else None
        tax_val = tax_fld.value if tax_fld and isinstance(tax_fld.value, (int, float)) else None
        total_val = total_fld.value if total_fld and isinstance(total_fld.value, (int, float)) else None

        # Check: Subtotal + Tax == Total (reconciled with shipping/freight/discounts)
        if subtotal_val is not None and tax_val is not None and total_val is not None:
            expected_total = round(subtotal_val + tax_val, 2)
            diff = round(abs(expected_total - total_val), 2)
            fee_reconciled = False
            if diff > 0.05:
                diff_str = f"{diff:.2f}"
                # Check if diff is accounted for in fields or line items or raw_text
                shipping_cand = fields.get("shipping") or fields.get("shipping_amount")
                if shipping_cand and shipping_cand.value and abs(float(shipping_cand.value) - diff) <= 0.05:
                    fee_reconciled = True
                elif raw_text and diff_str in raw_text:
                    fee_reconciled = True
                else:
                    for f in fields.values():
                        if f and f.raw_value and diff_str in f.raw_value:
                            fee_reconciled = True
                            break

            if diff <= 0.05 or fee_reconciled:
                # Math holds: Boost confidence!
                for k in ["subtotal", "tax_amount", "total_amount"]:
                    field_confidences[k] = min(0.99, round(field_confidences[k] + 0.05, 4))
                    if fields.get(k):
                        fields[k].confidence = field_confidences[k]
            else:
                # Math discrepancy!
                requires_review = True
                review_reasons.append(
                    f"Totals mismatch: subtotal ({subtotal_val:.2f}) + tax ({tax_val:.2f}) = {expected_total:.2f} != total ({total_val:.2f})"
                )
                field_confidences["total_amount"] = max(0.50, round(field_confidences["total_amount"] - 0.15, 4))
                if fields["total_amount"]:
                    fields["total_amount"].confidence = field_confidences["total_amount"]

        # Check: Line Items sum == Subtotal
        if line_items and subtotal_val is not None:
            line_sum = round(sum(li.line_total or 0.0 for li in line_items), 2)
            if abs(line_sum - subtotal_val) <= 0.05:
                field_confidences["line_items"] = min(0.99, round(field_confidences["line_items"] + 0.05, 4))
                field_confidences["subtotal"] = min(0.99, round(field_confidences["subtotal"] + 0.03, 4))
            elif abs(line_sum - (total_val or 0.0)) <= 0.05:
                field_confidences["line_items"] = min(0.99, round(field_confidences["line_items"] + 0.05, 4))

        # 3. Critical Field Validation
        critical_fields = ["invoice_number", "total_amount", "invoice_date"]
        for cf in critical_fields:
            cf_val = fields.get(cf)
            if not cf_val or cf_val.value is None:
                requires_review = True
                review_reasons.append(f"Mandatory invoice field '{cf}' could not be extracted.")
            elif field_confidences.get(cf, 0.0) < threshold:
                requires_review = True
                review_reasons.append(
                    f"Mandatory invoice field '{cf}' confidence ({field_confidences.get(cf, 0.0):.2f}) is below threshold ({threshold})."
                )

        # 4. Overall Confidence Calculation
        weighted_sum = 0.0
        total_weight = 0.0
        for fname, weight in FIELD_WEIGHTS.items():
            conf = field_confidences.get(fname, 0.0)
            weighted_sum += conf * weight
            total_weight += weight

        overall_confidence = round(weighted_sum / total_weight, 4) if total_weight > 0 else 0.0

        if overall_confidence < threshold:
            requires_review = True
            review_reasons.append(
                f"Overall document extraction confidence ({overall_confidence:.2f}) is below threshold ({threshold})."
            )

        return overall_confidence, field_confidences, requires_review, review_reasons
