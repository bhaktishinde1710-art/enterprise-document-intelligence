from typing import Any, Dict, List, Optional, Tuple
from app.services.extraction.invoice.base import ExtractedFieldValue
from app.services.extraction.form.base import ExtractedFormFieldItem

ENTERPRISE_CONFIDENCE_THRESHOLD = 0.75


class FormConfidenceScorer:
    """
    Evaluates evidence-based extraction confidence, distinguishes extraction
    confidence from form completion, and determines overall Form Completion Status
    (COMPLETE, INCOMPLETE, NEEDS_REVIEW, UNREADABLE).
    """

    def evaluate(
        self,
        metadata_fields: Dict[str, Optional[ExtractedFieldValue]],
        structured_fields: List[ExtractedFormFieldItem],
        unreadable_fields: List[str],
        unmapped_fields: List[str],
        extraction_warnings: List[str],
    ) -> Tuple[float, Dict[str, float], str, bool, List[str], List[str]]:
        """
        Calculates confidence and form completion status.
        Returns:
            - overall_confidence: float [0.0 - 1.0]
            - field_confidences: Dict[str, float]
            - completion_status: str (COMPLETE, INCOMPLETE, NEEDS_REVIEW, UNREADABLE)
            - requires_review: bool
            - review_reasons: List[str]
            - missing_fields: List[str] (missing required or empty field labels)
        """
        review_reasons: List[str] = []
        missing_fields: List[str] = []
        field_confidences: Dict[str, float] = {}

        # 1. Collect Field Confidences
        scores: List[float] = []

        # From metadata
        for fname, fval in metadata_fields.items():
            if fval and fval.value is not None:
                field_confidences[fname] = round(fval.confidence, 3)
                scores.append(fval.confidence)

        # From structured fields
        for sf in structured_fields:
            field_confidences[sf.field_label] = round(sf.confidence, 3)
            scores.append(sf.confidence)

            # Check if empty
            if sf.completion_status == "EMPTY":
                missing_fields.append(sf.field_label)

        # Base confidence calculation
        if scores:
            base_conf = sum(scores) / len(scores)
        else:
            base_conf = 0.50

        # Penalties
        # Unreadable fields penalty
        if unreadable_fields:
            base_conf -= min(0.30, len(unreadable_fields) * 0.10)

        # Warnings penalty
        if extraction_warnings:
            base_conf -= min(0.10, len(extraction_warnings) * 0.05)

        overall_confidence = max(0.05, min(1.0, round(base_conf, 3)))

        # 2. Determine Completion Status
        # Check required fields
        missing_required = [
            sf.field_label for sf in structured_fields
            if sf.is_required and sf.completion_status in ["EMPTY", "UNREADABLE"]
        ]

        completion_status = "COMPLETE"

        if unreadable_fields:
            completion_status = "UNREADABLE"
            review_reasons.append(
                f"Degraded OCR: {len(unreadable_fields)} field(s) could not be read ({', '.join(unreadable_fields)})."
            )
        elif missing_required:
            completion_status = "INCOMPLETE"
            review_reasons.append(
                f"Required form field(s) explicitly marked with required indicators are missing: {', '.join(missing_required)}."
            )
        elif overall_confidence < ENTERPRISE_CONFIDENCE_THRESHOLD:
            completion_status = "NEEDS_REVIEW"
            review_reasons.append(
                f"Overall form extraction confidence ({overall_confidence:.1%}) is below enterprise threshold ({ENTERPRISE_CONFIDENCE_THRESHOLD:.1%})."
            )

        # Check for date ambiguities or unmapped fields
        if extraction_warnings:
            for w in extraction_warnings:
                if "Ambiguous date format" in w:
                    if completion_status == "COMPLETE":
                        completion_status = "NEEDS_REVIEW"
                    review_reasons.append(w)

        # 3. Final Review Flag
        requires_review = (
            completion_status in ["INCOMPLETE", "NEEDS_REVIEW", "UNREADABLE"]
            or overall_confidence < ENTERPRISE_CONFIDENCE_THRESHOLD
            or len(missing_required) > 0
            or len(unreadable_fields) > 0
        )

        return (
            overall_confidence,
            field_confidences,
            completion_status,
            requires_review,
            review_reasons,
            missing_fields,
        )
