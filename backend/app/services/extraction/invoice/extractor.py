import time
from typing import Any, Dict, List, Optional
from app.services.extraction.base import BaseExtractor
from app.services.extraction.invoice.base import (
    ExtractedFieldValue,
    ExtractedLineItem,
    InvoiceExtractionResult,
)
from app.services.extraction.invoice.confidence import ExtractionConfidenceScorer
from app.services.extraction.invoice.field_extractors import FieldExtractors
from app.services.extraction.invoice.line_items import LineItemsExtractor
from app.services.layout.models import DocumentLayoutResult, KeyValuePair, LayoutElement
from app.services.ocr.models import OCRDocumentResult


class InvoiceExtractor(BaseExtractor):
    """
    Main invoice extractor engine combining layout spatial understanding,
    table structures, key-value associations, and mathematical verification.
    """

    def extract(
        self,
        ocr_result: OCRDocumentResult,
        layout_result: Optional[DocumentLayoutResult] = None,
        **kwargs: Any,
    ) -> InvoiceExtractionResult:
        start_time = time.perf_counter()

        # Gather layout elements & key-values
        elements: List[LayoutElement] = []
        key_values: List[KeyValuePair] = []
        vendor_zone_ids: List[str] = []
        line_items_zone_ids: List[str] = []
        totals_zone_ids: List[str] = []

        if layout_result and layout_result.pages:
            for page in layout_result.pages:
                elements.extend(page.elements)
                key_values.extend(page.key_values)
                if page.zoning and page.zoning.zones:
                    vendor_zone_ids.extend(page.zoning.zones.get("vendor_zone", []))
                    line_items_zone_ids.extend(page.zoning.zones.get("line_items_zone", []))
                    totals_zone_ids.extend(page.zoning.zones.get("totals_zone", []))

        # Reconstruct raw document text
        raw_text = getattr(ocr_result, "full_text", "")
        if not raw_text and getattr(ocr_result, "pages", None):
            raw_text = "\n".join(getattr(p, "page_text", getattr(p, "text", "")) for p in ocr_result.pages)

        # 1. Extract Invoice Number
        invoice_number = FieldExtractors.extract_invoice_number(key_values, elements, raw_text)

        # 2. Extract Vendor Information
        vendor_name = FieldExtractors.extract_vendor_name(key_values, elements, vendor_zone_ids)
        vendor_bbox = vendor_name.bounding_box if vendor_name else None
        vendor_address = FieldExtractors.extract_vendor_address(elements, vendor_zone_ids, vendor_bbox)

        # 3. Extract Customer / Bill To Information
        customer_name, customer_address = FieldExtractors.extract_customer_info(key_values, elements)

        # 4. Extract Dates
        invoice_date, due_date = FieldExtractors.extract_dates(key_values, elements, raw_text)

        # 5. Extract Monetary Totals and Currency
        subtotal, tax_amount, total_amount, currency = FieldExtractors.extract_monetary_totals(
            key_values, elements, totals_zone_ids
        )

        # 6. Extract Payment Terms
        payment_terms = FieldExtractors.extract_payment_terms(key_values, elements, raw_text)

        # 7. Extract Line Items
        line_items = LineItemsExtractor.extract_line_items(layout_result, elements, line_items_zone_ids)

        # Reconcile subtotal from line items if not directly extracted
        if not subtotal and line_items:
            valid_totals = [li.line_total for li in line_items if li.line_total is not None]
            if len(valid_totals) == len(line_items) and len(valid_totals) > 0:
                line_sum = round(sum(valid_totals), 2)
                subtotal = ExtractedFieldValue(
                    field_name="subtotal",
                    value=line_sum,
                    raw_value=f"Sum of {len(line_items)} line items",
                    data_type="decimal",
                    confidence=0.94,
                    page_number=1,
                    source_method="line_items_aggregation",
                )

        # Reconcile tax amount from tax percentage if tax amount is missing but subtotal is available
        if not tax_amount and subtotal and subtotal.value:
            for kv in key_values:
                k = kv.key_text.lower().strip()
                tax_rate_match = re.search(r"(?:gst|vat|tax)\s*\(?(\d+(?:\.\d+)?)\s*%\)?", k)
                if tax_rate_match:
                    rate_pct = float(tax_rate_match.group(1))
                    inferred_tax = round(float(subtotal.value) * (rate_pct / 100.0), 2)
                    tax_amount = ExtractedFieldValue(
                        field_name="tax_amount",
                        value=inferred_tax,
                        raw_value=f"{tax_rate_match.group(1)}% on {subtotal.value}",
                        data_type="decimal",
                        confidence=0.92,
                        page_number=kv.page_number,
                        bounding_box=kv.key_bbox,
                        source_method="tax_percentage_calculation",
                    )
                    break

        # 8. Confidence Scoring & Review Evaluation
        fields_dict: Dict[str, Optional[ExtractedFieldValue]] = {
            "invoice_number": invoice_number,
            "vendor_name": vendor_name,
            "vendor_address": vendor_address,
            "customer_name": customer_name,
            "customer_address": customer_address,
            "invoice_date": invoice_date,
            "due_date": due_date,
            "subtotal": subtotal,
            "tax_amount": tax_amount,
            "total_amount": total_amount,
            "currency": currency,
            "payment_terms": payment_terms,
        }

        overall_conf, field_confs, req_review, rev_reasons = ExtractionConfidenceScorer.evaluate(
            fields=fields_dict,
            line_items=line_items,
            raw_text=raw_text,
        )

        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        return InvoiceExtractionResult(
            document_id=ocr_result.document_id,
            invoice_number=invoice_number,
            vendor_name=vendor_name,
            vendor_address=vendor_address,
            customer_name=customer_name,
            customer_address=customer_address,
            invoice_date=invoice_date,
            due_date=due_date,
            subtotal=subtotal,
            tax_amount=tax_amount,
            total_amount=total_amount,
            currency=currency,
            payment_terms=payment_terms,
            line_items=line_items,
            overall_confidence=overall_conf,
            field_confidences=field_confs,
            requires_review=req_review,
            review_reasons=rev_reasons,
            processing_time_ms=latency_ms,
        )
