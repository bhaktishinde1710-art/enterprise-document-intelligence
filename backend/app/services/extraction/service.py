import json
import logging
import time
from datetime import date, datetime, timezone
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit import AuditLog
from app.models.document import Document, DocumentOCRResult, DocumentStatus, DocumentType
from app.models.extraction import ExtractedField
from app.models.invoice import InvoiceDetails, InvoiceLineItem
from app.schemas.extraction import (
    ExtractedFieldResponse,
    InvoiceDetailsResponse,
    InvoiceExtractionResponse,
    InvoiceLineItemResponse,
)
from app.services.extraction.invoice.extractor import InvoiceExtractor
from app.services.extraction.invoice.preprocessing import parse_date_to_iso
from app.services.layout.models import DocumentLayoutResult
from app.services.layout.service import get_layout_service
from app.services.ocr.models import OCRDocumentResult, OCRPageResult, OCRTextElement

logger = logging.getLogger("enterprise_document_intelligence.extraction.invoice")


class InvoiceExtractionService:
    """
    Orchestrates invoice information extraction:
    1. Enforces classification gate (must be classified as INVOICE)
    2. Validates OCR and Layout prerequisites
    3. Runs InvoiceExtractor
    4. Persists InvoiceDetails, InvoiceLineItems, and ExtractedFields
    5. Records AuditLog and updates Document status
    """

    def __init__(self, extractor: Optional[InvoiceExtractor] = None):
        self.extractor = extractor or InvoiceExtractor()

    def extract_invoice(
        self,
        db: Session,
        document_id: str,
        user_id: int,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InvoiceExtractionResponse:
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

        # 2. Classification Gate
        pred_type = None
        if doc.classification and doc.classification.predicted_type:
            pred_type = doc.classification.predicted_type
        elif doc.classification and doc.classification.predicted_class:
            pred_type = doc.classification.predicted_class.lower()

        if not pred_type or pred_type.lower() != "invoice":
            current_cls = pred_type.upper() if pred_type else "UNCLASSIFIED"
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Document classification prerequisite failed: Document must be classified as 'INVOICE' "
                    f"before invoice extraction can proceed. Current classification: '{current_cls}'."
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
            # 7. Execute Extraction
            result = self.extractor.extract(ocr_result=ocr_result, layout_result=layout_result)

            # 8. Persist Database Records (Clear previous extraction runs for idempotency)
            # Remove previous line items & invoice details
            existing_inv = db.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
            if existing_inv:
                db.delete(existing_inv)

            # Remove previous extracted fields
            db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).delete()
            db.flush()

            # Date conversions
            inv_date_obj: Optional[date] = None
            if result.invoice_date and result.invoice_date.value:
                parsed = parse_date_to_iso(str(result.invoice_date.value))
                if parsed:
                    inv_date_obj = parsed[1]

            due_date_obj: Optional[date] = None
            if result.due_date and result.due_date.value:
                parsed = parse_date_to_iso(str(result.due_date.value))
                if parsed:
                    due_date_obj = parsed[1]

            # Create InvoiceDetails
            inv_details = InvoiceDetails(
                document_id=doc.id,
                invoice_number=str(result.invoice_number.value) if result.invoice_number else None,
                vendor_name=str(result.vendor_name.value) if result.vendor_name else None,
                vendor_address=str(result.vendor_address.value) if result.vendor_address else None,
                customer_name=str(result.customer_name.value) if result.customer_name else None,
                customer_address=str(result.customer_address.value) if result.customer_address else None,
                invoice_date=inv_date_obj,
                due_date=due_date_obj,
                subtotal=float(result.subtotal.value) if result.subtotal and result.subtotal.value is not None else None,
                tax_amount=float(result.tax_amount.value) if result.tax_amount and result.tax_amount.value is not None else None,
                total_amount=float(result.total_amount.value) if result.total_amount and result.total_amount.value is not None else None,
                currency=str(result.currency.value) if result.currency and result.currency.value else "USD",
                payment_terms=str(result.payment_terms.value) if result.payment_terms else None,
                is_overdue=False,
            )
            db.add(inv_details)
            db.flush()

            # Create Line Items
            db_line_items = []
            for idx, li in enumerate(result.line_items):
                line_entry = InvoiceLineItem(
                    invoice_id=inv_details.id,
                    line_number=idx + 1,
                    description=li.description,
                    quantity=li.quantity,
                    unit_price=li.unit_price,
                    line_total=li.line_total,
                    tax_rate=li.tax_rate,
                )
                db.add(line_entry)
                db_line_items.append(line_entry)

            # Create ExtractedField records for traceability and explainability
            field_mappings = [
                ("invoice_number", result.invoice_number),
                ("vendor_name", result.vendor_name),
                ("vendor_address", result.vendor_address),
                ("customer_name", result.customer_name),
                ("customer_address", result.customer_address),
                ("invoice_date", result.invoice_date),
                ("due_date", result.due_date),
                ("subtotal", result.subtotal),
                ("tax_amount", result.tax_amount),
                ("total_amount", result.total_amount),
                ("currency", result.currency),
                ("payment_terms", result.payment_terms),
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

            # Update Document Status
            doc.status = DocumentStatus.EXTRACTION_COMPLETED
            db.flush()

            # Record Audit Log
            total_duration_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
            audit = AuditLog(
                user_id=user_id,
                action="INVOICE_EXTRACTION_EXECUTED",
                resource_type="document",
                resource_id=doc.document_id,
                details=json.dumps({
                    "invoice_number": inv_details.invoice_number,
                    "total_amount": float(inv_details.total_amount) if inv_details.total_amount else None,
                    "overall_confidence": result.overall_confidence,
                    "requires_review": result.requires_review,
                    "line_items_count": len(result.line_items),
                    "processing_time_ms": total_duration_ms,
                }),
                ip_address=client_ip,
                user_agent=user_agent,
            )
            db.add(audit)
            db.commit()
            db.refresh(doc)
            db.refresh(inv_details)

            # Return response
            return self._build_response(
                doc=doc,
                inv_details=inv_details,
                line_items=db_line_items,
                extracted_fields=db_extracted_fields,
                overall_confidence=result.overall_confidence,
                field_confidences=result.field_confidences,
                requires_review=result.requires_review,
                review_reasons=result.review_reasons,
                latency_ms=total_duration_ms,
            )

        except HTTPException:
            db.rollback()
            raise
        except Exception as err:
            db.rollback()
            logger.error("Extraction error for %s: %s", doc.document_id, err, exc_info=True)
            doc.status = DocumentStatus.EXTRACTION_FAILED
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Invoice information extraction failed: {str(err)}",
            )

    def get_extraction(
        self,
        db: Session,
        document_id: str,
        user_id: int,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> InvoiceExtractionResponse:
        """Retrieves stored invoice extraction results."""
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        inv_details = db.query(InvoiceDetails).filter(InvoiceDetails.document_id == doc.id).first()
        if not inv_details:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No invoice extraction results found for document '{doc.document_id}'. Run extraction first.",
            )

        line_items = db.query(InvoiceLineItem).filter(InvoiceLineItem.invoice_id == inv_details.id).all()
        extracted_fields = db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).all()

        field_confs = {ef.field_name: ef.confidence for ef in extracted_fields}
        overall_conf = (
            round(sum(ef.confidence for ef in extracted_fields) / len(extracted_fields), 4)
            if extracted_fields else 0.0
        )
        threshold = getattr(settings, "EXTRACTION_CONFIDENCE_THRESHOLD", 0.75)
        requires_review = overall_conf < threshold or any(ef.confidence < threshold for ef in extracted_fields if ef.field_name in ["invoice_number", "total_amount", "invoice_date"])
        review_reasons = []
        if overall_conf < threshold:
            review_reasons.append(f"Overall confidence {overall_conf:.2f} below threshold {threshold}")

        return self._build_response(
            doc=doc,
            inv_details=inv_details,
            line_items=line_items,
            extracted_fields=extracted_fields,
            overall_confidence=overall_conf,
            field_confidences=field_confs,
            requires_review=requires_review,
            review_reasons=review_reasons,
            latency_ms=doc.processing_latency_ms or 0.0,
        )

    def _build_response(
        self,
        doc: Document,
        inv_details: InvoiceDetails,
        line_items: list,
        extracted_fields: list,
        overall_confidence: float,
        field_confidences: dict,
        requires_review: bool,
        review_reasons: list,
        latency_ms: float,
    ) -> InvoiceExtractionResponse:
        lines_resp = [
            InvoiceLineItemResponse(
                id=li.id,
                invoice_id=li.invoice_id,
                line_number=li.line_number,
                description=li.description,
                quantity=float(li.quantity),
                unit_price=float(li.unit_price) if li.unit_price is not None else None,
                line_total=float(li.line_total) if li.line_total is not None else None,
                tax_rate=float(li.tax_rate) if li.tax_rate is not None else None,
            )
            for li in line_items
        ]

        details_resp = InvoiceDetailsResponse(
            id=inv_details.id,
            document_id=inv_details.document_id,
            invoice_number=inv_details.invoice_number,
            vendor_name=inv_details.vendor_name,
            vendor_address=inv_details.vendor_address,
            customer_name=inv_details.customer_name,
            customer_address=inv_details.customer_address,
            invoice_date=inv_details.invoice_date,
            due_date=inv_details.due_date,
            subtotal=float(inv_details.subtotal) if inv_details.subtotal is not None else None,
            tax_amount=float(inv_details.tax_amount) if inv_details.tax_amount is not None else None,
            total_amount=float(inv_details.total_amount) if inv_details.total_amount is not None else None,
            currency=inv_details.currency,
            payment_terms=inv_details.payment_terms,
            is_overdue=inv_details.is_overdue,
            line_items=lines_resp,
        )

        fields_resp = [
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

        return InvoiceExtractionResponse(
            document_id=doc.document_id,
            status=doc.status.value,
            invoice_details=details_resp,
            line_items=lines_resp,
            extracted_fields=fields_resp,
            field_confidence=field_confidences,
            overall_confidence=overall_confidence,
            requires_review=requires_review,
            review_reasons=review_reasons,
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
            elem = OCRTextElement(
                text=raw_t,
                confidence=doc.ocr_confidence or 0.85,
                bbox=[0.0, 0.0, 1000.0, 1000.0],
                page_number=1,
            )
            pages.append(
                OCRPageResult(
                    page_number=1,
                    width=1000,
                    height=1000,
                    elements=[elem],
                    page_text=raw_t,
                    average_confidence=doc.ocr_confidence or 0.85,
                )
            )

        full_text = "\n\n".join(p.page_text for p in pages)
        overall_c = sum(p.average_confidence for p in pages) / len(pages) if pages else 0.85

        return OCRDocumentResult(
            document_id=doc.document_id,
            status=doc.status.value,
            page_count=len(pages),
            full_text=full_text,
            average_confidence=overall_c,
            pages=pages,
            processing_time_ms=doc.ocr_processing_time_ms or 0.0,
            ocr_engine="stored_results",
        )


default_extraction_service = InvoiceExtractionService()


def get_invoice_extraction_service() -> InvoiceExtractionService:
    """Returns singleton instance of InvoiceExtractionService."""
    return default_extraction_service
