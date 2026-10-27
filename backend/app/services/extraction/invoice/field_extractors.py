import re
from typing import List, Optional, Tuple
from app.services.layout.models import DocumentLayoutResult, KeyValuePair, LayoutElement, PageLayout
from app.services.ocr.models import OCRDocumentResult, OCRTextElement
from app.services.extraction.invoice.base import ExtractedFieldValue
from app.services.extraction.invoice.preprocessing import (
    clean_text,
    detect_currency,
    parse_date_to_iso,
    parse_monetary_amount,
)

GENERIC_HEADERS = {
    "invoice",
    "tax invoice",
    "commercial invoice",
    "proforma invoice",
    "bill",
    "original",
    "duplicate",
    "receipt",
}


INVOICE_STOPWORDS = {
    "only", "sample", "test", "fictional", "draft", "copy", "date",
    "total", "amount", "receipt", "details", "summary", "template",
    "specimen", "page", "item", "subtotal", "tax", "gstin", "code",
}


def is_valid_invoice_number(cand: str) -> bool:
    if not cand or len(cand) < 3 or len(cand) > 35:
        return False
    cl = cand.lower().strip()
    if cl in GENERIC_HEADERS or cl in INVOICE_STOPWORDS:
        return False
    if re.search(r"^(?:only|sample|test|draft|fictional)\b", cl):
        return False
    if not any(c.isdigit() for c in cand) and not any(c in cand for c in "-/_"):
        return False
    return True


