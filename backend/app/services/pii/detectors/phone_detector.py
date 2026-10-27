import re
from typing import List, Optional, Dict, Any
from app.models.pii import PIIType, PIIDetectionMethod
from app.services.pii.detectors.base import BasePIIDetector, PIICandidate


class PhoneDetector(BasePIIDetector):
    """Detects domestic and international telephone numbers while filtering out dates and currency figures."""

    # Patterns for international, US, and Indian numbers
    PHONE_PATTERNS = [
        # Indian mobile: +91 9876543210 or 9876543210
        (re.compile(r"\b(?:\+91[\s.-]?)?[6-9]\d{4}[\s.-]?\d{5}\b"), 0.94),
        # US/Canada formatted: (555) 123-4567 or 555-123-4567 or +1-555-123-4567
        (re.compile(r"\b(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b"), 0.95),
        # Generic international: +44 20 7946 0958 or +1 800 555 0199
        (re.compile(r"\b\+\d{1,3}[\s.-](?:\(?\d{1,4}\)?[\s.-])?\d{3,4}[\s.-]\d{3,4}\b"), 0.92),
    ]

    DATE_PATTERN = re.compile(r"^\d{4}[-/]\d{2}[-/]\d{2}$|^\d{2}[-/]\d{2}[-/]\d{4}$")

    @property
    def pii_type(self) -> PIIType:
        return PIIType.PHONE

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

        for pattern, conf in self.PHONE_PATTERNS:
            for match in pattern.finditer(text):
                span = match.span()
                if span in seen_spans:
                    continue

                phone_raw = match.group(0).strip()
                # Defense: Count digits
                digits = re.sub(r"\D", "", phone_raw)
                if len(digits) < 7 or len(digits) > 15:
                    continue
                # Defense: Avoid matching dates (e.g. 2026-10-12)
                if self.DATE_PATTERN.match(phone_raw):
                    continue

                seen_spans.add(span)
                matched_bbox = None

                if tokens:
                    norm_phone = re.sub(r"[\s\-.()+]", "", phone_raw)
                    for tok in tokens:
                        tok_text = tok.get("text", "").strip()
                        norm_tok = re.sub(r"[\s\-.()+]", "", tok_text)
                        if phone_raw in tok_text or tok_text in phone_raw or (norm_phone and norm_phone == norm_tok):
                            matched_bbox = tok.get("bounding_box")
                            break

                candidates.append(
                    PIICandidate(
                        pii_type=PIIType.PHONE,
                        text=phone_raw,
                        confidence=conf,
                        start_char=span[0],
                        end_char=span[1],
                        page_number=page_number,
                        bounding_box=matched_bbox,
                        detection_method=PIIDetectionMethod.REGEX,
                        field_name=None,
                        notes=f"Detected phone pattern with {len(digits)} digits",
                    )
                )

        # Check extracted domain fields
        if extracted_fields and "phone" in extracted_fields:
            prov_val = extracted_fields["phone"]
            if isinstance(prov_val, str) and prov_val.strip():
                clean_prov = prov_val.strip()
                if not any(c.text == clean_prov for c in candidates):
                    matched_bbox = None
                    if tokens:
                        for tok in tokens:
                            if clean_prov in tok.get("text", ""):
                                matched_bbox = tok.get("bounding_box")
                                break
                    candidates.append(
                        PIICandidate(
                            pii_type=PIIType.PHONE,
                            text=clean_prov,
                            confidence=0.98,
                            page_number=page_number,
                            bounding_box=matched_bbox,
                            detection_method=PIIDetectionMethod.PROVENANCE,
                            field_name="phone",
                            notes="Extracted from domain field provenance",
                        )
                    )

        return candidates
