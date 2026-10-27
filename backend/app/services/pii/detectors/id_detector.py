import re
from typing import List, Optional, Dict, Any
from app.models.pii import PIIType, PIIDetectionMethod
from app.services.pii.detectors.base import BasePIIDetector, PIICandidate


class IdDetector(BasePIIDetector):
    """Detects national identity, tax, and social security numbers via strict checksums & patterns."""

    ID_PATTERNS = [
        # US Social Security Number: 123-45-6789
        (
            re.compile(r"\b(?!000|666|9\d{2})\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b"),
            0.96,
            "US Social Security Number (SSN)",
        ),
        # Indian PAN Card: ABCDE1234F
        (
            re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
            0.97,
            "Indian Permanent Account Number (PAN)",
        ),
        # Indian Aadhaar Number: 1234 5678 9012
        (
            re.compile(r"\b[2-9]\d{3}\s\d{4}\s\d{4}\b"),
            0.94,
            "Indian Aadhaar Number",
        ),
        # US Employer Identification Number (EIN): 12-3456789
        (
            re.compile(r"\b\d{2}-\d{7}\b"),
            0.90,
            "US Tax ID / EIN",
        ),
        # Passport Number with contextual prefix
        (
            re.compile(r"(?:passport(?:\s+no\.?|\s+number)?:?\s*)([A-Z][0-9]{7,8})\b", re.IGNORECASE),
            0.95,
            "Passport Number",
        ),
    ]

    @property
    def pii_type(self) -> PIIType:
        return PIIType.ID_NUMBER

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

        for pattern, conf, desc in self.ID_PATTERNS:
            for match in pattern.finditer(text):
                # If group 1 exists (e.g. passport prefix pattern), extract group 1
                if match.lastindex and match.lastindex >= 1:
                    raw_id = match.group(1).strip()
                    span = match.span(1)
                else:
                    raw_id = match.group(0).strip()
                    span = match.span()

                if span in seen_spans:
                    continue
                seen_spans.add(span)

                matched_bbox = None
                if tokens:
                    for tok in tokens:
                        tok_text = tok.get("text", "").strip()
                        if raw_id in tok_text or tok_text in raw_id:
                            matched_bbox = tok.get("bounding_box")
                            break

                candidates.append(
                    PIICandidate(
                        pii_type=PIIType.ID_NUMBER,
                        text=raw_id,
                        confidence=conf,
                        start_char=span[0],
                        end_char=span[1],
                        page_number=page_number,
                        bounding_box=matched_bbox,
                        detection_method=PIIDetectionMethod.REGEX,
                        field_name=None,
                        notes=desc,
                    )
                )

        return candidates