class FieldExtractors:
    """Specialized extraction rules for enterprise invoice fields."""

    @staticmethod
    def extract_invoice_number(
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        raw_text: str,
    ) -> Optional[ExtractedFieldValue]:
        # 1. Check Key-Value pairs - prioritize specific invoice number / payment reference keys
        sorted_kvs = sorted(
            key_values,
            key=lambda kv: 0 if any(t in kv.key_text.lower() for t in ["no", "number", "#", "num", "reference", "id"]) else 1
        )
        for kv in sorted_kvs:
            k = kv.key_text.lower().strip()
            if re.search(r"^(?:invoice|inv|bill)\s*(?:no|number|num|id|#|\.)?$", k) or \
               re.search(r"\binvoice\s*(?:no|number|id|#)", k) or \
               re.search(r"^payment\s*reference$", k):
                val = clean_text(kv.value_text)
                val_clean = re.sub(r"^(?:invoice|inv|bill|payment\s*reference)?\s*(?:no|number|num|id|#|:|\s)+", "", val, flags=re.IGNORECASE).strip()
                if is_valid_invoice_number(val_clean):
                    return ExtractedFieldValue(
                        field_name="invoice_number",
                        value=val_clean,
                        raw_value=kv.value_text,
                        data_type="string",
                        confidence=min(0.98, max(0.85, kv.confidence + 0.05)),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )

        # 2. Check layout elements via regex with strict word boundaries
        inv_pattern = re.compile(
            r"\b(?:invoice|inv|payment\s*reference)\b\s*(?:no|number|id|#|num)?[:\s#]*([A-Za-z0-9][A-Za-z0-9\-_/]{2,25})\b",
            re.IGNORECASE,
        )
        for el in elements:
            match = inv_pattern.search(el.text)
            if match:
                candidate = match.group(1).strip()
                if is_valid_invoice_number(candidate):
                    return ExtractedFieldValue(
                        field_name="invoice_number",
                        value=candidate,
                        raw_value=el.text,
                        data_type="string",
                        confidence=min(0.92, el.confidence),
                        page_number=el.page_number,
                        bounding_box=el.bbox,
                        source_method="element_regex",
                    )

        # 3. Fallback search across full raw text
        match = inv_pattern.search(raw_text)
        if match:
            candidate = match.group(1).strip()
            if is_valid_invoice_number(candidate):
                return ExtractedFieldValue(
                    field_name="invoice_number",
                    value=candidate,
                    raw_value=match.group(0),
                    data_type="string",
                    confidence=0.78,
                    source_method="raw_text_regex",
                )

        return None

    @staticmethod
    def extract_vendor_name(
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        vendor_zone_ids: List[str],
    ) -> Optional[ExtractedFieldValue]:
        # Find BILL TO boundary to prevent bleeding into customer info
        bill_to_y = 10000.0
        for el in elements:
            if el.text.strip().upper() == "BILL TO" or re.match(r"^bill\s*to\b", el.text.strip(), re.IGNORECASE):
                bill_to_y = el.bbox[1]
                break

        # 1. Key-Value match (including account name in payment details)
        for kv in key_values:
            k = kv.key_text.lower().strip()
            if re.search(r"^(?:vendor|seller|from|company|supplier)\s*(?:name|id)?$", k):
                val = clean_text(kv.value_text)
                if val:
                    return ExtractedFieldValue(
                        field_name="vendor_name",
                        value=val,
                        raw_value=kv.value_text,
                        data_type="string",
                        confidence=min(0.95, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )
            elif re.search(r"^account\s*name\b", k):
                val = clean_text(kv.value_text)
                if val and len(val) >= 4:
                    return ExtractedFieldValue(
                        field_name="vendor_name",
                        value=val,
                        raw_value=kv.value_text,
                        data_type="string",
                        confidence=min(0.94, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="payment_account_name",
                    )

        # 2. Look in vendor zone or top left of page 1 before bill_to_y
        vendor_elements = [e for e in elements if e.id in vendor_zone_ids] if vendor_zone_ids else []
        if not vendor_elements:
            vendor_elements = [
                e for e in elements
                if e.page_number == 1 and e.bbox[3] < bill_to_y and e.bbox[0] < 550.0
            ]

        # Prioritize elements with corporate suffixes
        corp_pattern = re.compile(
            r"\b(?:Inc|LLC|Ltd|Corp|Corporation|Enterprises|Technologies|Solutions|Services|Supplies|Group|Pvt|Company|Co\.)\b",
            re.IGNORECASE,
        )

        for el in vendor_elements:
            txt = clean_text(el.text)
            if txt.lower() in GENERIC_HEADERS:
                continue
            if any(txt.lower().startswith(p) for p in ["email:", "phone:", "tel:", "gstin:", "fax:", "web:", "attn:", "notes:"]):
                continue
            if re.search(r"\b(?:Street|St|Road|Rd|Lane|Ln|Drive|Dr|\d{5,6})\b", txt, re.IGNORECASE):
                continue
            if corp_pattern.search(txt):
                clean_name = re.sub(r"^(?:vendor|from|company|supplier|seller)[:\.\s\-]+", "", txt, flags=re.IGNORECASE).strip()
                return ExtractedFieldValue(
                    field_name="vendor_name",
                    value=clean_name,
                    raw_value=el.text,
                    data_type="string",
                    confidence=min(0.92, el.confidence + 0.05),
                    page_number=el.page_number,
                    bounding_box=el.bbox,
                    source_method="vendor_zone_corp_match",
                )

        # 3. Fallback: First non-generic header element in vendor zone or page top
        for el in vendor_elements:
            txt = clean_text(el.text)
            if txt.lower() in GENERIC_HEADERS:
                continue
            if any(txt.lower().startswith(p) for p in ["email:", "phone:", "tel:", "gstin:", "fax:", "web:", "attn:", "notes:"]):
                continue
            if re.search(r"\b(?:Street|St|Road|Rd|Lane|Ln|Drive|Dr|\d{5,6})\b", txt, re.IGNORECASE):
                continue
            if len(txt) >= 3 and not re.match(r"^\d", txt):
                clean_name = re.sub(r"^(?:vendor|from|company|supplier|seller)[:\.\s\-]+", "", txt, flags=re.IGNORECASE).strip()
                return ExtractedFieldValue(
                    field_name="vendor_name",
                    value=clean_name,
                    raw_value=el.text,
                    data_type="string",
                    confidence=min(0.85, el.confidence),
                    page_number=el.page_number,
                    bounding_box=el.bbox,
                    source_method="vendor_zone_position",
                )

        return None

    @staticmethod
    def extract_vendor_address(
        elements: List[LayoutElement],
        vendor_zone_ids: List[str],
        vendor_name_bbox: Optional[List[float]],
    ) -> Optional[ExtractedFieldValue]:
        # Find BILL TO boundary to prevent bleeding into customer info
        bill_to_y = 10000.0
        for el in elements:
            if el.text.strip().upper() == "BILL TO" or re.match(r"^bill\s*to\b", el.text.strip(), re.IGNORECASE):
                bill_to_y = el.bbox[1]
                break

        # Collect candidate address lines in vendor zone strictly above bill_to_y
        address_elements = [e for e in elements if e.id in vendor_zone_ids and e.bbox[3] < bill_to_y] if vendor_zone_ids else []
        if not address_elements:
            address_elements = [
                e for e in elements
                if e.page_number == 1 and e.bbox[3] < bill_to_y and e.bbox[0] < 550.0
            ]

        addr_parts = []
        bboxes = []
        confidences = []

        addr_regex = re.compile(
            r"\b(?:Street|St|Avenue|Ave|Road|Rd|Suite|Ste|Floor|Blvd|Boulevard|Lane|Ln|Drive|Dr|Way|Pkwy|Parkway|Box|PO Box|\d{5}(?:-\d{4})?|\d{6})\b",
            re.IGNORECASE,
        )

        for el in address_elements:
            txt = clean_text(el.text)
            if txt.lower() in GENERIC_HEADERS or "invoice" in txt.lower() or "bill to" in txt.lower():
                continue
            if any(txt.lower().startswith(p) for p in ["email:", "phone:", "tel:", "gstin:"]):
                continue
            if addr_regex.search(txt) or re.search(r"\b[A-Za-z]+,\s*[A-Z]{2}\b", txt):
                addr_parts.append(txt)
                bboxes.append(el.bbox)
                confidences.append(el.confidence)

        if addr_parts:
            combined_addr = ", ".join(addr_parts)
            avg_conf = sum(confidences) / len(confidences) if confidences else 0.8
            return ExtractedFieldValue(
                field_name="vendor_address",
                value=combined_addr,
                raw_value=" | ".join(addr_parts),
                data_type="string",
                confidence=round(avg_conf, 4),
                bounding_box=bboxes[0] if bboxes else None,
                source_method="vendor_zone_address_heuristic",
            )

        return None

    @staticmethod
    def extract_customer_info(
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
    ) -> Tuple[Optional[ExtractedFieldValue], Optional[ExtractedFieldValue]]:
        cust_name = None
        cust_addr = None

        # Find BILL TO element
        bill_to_el = None
        for el in elements:
            if el.text.strip().upper() == "BILL TO" or re.match(r"^bill\s*to\b", el.text.strip(), re.IGNORECASE):
                bill_to_el = el
                break

        # 1. Key-Value match: Prioritize explicit "Customer" or "Client" key first
        for kv in key_values:
            k = kv.key_text.lower().strip()
            if re.search(r"^(?:customer|client)(?:\s*name)?$", k):
                val = clean_text(kv.value_text)
                if val and not any(term in val.lower() for term in ["code", "id", "no", "number"]):
                    cust_name = ExtractedFieldValue(
                        field_name="customer_name",
                        value=val,
                        raw_value=kv.value_text,
                        data_type="string",
                        confidence=min(0.96, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )
                    break

        if not cust_name:
            for kv in key_values:
                if re.search(r"^bill\s*to\b", kv.key_text.strip(), re.IGNORECASE):
                    val = clean_text(kv.value_text)
                    if val and not any(term in val.lower() for term in ["ship to", "bill to", "deliver to", "sold to", "payment", "due", "total", "subtotal", "date", "inv"]):
                        cust_name = ExtractedFieldValue(
                            field_name="customer_name",
                            value=val,
                            raw_value=kv.value_text,
                            data_type="string",
                            confidence=min(0.95, kv.confidence + 0.05),
                            page_number=kv.page_number,
                            bounding_box=kv.value_bbox or kv.combined_bbox,
                            source_method="key_value_pair",
                        )
                        break

        # 2. Check element immediately below BILL TO
        if not cust_name and bill_to_el:
            below_elements = [
                e for e in elements
                if e.page_number == bill_to_el.page_number
                and e.bbox[1] > bill_to_el.bbox[1]
                and (e.bbox[1] - bill_to_el.bbox[3]) < 65.0
                and abs(e.bbox[0] - bill_to_el.bbox[0]) < 80.0
            ]
            if below_elements:
                first_below = min(below_elements, key=lambda e: e.bbox[1])
                cand_name = clean_text(first_below.text)
                cand_name = re.sub(r"^(?:customer|client)[:\s\-]+", "", cand_name, flags=re.IGNORECASE).strip()
                if cand_name and not any(term in cand_name.lower() for term in ["attn:", "ref:", "email:", "phone:", "ship to", "contact:"]):
                    cust_name = ExtractedFieldValue(
                        field_name="customer_name",
                        value=cand_name,
                        raw_value=first_below.text,
                        data_type="string",
                        confidence=min(0.92, first_below.confidence + 0.05),
                        page_number=first_below.page_number,
                        bounding_box=first_below.bbox,
                        source_method="bill_to_block_layout",
                    )

        # 3. Direct check on layout elements for "Bill To: <Customer Name>" or "Customer: <Name>"
        if not cust_name:
            for el in elements:
                txt = clean_text(el.text)
                m = re.match(
                    r"^(?:bill\s*to|billed\s*to|sold\s*to|customer(?:\s*name)?|client(?:\s*name)?)\s*[:\-]?\s*(.+)$",
                    txt,
                    re.IGNORECASE,
                )
                if m:
                    extracted = clean_text(m.group(1))
                    if extracted and not re.search(r"^(?:ref|id|no|#|code|number|num|account)\b", extracted, re.IGNORECASE):
                        if not any(term in extracted.lower() for term in ["payment", "terms", "due", "total", "subtotal", "date", "inv", "invoice", "ship to"]):
                            cust_name = ExtractedFieldValue(
                                field_name="customer_name",
                                value=extracted,
                                raw_value=el.text,
                                data_type="string",
                                confidence=min(0.93, el.confidence + 0.05),
                                page_number=el.page_number,
                                bounding_box=el.bbox,
                                source_method="element_regex_match",
                            )
                            break

        # Extract Customer Address: search elements below customer name / BILL TO within 160px
        ref_y = cust_name.bounding_box[3] if cust_name and cust_name.bounding_box else (bill_to_el.bbox[3] if bill_to_el else 0.0)
        addr_regex = re.compile(
            r"\b(?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Dr|Way|Suite|Ste|Floor|\d{5,6})\b",
            re.IGNORECASE,
        )
        if ref_y > 0.0:
            addr_parts = []
            addr_boxes = []
            cand_els = sorted(
                [e for e in elements if e.bbox[1] > ref_y and (e.bbox[1] - ref_y) < 160.0 and e.bbox[0] < 550.0],
                key=lambda e: e.bbox[1],
            )
            for el in cand_els:
                txt = clean_text(el.text)
                if any(kw in txt.lower() for kw in ["items", "charges", "attn:", "ref:", "email:", "contact:", "customer code:"]):
                    continue
                if addr_regex.search(txt) or re.search(r"\b[A-Za-z]+,\s*[A-Za-z]+\b", txt):
                    addr_parts.append(txt)
                    addr_boxes.append(el.bbox)
            if addr_parts:
                cust_addr = ExtractedFieldValue(
                    field_name="customer_address",
                    value=", ".join(addr_parts),
                    raw_value=" | ".join(addr_parts),
                    data_type="string",
                    confidence=0.92,
                    page_number=elements[0].page_number if elements else 1,
                    bounding_box=addr_boxes[0] if addr_boxes else None,
                    source_method="customer_block_address",
                )

        return cust_name, cust_addr

    @staticmethod
    def extract_dates(
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        raw_text: str,
    ) -> Tuple[Optional[ExtractedFieldValue], Optional[ExtractedFieldValue]]:
        invoice_date = None
        due_date = None

        # 1. Check Key-Value pairs
        for kv in key_values:
            k = kv.key_text.lower().strip()
            parsed = parse_date_to_iso(kv.value_text)
            if not parsed:
                continue

            iso_str, dt_obj = parsed

            # Due Date
            if re.search(r"\b(?:due\s*date|payment\s*due|due)\b", k) and not due_date:
                due_date = ExtractedFieldValue(
                    field_name="due_date",
                    value=iso_str,
                    raw_value=kv.value_text,
                    data_type="date",
                    confidence=min(0.96, kv.confidence + 0.05),
                    page_number=kv.page_number,
                    bounding_box=kv.value_bbox or kv.combined_bbox,
                    source_method="key_value_pair",
                )
            # Invoice Date
            elif re.search(r"\b(?:invoice\s*date|inv\s*date|issue\s*date|issued|bill\s*date|date)\b", k) and not invoice_date:
                invoice_date = ExtractedFieldValue(
                    field_name="invoice_date",
                    value=iso_str,
                    raw_value=kv.value_text,
                    data_type="date",
                    confidence=min(0.96, kv.confidence + 0.05),
                    page_number=kv.page_number,
                    bounding_box=kv.value_bbox or kv.combined_bbox,
                    source_method="key_value_pair",
                )

        # 2. Layout Elements regex fallback
        date_pattern = re.compile(
            r"\b(invoice\s*date|issue\s*date|issued|due\s*date|payment\s*due|date)[:\s]+(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|"
            r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}|"
            r"\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b",
            re.IGNORECASE,
        )

        for el in elements:
            m = date_pattern.search(el.text)
            if m:
                label = m.group(1).lower()
                dt_str = m.group(2)
                parsed = parse_date_to_iso(dt_str)
                if parsed:
                    iso_str, _ = parsed
                    if "due" in label and not due_date:
                        due_date = ExtractedFieldValue(
                            field_name="due_date",
                            value=iso_str,
                            raw_value=dt_str,
                            data_type="date",
                            confidence=min(0.88, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_regex",
                        )
                    elif not invoice_date:
                        invoice_date = ExtractedFieldValue(
                            field_name="invoice_date",
                            value=iso_str,
                            raw_value=dt_str,
                            data_type="date",
                            confidence=min(0.88, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_regex",
                        )

        return invoice_date, due_date

    @staticmethod
    def extract_monetary_totals(
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        totals_zone_ids: List[str],
    ) -> Tuple[Optional[ExtractedFieldValue], Optional[ExtractedFieldValue], Optional[ExtractedFieldValue], Optional[ExtractedFieldValue]]:
        subtotal = None
        tax_amount = None
        total_amount = None
        detected_currency_field = None

        # 1. Match from Key-Value pairs
        for kv in key_values:
            k = kv.key_text.lower().strip()
            val = parse_monetary_amount(kv.value_text)
            curr = detect_currency(kv.value_text) or detect_currency(kv.key_text)
            if curr and not detected_currency_field:
                detected_currency_field = ExtractedFieldValue(
                    field_name="currency",
                    value=curr,
                    raw_value=kv.value_text,
                    data_type="currency",
                    confidence=0.92,
                    page_number=kv.page_number,
                    bounding_box=kv.value_bbox,
                    source_method="key_value_symbol",
                )

            if val is not None:
                # Subtotal (including OCR typo ubtotal)
                if re.search(r"^(?:s?ubtotal|sub\s*total|sub-total|net\s*amount)\b", k) and not subtotal:
                    subtotal = ExtractedFieldValue(
                        field_name="subtotal",
                        value=val,
                        raw_value=kv.value_text,
                        data_type="decimal",
                        confidence=min(0.96, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )
                # Tax Amount
                elif re.search(r"^(?:tax|vat|gst|sales\s*tax|tax\s*amount)\b", k) and not tax_amount:
                    tax_amount = ExtractedFieldValue(
                        field_name="tax_amount",
                        value=val,
                        raw_value=kv.value_text,
                        data_type="decimal",
                        confidence=min(0.94, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )
                # Total Amount (including total payable)
                elif re.search(r"^(?:total\s*payable|total\s*amount|total|grand\s*total|amount\s*due|total\s*due|balance\s*due|invoice\s*total)\b", k) and not total_amount:
                    total_amount = ExtractedFieldValue(
                        field_name="total_amount",
                        value=val,
                        raw_value=kv.value_text,
                        data_type="decimal",
                        confidence=min(0.97, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )

        # Tax calculation fallback from tax percentage if value was misread / noisy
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

        # 2. Check layout elements in totals zone or with regex
        totals_elements = [e for e in elements if e.id in totals_zone_ids] if totals_zone_ids else elements
        for el in totals_elements:
            txt = el.text.strip()
            # Currency detection check across elements
            curr = detect_currency(txt)
            if curr and not detected_currency_field:
                detected_currency_field = ExtractedFieldValue(
                    field_name="currency",
                    value=curr,
                    raw_value=txt,
                    data_type="currency",
                    confidence=0.88,
                    page_number=el.page_number,
                    bounding_box=el.bbox,
                    source_method="element_symbol",
                )

            # Subtotal regex
            if not subtotal:
                sub_match = re.search(r"(?:s?ubtotal|sub\s*total|sub-total)[:\s]+([^\s]+)", txt, re.IGNORECASE)
                if sub_match:
                    val = parse_monetary_amount(sub_match.group(1))
                    if val is not None:
                        subtotal = ExtractedFieldValue(
                            field_name="subtotal",
                            value=val,
                            raw_value=sub_match.group(1),
                            data_type="decimal",
                            confidence=min(0.90, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_regex",
                        )

            # Tax regex
            if not tax_amount:
                tax_match = re.search(r"(?:tax(?:\s*\(\d+%\))?|vat|gst)[:\s]+([^\s]+)", txt, re.IGNORECASE)
                if tax_match:
                    val = parse_monetary_amount(tax_match.group(1))
                    if val is not None:
                        tax_amount = ExtractedFieldValue(
                            field_name="tax_amount",
                            value=val,
                            raw_value=tax_match.group(1),
                            data_type="decimal",
                            confidence=min(0.88, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_regex",
                        )

            # Total amount regex (ensure we do not match 'subtotal')
            if not total_amount:
                if not re.search(r"\bs?ub[\s\-]?total\b", txt, re.IGNORECASE):
                    tot_match = re.search(r"\b(?:total\s*payable|grand\s*total|total\s*amount|total\s*due|invoice\s*total|amount\s*due|balance\s*due|total)[:\s]+([^\s]+)", txt, re.IGNORECASE)
                    if tot_match:
                        val = parse_monetary_amount(tot_match.group(1))
                        if val is not None:
                            total_amount = ExtractedFieldValue(
                                field_name="total_amount",
                                value=val,
                                raw_value=tot_match.group(1),
                                data_type="decimal",
                                confidence=min(0.92, el.confidence),
                                page_number=el.page_number,
                                bounding_box=el.bbox,
                                source_method="element_regex",
                            )

        # 3. Check for currency across all elements if not yet detected
        if not detected_currency_field:
            for el in elements:
                curr = detect_currency(el.text)
                if curr:
                    detected_currency_field = ExtractedFieldValue(
                        field_name="currency",
                        value=curr,
                        raw_value=el.text,
                        data_type="currency",
                        confidence=0.90,
                        page_number=el.page_number,
                        bounding_box=el.bbox,
                        source_method="document_symbol",
                    )
                    break

        # Default currency if not detected
        if not detected_currency_field:
            detected_currency_field = ExtractedFieldValue(
                field_name="currency",
                value="USD",
                raw_value="DEFAULT",
                data_type="currency",
                confidence=0.60,
                source_method="fallback_default",
            )

        return subtotal, tax_amount, total_amount, detected_currency_field

    @staticmethod
    def extract_payment_terms(
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> Optional[ExtractedFieldValue]:
        def _normalize_terms(text: str) -> str:
            cleaned = clean_text(text)
            # Normalize "Net30" -> "Net 30"
            return re.sub(r"\bNet(\d+)\b", r"Net \1", cleaned, flags=re.IGNORECASE)

        # 1. Key-Value match
        for kv in key_values:
            k = kv.key_text.lower().strip()
            if re.search(r"\b(?:payment\s*terms|terms|pay\s*terms)\b", k):
                val = _normalize_terms(kv.value_text)
                if val:
                    return ExtractedFieldValue(
                        field_name="payment_terms",
                        value=val,
                        raw_value=kv.value_text,
                        data_type="string",
                        confidence=min(0.94, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )

        # 2. Element search
        terms_pattern = re.compile(
            r"\b(?:payment\s*terms[:\s]+(Net\s*\d+(?:\s*Days)?|Due\s+upon\s+receipt|Due\s+on\s+receipt|\d+\s*Days|Immediate)|(Net\s*\d+(?:\s*Days)?))\b",
            re.IGNORECASE,
        )
        for el in elements:
            m = terms_pattern.search(el.text)
            if m:
                term_val = m.group(1) or m.group(2)
                return ExtractedFieldValue(
                    field_name="payment_terms",
                    value=_normalize_terms(term_val),
                    raw_value=el.text,
                    data_type="string",
                    confidence=min(0.85, el.confidence),
                    page_number=el.page_number,
                    bounding_box=el.bbox,
                    source_method="element_regex",
                )

        # 3. Fallback raw text search
        if raw_text:
            m = terms_pattern.search(raw_text)
            if m:
                term_val = m.group(1) or m.group(2)
                return ExtractedFieldValue(
                    field_name="payment_terms",
                    value=_normalize_terms(term_val),
                    raw_value=m.group(0),
                    data_type="string",
                    confidence=0.80,
                    source_method="raw_text_regex",
                )

        return None
