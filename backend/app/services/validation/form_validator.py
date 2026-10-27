import json
import logging
import re
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.form import FormDetails, FormField
from app.services.validation.base import BaseValidator, ValidationExecutionResult, ValidationRuleResult

logger = logging.getLogger("enterprise_document_intelligence.validation.form")

# Standard RFC 5322-compatible email pattern
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class FormValidator(BaseValidator):
    """
    Validates extracted form fields, required field satisfaction, structural email/phone
    formats, date notations, duplicate label consistency, and completion status coherence.
    """

    def validate(self, doc: Document, db: Session) -> ValidationExecutionResult:
        rule_results: List[ValidationRuleResult] = []
        form_details: Optional[FormDetails] = (
            doc.form_details
            or db.query(FormDetails).filter(FormDetails.document_id == doc.id).first()
        )

        if not form_details:
            rule_results.append(
                ValidationRuleResult(
                    rule_id="FORM_EXTRACT_PREREQ",
                    validation_type="PREREQUISITE",
                    status="ERROR",
                    severity="CRITICAL",
                    message="Document has no extracted form records. Extraction must be executed before validation.",
                    affected_fields=["form_details"],
                    requires_review=True,
                )
            )
            return self._compile_run_result(doc.document_id, "form", rule_results)

        fields: List[FormField] = (
            form_details.fields
            if form_details.fields
            else db.query(FormField).filter(FormField.form_id == form_details.id).all()
        )

        # ----------------------------------------------------------------------
        # Rule 1: FORM_REQ_FIELDS (Explicitly Required Fields Check)
        # ----------------------------------------------------------------------
        missing_required = []
        for f in fields:
            if f.is_required:
                is_empty = not f.field_value or f.completion_status in ["EMPTY", "UNREADABLE"]
                if is_empty:
                    missing_required.append(f.field_label)

        if missing_required:
            rule_results.append(
                ValidationRuleResult(
                    rule_id="FORM_REQ_FIELDS",
                    validation_type="REQUIRED_FIELDS",
                    status="ERROR",
                    severity="HIGH",
                    message=f"Explicitly marked required field(s) missing or blank: {', '.join(missing_required)}.",
                    affected_fields=missing_required,
                    requires_review=True,
                )
            )
        else:
            rule_results.append(
                ValidationRuleResult(
                    rule_id="FORM_REQ_FIELDS",
                    validation_type="REQUIRED_FIELDS",
                    status="PASS",
                    severity="LOW",
                    message="All explicitly required form fields are populated.",
                    affected_fields=[f.field_label for f in fields if f.is_required],
                )
            )

        # ----------------------------------------------------------------------
        # Rule 2: FORM_EMAIL_FORMAT (Email Structural Format)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_email_formatting(form_details, fields))

        # ----------------------------------------------------------------------
        # Rule 3: FORM_PHONE_STRUCT (Phone Number Structural Integrity)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_phone_formatting(form_details, fields))

        # ----------------------------------------------------------------------
        # Rule 4: FORM_DATE_AMBIGUITY (Ambiguous Date Formats)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_date_ambiguities(form_details, doc))

        # ----------------------------------------------------------------------
        # Rule 5: FORM_CONFLICTING_VALUES (Duplicate Label Discrepancies)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_label_consistency(fields))

        # ----------------------------------------------------------------------
        # Rule 6: FORM_UNREADABLE_FIELDS (Illegible OCR Evident in Fields)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_unreadable_fields(form_details, fields))

        # ----------------------------------------------------------------------
        # Rule 7: FORM_COMPLETION_CONSISTENCY (Status vs Field Evidence)
        # ----------------------------------------------------------------------
        rule_results.append(self._validate_completion_status_coherence(form_details, missing_required))

        return self._compile_run_result(doc.document_id, "form", rule_results)

    def _validate_email_formatting(
        self, form_details: FormDetails, fields: List[FormField]
    ) -> ValidationRuleResult:
        # Check primary email
        candidate_emails = []
        if form_details.email:
            candidate_emails.append(("email", form_details.email))

        for f in fields:
            if "email" in f.field_label.lower() and f.field_value:
                candidate_emails.append((f.field_label, f.field_value))

        if not candidate_emails:
            return ValidationRuleResult(
                rule_id="FORM_EMAIL_FORMAT",
                validation_type="FORMAT_VALIDATION",
                status="PASS",
                severity="LOW",
                message="No email field provided; skipping email format check.",
                affected_fields=["email"],
            )

        invalid_emails = []
        for lbl, val in candidate_emails:
            val_clean = val.strip()
            if not EMAIL_REGEX.match(val_clean):
                invalid_emails.append(f"'{lbl}': '{val_clean}'")

        if invalid_emails:
            return ValidationRuleResult(
                rule_id="FORM_EMAIL_FORMAT",
                validation_type="FORMAT_VALIDATION",
                status="ERROR",
                severity="MEDIUM",
                message=f"Invalid email structure detected in: {', '.join(invalid_emails)}.",
                affected_fields=["email"],
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="FORM_EMAIL_FORMAT",
            validation_type="FORMAT_VALIDATION",
            status="PASS",
            severity="LOW",
            message="Extracted email matches valid RFC format specifications.",
            affected_fields=["email"],
        )

    def _validate_phone_formatting(
        self, form_details: FormDetails, fields: List[FormField]
    ) -> ValidationRuleResult:
        candidate_phones = []
        if form_details.phone:
            candidate_phones.append(("phone", form_details.phone))

        for f in fields:
            lbl_lower = f.field_label.lower()
            if any(k in lbl_lower for k in ["phone", "mobile", "telephone", "contact number"]) and f.field_value:
                candidate_phones.append((f.field_label, f.field_value))

        if not candidate_phones:
            return ValidationRuleResult(
                rule_id="FORM_PHONE_STRUCT",
                validation_type="FORMAT_VALIDATION",
                status="PASS",
                severity="LOW",
                message="No phone field detected; skipping phone format validation.",
                affected_fields=["phone"],
            )

        invalid_phones = []
        for lbl, val in candidate_phones:
            val_clean = val.strip()
            # Extract digits only
            digits = re.sub(r"\D", "", val_clean)
            # Accept reasonable international & national formats (7 to 15 digits)
            # Also ensure no unexpected alphabetical characters are mixed in
            has_letters = bool(re.search(r"[A-Za-z]", val_clean))
            if has_letters or len(digits) < 7 or len(digits) > 15:
                invalid_phones.append(f"'{lbl}': '{val_clean}' ({len(digits)} digits)")

        if invalid_phones:
            return ValidationRuleResult(
                rule_id="FORM_PHONE_STRUCT",
                validation_type="FORMAT_VALIDATION",
                status="WARNING",
                severity="MEDIUM",
                message=(
                    f"Phone number failed structural check in: {', '.join(invalid_phones)}. "
                    "Expected 7 to 15 digits without alphabetical characters. Manual verification recommended."
                ),
                affected_fields=["phone"],
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="FORM_PHONE_STRUCT",
            validation_type="FORMAT_VALIDATION",
            status="PASS",
            severity="LOW",
            message="Extracted phone numbers conform to standard structural digit ranges.",
            affected_fields=["phone"],
        )

    def _validate_date_ambiguities(self, form_details: FormDetails, doc: Document) -> ValidationRuleResult:
        warnings = []
        if form_details.extraction_warnings:
            try:
                warnings = json.loads(form_details.extraction_warnings) if isinstance(form_details.extraction_warnings, str) else form_details.extraction_warnings
            except Exception:
                warnings = []

        raw = doc.ocr_raw_text or ""
        ambiguous_pattern = re.search(r"\b(0[1-9]|1[0-2])/(0[1-9]|1[0-2])/(\d{4})\b", raw)

        has_ambig_warning = any("ambiguous" in str(w).lower() for w in warnings)
        if has_ambig_warning or ambiguous_pattern:
            d_str = ambiguous_pattern.group(0) if ambiguous_pattern else "detected date"
            return ValidationRuleResult(
                rule_id="FORM_DATE_AMBIGUITY",
                validation_type="FORMAT_VALIDATION",
                status="REVIEW_REQUIRED",
                severity="MEDIUM",
                message=f"Ambiguous date notation '{d_str}' detected (both day and month are <= 12). Manual review recommended to confirm date interpretation.",
                affected_fields=["form_date", "submission_deadline"],
                evidence=d_str,
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="FORM_DATE_AMBIGUITY",
            validation_type="FORMAT_VALIDATION",
            status="PASS",
            severity="LOW",
            message="Form dates appear clear and unambiguous.",
            affected_fields=["form_date", "submission_deadline"],
        )

    def _validate_label_consistency(self, fields: List[FormField]) -> ValidationRuleResult:
        # Group by normalized label
        grouped: Dict[str, List[str]] = {}
        for f in fields:
            norm = f.field_label.strip().lower()
            val = (f.field_value or "").strip()
            if val:
                grouped.setdefault(norm, []).append(val)

        conflicts = []
        for norm_lbl, vals in grouped.items():
            unique_vals = set(vals)
            if len(unique_vals) > 1:
                conflicts.append(f"'{norm_lbl}' has multiple conflicting values: {', '.join(list(unique_vals)[:2])}")

        if conflicts:
            return ValidationRuleResult(
                rule_id="FORM_CONFLICTING_VALUES",
                validation_type="CONSISTENCY",
                status="WARNING",
                severity="MEDIUM",
                message=f"Conflicting values detected for same labeled field: {'; '.join(conflicts)}.",
                affected_fields=list(grouped.keys()),
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="FORM_CONFLICTING_VALUES",
            validation_type="CONSISTENCY",
            status="PASS",
            severity="LOW",
            message="No conflicting values detected across identical field labels.",
            affected_fields=[],
        )

    def _validate_unreadable_fields(
        self, form_details: FormDetails, fields: List[FormField]
    ) -> ValidationRuleResult:
        unreadable_labels = []
        for f in fields:
            if f.completion_status == "UNREADABLE":
                unreadable_labels.append(f.field_label)

        if form_details.unreadable_fields:
            try:
                uf_list = json.loads(form_details.unreadable_fields) if isinstance(form_details.unreadable_fields, str) else form_details.unreadable_fields
                unreadable_labels.extend(uf_list)
            except Exception:
                pass

        unreadable_labels = list(set(unreadable_labels))
        if unreadable_labels:
            return ValidationRuleResult(
                rule_id="FORM_UNREADABLE_FIELDS",
                validation_type="DATA_INTEGRITY",
                status="REVIEW_REQUIRED",
                severity="HIGH",
                message=f"Illegible or degraded OCR detected in form field(s): {', '.join(unreadable_labels)}. Manual transcription recommended.",
                affected_fields=unreadable_labels,
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="FORM_UNREADABLE_FIELDS",
            validation_type="DATA_INTEGRITY",
            status="PASS",
            severity="LOW",
            message="All detected form fields have clear, legible OCR tokens.",
            affected_fields=[],
        )

    def _validate_completion_status_coherence(
        self, form_details: FormDetails, missing_required: List[str]
    ) -> ValidationRuleResult:
        status = form_details.completion_status or "COMPLETE"

        if status == "COMPLETE" and missing_required:
            return ValidationRuleResult(
                rule_id="FORM_COMPLETION_CONSISTENCY",
                validation_type="COMPLETION_COHERENCE",
                status="ERROR",
                severity="HIGH",
                message=(
                    "Inconsistency detected: Form status is recorded as 'COMPLETE' despite missing "
                    f"explicitly required field(s): {', '.join(missing_required)}."
                ),
                affected_fields=["completion_status"],
                observed_value="COMPLETE",
                expected_value="INCOMPLETE",
                requires_review=True,
            )

        return ValidationRuleResult(
            rule_id="FORM_COMPLETION_CONSISTENCY",
            validation_type="COMPLETION_COHERENCE",
            status="PASS",
            severity="LOW",
            message=f"Recorded form completion status ('{status}') is consistent with field evidence.",
            affected_fields=["completion_status"],
            observed_value=status,
        )
