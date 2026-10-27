import time
from typing import Any, Optional

from app.services.ocr.models import OCRDocumentResult
from app.services.layout.models import DocumentLayoutResult
from app.services.extraction.base import BaseExtractor
from app.services.extraction.form.base import FormExtractionResult
from app.services.extraction.form.field_detector import FormFieldDetector
from app.services.extraction.form.metadata_extractor import FormMetadataExtractor
from app.services.extraction.form.confidence import FormConfidenceScorer


class FormExtractor(BaseExtractor):
    """
    Main Form Information Extraction Pipeline.
    Implements BaseExtractor interface, orchestrating:
    1. FormFieldDetector (label-value associations, adjacent lines, checkboxes, addresses)
    2. FormMetadataExtractor (form name, type, number, organization, dates, person/org info)
    3. FormConfidenceScorer (evidence-based scoring, completion status analysis, review routing)
    """

    def __init__(self) -> None:
        self.field_detector = FormFieldDetector()
        self.metadata_extractor = FormMetadataExtractor()
        self.confidence_scorer = FormConfidenceScorer()

    def extract(
        self,
        ocr_result: OCRDocumentResult,
        layout_result: Optional[DocumentLayoutResult] = None,
        document_id: str = "doc_form_unknown",
        **kwargs: Any,
    ) -> FormExtractionResult:
        """
        Executes end-to-end form extraction from OCR and spatial layout evidence.
        """
        start_time = time.perf_counter()

        # 1. Detect Structured Form Fields
        structured_fields, unreadable_fields, unmapped_fields, field_warnings = (
            self.field_detector.detect_fields(
                ocr_result=ocr_result,
                layout_result=layout_result,
            )
        )

        # 2. Extract Metadata & Person/Organization Identifiers
        metadata_fields, meta_warnings = self.metadata_extractor.extract_metadata(
            ocr_result=ocr_result,
            layout_result=layout_result,
            structured_fields=structured_fields,
        )

        all_warnings = field_warnings + meta_warnings

        # 3. Evaluate Confidence and Form Completion Status
        (
            overall_conf,
            field_confidences,
            completion_status,
            requires_review,
            review_reasons,
            missing_fields,
        ) = self.confidence_scorer.evaluate(
            metadata_fields=metadata_fields,
            structured_fields=structured_fields,
            unreadable_fields=unreadable_fields,
            unmapped_fields=unmapped_fields,
            extraction_warnings=all_warnings,
        )

        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        # 4. Assemble FormExtractionResult
        result = FormExtractionResult(
            document_id=document_id,
            form_name=metadata_fields.get("form_name"),
            form_type=metadata_fields.get("form_type"),
            form_number=metadata_fields.get("form_number"),
            organization_name=metadata_fields.get("organization_name"),
            form_date=metadata_fields.get("form_date"),
            submission_deadline=metadata_fields.get("submission_deadline"),
            reference_number=metadata_fields.get("reference_number"),
            person_name=metadata_fields.get("person_name"),
            email=metadata_fields.get("email"),
            phone=metadata_fields.get("phone"),
            address=metadata_fields.get("address"),
            department=metadata_fields.get("department"),
            designation=metadata_fields.get("designation"),
            structured_fields=structured_fields,
            completion_status=completion_status,
            overall_confidence=overall_conf,
            field_confidences=field_confidences,
            requires_review=requires_review,
            review_reasons=review_reasons,
            missing_fields=missing_fields,
            unreadable_fields=unreadable_fields,
            unmapped_fields=unmapped_fields,
            extraction_warnings=all_warnings,
            processing_time_ms=elapsed_ms,
        )

        return result
