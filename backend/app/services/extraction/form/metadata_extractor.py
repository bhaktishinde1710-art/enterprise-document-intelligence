import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from app.services.ocr.models import OCRDocumentResult
from app.services.layout.models import DocumentLayoutResult
from app.services.extraction.invoice.base import ExtractedFieldValue
from app.services.extraction.form.base import ExtractedFormFieldItem


FORM_TYPE_PATTERNS = [
    (re.compile(r"\b(?:registration|enrollment|onboarding)\b", re.IGNORECASE), "REGISTRATION_FORM"),
    (re.compile(r"\b(?:application|apply|admission)\b", re.IGNORECASE), "APPLICATION_FORM"),
    (re.compile(r"\b(?:tax|w-9|w-4|1040|irs)\b", re.IGNORECASE), "TAX_FORM"),
    (re.compile(r"\b(?:feedback|evaluation|review|survey)\b", re.IGNORECASE), "FEEDBACK_FORM"),
    (re.compile(r"\b(?:verification|attestation|declaration|affidavit)\b", re.IGNORECASE), "VERIFICATION_FORM"),
    (re.compile(r"\b(?:claim|reimbursement|expense)\b", re.IGNORECASE), "CLAIM_FORM"),
    (re.compile(r"\b(?:consent|authorization|nda|release)\b", re.IGNORECASE), "CONSENT_FORM"),
]

MONTH_NAMES = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


