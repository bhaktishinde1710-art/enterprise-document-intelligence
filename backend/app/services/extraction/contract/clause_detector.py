import re
from typing import Any, Dict, List, Optional, Tuple
from app.services.extraction.contract.base import ExtractedClause
from app.services.layout.models import DocumentLayoutResult, ElementType, LayoutElement


CLAUSE_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "TERMINATION": {
        "headings": [
            r"\b(?:term\s+and\s+)?termination\b",
            r"\bearly\s+termination\b",
            r"\btermination\s+(?:for\s+cause|for\s+convenience)\b",
            r"\bexpiration\s+and\s+termination\b",
        ],
        "keywords": ["terminate", "termination", "convenience", "material breach", "cure period", "written notice", "expiration"],
        "high_risk_indicators": [r"\bimmediate\s+termination\b", r"\bwithout\s+cause\b", r"\b\d+\s+days?\s+notice\b"],
    },
    "CONFIDENTIALITY": {
        "headings": [
            r"\bconfidentiality\b",
            r"\bnon[\-\s]disclosure\b",
            r"\bconfidential\s+information\b",
            r"\bproprietary\s+information\b",
        ],
        "keywords": ["confidential", "proprietary", "trade secret", "disclose", "recipient", "non-disclosure"],
        "high_risk_indicators": [r"\bperpetual\b", r"\bin perpetuity\b", r"\binjunctive\s+relief\b"],
    },
    "LIABILITY": {
        "headings": [
            r"\blimitation\s+of\s+liability\b",
            r"\bliability\s+and\s+damages\b",
            r"\baggregate\s+liability\b",
            r"\bconsequential\s+damages\b",
            r"\bliability\b",
        ],
        "keywords": ["limitation of liability", "consequential damages", "indirect damages", "aggregate liability", "in no event shall", "punitive damages", "exceed"],
        "high_risk_indicators": [r"\bunlimited\s+liability\b", r"\bunlimited\b", r"\buncapped\b", r"\bshall\s+not\s+apply\s+to\b", r"\bgross\s+negligence\b", r"\bwillful\s+misconduct\b"],
    },
    "INDEMNIFICATION": {
        "headings": [
            r"\bindemnification\b",
            r"\bindemnity\b",
            r"\bdefense\s+and\s+indemnification\b",
            r"\bhold\s+harmless\b",
        ],
        "keywords": ["indemnify", "defend", "hold harmless", "third-party claim", "infringement", "losses", "damages", "liabilities"],
        "high_risk_indicators": [r"\bunlimited\s+indemnity\b", r"\bsole\s+expense\b", r"\bany\s+and\s+all\s+claims\b"],
    },
    "INTELLECTUAL_PROPERTY": {
        "headings": [
            r"\bintellectual\s+property(?:\s+rights)?\b",
            r"\bip\s+rights\b",
            r"\bproprietary\s+rights\b",
            r"\bownership\s+of\s+(?:work|deliverables|ip)\b",
            r"\bwork\s+(?:made\s+)?for\s+hire\b",
        ],
        "keywords": ["intellectual property", "ownership", "work made for hire", "license", "patents", "copyrights", "trademarks", "deliverables"],
        "high_risk_indicators": [r"\bassigns\s+all\s+right\b", r"\bwork\s+(?:made\s+)?for\s+hire\b", r"\bexclusive\s+ownership\b"],
    },
    "DATA_PROTECTION": {
        "headings": [
            r"\bdata\s+protection\b",
            r"\bdata\s+privacy\b",
            r"\bprivacy\s+and\s+security\b",
            r"\binformation\s+security\b",
            r"\bgdpr\b",
            r"\bsecurity\s+measures\b",
        ],
        "keywords": ["personal data", "personally identifiable", "data protection", "gdpr", "ccpa", "security breach", "sub-processor"],
        "high_risk_indicators": [r"\bwithin\s+24\s+hours\b", r"\bimmediate\s+notification\b", r"\bdata\s+breach\b"],
    },
    "DISPUTE_RESOLUTION": {
        "headings": [
            r"\bdispute\s+resolution\b",
            r"\barbitration\b",
            r"\bmediation\b",
            r"\bdisputes\b",
            r"\bsettlement\s+of\s+disputes\b",
        ],
        "keywords": ["dispute", "arbitration", "mediation", "binding arbitration", "american arbitration association", "tribunal", "amicable settlement"],
        "high_risk_indicators": [r"\bmandatory\s+arbitration\b", r"\bwaiver\s+of\s+jury\s+trial\b", r"\bclass\s+action\s+waiver\b"],
    },
    "RENEWAL": {
        "headings": [
            r"\brenewal\b",
            r"\bautomatic\s+renewal\b",
            r"\bterm\s+extension\b",
            r"\bevergreen\b",
        ],
        "keywords": ["renew", "automatic renewal", "automatically renew", "subsequent period", "opt-out", "notice of non-renewal"],
        "high_risk_indicators": [r"\bautomatically\s+renew\b", r"\bevergreen\b", r"\bnotice\s+prior\s+to\s+renewal\b"],
    },
}


