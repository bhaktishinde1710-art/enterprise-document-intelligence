import re
import json
from typing import Any, Dict, List, Optional, Set, Tuple

from app.services.ocr.models import OCRDocumentResult, OCRTextElement
from app.services.layout.models import DocumentLayoutResult, KeyValuePair
from app.services.extraction.form.base import ExtractedFormFieldItem


CHECKBOX_CHECKED_PATTERN = re.compile(r"(\[x\]|\[X\]|\[✓\]|\(x\)|\(X\)|■|☑)", re.IGNORECASE)
CHECKBOX_UNCHECKED_PATTERN = re.compile(r"(\[\s*\]|\(\s*\)|□|☐)")
REQUIRED_MARKER_PATTERN = re.compile(r"(\*|\b(?:required|mandatory)\b)", re.IGNORECASE)

EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")
PHONE_REGEX = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")
DATE_PATTERN = re.compile(
    r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)
STREET_ADDRESS_PATTERN = re.compile(
    r"\b\d{1,6}\s+[A-Za-z0-9\s.,#-]+(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Way|Court|Ct|Suite|Ste|Apt|Unit)\b",
    re.IGNORECASE,
)
CITY_STATE_ZIP_PATTERN = re.compile(
    r"\b[A-Za-z\s.-]+,\s*[A-Z]{2}\s+\d{5}(?:-\d{4})?\b"
)
UNREADABLE_MARKERS = re.compile(r"(\[\?\]|\?{3,}|\[unreadable\]|\+{3,})", re.IGNORECASE)

COMMON_FORM_LABELS = [
    "full name", "first name", "last name", "middle name", "name",
    "applicant name", "candidate name", "employee name", "contact person",
    "email", "email address", "e-mail",
    "phone", "phone number", "mobile", "telephone", "contact number", "fax",
    "address", "street address", "permanent address", "residential address",
    "mailing address", "city", "state", "zip code", "postal code", "country",
    "organization", "organization name", "company", "employer", "institution",
    "department", "division", "dept", "unit",
    "designation", "job title", "title", "position", "role",
    "employee id", "staff id", "id number", "reference number", "ref no",
    "date of birth", "dob", "gender", "sex", "nationality", "citizenship",
    "form date", "date", "submission date", "effective date", "deadline",
    "emergency contact", "relationship", "signature", "status",
]


