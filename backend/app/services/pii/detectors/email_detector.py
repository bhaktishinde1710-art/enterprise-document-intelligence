import re
from typing import List, Optional, Dict, Any
from app.models.pii import PIIType, PIIDetectionMethod
from app.services.pii.detectors.base import BasePIIDetector, PIICandidate


class EmailDetector(BasePIIDetector):
    """Detects RFC-compliant email addresses via regex and spatial token correlation."""

    EMAIL_PATTERN = re.compile(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        re.IGNORECASE,
    )

    @property
    def pii_type(self) -> PIIType:
        return PIIType.EMAIL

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

        for match in self.EMAIL_PATTERN.finditer(text):
            email_val = match.group(0).strip()
            # Basic validation
            parts = email_val.split("@")
            if len(parts) != 2 or "." not in parts[1]:
                continue

            start_char, end_char = match.span()
            matched_bbox = None

            # Spatial token alignment
            if tokens:
                for tok in tokens:
                    tok_text = tok.get("text", "").strip()
                    if email_val in tok_text or tok_text in email_val:
                        matched_bbox = tok.get("bounding_box")
                        break

            candidates.append(
                PIICandidate(
                    pii_type=PIIType.EMAIL,
                    text=email_val,
                    confidence=0.98,
                    start_char=start_char,
                    end_char=end_char,
                    page_number=page_number,
                    bounding_box=matched_bbox,
                    detection_method=PIIDetectionMethod.REGEX,
                    field_name=None,
                    notes="Verified RFC email pattern",
                )
            )

        # Also check domain extraction provenance if provided
        if extracted_fields and "email" in extracted_fields:
            provenance_val = extracted_fields["email"]
            if isinstance(provenance_val, str) and "@" in provenance_val:
                clean_prov = provenance_val.strip()
                if not any(c.text.lower() == clean_prov.lower() for c in candidates):
                    matched_bbox = None
                    if tokens:
                        for tok in tokens:
                            if clean_prov.lower() in tok.get("text", "").lower():
                                matched_bbox = tok.get("bounding_box")
                                break
                    candidates.append(
                        PIICandidate(
                            pii_type=PIIType.EMAIL,
                            text=clean_prov,
                            confidence=0.99,
                            page_number=page_number,
                            bounding_box=matched_bbox,
                            detection_method=PIIDetectionMethod.PROVENANCE,
                            field_name="email",
                            notes="Extracted from domain field provenance",
                        )
                    )

        return candidates
