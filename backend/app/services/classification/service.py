import json
import logging
from typing import Optional, Dict, Any
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit import AuditLog
from app.models.classification import Classification
from app.models.document import Document, DocumentStatus, DocumentType
from app.schemas.classification import ClassificationResponse
from app.services.classification.inference import MLClassifierEngine
from app.services.storage import get_storage_service

logger = logging.getLogger(__name__)


class ClassificationService:
    """
    High-level business service orchestrating document classification workflows,
    state transitions, database persistence, and audit trail generation.
    """

    def __init__(self, engine: Optional[MLClassifierEngine] = None):
        self.engine = engine or MLClassifierEngine.get_instance()
        self.storage = get_storage_service()

    def get_document_ocr_text(self, db: Session, doc: Document) -> str:
        """
        Retrieves OCR text for a document from the database column or cached JSON file.
        """
        if doc.ocr_raw_text and len(doc.ocr_raw_text.strip()) > 0:
            return doc.ocr_raw_text

        # Fallback to processed OCR JSON
        try:
            cached_filename = f"{doc.document_id}_ocr.json"
            if self.storage.file_exists(cached_filename, subfolder="processed"):
                raw_bytes = self.storage.get_file(cached_filename, subfolder="processed")
                data = json.loads(raw_bytes.decode("utf-8"))
                return data.get("full_text", "")
        except Exception as exc:
            logger.warning(f"Could not load cached OCR JSON for doc {doc.document_id}: {exc}")

        # Fallback to document_ocr_results table
        if doc.ocr_results:
            ordered_results = sorted(doc.ocr_results, key=lambda r: (r.page_number, r.id))
            return " ".join(r.text for r in ordered_results if r.text)

        return ""

    def classify_document(
        self,
        db: Session,
        document_id: str,
        user_id: Optional[int] = None,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> ClassificationResponse:
        """
        Executes ML classification for a specified document.
        Enforces prerequisites (OCR must be completed), transitions status,
        runs inference, updates DB records, and logs compliance audit entries.
        """
        # 1. Fetch document
        doc = db.query(Document).filter(
            (Document.document_id == document_id) | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        # 2. Check OCR prerequisite
        ocr_text = self.get_document_ocr_text(db, doc)

        # Allow classification if OCR was completed or text exists
        valid_ocr_statuses = {
            DocumentStatus.OCR_COMPLETED,
            DocumentStatus.CLASSIFICATION_PROCESSING,
            DocumentStatus.CLASSIFIED,
            DocumentStatus.CLASSIFICATION_REVIEW_REQUIRED,
            DocumentStatus.CLASSIFICATION_FAILED,
            DocumentStatus.PROCESSING,
            DocumentStatus.PROCESSED,
        }

        if not ocr_text or (doc.status not in valid_ocr_statuses and not doc.ocr_raw_text):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Document '{document_id}' has not undergone OCR processing or text is missing. "
                    f"Please run OCR before classification (current status: {doc.status.value})."
                ),
            )

        # 3. Transition status to CLASSIFICATION_PROCESSING
        doc.status = DocumentStatus.CLASSIFICATION_PROCESSING
        db.add(doc)
        db.commit()
        db.refresh(doc)

        # 4. Run ML inference
        threshold = settings.CLASSIFICATION_CONFIDENCE_THRESHOLD
        result = self.engine.predict(ocr_text, confidence_threshold=threshold)

        # 5. Determine resulting document status
        if result.status == "CLASSIFIED":
            new_doc_status = DocumentStatus.CLASSIFIED
        elif result.status == "REVIEW_REQUIRED":
            new_doc_status = DocumentStatus.CLASSIFICATION_REVIEW_REQUIRED
        else:
            new_doc_status = DocumentStatus.CLASSIFICATION_FAILED

        doc.status = new_doc_status

        # 6. Upsert classification record in database
        classification = db.query(Classification).filter(Classification.document_id == doc.id).first()
        if not classification:
            classification = Classification(
                document_id=doc.id,
                predicted_type=result.predicted_type,
                confidence=result.confidence,
                model_name=result.model_name,
                model_version=result.model_version,
                probabilities=json.dumps(result.probabilities),
                classification_status=result.status,
                inference_time_ms=result.inference_time_ms,
            )
            db.add(classification)
        else:
            classification.predicted_type = result.predicted_type
            classification.confidence = result.confidence
            classification.model_name = result.model_name
            classification.model_version = result.model_version
            classification.probabilities = json.dumps(result.probabilities)
            classification.classification_status = result.status
            classification.inference_time_ms = result.inference_time_ms
            db.add(classification)

        # 7. Record compliance audit entry
        audit_log = AuditLog(
            user_id=user_id,
            action="DOCUMENT_CLASSIFIED" if new_doc_status != DocumentStatus.CLASSIFICATION_FAILED else "CLASSIFICATION_FAILED",
            resource_type="document",
            resource_id=doc.document_id,
            details=json.dumps({
                "predicted_class": result.predicted_class,
                "confidence": result.confidence,
                "status": result.status,
                "model_name": result.model_name,
                "model_version": result.model_version,
                "threshold": threshold,
                "inference_time_ms": result.inference_time_ms,
            }),
            ip_address=client_ip,
            user_agent=user_agent,
        )
        db.add(audit_log)

        db.commit()
        db.refresh(classification)

        return ClassificationResponse(
            id=classification.id,
            document_id=doc.id,
            predicted_class=result.predicted_class,
            predicted_type=result.predicted_type,
            confidence=result.confidence,
            probabilities=result.probabilities,
            model_name=result.model_name,
            model_version=result.model_version,
            status=result.status,
            is_overridden=classification.is_overridden,
            override_type=classification.override_type,
            inference_time_ms=result.inference_time_ms,
            created_at=classification.created_at,
        )

    def get_classification(self, db: Session, document_id: str) -> Optional[ClassificationResponse]:
        """
        Retrieves the existing classification record for a document.
        """
        doc = db.query(Document).filter(
            (Document.document_id == document_id) | (Document.id == int(document_id) if document_id.isdigit() else False)
        ).first()

        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        classification = db.query(Classification).filter(Classification.document_id == doc.id).first()
        if not classification:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' has not been classified yet.",
            )

        # Parse probabilities safely
        probs = {}
        if classification.probabilities:
            try:
                probs = json.loads(classification.probabilities)
            except Exception:
                probs = {}

        predicted_class = classification.predicted_type.value.upper()

        return ClassificationResponse(
            id=classification.id,
            document_id=doc.id,
            predicted_class=predicted_class,
            predicted_type=classification.predicted_type,
            confidence=classification.confidence,
            probabilities=probs,
            model_name=classification.model_name or "document-classifier-tfidf-lr",
            model_version=classification.model_version,
            status=classification.classification_status or "CLASSIFIED",
            is_overridden=classification.is_overridden,
            override_type=classification.override_type,
            inference_time_ms=classification.inference_time_ms,
            created_at=classification.created_at,
        )


_classification_service_instance: Optional[ClassificationService] = None


def get_classification_service() -> ClassificationService:
    global _classification_service_instance
    if _classification_service_instance is None:
        _classification_service_instance = ClassificationService()
    return _classification_service_instance
