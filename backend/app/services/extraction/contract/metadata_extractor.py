import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from app.services.extraction.contract.base import ExtractedParty
from app.services.extraction.invoice.base import ExtractedFieldValue
from app.services.extraction.invoice.preprocessing import clean_text, detect_currency, parse_monetary_amount
from app.services.layout.models import DocumentLayoutResult, ElementType, KeyValuePair, LayoutElement

GENERIC_CONTRACT_TERMS = {
    "agreement", "contract", "parties", "party", "whereas", "witnesseth",
    "section", "article", "page", "confidential",
}

US_STATES = {
    "california", "delaware", "new york", "texas", "florida", "illinois",
    "pennsylvania", "ohio", "georgia", "washington", "massachusetts",
    "virginia", "colorado", "arizona", "north carolina", "michigan",
}


class ContractMetadataExtractor:
    """
    Extracts structured contract metadata, contracting parties, dates,
    governing law, commercial terms, and signature status from OCR & layout evidence.
    """

    @classmethod
    def extract_metadata(
        cls,
        elements: List[LayoutElement],
        key_values: List[KeyValuePair],
        raw_text: str = "",
    ) -> Dict[str, Any]:
        """Orchestrates extraction of all contract metadata and commercial terms."""
        title_res = cls.extract_contract_title(elements, raw_text)
        type_res = cls.derive_contract_type(title_res.value if title_res else None, raw_text)
        number_res = cls.extract_contract_number(key_values, elements, raw_text)
        parties_list = cls.extract_parties(elements, raw_text)

        eff_date, exp_date, ren_date, notice_str, notice_days, date_warnings = cls.extract_dates(
            key_values, elements, raw_text
        )

        gov_law, jurisdiction = cls.extract_legal_venue(key_values, elements, raw_text)
        val_res, curr_res, pay_terms, pay_freq = cls.extract_commercial_terms(key_values, elements, raw_text)
        sig_status = cls.extract_signature_status(elements, raw_text)

        return {
            "contract_title": title_res,
            "contract_type": type_res,
            "contract_number": number_res,
            "parties": parties_list,
            "effective_date": eff_date,
            "expiration_date": exp_date,
            "renewal_date": ren_date,
            "notice_period": notice_str,
            "notice_period_days": notice_days,
            "governing_law": gov_law,
            "jurisdiction": jurisdiction,
            "contract_value": val_res,
            "currency": curr_res,
            "payment_terms": pay_terms,
            "payment_frequency": pay_freq,
            "signature_status": sig_status,
            "date_warnings": date_warnings,
        }

    @classmethod
    def extract_contract_title(
        cls,
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> Optional[ExtractedFieldValue]:
        """Extracts formal contract title from top layout headings or document header."""
        title_pattern = re.compile(
            r"\b((?:MASTER\s+SERVICES|NON[\-\s]DISCLOSURE|SOFTWARE\s+LICENSE|SERVICE\s+LEVEL|"
            r"EMPLOYMENT|CONSULTING|INDEPENDENT\s+CONTRACTOR|COMMERCIAL\s+SERVICES|"
            r"STATEMENT\s+OF\s+WORK|MEMORANDUM\s+OF\s+UNDERSTANDING|DATA\s+PROCESSING)\s+AGREEMENT|"
            r"MASTER\s+SERVICES\s+AGREEMENT|MUTUAL\s+NON[\-\s]DISCLOSURE\s+AGREEMENT|"
            r"LICENSE\s+AGREEMENT|SERVICES\s+AGREEMENT|COMMERCIAL\s+CONTRACT)\b",
            re.IGNORECASE,
        )

        # 1. Check layout elements in top 25% of page 1
        top_elements = [
            e for e in elements
            if e.page_number == 1 and e.normalized_bbox.ny1 <= 0.25
        ]

        # Prioritize headings
        headings = [e for e in top_elements if e.element_type == ElementType.HEADING]
        for h in headings:
            clean_h = clean_text(h.text)
            m = title_pattern.search(clean_h)
            if m:
                return ExtractedFieldValue(
                    field_name="contract_title",
                    value=clean_text(m.group(1)).upper(),
                    raw_value=h.text,
                    data_type="string",
                    confidence=min(0.96, h.confidence + 0.05),
                    page_number=h.page_number,
                    bounding_box=h.bbox,
                    source_method="layout_heading_pattern",
                )

        # Non-heading top elements
        for el in top_elements:
            clean_el = clean_text(el.text)
            m = title_pattern.search(clean_el)
            if m:
                return ExtractedFieldValue(
                    field_name="contract_title",
                    value=clean_text(m.group(1)).upper(),
                    raw_value=el.text,
                    data_type="string",
                    confidence=min(0.92, el.confidence),
                    page_number=el.page_number,
                    bounding_box=el.bbox,
                    source_method="top_element_pattern",
                )

        # Fallback to first lines of raw text
        if raw_text:
            first_lines = "\n".join(raw_text.splitlines()[:10])
            m = title_pattern.search(first_lines)
            if m:
                return ExtractedFieldValue(
                    field_name="contract_title",
                    value=clean_text(m.group(1)).upper(),
                    raw_value=m.group(1),
                    data_type="string",
                    confidence=0.82,
                    page_number=1,
                    source_method="raw_text_regex",
                )

        return None

    @classmethod
    def derive_contract_type(
        cls,
        title: Optional[str],
        raw_text: str = "",
    ) -> Optional[ExtractedFieldValue]:
        """Categorizes contract type from title and substantive agreement terms."""
        search_target = f"{title or ''} {raw_text[:500]}".lower()

        c_type = None
        if "master services" in search_target or "msa" in search_target:
            c_type = "Master Services Agreement (MSA)"
        elif "non-disclosure" in search_target or "nondisclosure" in search_target or "nda" in search_target:
            c_type = "Non-Disclosure Agreement (NDA)"
        elif "software license" in search_target or "license agreement" in search_target:
            c_type = "Software License Agreement"
        elif "service level" in search_target or "sla" in search_target:
            c_type = "Service Level Agreement (SLA)"
        elif "employment" in search_target:
            c_type = "Employment Agreement"
        elif "consulting" in search_target:
            c_type = "Consulting Agreement"
        elif "statement of work" in search_target or "sow" in search_target:
            c_type = "Statement of Work (SOW)"
        elif "data processing" in search_target or "dpa" in search_target:
            c_type = "Data Processing Agreement (DPA)"
        elif "agreement" in search_target or "contract" in search_target:
            c_type = "Commercial Services Agreement"

        if c_type:
            return ExtractedFieldValue(
                field_name="contract_type",
                value=c_type,
                raw_value=title or c_type,
                data_type="string",
                confidence=0.90 if title else 0.80,
                page_number=1,
                source_method="title_classification_mapping",
            )
        return None

    @classmethod
    def extract_contract_number(
        cls,
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> Optional[ExtractedFieldValue]:
        """Extracts unique contract identifier or agreement reference code."""
        # 1. Key-Value match
        for kv in key_values:
            k = kv.key_text.lower().strip()
            if re.search(r"^(?:contract|agreement|reference|ref)\s*(?:id|number|no|#)?$", k):
                val = clean_text(kv.value_text)
                if val and len(val) >= 3 and not any(term in val.lower() for term in ["date", "agreement"]):
                    return ExtractedFieldValue(
                        field_name="contract_number",
                        value=val,
                        raw_value=kv.value_text,
                        data_type="string",
                        confidence=min(0.96, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )

        # 2. Layout element regex
        num_pattern = re.compile(
            r"\b(?:Agreement\s*(?:No\.?|Number|#)|Contract\s*(?:ID|No\.?|Number|#)|Reference\s*#?)[:\s]+([A-Z0-9\-_/]{4,30})\b",
            re.IGNORECASE,
        )
        for el in elements:
            m = num_pattern.search(el.text)
            if m:
                return ExtractedFieldValue(
                    field_name="contract_number",
                    value=clean_text(m.group(1)),
                    raw_value=el.text,
                    data_type="string",
                    confidence=min(0.90, el.confidence),
                    page_number=el.page_number,
                    bounding_box=el.bbox,
                    source_method="element_regex",
                )

        # 3. Raw text fallback
        if raw_text:
            m = num_pattern.search(raw_text)
            if m:
                return ExtractedFieldValue(
                    field_name="contract_number",
                    value=clean_text(m.group(1)),
                    raw_value=m.group(0),
                    data_type="string",
                    confidence=0.82,
                    page_number=1,
                    source_method="raw_text_regex",
                )

        return None

    @classmethod
    def extract_parties(
        cls,
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> List[ExtractedParty]:
        """
        Extracts contracting counterparties and their respective legal roles
        from preamble and introductory recitals.
        """
        parties: List[ExtractedParty] = []

        # Preamble regex: matches "entered into by and between [Party 1] ("Role 1") and [Party 2] ("Role 2")"
        preamble_regex = re.compile(
            r"(?:entered\s+into|made\s+and\s+entered\s+into|by\s+and\s+between)\s+(?:as\s+of[^\n,]+,?\s*)?(?:by\s+and\s+between\s+)?"
            r"([A-Za-z0-9\s\.,&]+?)(?:\s*[\(\[]\s*(?:the\s*)?[\"']?([A-Za-z\s/]+)[\"']?\s*[\)\]])?\s+and\s+"
            r"([A-Za-z0-9\s\.,&]+?)(?:\s*[\(\[]\s*(?:the\s*)?[\"']?([A-Za-z\s/]+)[\"']?\s*[\)\]])?(?:[,\.]|\s+collectively|\s+WHEREAS)",
            re.IGNORECASE,
        )

        # Search in top elements of page 1
        top_text = " ".join(
            e.text for e in elements
            if e.page_number == 1 and e.normalized_bbox.ny1 <= 0.45
        )
        target_text = top_text if len(top_text) > 40 else raw_text[:1500]

        m = preamble_regex.search(target_text)
        if m:
            p1_name = cls._clean_party_name(m.group(1))
            p1_role = m.group(2).strip() if m.group(2) else "First Party"
            p2_name = cls._clean_party_name(m.group(3))
            p2_role = m.group(4).strip() if m.group(4) else "Second Party"

            if p1_name and len(p1_name) >= 3:
                parties.append(
                    ExtractedParty(
                        name=p1_name,
                        role=p1_role,
                        raw_text=m.group(1),
                        confidence=0.92,
                        page_number=1,
                        source_method="preamble_syntactic_pattern",
                    )
                )

            if p2_name and len(p2_name) >= 3:
                parties.append(
                    ExtractedParty(
                        name=p2_name,
                        role=p2_role,
                        raw_text=m.group(3),
                        confidence=0.92,
                        page_number=1,
                        source_method="preamble_syntactic_pattern",
                    )
                )

        # Fallback 2: Separate "Party A: ..." and "Party B: ..." lines
        if not parties:
            party_line_pattern = re.compile(
                r"\b(?:Party\s*[12AB]|Provider|Client|Customer|Supplier|Company|Contractor)[:\s]+([A-Za-z0-9\s\.,&]{3,60})\b",
                re.IGNORECASE,
            )
            for el in elements:
                if el.page_number == 1 and el.normalized_bbox.ny1 <= 0.45:
                    match = party_line_pattern.search(el.text)
                    if match:
                        clean_n = cls._clean_party_name(match.group(1))
                        if clean_n and len(clean_n) >= 3 and clean_n not in [p.name for p in parties]:
                            parties.append(
                                ExtractedParty(
                                    name=clean_n,
                                    role="Party",
                                    raw_text=el.text,
                                    confidence=min(0.88, el.confidence),
                                    page_number=el.page_number,
                                    bounding_box=el.bbox,
                                    source_method="labeled_party_element",
                                )
                            )

        return parties

    @classmethod
    def extract_dates(
        cls,
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> Tuple[
        Optional[ExtractedFieldValue],
        Optional[ExtractedFieldValue],
        Optional[ExtractedFieldValue],
        Optional[ExtractedFieldValue],
        Optional[int],
        List[str],
    ]:
        """
        Extracts effective date, expiration date, renewal date, and notice period.
        Performs date normalization to ISO (YYYY-MM-DD), checks ambiguity,
        and flags conflicting chronological logic.
        """
        eff_date = None
        exp_date = None
        ren_date = None
        notice_field = None
        notice_days = None
        date_warnings: List[str] = []

        # 1. Key-Value pairs
        for kv in key_values:
            k = kv.key_text.lower().strip()
            iso_val, is_ambiguous = cls._parse_and_validate_date(kv.value_text)
            if is_ambiguous:
                date_warnings.append(f"Ambiguous date format '{kv.value_text}' in key '{kv.key_text}'")

            if iso_val:
                if re.search(r"\b(?:effective\s*date|commencement\s*date|agreement\s*date|start\s*date)\b", k) and not eff_date:
                    eff_date = ExtractedFieldValue(
                        field_name="effective_date",
                        value=iso_val,
                        raw_value=kv.value_text,
                        data_type="date",
                        confidence=min(0.96, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )
                elif re.search(r"\b(?:expiration\s*date|expiry\s*date|termination\s*date|end\s*date)\b", k) and not exp_date:
                    exp_date = ExtractedFieldValue(
                        field_name="expiration_date",
                        value=iso_val,
                        raw_value=kv.value_text,
                        data_type="date",
                        confidence=min(0.95, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )
                elif re.search(r"\b(?:renewal\s*date|renew\s*on)\b", k) and not ren_date:
                    ren_date = ExtractedFieldValue(
                        field_name="renewal_date",
                        value=iso_val,
                        raw_value=kv.value_text,
                        data_type="date",
                        confidence=min(0.92, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )

        # 2. Text regex extraction for dates
        eff_pattern = re.compile(
            r"\b(?:effective\s*(?:date|as\s+of)?|as\s+of|dated)[:\s]+([0-9]{4}[\-\/][0-9]{1,2}[\-\/][0-9]{1,2}|[0-9]{1,2}[\-\/][0-9]{1,2}[\-\/][0-9]{4}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}|[A-Za-z0-9\s,\/\.\-]+?)(?=[,\.\(\"\'\)]|\s+by\s+and|\s+between|\n|\Z)",
            re.IGNORECASE,
        )
        exp_pattern = re.compile(
            r"\b(?:expiration\s*date|expire(?:s)?\s*on|terminate(?:s)?\s*on|end\s*date)[:\s]+([0-9]{4}[\-\/][0-9]{1,2}[\-\/][0-9]{1,2}|[0-9]{1,2}[\-\/][0-9]{1,2}[\-\/][0-9]{4}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}|[A-Za-z0-9\s,\/\.\-]+?)(?=[,\.\(\"\'\)]|\n|\Z)",
            re.IGNORECASE,
        )
        ren_pattern = re.compile(
            r"\b(?:renewal\s*date|renew(?:s)?\s*on)[:\s]+([0-9]{4}[\-\/][0-9]{1,2}[\-\/][0-9]{1,2}|[0-9]{1,2}[\-\/][0-9]{1,2}[\-\/][0-9]{4}|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}|[A-Za-z0-9\s,\/\.\-]+?)(?=[,\.\(\"\'\)]|\n|\Z)",
            re.IGNORECASE,
        )

        for el in elements:
            txt = el.text
            if not eff_date:
                m = eff_pattern.search(txt)
                if m:
                    iso_val, is_amb = cls._parse_and_validate_date(m.group(1))
                    if is_amb:
                        date_warnings.append(f"Ambiguous effective date candidate '{m.group(1)}'")
                    if iso_val:
                        eff_date = ExtractedFieldValue(
                            field_name="effective_date",
                            value=iso_val,
                            raw_value=m.group(1).strip(),
                            data_type="date",
                            confidence=min(0.90, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_regex",
                        )
            if not exp_date:
                m = exp_pattern.search(txt)
                if m:
                    iso_val, is_amb = cls._parse_and_validate_date(m.group(1))
                    if is_amb:
                        date_warnings.append(f"Ambiguous expiration date candidate '{m.group(1)}'")
                    if iso_val:
                        exp_date = ExtractedFieldValue(
                            field_name="expiration_date",
                            value=iso_val,
                            raw_value=m.group(1).strip(),
                            data_type="date",
                            confidence=min(0.90, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_regex",
                        )
            if not ren_date:
                m = ren_pattern.search(txt)
                if m:
                    iso_val, is_amb = cls._parse_and_validate_date(m.group(1))
                    if iso_val:
                        ren_date = ExtractedFieldValue(
                            field_name="renewal_date",
                            value=iso_val,
                            raw_value=m.group(1).strip(),
                            data_type="date",
                            confidence=min(0.88, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_regex",
                        )

        # Notice period extraction
        def _parse_notice_helper(target: str):
            p1 = re.search(r"\b(\d+)\s*(days?|months?|weeks?)\s*(?:prior\s+)?(?:written\s+)?notice\b", target, re.IGNORECASE)
            if p1:
                return int(p1.group(1)), p1.group(2).lower(), p1.group(0)
            p2 = re.search(r"\bnotice[:\s]+(\d+)\s*(days?|months?|weeks?)\b", target, re.IGNORECASE)
            if p2:
                return int(p2.group(1)), p2.group(2).lower(), p2.group(0)
            return None

        for el in elements:
            res = _parse_notice_helper(el.text)
            if res:
                count, unit, raw_match = res
                calc_days = count if "day" in unit else (count * 30 if "month" in unit else count * 7)
                notice_str = f"{count} {unit}"
                notice_days = calc_days
                notice_field = ExtractedFieldValue(
                    field_name="notice_period",
                    value=notice_str,
                    raw_value=raw_match,
                    data_type="string",
                    confidence=min(0.92, el.confidence),
                    page_number=el.page_number,
                    bounding_box=el.bbox,
                    source_method="notice_period_regex",
                )
                break

        # Fallback raw text search for dates and notice period
        if raw_text:
            if not eff_date:
                m = eff_pattern.search(raw_text)
                if m:
                    iso_val, is_amb = cls._parse_and_validate_date(m.group(1))
                    if is_amb:
                        date_warnings.append(f"Ambiguous effective date candidate '{m.group(1)}'")
                    if iso_val:
                        eff_date = ExtractedFieldValue(
                            field_name="effective_date",
                            value=iso_val,
                            raw_value=m.group(1).strip(),
                            data_type="date",
                            confidence=0.85,
                            page_number=1,
                            source_method="raw_text_regex",
                        )
            if not exp_date:
                m = exp_pattern.search(raw_text)
                if m:
                    iso_val, is_amb = cls._parse_and_validate_date(m.group(1))
                    if is_amb:
                        date_warnings.append(f"Ambiguous expiration date candidate '{m.group(1)}'")
                    if iso_val:
                        exp_date = ExtractedFieldValue(
                            field_name="expiration_date",
                            value=iso_val,
                            raw_value=m.group(1).strip(),
                            data_type="date",
                            confidence=0.85,
                            page_number=1,
                            source_method="raw_text_regex",
                        )
            if not ren_date:
                m = ren_pattern.search(raw_text)
                if m:
                    iso_val, is_amb = cls._parse_and_validate_date(m.group(1))
                    if is_amb:
                        date_warnings.append(f"Ambiguous renewal date candidate '{m.group(1)}'")
                    if iso_val:
                        ren_date = ExtractedFieldValue(
                            field_name="renewal_date",
                            value=iso_val,
                            raw_value=m.group(1).strip(),
                            data_type="date",
                            confidence=0.85,
                            page_number=1,
                            source_method="raw_text_regex",
                        )
            if not notice_field:
                res = _parse_notice_helper(raw_text)
                if res:
                    count, unit, raw_match = res
                    calc_days = count if "day" in unit else (count * 30 if "month" in unit else count * 7)
                    notice_str = f"{count} {unit}"
                    notice_days = calc_days
                    notice_field = ExtractedFieldValue(
                        field_name="notice_period",
                        value=notice_str,
                        raw_value=raw_match,
                        data_type="string",
                        confidence=0.85,
                        page_number=1,
                        source_method="raw_text_notice_regex",
                    )

        # Chronological cross-validation: check if expiration precedes effective date
        if eff_date and exp_date and eff_date.value and exp_date.value:
            try:
                d_eff = date.fromisoformat(str(eff_date.value))
                d_exp = date.fromisoformat(str(exp_date.value))
                if d_exp < d_eff:
                    date_warnings.append(
                        f"Chronological conflict: Expiration date ({d_exp}) precedes Effective date ({d_eff})"
                    )
            except Exception:
                pass

        return eff_date, exp_date, ren_date, notice_field, notice_days, date_warnings

    @classmethod
    def extract_legal_venue(
        cls,
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> Tuple[Optional[ExtractedFieldValue], Optional[ExtractedFieldValue]]:
        """Extracts governing law jurisdiction and court venue."""
        gov_law = None
        jurisdiction = None

        gov_pattern = re.compile(
            r"\bgoverned\s+by\s+(?:and\s+construed\s+in\s+accordance\s+with\s+)?(?:the\s+laws\s+of\s+)?(?:the\s+State\s+of\s+)?([A-Za-z\s]+?)(?:[,\.]|\s+without\s+regard|\s+excluding|\n)",
            re.IGNORECASE,
        )
        jur_pattern = re.compile(
            r"\b(?:exclusive\s+)?jurisdiction\s+(?:and\s+venue\s+)?(?:of\s+the\s+courts\s+)?(?:located\s+in\s+)?(?:the\s+courts\s+of\s+)?([A-Za-z\s,\.]+?)(?:[,\.]|\s+for\s+any|\s+and\s+each|\n)",
            re.IGNORECASE,
        )
        jur_pattern_alt = re.compile(
            r"\bcourts\s+of\s+([A-Za-z\s,\.]+?)\s+shall\s+have\s+(?:exclusive\s+)?jurisdiction\b",
            re.IGNORECASE,
        )

        for el in elements:
            txt = el.text
            if not gov_law:
                m = gov_pattern.search(txt)
                if m:
                    cand = clean_text(m.group(1))
                    # Validate state/region candidate
                    if len(cand) >= 3 and len(cand) < 40 and not any(k in cand.lower() for k in ["agreement", "contract"]):
                        gov_law = ExtractedFieldValue(
                            field_name="governing_law",
                            value=cand,
                            raw_value=m.group(0),
                            data_type="string",
                            confidence=min(0.92, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="governing_law_regex",
                        )

            if not jurisdiction:
                m = jur_pattern.search(txt) or jur_pattern_alt.search(txt)
                if m:
                    cand = clean_text(m.group(1))
                    if len(cand) >= 3 and len(cand) < 60 and not any(k in cand.lower() for k in ["agreement", "party"]):
                        jurisdiction = ExtractedFieldValue(
                            field_name="jurisdiction",
                            value=cand,
                            raw_value=m.group(0),
                            data_type="string",
                            confidence=min(0.90, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="jurisdiction_regex",
                        )

        # Fallback raw text search
        if not gov_law and raw_text:
            m = gov_pattern.search(raw_text)
            if m:
                cand = clean_text(m.group(1))
                if len(cand) >= 3 and len(cand) < 40:
                    gov_law = ExtractedFieldValue(
                        field_name="governing_law",
                        value=cand,
                        raw_value=m.group(0),
                        data_type="string",
                        confidence=0.82,
                        page_number=1,
                        source_method="raw_text_regex",
                    )

        if not jurisdiction and raw_text:
            m = jur_pattern.search(raw_text) or jur_pattern_alt.search(raw_text)
            if m:
                cand = clean_text(m.group(1))
                if len(cand) >= 3 and len(cand) < 60 and not any(k in cand.lower() for k in ["agreement", "party"]):
                    jurisdiction = ExtractedFieldValue(
                        field_name="jurisdiction",
                        value=cand,
                        raw_value=m.group(0),
                        data_type="string",
                        confidence=0.82,
                        page_number=1,
                        source_method="raw_text_regex",
                    )

        return gov_law, jurisdiction

    @classmethod
    def extract_commercial_terms(
        cls,
        key_values: List[KeyValuePair],
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> Tuple[
        Optional[ExtractedFieldValue],
        Optional[ExtractedFieldValue],
        Optional[ExtractedFieldValue],
        Optional[ExtractedFieldValue],
    ]:
        """Extracts contract value, currency, payment terms, and frequency."""
        contract_val = None
        currency_field = None
        payment_terms = None
        payment_freq = None

        # 1. Key-Value match
        for kv in key_values:
            k = kv.key_text.lower().strip()
            curr = detect_currency(kv.value_text) or detect_currency(kv.key_text)
            if curr and not currency_field:
                currency_field = ExtractedFieldValue(
                    field_name="currency",
                    value=curr,
                    raw_value=kv.value_text,
                    data_type="currency",
                    confidence=0.92,
                    page_number=kv.page_number,
                    bounding_box=kv.value_bbox,
                    source_method="key_value_symbol",
                )

            amt = parse_monetary_amount(kv.value_text)
            if amt is not None and not contract_val:
                if re.search(r"\b(?:contract\s*value|total\s*(?:fee|amount|value)|compensation)\b", k):
                    contract_val = ExtractedFieldValue(
                        field_name="contract_value",
                        value=amt,
                        raw_value=kv.value_text,
                        data_type="decimal",
                        confidence=min(0.95, kv.confidence + 0.05),
                        page_number=kv.page_number,
                        bounding_box=kv.value_bbox or kv.combined_bbox,
                        source_method="key_value_pair",
                    )

        # 2. Layout elements regex search
        val_pattern = re.compile(
            r"\b(?:total\s*(?:contract\s*value|fee|compensation)|contract\s*value|not\s+to\s+exceed|fee\s+of)(?::|\s+is|\s+of)?[:\s]*([\$€£₹]?\s*[0-9,]+(?:\.[0-9]{2})?)\b",
            re.IGNORECASE,
        )
        pay_pattern = re.compile(
            r"\b(?:payment\s*terms[:\s]+)?(Net\s*\d+(?:\s*Days)?|within\s+\d+\s+days|upon\s+receipt|invoiced\s+monthly)\b",
            re.IGNORECASE,
        )
        freq_pattern = re.compile(
            r"\b(monthly|quarterly|annual(?:ly)?|milestone[\-\s]based|one[\-\s]time|bi[\-\s]weekly)\b",
            re.IGNORECASE,
        )

        for el in elements:
            txt = el.text
            if not contract_val:
                m = val_pattern.search(txt)
                if m:
                    amt = parse_monetary_amount(m.group(1))
                    curr = detect_currency(m.group(1))
                    if amt is not None:
                        contract_val = ExtractedFieldValue(
                            field_name="contract_value",
                            value=amt,
                            raw_value=m.group(1),
                            data_type="decimal",
                            confidence=min(0.90, el.confidence),
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_regex",
                        )
                    if curr and not currency_field:
                        currency_field = ExtractedFieldValue(
                            field_name="currency",
                            value=curr,
                            raw_value=m.group(1),
                            data_type="currency",
                            confidence=0.88,
                            page_number=el.page_number,
                            bounding_box=el.bbox,
                            source_method="element_symbol",
                        )

            if not payment_terms:
                m = pay_pattern.search(txt)
                if m:
                    payment_terms = ExtractedFieldValue(
                        field_name="payment_terms",
                        value=clean_text(m.group(1)),
                        raw_value=el.text,
                        data_type="string",
                        confidence=min(0.88, el.confidence),
                        page_number=el.page_number,
                        bounding_box=el.bbox,
                        source_method="element_regex",
                    )

            if not payment_freq:
                m = freq_pattern.search(txt)
                if m:
                    payment_freq = ExtractedFieldValue(
                        field_name="payment_frequency",
                        value=clean_text(m.group(1)).capitalize(),
                        raw_value=el.text,
                        data_type="string",
                        confidence=min(0.88, el.confidence),
                        page_number=el.page_number,
                        bounding_box=el.bbox,
                        source_method="element_regex",
                    )

        # 3. Fallback to raw text search
        if raw_text:
            if not contract_val:
                m = val_pattern.search(raw_text)
                if m:
                    amt = parse_monetary_amount(m.group(1))
                    curr = detect_currency(m.group(1))
                    if amt is not None:
                        contract_val = ExtractedFieldValue(
                            field_name="contract_value",
                            value=amt,
                            raw_value=m.group(1),
                            data_type="decimal",
                            confidence=0.82,
                            page_number=1,
                            source_method="raw_text_regex",
                        )
                    if curr and not currency_field:
                        currency_field = ExtractedFieldValue(
                            field_name="currency",
                            value=curr,
                            raw_value=m.group(1),
                            data_type="currency",
                            confidence=0.85,
                            page_number=1,
                            source_method="raw_text_symbol",
                        )

            if not payment_terms:
                m = pay_pattern.search(raw_text)
                if m:
                    payment_terms = ExtractedFieldValue(
                        field_name="payment_terms",
                        value=clean_text(m.group(1)),
                        raw_value=m.group(0),
                        data_type="string",
                        confidence=0.82,
                        page_number=1,
                        source_method="raw_text_regex",
                    )

            if not payment_freq:
                m = freq_pattern.search(raw_text)
                if m:
                    payment_freq = ExtractedFieldValue(
                        field_name="payment_frequency",
                        value=clean_text(m.group(1)).capitalize(),
                        raw_value=m.group(0),
                        data_type="string",
                        confidence=0.82,
                        page_number=1,
                        source_method="raw_text_regex",
                    )

        # Default currency if contract value found but no symbol
        if contract_val and not currency_field:
            currency_field = ExtractedFieldValue(
                field_name="currency",
                value="USD",
                raw_value="DEFAULT",
                data_type="currency",
                confidence=0.60,
                source_method="fallback_default",
            )

        return contract_val, currency_field, payment_terms, payment_freq

    @classmethod
    def extract_signature_status(
        cls,
        elements: List[LayoutElement],
        raw_text: str = "",
    ) -> ExtractedFieldValue:
        """
        Determines signature execution status ('SIGNED', 'UNSIGNED', 'UNKNOWN')
        based on signature blocks, authorized signatory lines, and date stamps.
        """
        target_text = (" ".join(e.text for e in elements[-20:]) if len(elements) >= 20 else raw_text[-2500:]).lower()

        # Check for signature block marker
        has_witness = any(k in target_text for k in [
            "in witness whereof", "executed by", "authorized signature", "signatures", "signature:", "signature", "signed by",
        ])

        if not has_witness:
            return ExtractedFieldValue(
                field_name="signature_status",
                value="UNKNOWN",
                raw_value="No signature block detected",
                data_type="string",
                confidence=0.50,
                page_number=elements[-1].page_number if elements else 1,
                source_method="signature_block_missing",
            )

        # Check for unsigned markers (empty blank lines, brackets)
        has_blank_lines = bool(re.search(r"(?:by|signature)[:\s]*_{3,}|\[\s*signature\s*\]|_{5,}", target_text))
        has_signed_markers = bool(re.search(r"/s/|\bdigitally\s+signed\b|\bsigned\s+by\b|signature\s*:\s*[a-z0-9]", target_text))

        if has_signed_markers:
            return ExtractedFieldValue(
                field_name="signature_status",
                value="SIGNED",
                raw_value="Signature verified",
                data_type="string",
                confidence=0.92,
                page_number=elements[-1].page_number if elements else 1,
                source_method="signed_marker_detected",
            )
        elif has_blank_lines:
            return ExtractedFieldValue(
                field_name="signature_status",
                value="UNSIGNED",
                raw_value="Unexecuted blank signature lines",
                data_type="string",
                confidence=0.88,
                page_number=elements[-1].page_number if elements else 1,
                source_method="blank_signature_line_detected",
            )

        # Default when witness header exists but execution is indeterminate
        return ExtractedFieldValue(
            field_name="signature_status",
            value="UNKNOWN",
            raw_value="Signature block present but execution status indeterminate",
            data_type="string",
            confidence=0.65,
            page_number=elements[-1].page_number if elements else 1,
            source_method="signature_status_indeterminate",
        )

    # -------------------------------------------------------------------------
    # Helper functions
    # -------------------------------------------------------------------------

    @staticmethod
    def _clean_party_name(text: str) -> str:
        """Strips leading/trailing boilerplate and punctuation from party names."""
        clean = clean_text(text)
        # Strip prefixes
        clean = re.sub(
            r"^(?:by\s+and\s+between|between|by|entered\s+into\s+by|party\s*[12AB]\s*[:\-])\s*",
            "",
            clean,
            flags=re.IGNORECASE,
        )
        # Strip trailing parentheticals or phrases
        clean = re.sub(r"[\(\[].*?[\)\]]", "", clean).strip()
        clean = re.sub(r"[,;:\.]+$", "", clean).strip()
        return clean

    @staticmethod
    def _parse_and_validate_date(text: str) -> Tuple[Optional[str], bool]:
        """
        Parses text into ISO format 'YYYY-MM-DD'.
        Returns (iso_string, is_ambiguous). If format is ambiguous, is_ambiguous is True.
        """
        from app.services.extraction.invoice.preprocessing import parse_date_to_iso
        clean = clean_text(text)

        # Check numeric slash pattern: MM/DD/YYYY vs DD/MM/YYYY
        slash_match = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", clean)
        if slash_match:
            n1 = int(slash_match.group(1))
            n2 = int(slash_match.group(2))
            year = int(slash_match.group(3))
            if n1 <= 12 and n2 <= 12 and n1 != n2:
                # Ambiguous: could be day or month
                return None, True
            elif n1 > 12:
                # DD/MM/YYYY
                return f"{year:04d}-{n2:02d}-{n1:02d}", False
            elif n2 > 12:
                # MM/DD/YYYY
                return f"{year:04d}-{n1:02d}-{n2:02d}", False

        parsed = parse_date_to_iso(clean)
        if parsed:
            return parsed[0], False

        return None, False