class FormMetadataExtractor:
    """
    Extracts high-level form metadata (name, type, number, organization, dates, reference)
    and maps standard person & organization identities from detected structured fields.
    """

    def extract_metadata(
        self,
        ocr_result: OCRDocumentResult,
        layout_result: Optional[DocumentLayoutResult],
        structured_fields: List[ExtractedFormFieldItem],
    ) -> Tuple[Dict[str, Optional[ExtractedFieldValue]], List[str]]:
        """
        Extracts form metadata and person/org entities.
        Returns:
            - fields_dict: mapping of field_name -> ExtractedFieldValue
            - warnings: list of date ambiguity or missing metadata warnings
        """
        warnings: List[str] = []
        fields_dict: Dict[str, Optional[ExtractedFieldValue]] = {}

        # 1. Title / Form Name extraction
        form_name, form_type = self._extract_form_title_and_type(ocr_result, layout_result)
        fields_dict["form_name"] = form_name
        fields_dict["form_type"] = form_type

        # 2. Form Number & Reference Number
        fields_dict["form_number"] = self._extract_form_number(ocr_result, structured_fields)
        fields_dict["reference_number"] = self._extract_reference_number(ocr_result, structured_fields)

        # 3. Organization Name
        fields_dict["organization_name"] = self._extract_organization(ocr_result, structured_fields)

        # 4. Form Date & Submission Deadline (with Ambiguity Checking)
        f_date, f_date_warn = self._extract_date_field(
            ["form date", "date", "issue date", "application date", "dated"],
            ocr_result,
            structured_fields,
            "form_date",
        )
        if f_date_warn:
            warnings.append(f_date_warn)
        fields_dict["form_date"] = f_date

        s_deadline, s_deadline_warn = self._extract_date_field(
            ["submission deadline", "deadline", "due date", "valid until", "expiration date"],
            ocr_result,
            structured_fields,
            "submission_deadline",
        )
        if s_deadline_warn:
            warnings.append(s_deadline_warn)
        fields_dict["submission_deadline"] = s_deadline

        # 5. Person & Organization Entity Extraction
        fields_dict["person_name"] = self._map_from_fields(
            ["full name", "applicant name", "employee name", "contact person", "name", "candidate name", "person name"],
            structured_fields,
            "person_name",
        )
        fields_dict["email"] = self._map_from_fields(
            ["email", "email address", "e-mail"],
            structured_fields,
            "email",
            data_type="email",
        )
        fields_dict["phone"] = self._map_from_fields(
            ["phone", "phone number", "mobile", "telephone", "contact number"],
            structured_fields,
            "phone",
            data_type="phone",
        )
        fields_dict["address"] = self._map_from_fields(
            ["address", "street address", "permanent address", "residential address", "mailing address"],
            structured_fields,
            "address",
            data_type="address",
        )
        fields_dict["department"] = self._map_from_fields(
            ["department", "division", "dept", "unit"],
            structured_fields,
            "department",
        )
        fields_dict["designation"] = self._map_from_fields(
            ["designation", "job title", "title", "position", "role"],
            structured_fields,
            "designation",
        )

        return fields_dict, warnings

    def _extract_form_title_and_type(
        self,
        ocr_result: OCRDocumentResult,
        layout_result: Optional[DocumentLayoutResult],
    ) -> Tuple[Optional[ExtractedFieldValue], Optional[ExtractedFieldValue]]:
        """Identifies form title and assigns canonical form type."""
        candidate_title = None
        title_bbox = None
        title_conf = 0.85

        # Check top lines of page 1
        if ocr_result.pages and ocr_result.pages[0].elements:
            for elem in ocr_result.pages[0].elements[:8]:
                txt = elem.text.strip()
                if "form" in txt.lower() or "application" in txt.lower() or "registration" in txt.lower():
                    candidate_title = txt
                    title_bbox = getattr(elem, "bbox", getattr(elem, "bounding_box", None))
                    title_conf = elem.confidence
                    break

        if not candidate_title and ocr_result.pages and ocr_result.pages[0].elements:
            candidate_title = ocr_result.pages[0].elements[0].text.strip()
            title_bbox = getattr(ocr_result.pages[0].elements[0], "bbox", getattr(ocr_result.pages[0].elements[0], "bounding_box", None))

        if not candidate_title:
            candidate_title = "STANDARD ENTERPRISE FORM"

        form_name_fv = ExtractedFieldValue(
            field_name="form_name",
            value=candidate_title,
            raw_value=candidate_title,
            data_type="string",
            confidence=round(title_conf, 3),
            page_number=1,
            bounding_box=title_bbox,
            source_method="header_title_scan",
        )

        # Deduce Form Type
        deduced_type = "GENERAL_FORM"
        for pattern, ftype in FORM_TYPE_PATTERNS:
            if pattern.search(candidate_title):
                deduced_type = ftype
                break

        form_type_fv = ExtractedFieldValue(
            field_name="form_type",
            value=deduced_type,
            raw_value=deduced_type,
            data_type="string",
            confidence=0.90,
            page_number=1,
            bounding_box=title_bbox,
            source_method="keyword_taxonomy",
        )

        return form_name_fv, form_type_fv

    def _extract_form_number(
        self,
        ocr_result: OCRDocumentResult,
        structured_fields: List[ExtractedFormFieldItem],
    ) -> Optional[ExtractedFieldValue]:
        """Extracts form number from structured fields or raw text."""
        # 1. Check structured fields first
        for sf in structured_fields:
            if sf.field_label.lower() in ["form number", "form no", "form #", "form id"] and sf.field_value:
                return ExtractedFieldValue(
                    field_name="form_number",
                    value=sf.field_value,
                    raw_value=sf.raw_value,
                    data_type="string",
                    confidence=sf.confidence,
                    page_number=sf.page_number,
                    bounding_box=sf.bounding_box,
                    source_method="structured_field",
                )

        # 2. Regex search in page 1 elements
        fn_pattern = re.compile(r"\b(?:Form\s*(?:No\.?|#)?\s*|Form-)([A-Z0-9\-_]{2,20})\b", re.IGNORECASE)
        if ocr_result.pages:
            for elem in ocr_result.pages[0].elements[:12]:
                m = fn_pattern.search(elem.text)
                if m:
                    val = m.group(1).strip()
                    return ExtractedFieldValue(
                        field_name="form_number",
                        value=val,
                        raw_value=m.group(0),
                        data_type="string",
                        confidence=round(elem.confidence, 3),
                        page_number=1,
                        bounding_box=getattr(elem, "bbox", getattr(elem, "bounding_box", None)),
                        source_method="regex_pattern",
                    )
        return None

    def _extract_reference_number(
        self,
        ocr_result: OCRDocumentResult,
        structured_fields: List[ExtractedFormFieldItem],
    ) -> Optional[ExtractedFieldValue]:
        """Extracts reference or application tracking number."""
        for sf in structured_fields:
            if sf.field_label.lower() in [
                "reference number", "ref no", "reference #", "application number", "app no", "tracking number"
            ] and sf.field_value:
                return ExtractedFieldValue(
                    field_name="reference_number",
                    value=sf.field_value,
                    raw_value=sf.raw_value,
                    data_type="string",
                    confidence=sf.confidence,
                    page_number=sf.page_number,
                    bounding_box=sf.bounding_box,
                    source_method="structured_field",
                )

        ref_pattern = re.compile(r"\b(?:Ref(?:erence)?\s*(?:No\.?|#)?|Application\s*#?)\s*([A-Z0-9\-_]{3,25})\b", re.IGNORECASE)
        if ocr_result.pages:
            for elem in ocr_result.pages[0].elements[:15]:
                m = ref_pattern.search(elem.text)
                if m:
                    return ExtractedFieldValue(
                        field_name="reference_number",
                        value=m.group(1).strip(),
                        raw_value=m.group(0),
                        data_type="string",
                        confidence=round(elem.confidence, 3),
                        page_number=1,
                        bounding_box=getattr(elem, "bbox", getattr(elem, "bounding_box", None)),
                        source_method="regex_pattern",
                    )
        return None

    def _extract_organization(
        self,
        ocr_result: OCRDocumentResult,
        structured_fields: List[ExtractedFormFieldItem],
    ) -> Optional[ExtractedFieldValue]:
        """Extracts issuing or parent organization name."""
        for sf in structured_fields:
            if sf.field_label.lower() in [
                "organization name", "organization", "company", "company name", "employer", "institution"
            ] and sf.field_value:
                return ExtractedFieldValue(
                    field_name="organization_name",
                    value=sf.field_value,
                    raw_value=sf.raw_value,
                    data_type="string",
                    confidence=sf.confidence,
                    page_number=sf.page_number,
                    bounding_box=sf.bounding_box,
                    source_method="structured_field",
                )

        # Check top lines for corporate indicators (LLC, Inc, Corp, Department)
        org_pattern = re.compile(r"\b([A-Z][A-Za-z0-9\s.,&-]+(?:Inc|LLC|Corp|Corporation|Department|Ministry|University|Agency))\b")
        if ocr_result.pages:
            for elem in ocr_result.pages[0].elements[:6]:
                m = org_pattern.search(elem.text)
                if m and len(m.group(1).strip()) > 3:
                    return ExtractedFieldValue(
                        field_name="organization_name",
                        value=m.group(1).strip(),
                        raw_value=m.group(0),
                        data_type="string",
                        confidence=round(elem.confidence, 3),
                        page_number=1,
                        bounding_box=getattr(elem, "bbox", getattr(elem, "bounding_box", None)),
                        source_method="corporate_indicator_match",
                    )
        return None

    def _extract_date_field(
        self,
        target_labels: List[str],
        ocr_result: OCRDocumentResult,
        structured_fields: List[ExtractedFormFieldItem],
        field_name: str,
    ) -> Tuple[Optional[ExtractedFieldValue], Optional[str]]:
        """
        Normalizes date to YYYY-MM-DD only when unambiguous.
        Returns: (ExtractedFieldValue, warning_message)
        """
        for sf in structured_fields:
            if sf.field_label.lower() in target_labels and sf.field_value:
                iso_date, is_ambiguous, warn = self._parse_date_with_ambiguity(sf.field_value)
                fv = ExtractedFieldValue(
                    field_name=field_name,
                    value=iso_date if iso_date else sf.field_value,
                    raw_value=sf.raw_value or sf.field_value,
                    data_type="date" if iso_date else "string",
                    confidence=sf.confidence if not is_ambiguous else round(sf.confidence * 0.8, 3),
                    page_number=sf.page_number,
                    bounding_box=sf.bounding_box,
                    source_method="structured_field",
                )
                return fv, warn

        return None, None

    def _parse_date_with_ambiguity(self, raw_str: str) -> Tuple[Optional[str], bool, Optional[str]]:
        """
        Parses date string to ISO YYYY-MM-DD if unambiguous.
        If ambiguous (e.g. 05/06/2026 where month vs day is unclear), retains original string.
        """
        raw_clean = raw_str.strip()

        # 1. ISO 8601 YYYY-MM-DD is completely unambiguous
        iso_m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", raw_clean)
        if iso_m:
            try:
                y, m, d = int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))
                dt = date(y, m, d)
                return dt.isoformat(), False, None
            except ValueError:
                return None, True, f"Invalid date values in '{raw_clean}'"

        # 2. Named month (e.g., April 15, 2026 or 15-Apr-2026) is unambiguous
        named_m = re.match(r"^([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$", raw_clean)
        if named_m:
            m_str, d_int, y_int = named_m.group(1).lower()[:3], int(named_m.group(2)), int(named_m.group(3))
            if m_str in MONTH_NAMES:
                try:
                    dt = date(y_int, MONTH_NAMES[m_str], d_int)
                    return dt.isoformat(), False, None
                except ValueError:
                    return None, True, f"Invalid calendar day in '{raw_clean}'"

        named_m2 = re.match(r"^(\d{1,2})[-/]([A-Za-z]+)[-/](\d{4})$", raw_clean)
        if named_m2:
            d_int, m_str, y_int = int(named_m2.group(1)), named_m2.group(2).lower()[:3], int(named_m2.group(3))
            if m_str in MONTH_NAMES:
                try:
                    dt = date(y_int, MONTH_NAMES[m_str], d_int)
                    return dt.isoformat(), False, None
                except ValueError:
                    return None, True, f"Invalid calendar day in '{raw_clean}'"

        # 3. Slash/dash numerical formats (e.g. 05/06/2026 vs 25/12/2026)
        num_m = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})$", raw_clean)
        if num_m:
            p1, p2, yr = int(num_m.group(1)), int(num_m.group(2)), int(num_m.group(3))
            if yr < 100:
                yr += 2000

            # If one part is > 12, it MUST be the day, so it is unambiguous!
            if p1 > 12 and p2 <= 12:
                # DD/MM/YYYY
                try:
                    dt = date(yr, p2, p1)
                    return dt.isoformat(), False, None
                except ValueError:
                    return None, True, f"Invalid date in '{raw_clean}'"
            elif p2 > 12 and p1 <= 12:
                # MM/DD/YYYY
                try:
                    dt = date(yr, p1, p2)
                    return dt.isoformat(), False, None
                except ValueError:
                    return None, True, f"Invalid date in '{raw_clean}'"
            elif p1 <= 12 and p2 <= 12:
                # AMBIGUOUS: e.g. 04/05/2026 could be April 5th or May 4th!
                warn = f"Ambiguous date format '{raw_clean}' detected (both {p1} and {p2} are valid months/days). Preserved verbatim OCR text."
                return None, True, warn

        return None, False, None

    def _map_from_fields(
        self,
        candidate_labels: List[str],
        structured_fields: List[ExtractedFormFieldItem],
        field_name: str,
        data_type: str = "string",
    ) -> Optional[ExtractedFieldValue]:
        """Maps an item from structured fields based on candidate label matching."""
        for sf in structured_fields:
            if sf.field_label.lower() in candidate_labels and sf.field_value:
                return ExtractedFieldValue(
                    field_name=field_name,
                    value=sf.field_value,
                    raw_value=sf.raw_value,
                    data_type=data_type,
                    confidence=sf.confidence,
                    page_number=sf.page_number,
                    bounding_box=sf.bounding_box,
                    source_method="structured_field",
                )
        return None
