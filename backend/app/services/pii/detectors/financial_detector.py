import re
from typing import List, Optional, Dict, Any
from app.models.pii import PIIType, PIIDetectionMethod
from app.services.pii.detectors.base import BasePIIDetector, PIICandidate


def luhn_checksum_valid(card_number: str) -> bool:
    """Verifies credit card authenticity using the standard Luhn algorithm."""
    digits = [int(c) for c in re.sub(r"\D", "", card_number)]
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    reverse_digits = digits[::-1]
    for i, d in enumerate(reverse_digits):
        if i % 2 == 1:
            doubled = d * 2
            checksum += doubled if doubled < 10 else (doubled - 9)
        else:
            checksum += d
    return checksum % 10 == 0


class FinancialDetector(BasePIIDetector):
    """Detects credit/debit card numbers, IBAN, and bank account numbers."""

    CARD_PATTERN = re.compile(r"\b(?:\d{4}[-\s]){3}\d{4}\b|\b\d{15,16}\b")
    IBAN_PATTERN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")
    BANK_ACC_PATTERN = re.compile(
        r"(?:(?:Account|Acc|A/C|Routing)\s*(?:No\.?|Number|#)?:?\s*)(\d{8,17})\b",
        re.IGNORECASE,
    )

    @property
    def pii_type(self) -> PIIType:
        return PIIType.FINANCIAL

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

        # 1. Credit Cards
        for match in self.CARD_PATTERN.finditer(text):
            card_raw = match.group(0).strip()
            span = match.span()
            if span in seen_spans:
                continue

            clean_digits = re.sub(r"\D", "", card_raw)
            if len(clean_digits) not in (15, 16):
                continue

            # Validate with Luhn algorithm
            is_valid = luhn_checksum_valid(card_raw)
            conf = 0.98 if is_valid else 0.70

            seen_spans.add(span)
            matched_bbox = None
            if tokens:
                for tok in tokens:
                    tok_text = tok.get("text", "").strip()
                    if card_raw in tok_text or tok_text in card_raw:
                        matched_bbox = tok.get("bounding_box")
                        break

            candidates.append(
                PIICandidate(
                    pii_type=PIIType.FINANCIAL,
                    text=card_raw,
                    confidence=conf,
                    start_char=span[0],
                    end_char=span[1],
                    page_number=page_number,
                    bounding_box=matched_bbox,
                    detection_method=PIIDetectionMethod.PATTERN,
                    field_name=None,
                    notes=f"Payment Card ({'Luhn Validated' if is_valid else 'Pattern Match'})",
                )
            )

        # 2. IBAN
        for match in self.IBAN_PATTERN.finditer(text):
            iban_raw = match.group(0).strip()
            span = match.span()
            if span in seen_spans:
                continue

            # Basic country code check
            if iban_raw[:2] in ("GB", "DE", "FR", "US", "IN", "CH", "NL", "ES", "IT"):
                seen_spans.add(span)
                matched_bbox = None
                if tokens:
                    for tok in tokens:
                        if iban_raw in tok.get("text", ""):
                            matched_bbox = tok.get("bounding_box")
                            break
                candidates.append(
                    PIICandidate(
                        pii_type=PIIType.FINANCIAL,
                        text=iban_raw,
                        confidence=0.96,
                        start_char=span[0],
                        end_char=span[1],
                        page_number=page_number,
                        bounding_box=matched_bbox,
                        detection_method=PIIDetectionMethod.REGEX,
                        field_name=None,
                        notes="International Bank Account Number (IBAN)",
                    )
                )

        # 3. Bank Account Numbers
        for match in self.BANK_ACC_PATTERN.finditer(text):
            acc_num = match.group(1).strip()
            span = match.span(1)
            if span in seen_spans:
                continue

            seen_spans.add(span)
            matched_bbox = None
            if tokens:
                for tok in tokens:
                    if acc_num in tok.get("text", ""):
                        matched_bbox = tok.get("bounding_box")
                        break
            candidates.append(
                PIICandidate(
                    pii_type=PIIType.FINANCIAL,
                    text=acc_num,
                    confidence=0.91,
                    start_char=span[0],
                    end_char=span[1],
                    page_number=page_number,
                    bounding_box=matched_bbox,
                    detection_method=PIIDetectionMethod.REGEX,
                    field_name=None,
                    notes="Bank Account Number (Contextual)",
                )
            )

        return candidates
