import re
from typing import List, Optional, Dict, Any
from app.models.pii import PIIType, PIIDetectionMethod
from app.services.pii.detectors.base import BasePIIDetector, PIICandidate


class AddressDetector(BasePIIDetector):
    """Detects postal addresses, street designations, and geographic zip/pin codes."""

    # Contextual address pattern: e.g. "123 Main Street, Suite 400, New York, NY 10001" or "Plot 42, Sector 18, Gurgaon 122015"
    STREET_PATTERN = re.compile(
        r"\b\d{1,5}\s+[A-Za-z0-9\s.,#-]+?\s+(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Boulevard|Blvd\.?|Drive|Dr\.?|Lane|Ln\.?|Way|Court|Ct\.?|Highway|Hwy\.?)"
        r"(?:,\s*(?:Suite|Ste\.?|Apt\.?|Unit|Floor|Fl\.?|Building|Bldg\.?|Block|Sector)\s+[A-Za-z0-9#-]+)?"
        r"(?:,\s*[A-Za-z\s]+)?"
        r"(?:,\s*[A-Z]{2}\s+\d{5}(?:-\d{4})?|\s+[A-Z]{2}\s+\d{5}(?:-\d{4})?|\s+\d{5,6}\b)?",
        re.IGNORECASE,
    )

    INDIAN_ADDR_PATTERN = re.compile(
        r"\b(?:Plot\s+\d+[A-Za-z0-9\s.,#-]*,\s*)?Sector\s+\d+,\s*[A-Za-z\s]+(?:\s+\d{6})?\b",
        re.IGNORECASE,
    )

    PO_BOX_PATTERN = re.compile(r"\b(?:P\.?O\.?\s*Box\s+\d+)\b", re.IGNORECASE)

    ZIP_CODE_PATTERN = re.compile(
        r"(?:(?:ZIP|Postal|PIN)\s*(?:Code)?:?\s*)(\b\d{5}(?:-\d{4})?|\b\d{6}\b)",
        re.IGNORECASE,
    )

    @property
    def pii_type(self) -> PIIType:
        return PIIType.ADDRESS

    def detect(
        self,
        text: str,
        page_number: int = 1,
        tokens: Optional[List[Dict[str, Any]]] = None,
        extracted_fields: Optional[Dict[str, Any]] = None,
    ) -> List[PIICandidate]:
        candidates: List[PIICandidate] = []
        if not text:
            return candidates

        seen_spans = set()

        # 1. Street and building patterns
        date_prefix_regex = re.compile(
            r"^(?:\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})[\s\n\r]*",
            re.IGNORECASE,
        )
        for pat in (self.STREET_PATTERN, self.INDIAN_ADDR_PATTERN):
            for match in pat.finditer(text):
                addr_raw = match.group(0).strip()
                # Strip any leading date prefix that might have been matched
                addr_raw = date_prefix_regex.sub("", addr_raw).strip()
                span = match.span()
                if span in seen_spans or len(addr_raw) < 10:
                    continue
                seen_spans.add(span)

                matched_bbox = None
                if tokens:
                    matched_tok_boxes = []
                    for tok in tokens:
                        tok_text = tok.get("text", "").strip()
                        if not tok_text or len(tok_text) < 2:
                            continue
                        is_match = False
                        if len(tok_text) <= 4:
                            is_match = bool(re.search(r"\b" + re.escape(tok_text) + r"\b", addr_raw, re.IGNORECASE))
                        else:
                            is_match = tok_text.lower() in addr_raw.lower()
                        if is_match:
                            box = tok.get("bounding_box")
                            if box and len(box) == 4:
                                matched_tok_boxes.append(box)

                    if matched_tok_boxes:
                        sorted_boxes = sorted(matched_tok_boxes, key=lambda b: b[1])
                        cluster_top = sorted_boxes[0][1]
                        filtered_boxes = [b for b in sorted_boxes if (b[1] - cluster_top) < 180.0]
                        matched_bbox = [
                            min(b[0] for b in filtered_boxes),
                            min(b[1] for b in filtered_boxes),
                            max(b[2] for b in filtered_boxes),
                            max(b[3] for b in filtered_boxes),
                        ]

                candidates.append(
                    PIICandidate(
                        pii_type=PIIType.ADDRESS,
                        text=addr_raw,
                        confidence=0.86,
                        start_char=span[0],
                        end_char=span[1],
                        page_number=page_number,
                        bounding_box=matched_bbox,
                        detection_method=PIIDetectionMethod.PATTERN,
                        field_name=None,
                        notes="Postal address pattern",
                    )
                )

        # 2. P.O. Box
        for match in self.PO_BOX_PATTERN.finditer(text):
            po_raw = match.group(0).strip()
            span = match.span()
            if span in seen_spans:
                continue
            seen_spans.add(span)
            candidates.append(
                PIICandidate(
                    pii_type=PIIType.ADDRESS,
                    text=po_raw,
                    confidence=0.92,
                    start_char=span[0],
                    end_char=span[1],
                    page_number=page_number,
                    bounding_box=None,
                    detection_method=PIIDetectionMethod.REGEX,
                    field_name=None,
                    notes="P.O. Box address",
                )
            )

        # 3. Domain field provenance (e.g. vendor_address or address)
        if extracted_fields:
            for f_key in ("vendor_address", "address", "company_address"):
                if f_key in extracted_fields:
                    prov_addr = extracted_fields[f_key]
                    if isinstance(prov_addr, str) and len(prov_addr.strip()) > 8:
                        clean_addr = prov_addr.strip()
                        if not any(clean_addr in c.text or c.text in clean_addr for c in candidates):
                            matched_bbox = None
                            if tokens:
                                matched_tok_boxes = []
                                for tok in tokens:
                                    t_txt = tok.get("text", "").strip()
                                    if not t_txt or len(t_txt) < 2:
                                        continue
                                    is_match = False
                                    if len(t_txt) <= 4:
                                        is_match = bool(re.search(r"\b" + re.escape(t_txt) + r"\b", clean_addr, re.IGNORECASE))
                                    else:
                                        is_match = t_txt.lower() in clean_addr.lower()
                                    if is_match:
                                        b = tok.get("bounding_box")
                                        if b and len(b) == 4:
                                            matched_tok_boxes.append(b)

                                if matched_tok_boxes:
                                    sorted_boxes = sorted(matched_tok_boxes, key=lambda b: b[1])
                                    cluster_top = sorted_boxes[0][1]
                                    filtered_boxes = [b for b in sorted_boxes if (b[1] - cluster_top) < 180.0]
                                    matched_bbox = [
                                        min(b[0] for b in filtered_boxes),
                                        min(b[1] for b in filtered_boxes),
                                        max(b[2] for b in filtered_boxes),
                                        max(b[3] for b in filtered_boxes),
                                    ]
                            candidates.append(
                                PIICandidate(
                                    pii_type=PIIType.ADDRESS,
                                    text=clean_addr,
                                    confidence=0.94,
                                    page_number=page_number,
                                    bounding_box=matched_bbox,
                                    detection_method=PIIDetectionMethod.PROVENANCE,
                                    field_name=f_key,
                                    notes="Extracted from domain field provenance",
                                )
                            )

        return candidates