class ClauseDetector:
    """
    Contract-specific section and clause detection engine.
    Locates clause boundaries using structural layout headings, section markers,
    and semantic proximity, preserving complete verbatim source text and context.
    """

    @classmethod
    def detect_clauses(
        cls,
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> List[ExtractedClause]:
        detected_clauses: List[ExtractedClause] = []

        # Strategy 1: Layout-based section extraction
        if elements:
            layout_clauses = cls._detect_from_layout_elements(elements)
            if layout_clauses:
                detected_clauses.extend(layout_clauses)

        # Strategy 2: Raw text fallback for any missing clause types
        existing_types = {c.clause_type for c in detected_clauses}
        if raw_text and len(existing_types) < len(CLAUSE_DEFINITIONS):
            text_clauses = cls._detect_from_raw_text(raw_text, existing_types)
            detected_clauses.extend(text_clauses)

        return detected_clauses

    @classmethod
    def _detect_from_layout_elements(cls, elements: List[LayoutElement]) -> List[ExtractedClause]:
        """Scans sequenced layout elements for section headings and binds following paragraphs."""
        clauses: List[ExtractedClause] = []
        heading_indices: List[Tuple[int, str, str]] = []  # (element_index, clause_type, heading_text)

        # 1. Identify section headings
        for idx, el in enumerate(elements):
            txt = el.text.strip()
            if not txt or len(txt) < 3:
                continue

            # Strip section number prefixes like "1. ", "Section 2: ", "Article IV - "
            clean_title = re.sub(
                r"^(?:(?:section|article|clause)\s*[0-9a-zA-Z\.\-]+\s*[:\.\-]?\s*|\d+[\.\:\-]\s*)",
                "",
                txt,
                flags=re.IGNORECASE,
            ).strip().lower()

            for c_type, c_def in CLAUSE_DEFINITIONS.items():
                for h_pattern in c_def["headings"]:
                    if re.search(h_pattern, clean_title, re.IGNORECASE) or re.search(h_pattern, txt.lower(), re.IGNORECASE):
                        heading_indices.append((idx, c_type, txt))
                        break

        # Remove duplicate headings for the same clause type (keep first)
        seen_types = set()
        filtered_headings = []
        for h in heading_indices:
            if h[1] not in seen_types:
                seen_types.add(h[1])
                filtered_headings.append(h)

        # 2. Gather body elements between consecutive headings
        for i, (h_idx, c_type, h_text) in enumerate(filtered_headings):
            next_h_idx = filtered_headings[i + 1][0] if i + 1 < len(filtered_headings) else len(elements)
            # Cap clause length to avoid capturing signature footer or unrelated blocks
            body_elements: List[LayoutElement] = []
            for b_idx in range(h_idx + 1, min(next_h_idx, h_idx + 15)):
                b_el = elements[b_idx]
                # Break if signature block reached
                if re.search(r"\b(?:in\s+witness\s+whereof|signatures?|signed\s+by)\b", b_el.text, re.IGNORECASE):
                    break
                # Break if new section heading pattern encountered
                if b_el.element_type == ElementType.HEADING and b_idx > h_idx + 1:
                    break
                body_elements.append(b_el)

            body_text = "\n".join(b.text.strip() for b in body_elements if b.text.strip())
            full_clause_text = f"{h_text}\n{body_text}".strip() if body_text else h_text

            if len(full_clause_text) < 15:
                continue

            c_def = CLAUSE_DEFINITIONS[c_type]
            confidence = cls._calculate_clause_confidence(full_clause_text, c_def)
            risk_level, req_attention = cls._evaluate_clause_risk(full_clause_text, c_def)

            first_el = elements[h_idx]
            bbox = first_el.bbox
            if body_elements:
                last_el = body_elements[-1]
                bbox = [
                    min(first_el.bbox[0], last_el.bbox[0]),
                    min(first_el.bbox[1], last_el.bbox[1]),
                    max(first_el.bbox[2], last_el.bbox[2]),
                    max(first_el.bbox[3], last_el.bbox[3]),
                ]

            clauses.append(
                ExtractedClause(
                    clause_type=c_type,
                    clause_text=full_clause_text,
                    heading=h_text,
                    confidence=confidence,
                    risk_level=risk_level,
                    requires_human_attention=req_attention,
                    page_number=first_el.page_number,
                    bounding_box=bbox,
                    source_method="layout_section_heading",
                )
            )

        return clauses

    @classmethod
    def _detect_from_raw_text(
        cls,
        raw_text: str,
        existing_types: set,
    ) -> List[ExtractedClause]:
        """Fallback: regex bounding on raw OCR text for clause types not detected in layout."""
        clauses: List[ExtractedClause] = []

        # Split raw text into sections by numbering or keywords
        for c_type, c_def in CLAUSE_DEFINITIONS.items():
            if c_type in existing_types:
                continue

            for h_pattern in c_def["headings"]:
                # Match section heading and bounded body text
                section_regex = re.compile(
                    rf"(?:^|\n)[ \t]*(?:\d+[\.\:\-]\s*|Section\s*\d+[\.\:\-]?\s*)?({h_pattern}[^\n]*)\n+([\s\S]+?)(?=\n+[ \t]*(?:\d+[\.\:\-]\s*|Section\s*\d+|\bIN\s+WITNESS\s+WHEREOF\b|\Z))",
                    re.IGNORECASE,
                )
                m = section_regex.search(raw_text)
                if m:
                    h_text = m.group(1).strip()
                    body_text = m.group(2).strip()
                    full_clause_text = f"{h_text}\n{body_text}".strip()

                    confidence = cls._calculate_clause_confidence(full_clause_text, c_def)
                    risk_level, req_attention = cls._evaluate_clause_risk(full_clause_text, c_def)

                    clauses.append(
                        ExtractedClause(
                            clause_type=c_type,
                            clause_text=full_clause_text,
                            heading=h_text,
                            confidence=confidence,
                            risk_level=risk_level,
                            requires_human_attention=req_attention,
                            page_number=1,
                            bounding_box=None,
                            source_method="raw_text_regex_bounded",
                        )
                    )
                    break

        return clauses

    @staticmethod
    def _calculate_clause_confidence(text: str, c_def: Dict[str, Any]) -> float:
        """Computes evidence-based confidence score based on heading & semantic keywords."""
        txt_lower = text.lower()
        keyword_hits = sum(1 for kw in c_def["keywords"] if kw in txt_lower)
        ratio = keyword_hits / max(len(c_def["keywords"]), 1)

        base_conf = 0.70
        if ratio >= 0.5:
            base_conf = 0.92
        elif ratio >= 0.25:
            base_conf = 0.85
        elif ratio > 0:
            base_conf = 0.78

        # Length penalty if clause is too short to be substantive
        if len(text) < 40:
            base_conf -= 0.15

        return round(min(0.98, max(0.40, base_conf)), 4)

    @staticmethod
    def _evaluate_clause_risk(text: str, c_def: Dict[str, Any]) -> Tuple[str, bool]:
        """Evaluates clause risk level (LOW, MEDIUM, HIGH) and human-attention flag."""
        txt_lower = text.lower()
        high_risk_hits = [ind for ind in c_def.get("high_risk_indicators", []) if re.search(ind, txt_lower)]

        if len(high_risk_hits) >= 2:
            return "HIGH", True
        elif len(high_risk_hits) == 1:
            return "MEDIUM", True
        return "LOW", False
