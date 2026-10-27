import re
from typing import List, Optional, Dict, Any
from app.models.pii import PIIType, PIIDetectionMethod
from app.services.pii.detectors.base import BasePIIDetector, PIICandidate


class NameDetector(BasePIIDetector):
    """Detects personal names using contextual prefixes, honorifics, and domain extraction provenance."""

    NAME_PREFIX_PATTERN = re.compile(
        r"(?:(?:Name|Applicant|Candidate|Employee|Patient|Customer|Attention|Attn|Contact|Signed[ \t]+by|Signatory|By|Mr\.?|Mrs\.?|Ms\.?|Dr\.?)[ \t]*[:\-]?[ \t]*)([A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){1,2})\b"
    )

    NON_NAME_WORDS = {
        "invoice", "total", "amount", "date", "subtotal", "tax", "terms", "payment",
        "contract", "agreement", "clause", "services", "company", "limited", "corp",
        "inc", "ltd", "corporation", "department", "office", "bank", "page", "number"
    }

    @property
    def pii_type(self) -> PIIType:
        return PIIType.NAME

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

        seen_names = set()

        # 1. Contextual prefix and honorific patterns
        for match in self.NAME_PREFIX_PATTERN.finditer(text):
            candidate_name = match.group(1).strip()
            # Filter non-names / company terms
            words = candidate_name.lower().split()
            if any(w in self.NON_NAME_WORDS for w in words):
                continue
            if len(candidate_name) < 4:
                continue

            name_key = candidate_name.lower()
            if name_key in seen_names:
                continue
            seen_names.add(name_key)

            span = match.span(1)
            matched_bbox = None
            if tokens:
                matched_tok_boxes = []
                for tok in tokens:
                    t_txt = tok.get("text", "").strip()
                    if t_txt and (t_txt in candidate_name or candidate_name in t_txt):
                        b = tok.get("bounding_box")
                        if b and len(b) == 4:
                            matched_tok_boxes.append(b)
                if matched_tok_boxes:
                    matched_bbox = [
                        min(b[0] for b in matched_tok_boxes),
                        min(b[1] for b in matched_tok_boxes),
                        max(b[2] for b in matched_tok_boxes),
                        max(b[3] for b in matched_tok_boxes),
                    ]

            candidates.append(
                PIICandidate(
                    pii_type=PIIType.NAME,
                    text=candidate_name,
                    confidence=0.88,
                    start_char=span[0],
                    end_char=span[1],
                    page_number=page_number,
                    bounding_box=matched_bbox,
                    detection_method=PIIDetectionMethod.PATTERN,
                    field_name=None,
                    notes="Contextual personal name pattern",
                )
            )

        # 2. Check domain provenance (e.g. person_name in forms or signatories)
        if extracted_fields:
            for f_key in ("person_name", "applicant_name", "signatory_name", "contact_person"):
                if f_key in extracted_fields:
                    prov_name = extracted_fields[f_key]
                    if isinstance(prov_name, str) and len(prov_name.strip()) > 3:
                        clean_name = prov_name.strip()
                        if clean_name.lower() not in seen_names:
                            seen_names.add(clean_name.lower())
                            matched_bbox = None
                            if tokens:
                                matched_tok_boxes = []
                                for tok in tokens:
                                    t_txt = tok.get("text", "").strip()
                                    if t_txt and (t_txt in clean_name or clean_name in t_txt):
                                        b = tok.get("bounding_box")
                                        if b and len(b) == 4:
                                            matched_tok_boxes.append(b)
                                if matched_tok_boxes:
                                    matched_bbox = [
                                        min(b[0] for b in matched_tok_boxes),
                                        min(b[1] for b in matched_tok_boxes),
                                        max(b[2] for b in matched_tok_boxes),
                                        max(b[3] for b in matched_tok_boxes),
                                    ]

                            candidates.append(
                                PIICandidate(
                                    pii_type=PIIType.NAME,
                                    text=clean_name,
                                    confidence=0.96,
                                    page_number=page_number,
                                    bounding_box=matched_bbox,
                                    detection_method=PIIDetectionMethod.PROVENANCE,
                                    field_name=f_key,
                                    notes="Extracted from domain field provenance",
                                )
                            )

        return candidates
