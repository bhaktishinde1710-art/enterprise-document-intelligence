import json
import logging
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.document import Document, DocumentLayout, DocumentLayoutElement, DocumentOCRResult, DocumentStatus
from app.schemas.layout import DocumentLayoutResponse
from app.services.layout.analysis import get_layout_analyzer
from app.services.layout.base import BaseLayoutAnalyzer
from app.services.layout.models import DocumentLayoutResult
from app.services.ocr.models import OCRDocumentResult, OCRPageResult, OCRTextElement
from app.services.storage import BaseStorageService, get_storage_service

logger = logging.getLogger("enterprise_document_intelligence.layout.service")


class DocumentLayoutService:
    """
    Orchestrates document layout analysis:
    1. Validates OCR prerequisite
    2. Retrieves OCR geometry and text tokens
    3. Executes spatial analysis (reading order, tables, key-values, zoning)
    4. Persists structured layout representation in database and storage
    5. Records compliance audit logs
    """

    def __init__(
        self,
        analyzer: Optional[BaseLayoutAnalyzer] = None,
        storage_service: Optional[BaseStorageService] = None,
    ):
        self.analyzer = analyzer or get_layout_analyzer()
        self.storage_service = storage_service or get_storage_service()

    def analyze_document(
        self,
        db: Session,
        document_id: str,
        user_id: int,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> DocumentLayoutResponse:
        """
        Executes layout analysis on OCR results for a document.
        Guards that OCR processing has already completed.
        """
        # 1. Fetch document
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        # 2. Prerequisite Check: OCR must have been performed
        ocr_row_count = db.query(DocumentOCRResult).filter(DocumentOCRResult.document_id == doc.id).count()
        if (
            doc.status == DocumentStatus.UPLOADED
            or (not doc.ocr_raw_text and ocr_row_count == 0)
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Document '{doc.document_id}' has not undergone OCR processing or text is missing. "
                    f"Please run OCR before layout analysis (current status: {doc.status.value})."
                ),
            )

        # 3. Retrieve OCR results
        ocr_result = self._load_ocr_result(db, doc)

        # 4. Check for classified document type if available
        doc_type_hint = None
        if doc.classification and doc.classification.predicted_type:
            doc_type_hint = doc.classification.predicted_type.value

        # 5. Mark status as LAYOUT_PROCESSING
        doc.status = DocumentStatus.LAYOUT_PROCESSING
        db.commit()

        # 6. Execute layout analysis
        try:
            layout_result = self.analyzer.analyze_document(
                ocr_result=ocr_result,
                doc_type=doc_type_hint,
            )
        except Exception as e:
            logger.error("Layout analysis failed for doc %s: %s", doc.document_id, e, exc_info=True)
            doc.status = DocumentStatus.LAYOUT_FAILED
            db.commit()

            audit_fail = AuditLog(
                user_id=user_id,
                action="LAYOUT_FAILED",
                resource_type="document",
                resource_id=doc.document_id,
                details=json.dumps({"error": str(e)}),
                ip_address=client_ip,
                user_agent=user_agent,
            )
            db.add(audit_fail)
            db.commit()

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Layout analysis failed for document '{doc.document_id}': {str(e)}",
            )

        # 7. Persist layout results
        self._persist_layout(db, doc, layout_result)

        # 8. Record audit log
        audit_entry = AuditLog(
            user_id=user_id,
            action="LAYOUT_ANALYZED",
            resource_type="document",
            resource_id=doc.document_id,
            details=json.dumps({
                "total_elements": layout_result.total_elements,
                "total_tables": layout_result.total_tables,
                "total_key_values": layout_result.total_key_values,
                "reading_order_strategy": layout_result.reading_order_strategy,
                "processing_time_ms": layout_result.processing_time_ms,
            }),
            ip_address=client_ip,
            user_agent=user_agent,
        )
        db.add(audit_entry)
        db.commit()

        return DocumentLayoutResponse(**layout_result.model_dump())

    def get_layout(
        self,
        db: Session,
        document_id: str,
        user_id: Optional[int] = None,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> DocumentLayoutResponse:
        """Retrieves structured layout analysis results for a document."""
        doc = db.query(Document).filter(
            (Document.document_id == document_id)
            | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        # 1. Attempt to load from storage JSON
        layout_filename = f"{doc.document_id}_layout.json"
        layout_res: Optional[DocumentLayoutResponse] = None

        if self.storage_service.file_exists(layout_filename, subfolder="processed"):
            try:
                raw_bytes = self.storage_service.get_file_bytes(layout_filename, subfolder="processed")
                data = json.loads(raw_bytes.decode("utf-8"))
                layout_res = DocumentLayoutResponse(**data)
            except Exception as e:
                logger.warning("Could not read layout JSON from storage for %s: %s", doc.document_id, e)

        # 2. Fallback to DB layout model
        if not layout_res:
            db_layout = db.query(DocumentLayout).filter(DocumentLayout.document_id == doc.id).first()
            if db_layout and db_layout.layout_data:
                try:
                    data = json.loads(db_layout.layout_data)
                    layout_res = DocumentLayoutResponse(**data)
                except Exception as e:
                    logger.warning("Could not parse layout_data from DB for %s: %s", doc.document_id, e)

        if not layout_res:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Layout analysis has not been executed for document '{doc.document_id}'.",
            )

        # 3. Log audit event
        if user_id:
            audit_entry = AuditLog(
                user_id=user_id,
                action="LAYOUT_VIEWED",
                resource_type="document",
                resource_id=doc.document_id,
                details=json.dumps({"document_id": doc.document_id}),
                ip_address=client_ip,
                user_agent=user_agent,
            )
            db.add(audit_entry)
            db.commit()

        return layout_res

    def _load_ocr_result(self, db: Session, doc: Document) -> OCRDocumentResult:
        """Loads OCRDocumentResult from disk storage or reconstructs from database."""
        json_filename = f"{doc.document_id}_ocr.json"

        if self.storage_service.file_exists(json_filename, subfolder="processed"):
            try:
                raw_bytes = self.storage_service.get_file_bytes(json_filename, subfolder="processed")
                data = json.loads(raw_bytes.decode("utf-8"))
                return OCRDocumentResult(**data)
            except Exception as e:
                logger.warning("Could not load OCR JSON from storage for %s: %s", doc.document_id, e)

        # Fallback reconstruction from DB
        ocr_elements = (
            db.query(DocumentOCRResult)
            .filter(DocumentOCRResult.document_id == doc.id)
            .order_by(DocumentOCRResult.page_number, DocumentOCRResult.id)
            .all()
        )

        pages_dict = {}
        for el in ocr_elements:
            pg = el.page_number
            if pg not in pages_dict:
                pages_dict[pg] = []
            try:
                bbox_list = json.loads(el.bounding_box)
            except Exception:
                bbox_list = [0.0, 0.0, 0.0, 0.0]

            pages_dict[pg].append(
                OCRTextElement(
                    text=el.text,
                    confidence=el.confidence,
                    bbox=bbox_list,
                    page=pg,
                )
            )

        pages = []
        for pg_num in sorted(pages_dict.keys()):
            el_list = pages_dict[pg_num]
            pages.append(
                OCRPageResult(
                    page_number=pg_num,
                    width=1000,
                    height=1000,
                    elements=el_list,
                    page_text="\n".join(e.text for e in el_list),
                    average_confidence=round(sum(e.confidence for e in el_list) / max(1, len(el_list)), 4),
                    processing_time_ms=0.0,
                )
            )

        return OCRDocumentResult(
            document_id=doc.document_id,
            status="OCR_COMPLETED",
            full_text=doc.ocr_raw_text or "",
            page_count=len(pages) or 1,
            average_confidence=doc.ocr_confidence or 1.0,
            processing_time_ms=doc.ocr_processing_time_ms or 0.0,
            pages=pages,
            elements_count=len(ocr_elements),
            characters_count=len(doc.ocr_raw_text or ""),
        )

    def _persist_layout(
        self,
        db: Session,
        doc: Document,
        result: DocumentLayoutResult,
    ) -> None:
        """Persists structured layout results to storage disk and database tables."""
        # 1. Save JSON to storage
        json_content = result.model_dump_json(indent=2).encode("utf-8")
        json_filename = f"{doc.document_id}_layout.json"
        self.storage_service.save_file(
            content=json_content,
            destination_filename=json_filename,
            subfolder="processed",
        )

        # 2. Update or create DocumentLayout record
        db_layout = db.query(DocumentLayout).filter(DocumentLayout.document_id == doc.id).first()
        if not db_layout:
            db_layout = DocumentLayout(document_id=doc.id)
            db.add(db_layout)

        db_layout.page_count = result.page_count
        db_layout.total_elements = result.total_elements
        db_layout.total_tables = result.total_tables
        db_layout.total_key_values = result.total_key_values
        db_layout.reading_order_strategy = result.reading_order_strategy
        db_layout.layout_approach = result.layout_approach
        db_layout.processing_time_ms = result.processing_time_ms
        db_layout.layout_data = result.model_dump_json()

        # 3. Clear existing layout elements if re-analyzing
        db.query(DocumentLayoutElement).filter(DocumentLayoutElement.document_id == doc.id).delete()

        # 4. Insert individual element records
        for page in result.pages:
            for el in page.elements:
                norm = el.normalized_bbox
                el_row = DocumentLayoutElement(
                    document_id=doc.id,
                    page_number=page.page_number,
                    element_type=el.element_type,
                    detection_type=el.detection_type,
                    text=el.text,
                    confidence=el.confidence,
                    bounding_box=json.dumps(el.bbox),
                    normalized_coordinates=json.dumps([norm.nx1, norm.ny1, norm.nx2, norm.ny2]),
                    reading_order_index=el.reading_order,
                    relationships=json.dumps(el.metadata),
                )
                db.add(el_row)

        # 5. Update document status
        doc.status = DocumentStatus.LAYOUT_COMPLETED
        db.commit()
        db.refresh(doc)


# Singleton Layout Service
default_layout_service = DocumentLayoutService()


def get_layout_service() -> DocumentLayoutService:
    """Returns the singleton DocumentLayoutService instance."""
    return default_layout_service