class FormFieldDetector:
    """
    Detects and structures field-label associations, inline key-values,
    adjacent stacked lines, checkboxes/selection markers, and multi-line addresses
    from OCR tokens and spatial layout structures.
    """

    def detect_fields(
        self,
        ocr_result: OCRDocumentResult,
        layout_result: Optional[DocumentLayoutResult] = None,
    ) -> Tuple[List[ExtractedFormFieldItem], List[str], List[str], List[str]]:
        """
        Extracts structured form fields from OCR tokens and spatial layout.
        Returns:
            - structured_fields: List[ExtractedFormFieldItem]
            - unreadable_fields: List of labels that could not be deciphered
            - unmapped_fields: List of unmapped label/tokens
            - warnings: List of detection warning strings
        """
        structured_fields: List[ExtractedFormFieldItem] = []
        unreadable_fields: List[str] = []
        unmapped_fields: List[str] = []
        warnings: List[str] = []

        seen_labels: Set[str] = set()

        # 1. First Pass: Leverage Layout KeyValuePair associations if available
        if layout_result and layout_result.pages:
            for page_layout in layout_result.pages:
                for kv in page_layout.key_values:
                    clean_lbl, is_req = self._clean_label_and_check_required(kv.key_text)
                    norm_key = clean_lbl.lower().strip()
                    if not norm_key or norm_key in seen_labels:
                        continue

                    val_str = kv.value_text
                    if "address" in norm_key and "email" not in norm_key and val_str and ocr_result:
                        val_str = self._expand_multiline_address(val_str, kv.page_number, ocr_result)

                    seen_labels.add(norm_key)
                    field_item = self._process_kv_pair(
                        label=clean_lbl,
                        raw_val=val_str,
                        is_required=is_req,
                        page=kv.page_number,
                        confidence=kv.confidence,
                        bbox=kv.combined_bbox,
                        method="layout_key_value",
                    )
                    structured_fields.append(field_item)
                    if field_item.completion_status == "UNREADABLE":
                        unreadable_fields.append(clean_lbl)

        # 2. Second Pass: Sequential Text Analysis for uncaptured fields
        # Flatten and group tokens by page
        for page in ocr_result.pages:
            lines = [elem.text.strip() for elem in page.elements if elem.text.strip()]
            elements = page.elements

            idx = 0
            while idx < len(lines):
                line = lines[idx]
                elem = elements[idx] if idx < len(elements) else None

                # Check if line contains a colon separator (e.g. "Full Name: John Doe")
                if ":" in line:
                    parts = line.split(":", 1)
                    cand_lbl = parts[0].strip()
                    cand_val = parts[1].strip()

                    clean_lbl, is_req = self._clean_label_and_check_required(cand_lbl)
                    norm_key = clean_lbl.lower()

                    if norm_key and norm_key not in seen_labels and self._is_plausible_label(norm_key):
                        # Check if value is on this line or on adjacent line
                        val_str = cand_val
                        method = "colon_delimiter"
                        used_next_line = False

                        # If cand_val is empty or underline-filler, inspect next line
                        if (not val_str or self._is_blank_placeholder(val_str)) and idx + 1 < len(lines):
                            next_line = lines[idx + 1]
                            if not self._is_likely_another_label(next_line):
                                val_str = next_line
                                used_next_line = True
                                method = "adjacent_line"

                        # Check for multi-line address continuation
                        if "address" in norm_key and "email" not in norm_key and val_str and ocr_result:
                            val_str = self._expand_multiline_address(val_str, page.page_number, ocr_result)

                        seen_labels.add(norm_key)
                        field_item = self._process_kv_pair(
                            label=clean_lbl,
                            raw_val=val_str,
                            is_required=is_req,
                            page=page.page_number,
                            confidence=elem.confidence if elem else 0.85,
                            bbox=getattr(elem, "bbox", getattr(elem, "bounding_box", None)) if elem else None,
                            method=method,
                        )
                        structured_fields.append(field_item)
                        if field_item.completion_status == "UNREADABLE":
                            unreadable_fields.append(clean_lbl)

                        if used_next_line:
                            idx += 1

                # Check for checkbox options on the line (e.g. "[X] Agree to terms" or "[ ] Full-time")
                elif CHECKBOX_CHECKED_PATTERN.search(line) or CHECKBOX_UNCHECKED_PATTERN.search(line):
                    cb_items = self._parse_checkbox_line(
                        line=line,
                        page_num=page.page_number,
                        confidence=elem.confidence if elem else 0.85,
                        bbox=getattr(elem, "bbox", getattr(elem, "bounding_box", None)) if elem else None,
                    )
                    for cbi in cb_items:
                        norm_cb = cbi.field_label.lower()
                        if norm_cb not in seen_labels:
                            seen_labels.add(norm_cb)
                            structured_fields.append(cbi)

                # Check for stacked label on current line and value on adjacent line
                elif self._is_plausible_label(line.lower()) and idx + 1 < len(lines):
                    next_line = lines[idx + 1]
                    clean_lbl, is_req = self._clean_label_and_check_required(line)
                    norm_key = clean_lbl.lower()

                    if norm_key not in seen_labels and not self._is_likely_another_label(next_line):
                        seen_labels.add(norm_key)
                        field_item = self._process_kv_pair(
                            label=clean_lbl,
                            raw_val=next_line,
                            is_required=is_req,
                            page=page.page_number,
                            confidence=elem.confidence if elem else 0.85,
                            bbox=getattr(elem, "bbox", getattr(elem, "bounding_box", None)) if elem else None,
                            method="adjacent_line",
                        )
                        structured_fields.append(field_item)
                        if field_item.completion_status == "UNREADABLE":
                            unreadable_fields.append(clean_lbl)
                        idx += 1

                idx += 1

        # Check for unmapped labels
        for common_lbl in COMMON_FORM_LABELS:
            # If a common label was not found in any structured field
            found = any(common_lbl in sf.field_label.lower() for sf in structured_fields)
            if not found and common_lbl in [
                "full name", "email", "phone", "address", "organization name", "form date"
            ]:
                # Notice: we don't invent fields; we note potential unmapped standard slots if text contains clues
                pass

        return structured_fields, unreadable_fields, unmapped_fields, warnings

    def _expand_multiline_address(
        self,
        current_val: str,
        page_num: int,
        ocr_result: OCRDocumentResult,
    ) -> str:
        """
        Inspects subsequent lines on the same page for address continuation
        (e.g., 'Suite 500', 'Gotham, NJ 07101', city/state/zip).
        """
        if not ocr_result or not current_val:
            return current_val

        target_page = None
        for p in ocr_result.pages:
            if p.page_number == page_num:
                target_page = p
                break
        if not target_page:
            return current_val

        lines = [elem.text.strip() for elem in target_page.elements if elem.text.strip()]
        val_idx = -1
        for i, line in enumerate(lines):
            if current_val in line or line in current_val or (current_val.split(",")[0].strip() in line):
                val_idx = i
                break

        if val_idx == -1:
            return current_val

        addr_parts = [current_val]
        look_idx = val_idx + 1
        while look_idx < len(lines) and look_idx <= val_idx + 4:
            potential_cont = lines[look_idx]
            if self._is_likely_another_label(potential_cont):
                break
            cont_lower = potential_cont.lower()
            is_cont = (
                CITY_STATE_ZIP_PATTERN.search(potential_cont) is not None
                or any(kw in cont_lower for kw in ["suite", "ste", "apt", "unit", "floor", "fl.", "po box", "p.o. box"])
                or re.search(r"\b[A-Z]{2}\s+\d{5}\b", potential_cont) is not None
            )
            if is_cont:
                if potential_cont not in current_val:
                    addr_parts.append(potential_cont)
                look_idx += 1
            else:
                break

        return ", ".join(addr_parts)

    def _clean_label_and_check_required(self, raw_label: str) -> Tuple[str, bool]:
        """Strips punctuation, asterisks, and determines explicit required indicator."""
        is_required = False
        if REQUIRED_MARKER_PATTERN.search(raw_label):
            is_required = True

        # Remove asterisks and required parentheticals
        cleaned = re.sub(r"[\*]", "", raw_label)
        cleaned = re.sub(r"\((?:required|mandatory)\)", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\[(?:required|mandatory)\]", "", cleaned, flags=re.IGNORECASE)
        cleaned = cleaned.strip(" :-\t\r\n")
        return cleaned, is_required

    def _is_plausible_label(self, text: str) -> bool:
        """Determines if candidate string has form label characteristics."""
        text_lower = text.lower().strip()
        if len(text_lower) < 2 or len(text_lower) > 60:
            return False
        # Do not treat pure values, dates, or full sentences as labels
        if text_lower.startswith("http") or "@" in text_lower:
            return False
        if any(lbl in text_lower for lbl in COMMON_FORM_LABELS):
            return True
        # Words ending in colon or typical title case patterns
        words = text.split()
        if 1 <= len(words) <= 5 and not any(char in text for char in [";", "$", "%"]):
            return True
        return False

    def _is_likely_another_label(self, text: str) -> bool:
        """Checks if a following line or candidate string is another field label rather than a value."""
        if not text:
            return False
        cleaned = text.strip()
        if ":" in cleaned:
            pfx = cleaned.split(":", 1)[0].strip()
            clean_pfx, _ = self._clean_label_and_check_required(pfx)
            if self._is_plausible_label(clean_pfx):
                return True
            return False

        clean_lbl, is_req = self._clean_label_and_check_required(cleaned)
        if is_req and len(cleaned.split()) <= 4:
            return True

        norm = clean_lbl.lower().strip()
        if len(cleaned.split()) <= 4 and len(norm) <= 30:
            if norm in COMMON_FORM_LABELS:
                return True
        return False

    def _is_blank_placeholder(self, text: str) -> bool:
        """Checks if value consists solely of fill-in underscores, dots, or blank placeholders."""
        cleaned = text.strip()
        if not cleaned:
            return True
        if set(cleaned).issubset({"_", ".", "-", " "}) and len(cleaned) >= 2:
            return True
        if cleaned.lower() in ["n/a", "none", "null", "[ ]", "( )"]:
            return True
        return False

    def _process_kv_pair(
        self,
        label: str,
        raw_val: str,
        is_required: bool,
        page: int,
        confidence: float,
        bbox: Optional[Any],
        method: str,
    ) -> ExtractedFormFieldItem:
        """Constructs an ExtractedFormFieldItem with type deduction and completion state."""
        raw_clean = raw_val.strip() if raw_val else ""

        # Guard against incorrectly assigning an adjacent label as this field's value
        if self._is_likely_another_label(raw_clean):
            raw_clean = ""

        # Check for unreadable markers
        if UNREADABLE_MARKERS.search(raw_clean) or (confidence < 0.40 and raw_clean):
            return ExtractedFormFieldItem(
                field_label=label,
                field_value=None,
                raw_value=raw_clean or "[unreadable]",
                field_type="text",
                is_required=is_required,
                completion_status="UNREADABLE",
                confidence=round(min(confidence, 0.40), 3),
                page_number=page,
                bounding_box=bbox if isinstance(bbox, list) else None,
                extraction_method=method,
            )

        # Check for empty value
        if not raw_clean or self._is_blank_placeholder(raw_clean):
            return ExtractedFormFieldItem(
                field_label=label,
                field_value=None,
                raw_value=raw_clean if raw_clean else None,
                field_type="text",
                is_required=is_required,
                completion_status="EMPTY",
                confidence=round(confidence, 3),
                page_number=page,
                bounding_box=bbox if isinstance(bbox, list) else None,
                extraction_method=method,
            )

        # Check for Checkbox marker inside value
        if CHECKBOX_CHECKED_PATTERN.search(raw_clean):
            cleaned_val = CHECKBOX_CHECKED_PATTERN.sub("", raw_clean).strip()
            return ExtractedFormFieldItem(
                field_label=label,
                field_value=cleaned_val if cleaned_val else "Yes",
                raw_value=raw_clean,
                field_type="checkbox",
                is_required=is_required,
                completion_status="FILLED",
                confidence=round(confidence, 3),
                page_number=page,
                bounding_box=bbox if isinstance(bbox, list) else None,
                extraction_method="checkbox_marker",
            )
        elif CHECKBOX_UNCHECKED_PATTERN.search(raw_clean):
            cleaned_val = CHECKBOX_UNCHECKED_PATTERN.sub("", raw_clean).strip()
            return ExtractedFormFieldItem(
                field_label=label,
                field_value="No",
                raw_value=raw_clean,
                field_type="checkbox",
                is_required=is_required,
                completion_status="FILLED",
                confidence=round(confidence, 3),
                page_number=page,
                bounding_box=bbox if isinstance(bbox, list) else None,
                extraction_method="checkbox_marker",
            )

        # Type deduction
        field_type = "text"
        val = raw_clean

        if EMAIL_REGEX.search(raw_clean):
            field_type = "email"
            val = EMAIL_REGEX.search(raw_clean).group(0)
        elif PHONE_REGEX.search(raw_clean):
            field_type = "phone"
            val = PHONE_REGEX.search(raw_clean).group(0)
        elif DATE_PATTERN.search(raw_clean):
            field_type = "date"
        elif STREET_ADDRESS_PATTERN.search(raw_clean) or CITY_STATE_ZIP_PATTERN.search(raw_clean):
            field_type = "address"
        elif raw_clean.replace(".", "", 1).isdigit():
            field_type = "number"

        # Stripping leading underscores if inline fill
        val = re.sub(r"^[_\s.-]{2,}", "", val).strip()

        return ExtractedFormFieldItem(
            field_label=label,
            field_value=val,
            raw_value=raw_clean,
            field_type=field_type,
            is_required=is_required,
            completion_status="FILLED",
            confidence=round(confidence, 3),
            page_number=page,
            bounding_box=bbox if isinstance(bbox, list) else None,
            extraction_method=method,
        )

    def _parse_checkbox_line(
        self,
        line: str,
        page_num: int,
        confidence: float,
        bbox: Optional[Any],
    ) -> List[ExtractedFormFieldItem]:
        """Parses lines with multiple checkbox choices or standalone checkbox items."""
        items: List[ExtractedFormFieldItem] = []
        # Pattern matching "[X] Option" or "[ ] Option"
        # Split tokens by checkbox patterns
        tokens = re.split(r"(\[x\]|\[X\]|\[✓\]|\(x\)|\(X\)|■|☑|\[\s*\]|\(\s*\)|□|☐)", line)
        if len(tokens) >= 3:
            curr_state = None
            for token in tokens:
                token_clean = token.strip()
                if not token_clean:
                    continue
                if CHECKBOX_CHECKED_PATTERN.fullmatch(token_clean):
                    curr_state = ("Yes", "FILLED")
                elif CHECKBOX_UNCHECKED_PATTERN.fullmatch(token_clean):
                    curr_state = ("No", "EMPTY")
                elif curr_state:
                    opt_label, is_req = self._clean_label_and_check_required(token_clean)
                    if opt_label:
                        items.append(
                            ExtractedFormFieldItem(
                                field_label=opt_label,
                                field_value=curr_state[0],
                                raw_value=f"[{'X' if curr_state[0]=='Yes' else ' '}] {opt_label}",
                                field_type="checkbox",
                                is_required=is_req,
                                completion_status=curr_state[1],
                                confidence=round(confidence, 3),
                                page_number=page_num,
                                bounding_box=bbox if isinstance(bbox, list) else None,
                                extraction_method="checkbox_marker",
                            )
                        )
                    curr_state = None

        return items
