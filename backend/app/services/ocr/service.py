import io
import json
import logging
import time
from typing import List, Optional, Tuple
from PIL import Image
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentOCRResult, DocumentStatus
from app.services.ocr.base import BaseOCREngine
from app.services.ocr.models import OCRDocumentResult, OCRPageResult
from app.services.ocr.paddleocr_engine import PaddleOCREngine
from app.services.storage import BaseStorageService

logger = logging.getLogger("enterprise_document_intelligence.ocr.service")


class OCRService:
    """
    High-level OCR Service that orchestrates multi-format document ingestion,
    safe PDF rendering, OCR inference delegation, quality metric aggregation,
    and database persistence.
    """

    def __init__(self, engine: Optional[BaseOCREngine] = None):
        self.engine = engine or PaddleOCREngine()

    def process_document(
        self,
        file_bytes: bytes,
        original_filename: str,
        document_id: str,
        file_type: Optional[str] = None,
    ) -> OCRDocumentResult:
        """
        Processes a PDF or image document from raw bytes.
        Returns complete, structured OCRDocumentResult.
        """
        overall_start = time.perf_counter()

        # 1. Basic validation
        if not file_bytes or len(file_bytes) == 0:
            return OCRDocumentResult(
                document_id=document_id,
                status="OCR_FAILED",
                error_message="Document binary content is empty (0 bytes).",
                ocr_engine=self.engine.get_engine_name(),
                ocr_engine_version=self.engine.get_engine_version(),
            )

        # 2. Extract page images
        page_images: List[Tuple[Image.Image, int]] = []
        is_pdf = file_type == "application/pdf" or original_filename.lower().endswith(".pdf")

        if is_pdf:
            try:
                import pypdfium2 as pdfium
                pdf = pdfium.PdfDocument(file_bytes)
                page_count = len(pdf)
                if page_count == 0:
                    return OCRDocumentResult(
                        document_id=document_id,
                        status="OCR_FAILED",
                        error_message="PDF document contains zero pages.",
                        ocr_engine=self.engine.get_engine_name(),
                        ocr_engine_version=self.engine.get_engine_version(),
                    )

                for page_idx in range(page_count):
                    page = pdf[page_idx]
                    # Render at scale 2.0 (approx 144 DPI) for optimal OCR accuracy
                    pil_img = page.render(scale=2.0).to_pil()
                    page_images.append((pil_img, page_idx + 1))

            except Exception as e:
                logger.error("Failed to render PDF pages for doc %s: %s", document_id, e, exc_info=True)
                return OCRDocumentResult(
                    document_id=document_id,
                    status="OCR_FAILED",
                    error_message=f"Failed to render PDF pages: Invalid or corrupted PDF file structure.",
                    ocr_engine=self.engine.get_engine_name(),
                    ocr_engine_version=self.engine.get_engine_version(),
                )
        else:
            # Image formats (PNG, JPG, JPEG)
            try:
                img = Image.open(io.BytesIO(file_bytes))
                img.load()  # Verify image data integrity
                page_images.append((img, 1))
            except Exception as e:
                logger.error("Failed to decode image data for doc %s: %s", document_id, e, exc_info=True)
                return OCRDocumentResult(
                    document_id=document_id,
                    status="OCR_FAILED",
                    error_message="Failed to decode image: Corrupted or unreadable image file.",
                    ocr_engine=self.engine.get_engine_name(),
                    ocr_engine_version=self.engine.get_engine_version(),
                )

        # 3. Process each page through the OCR Engine
        page_results: List[OCRPageResult] = []
        full_text_blocks: List[str] = []
        all_confidences: List[float] = []
        total_elements = 0
        total_chars = 0
        pages_succeeded = 0
        pages_failed = 0

        for page_img, page_num in page_images:
            try:
                page_res = self.engine.process_image(page_img, page_num=page_num)
                page_results.append(page_res)

                if page_res.page_text:
                    full_text_blocks.append(page_res.page_text)
                    total_chars += len(page_res.page_text)

                total_elements += len(page_res.elements)
                for el in page_res.elements:
                    all_confidences.append(el.confidence)

                pages_succeeded += 1
            except Exception as exc:
                logger.error("Page %d OCR processing failed for doc %s: %s", page_num, document_id, exc)
                pages_failed += 1

        overall_time_ms = round((time.perf_counter() - overall_start) * 1000.0, 2)
        doc_avg_conf = (
            round(sum(all_confidences) / len(all_confidences), 4) if all_confidences else 1.0
        )
        full_document_text = "\n\n".join(full_text_blocks)

        status = "OCR_COMPLETED" if pages_succeeded > 0 else "OCR_FAILED"
        error_msg = None if status == "OCR_COMPLETED" else "Failed to extract text from any page."

        # Record Prometheus OCR metrics
        try:
            from app.core.metrics import record_ocr
            record_ocr(
                engine=self.engine.get_engine_name(),
                status=status.lower(),
                duration=overall_time_ms / 1000.0,
                error_type="ocr_processing_error" if status != "OCR_COMPLETED" else None,
            )
        except Exception:
            pass

        return OCRDocumentResult(
            document_id=document_id,
            status=status,
            full_text=full_document_text,
            page_count=len(page_images),
            average_confidence=doc_avg_conf,
            processing_time_ms=overall_time_ms,
            ocr_engine=self.engine.get_engine_name(),
            ocr_engine_version=self.engine.get_engine_version(),
            pages=page_results,
            elements_count=total_elements,
            characters_count=total_chars,
            pages_succeeded=pages_succeeded,
            pages_failed=pages_failed,
            error_message=error_msg,
        )

    def persist_ocr_results(
        self,
        db: Session,
        document: Document,
        result: OCRDocumentResult,
        storage_service: BaseStorageService,
    ) -> None:
        """
        Persists OCR results:
        1. Stores structured raw JSON in storage/processed/{document_id}_ocr.json
        2. Inserts individual element records into document_ocr_results table
        3. Updates Document entity metadata and lifecycle status
        """
        # 1. Save full JSON to disk storage
        json_content = result.model_dump_json(indent=2).encode("utf-8")
        json_filename = f"{document.document_id}_ocr.json"
        storage_service.save_file(
            content=json_content,
            destination_filename=json_filename,
            subfolder="processed",
        )

        # 2. Clear old OCR elements if re-running OCR
        db.query(DocumentOCRResult).filter(DocumentOCRResult.document_id == document.id).delete()

        # 3. Insert new OCR element records
        for page in result.pages:
            for element in page.elements:
                ocr_row = DocumentOCRResult(
                    document_id=document.id,
                    page_number=element.page,
                    text=element.text,
                    confidence=element.confidence,
                    bounding_box=json.dumps(element.bbox),
                )
                db.add(ocr_row)

        # 4. Update Document status and metrics
        document.status = (
            DocumentStatus.OCR_COMPLETED
            if result.status == "OCR_COMPLETED"
            else DocumentStatus.OCR_FAILED
        )
        document.ocr_raw_text = result.full_text
        document.ocr_page_count = result.page_count
        document.ocr_confidence = result.average_confidence
        document.ocr_processing_time_ms = result.processing_time_ms
        document.processing_latency_ms = result.processing_time_ms

        db.commit()
        db.refresh(document)


# Singleton OCR Service
default_ocr_service = OCRService()


def get_ocr_service() -> OCRService:
    return default_ocr_service
