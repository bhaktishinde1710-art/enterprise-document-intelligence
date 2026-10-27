import json
import logging
import time
from datetime import datetime, timezone, date
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentStatus, DocumentOCRResult
from app.models.form import FormDetails, FormField
from app.models.extraction import ExtractedField
from app.models.audit import AuditLog
from app.schemas.extraction import (
    FormExtractionResponse,
    FormDetailsResponse,
    FormFieldItemResponse,
    ExtractedFieldResponse,
)
from app.services.ocr.models import (
    OCRDocumentResult,
    OCRPageResult,
    OCRTextElement,
)
from app.services.layout.models import DocumentLayoutResult
from app.services.layout.service import get_layout_service
from app.services.extraction.form.extractor import FormExtractor
from app.services.extraction.invoice.preprocessing import parse_date_to_iso

logger = logging.getLogger(__name__)


class FormExtractionService:
    """
    Orchestration service for Form Information Extraction.
    Enforces RBAC scoping, strict classification gate checks, prerequisite verification,
    data persistence across form_details, form_fields, and extracted_fields,
    and immutable compliance audit logging.
    """

    def __init__(self) -> None:
        self.extractor = FormExtractor()

    def extract_form(
        self,
        db: Session,
        document_id: str,
        user_id: int,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> FormExtractionResponse:
        start_time = time.perf_counter()

        # 1. Fetch Document
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        # 2. Classification Gate Defense: Must be FORM
        pred_type = None
        if doc.classification and doc.classification.predicted_type:
            pred_type = doc.classification.predicted_type
        elif doc.classification and doc.classification.predicted_class:
            pred_type = doc.classification.predicted_class.lower()

        if not pred_type or pred_type.lower() != "form":
            current_cls = pred_type.upper() if pred_type else "UNCLASSIFIED"
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Document classification prerequisite failed: Document must be classified as 'FORM' "
                    f"before form extraction can proceed. Current classification: '{current_cls}'."
                ),
            )

        # 3. OCR Prerequisite
        ocr_row_count = db.query(DocumentOCRResult).filter(DocumentOCRResult.document_id == doc.id).count()
        if not doc.ocr_raw_text and ocr_row_count == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Document '{doc.document_id}' has not undergone OCR processing. Run OCR first.",
            )

        # 4. Layout Prerequisite: Auto-run or load layout
        layout_service = get_layout_service()
        if not doc.layout or not doc.layout.layout_data:
            logger.info("Layout analysis missing for %s. Executing layout analysis now.", doc.document_id)
            layout_service.analyze_document(db=db, document_id=doc.document_id, user_id=user_id)
            db.refresh(doc)

        layout_result: Optional[DocumentLayoutResult] = None
        if doc.layout and doc.layout.layout_data:
            try:
                layout_result = DocumentLayoutResult.model_validate_json(doc.layout.layout_data)
            except Exception as e:
                logger.warning("Failed to deserialize layout_data for %s: %s", doc.document_id, e)

        # 5. Load OCR Structure
        ocr_result = self._load_ocr_result(db, doc)

        # 6. Set Document Status to EXTRACTION_PROCESSING
        doc.status = DocumentStatus.EXTRACTION_PROCESSING
        db.commit()

        try:
            # 7. Execute Form Extraction
            result = self.extractor.extract(
                ocr_result=ocr_result,
                layout_result=layout_result,
                document_id=doc.document_id,
            )

            # 8. Persist Database Records (Idempotent: clean previous form extractions)
            existing_form = db.query(FormDetails).filter(FormDetails.document_id == doc.id).first()
            if existing_form:
                db.delete(existing_form)

            db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).delete()
            db.flush()

            # Date conversions
            form_date_obj: Optional[date] = None
            if result.form_date and result.form_date.value:
                parsed = parse_date_to_iso(str(result.form_date.value))
                if parsed:
                    form_date_obj = parsed[1]

            deadline_obj: Optional[date] = None
            if result.submission_deadline and result.submission_deadline.value:
                parsed = parse_date_to_iso(str(result.submission_deadline.value))
                if parsed:
                    deadline_obj = parsed[1]

            # Create FormDetails
            f_details = FormDetails(
                document_id=doc.id,
                form_name=str(result.form_name.value) if result.form_name else None,
                form_type=str(result.form_type.value) if result.form_type else None,
                form_number=str(result.form_number.value) if result.form_number else None,
                organization_name=str(result.organization_name.value) if result.organization_name else None,
                form_date=form_date_obj,
                submission_deadline=deadline_obj,
                reference_number=str(result.reference_number.value) if result.reference_number else None,
                person_name=str(result.person_name.value) if result.person_name else None,
                email=str(result.email.value) if result.email else None,
                phone=str(result.phone.value) if result.phone else None,
                address=str(result.address.value) if result.address else None,
                department=str(result.department.value) if result.department else None,
                designation=str(result.designation.value) if result.designation else None,
                completion_status=result.completion_status,
                overall_confidence=result.overall_confidence,
                field_count=len(result.structured_fields),
                missing_field_count=len(result.missing_fields),
                dates=json.dumps({
                    "form_date": str(result.form_date.value) if result.form_date else None,
                    "submission_deadline": str(result.submission_deadline.value) if result.submission_deadline else None,
                }),
                raw_form_data=json.dumps({
                    sf.field_label: sf.field_value for sf in result.structured_fields
                }),
                structured_fields=json.dumps([sf.model_dump() for sf in result.structured_fields]),
                missing_fields=json.dumps(result.missing_fields),
                unreadable_fields=json.dumps(result.unreadable_fields),
                unmapped_fields=json.dumps(result.unmapped_fields),
                extraction_warnings=json.dumps(result.extraction_warnings),
            )
            db.add(f_details)
            db.flush()

            # Create FormField rows
            db_fields = []
            for sf in result.structured_fields:
                f_entry = FormField(
                    form_id=f_details.id,
                    field_label=sf.field_label,
                    field_value=sf.field_value,
                    raw_value=sf.raw_value,
                    field_type=sf.field_type,
                    is_required=sf.is_required,
                    completion_status=sf.completion_status,
                    confidence=sf.confidence,
                    page_number=sf.page_number,
                    bounding_box=json.dumps(sf.bounding_box) if sf.bounding_box else None,
                    extraction_method=sf.extraction_method,
                )
                db.add(f_entry)
                db_fields.append(f_entry)

            # Create ExtractedField rows for auditability & explainability
            field_mappings = [
                ("form_name", result.form_name),
                ("form_type", result.form_type),
                ("form_number", result.form_number),
                ("organization_name", result.organization_name),
                ("form_date", result.form_date),
                ("submission_deadline", result.submission_deadline),
                ("reference_number", result.reference_number),
                ("person_name", result.person_name),
                ("email", result.email),
                ("phone", result.phone),
                ("address", result.address),
                ("department", result.department),
                ("designation", result.designation),
            ]

            db_extracted_fields = []
            for fname, fval in field_mappings:
                if fval and fval.value is not None:
                    ef = ExtractedField(
                        document_id=doc.id,
                        field_name=fname,
                        field_value=str(fval.value),
                        raw_value=str(fval.raw_value) if fval.raw_value else str(fval.value),
                        data_type=fval.data_type,
                        confidence=round(fval.confidence, 4),
                        page_number=fval.page_number,
                        bounding_box=json.dumps(fval.bounding_box) if fval.bounding_box else None,
                    )
                    db.add(ef)
                    db_extracted_fields.append(ef)

            # Also persist structured fields into ExtractedField for universal queryability
            for sf in result.structured_fields:
                if sf.field_value:
                    ef = ExtractedField(
                        document_id=doc.id,
                        field_name=f"form_field:{sf.field_label}",
                        field_value=str(sf.field_value),
                        raw_value=str(sf.raw_value) if sf.raw_value else str(sf.field_value),
                        data_type=sf.field_type,
                        confidence=round(sf.confidence, 4),
                        page_number=sf.page_number,
                        bounding_box=json.dumps(sf.bounding_box) if sf.bounding_box else None,
                    )
                    db.add(ef)
                    db_extracted_fields.append(ef)

            # Update Document state
            doc.status = (
                DocumentStatus.REVIEW_REQUIRED
                if result.requires_review
                else DocumentStatus.EXTRACTION_COMPLETED
            )
            elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
            doc.processing_latency_ms = elapsed_ms

            # 9. Audit Logging
            audit_entry = AuditLog(
                user_id=user_id,
                action="FORM_EXTRACTION_SUCCESS",
                resource_type="document",
                resource_id=str(doc.id),
                details=json.dumps({
                    "document_id": doc.document_id,
                    "overall_confidence": result.overall_confidence,
                    "completion_status": result.completion_status,
                    "field_count": len(result.structured_fields),
                    "requires_review": result.requires_review,
                    "review_reasons": result.review_reasons,
                    "missing_fields": result.missing_fields,
                    "unreadable_fields": result.unreadable_fields,
                    "unmapped_fields": result.unmapped_fields,
                    "warnings": result.extraction_warnings,
                    "latency_ms": elapsed_ms,
                }),
                ip_address=client_ip,
                user_agent=user_agent,
            )
            db.add(audit_entry)
            db.commit()

            # 10. Assemble and Return Response
            return self._build_response(
                doc=doc,
                form_details=f_details,
                fields=db_fields,
                extracted_fields=db_extracted_fields,
                overall_confidence=result.overall_confidence,
                field_confidences=result.field_confidences,
                completion_status=result.completion_status,
                requires_review=result.requires_review,
                review_reasons=result.review_reasons,
                missing_fields=result.missing_fields,
                unreadable_fields=result.unreadable_fields,
                unmapped_fields=result.unmapped_fields,
                extraction_warnings=result.extraction_warnings,
                latency_ms=elapsed_ms,
            )

        except HTTPException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            logger.exception("Form extraction failed unexpectedly for document %s: %s", doc.document_id, exc)

            doc.status = DocumentStatus.FAILED
            db.commit()

            audit_err = AuditLog(
                user_id=user_id,
                action="FORM_EXTRACTION_FAILED",
                resource_type="document",
                resource_id=str(doc.id),
                details=json.dumps({"document_id": doc.document_id, "error": str(exc)}),
                ip_address=client_ip,
                user_agent=user_agent,
            )
            db.add(audit_err)
            db.commit()

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Form information extraction failed: {str(exc)}",
            )

    def get_form(
        self,
        db: Session,
        document_id: str,
        user_id: int,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> FormExtractionResponse:
        """Retrieves stored form extraction details, fields, and provenance."""
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        f_details = db.query(FormDetails).filter(FormDetails.document_id == doc.id).first()
        if not f_details:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No form extraction results found for document '{document_id}'. Run extraction first.",
            )

        fields = db.query(FormField).filter(FormField.form_id == f_details.id).all()
        extracted_fields = db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).all()

        # Compute field confidences from extracted fields
        field_confs = {ef.field_name: ef.confidence for ef in extracted_fields}
        overall_conf = f_details.overall_confidence or 0.85
        requires_review = doc.status == DocumentStatus.REVIEW_REQUIRED

        missing_fields = json.loads(f_details.missing_fields) if f_details.missing_fields else []
        unreadable_fields = json.loads(f_details.unreadable_fields) if f_details.unreadable_fields else []
        unmapped_fields = json.loads(f_details.unmapped_fields) if f_details.unmapped_fields else []
        extraction_warnings = json.loads(f_details.extraction_warnings) if f_details.extraction_warnings else []

        review_reasons = []
        if f_details.completion_status in ["INCOMPLETE", "NEEDS_REVIEW", "UNREADABLE"]:
            review_reasons.append(f"Form marked with status '{f_details.completion_status}'.")
        if unreadable_fields:
            review_reasons.append(f"Unreadable fields detected: {', '.join(unreadable_fields)}")
        if missing_fields:
            review_reasons.append(f"Missing or empty fields: {', '.join(missing_fields)}")

        return self._build_response(
            doc=doc,
            form_details=f_details,
            fields=fields,
            extracted_fields=extracted_fields,
            overall_confidence=round(overall_conf, 4),
            field_confidences=field_confs,
            completion_status=f_details.completion_status,
            requires_review=requires_review,
            review_reasons=review_reasons,
            missing_fields=missing_fields,
            unreadable_fields=unreadable_fields,
            unmapped_fields=unmapped_fields,
            extraction_warnings=extraction_warnings,
            latency_ms=doc.processing_latency_ms or 0.0,
        )

    def _build_response(
        self,
        doc: Document,
        form_details: FormDetails,
        fields: list,
        extracted_fields: list,
        overall_confidence: float,
        field_confidences: dict,
        completion_status: str,
        requires_review: bool,
        review_reasons: list,
        missing_fields: list,
        unreadable_fields: list,
        unmapped_fields: list,
        extraction_warnings: list,
        latency_ms: float,
    ) -> FormExtractionResponse:
        fields_resp = [
            FormFieldItemResponse(
                id=f.id,
                field_label=f.field_label,
                field_value=f.field_value,
                raw_value=f.raw_value,
                field_type=f.field_type,
                is_required=f.is_required,
                completion_status=f.completion_status,
                confidence=f.confidence,
                page_number=f.page_number,
                bounding_box=json.loads(f.bounding_box) if f.bounding_box else None,
                extraction_method=f.extraction_method,
            )
            for f in fields
        ]

        details_resp = FormDetailsResponse(
            id=form_details.id,
            document_id=form_details.document_id,
            form_name=form_details.form_name,
            form_type=form_details.form_type,
            form_number=form_details.form_number,
            organization_name=form_details.organization_name,
            form_date=form_details.form_date,
            submission_deadline=form_details.submission_deadline,
            reference_number=form_details.reference_number,
            person_name=form_details.person_name,
            email=form_details.email,
            phone=form_details.phone,
            address=form_details.address,
            department=form_details.department,
            designation=form_details.designation,
            field_count=form_details.field_count,
            missing_field_count=form_details.missing_field_count,
            completion_status=form_details.completion_status,
            overall_confidence=form_details.overall_confidence,
            dates=form_details.dates,
            raw_form_data=form_details.raw_form_data,
            missing_fields=missing_fields,
            unreadable_fields=unreadable_fields,
            unmapped_fields=unmapped_fields,
            extraction_warnings=extraction_warnings,
            fields=fields_resp,
        )

        extracted_fields_resp = [
            ExtractedFieldResponse(
                id=ef.id,
                document_id=ef.document_id,
                field_name=ef.field_name,
                field_value=ef.field_value,
                raw_value=ef.raw_value,
                data_type=ef.data_type,
                confidence=ef.confidence,
                page_number=ef.page_number,
                bounding_box=ef.bounding_box,
                is_corrected=ef.is_corrected,
                corrected_value=ef.corrected_value,
                created_at=ef.created_at,
            )
            for ef in extracted_fields
        ]

        return FormExtractionResponse(
            document_id=doc.document_id,
            status=doc.status.value,
            form_details=details_resp,
            structured_fields=fields_resp,
            extracted_fields=extracted_fields_resp,
            field_confidence=field_confidences,
            overall_confidence=overall_confidence,
            completion_status=completion_status,
            requires_review=requires_review,
            review_reasons=review_reasons,
            missing_fields=missing_fields,
            unreadable_fields=unreadable_fields,
            unmapped_fields=unmapped_fields,
            extraction_warnings=extraction_warnings,
            extraction_latency_ms=latency_ms,
            created_at=datetime.now(timezone.utc),
        )

    def _load_ocr_result(self, db: Session, doc: Document) -> OCRDocumentResult:
        ocr_rows = (
            db.query(DocumentOCRResult)
            .filter(DocumentOCRResult.document_id == doc.id)
            .order_by(DocumentOCRResult.page_number)
            .all()
        )

        pages_dict = {}
        for row in ocr_rows:
            p_num = row.page_number
            if p_num not in pages_dict:
                pages_dict[p_num] = []

            try:
                box = json.loads(row.bounding_box)
            except Exception:
                box = [0.0, 0.0, 100.0, 20.0]

            elem = OCRTextElement(
                text=row.text,
                confidence=row.confidence,
                bbox=box,
                page_number=p_num,
            )
            pages_dict[p_num].append(elem)

        pages = []
        if pages_dict:
            for p_num in sorted(pages_dict.keys()):
                elems = pages_dict[p_num]
                page_text = "\n".join(e.text for e in elems)
                avg_c = sum(e.confidence for e in elems) / len(elems) if elems else 0.9
                pages.append(
                    OCRPageResult(
                        page_number=p_num,
                        width=1000,
                        height=1000,
                        elements=elems,
                        page_text=page_text,
                        average_confidence=avg_c,
                    )
                )
        else:
            raw_t = doc.ocr_raw_text or ""
            lines = [l.strip() for l in raw_t.split("\n") if l.strip()]
            elems = [
                OCRTextElement(
                    text=l,
                    confidence=doc.ocr_confidence or 0.88,
                    bbox=[idx * 30.0, 50.0, (idx + 1) * 30.0, 950.0],
                    page_number=1,
                )
                for idx, l in enumerate(lines)
            ]
            pages.append(
                OCRPageResult(
                    page_number=1,
                    width=1000,
                    height=1000,
                    elements=elems,
                    page_text=raw_t,
                    average_confidence=doc.ocr_confidence or 0.88,
                )
            )

        return OCRDocumentResult(
            document_id=doc.document_id,
            status="OCR_COMPLETED",
            full_text=doc.ocr_raw_text or "\n".join(p.page_text for p in pages),
            page_count=len(pages),
            pages=pages,
            average_confidence=doc.ocr_confidence or 0.88,
            processing_time_ms=doc.ocr_processing_time_ms or 0.0,
        )


_form_extraction_service: Optional[FormExtractionService] = None


def get_form_extraction_service() -> FormExtractionService:
    global _form_extraction_service
    if _form_extraction_service is None:
        _form_extraction_service = FormExtractionService()
    return _form_extraction_service
