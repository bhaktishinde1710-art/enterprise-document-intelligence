import json
from pathlib import Path
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.user import User, UserRole
from app.models.document import Document
from app.models.pii import PIIDetection, PIIType, PIIStatus
from app.schemas.pii import (
    PIIDetectionItemResponse,
    PIIDetectionListResponse,
    PIIDetectRequest,
    PIIRedactRequest,
    PIIRedactedResponse,
    PIISanitizedPreviewResponse,
    PIIDetectionUpdateRequest,
)
from app.core.rbac import Permission
from app.api.deps import require_permissions, get_current_active_user
from app.services.pii.service import PIIService
from app.services.storage import LocalStorageService

router = APIRouter()
pii_service = PIIService()
storage_service = LocalStorageService()


def _resolve_document_or_404(id_or_uuid: str, db: Session) -> Document:
    """Finds document by integer ID or string document_id."""
    doc = None
    if id_or_uuid.isdigit():
        doc = db.query(Document).filter(Document.id == int(id_or_uuid)).first()
    if not doc:
        doc = db.query(Document).filter(Document.document_id == id_or_uuid).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id_or_uuid}' not found.",
        )
    return doc


def _enforce_pii_view_access(doc: Document, user: User) -> bool:
    """
    Returns True if user has full unmasked PII view privileges (ADMIN, REVIEWER, or uploader).
    Returns False if user is only permitted to see masked summaries.
    """
    if user.is_superuser or user.role in {UserRole.ADMIN, UserRole.REVIEWER}:
        return True
    if doc.uploader_id == user.id:
        return True
    return False


@router.post(
    "/documents/{id}/pii/detect",
    response_model=PIIDetectionListResponse,
    summary="Run PII Detection on Document",
    description="Executes modular regex, pattern, and provenance PII detectors against document evidence.",
)
def detect_pii(
    id: str,
    req: PIIDetectRequest = PIIDetectRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.PII_MANAGE)),
):
    doc = _resolve_document_or_404(id, db)
    detections = pii_service.detect_pii_for_document(
        db=db,
        document_id=doc.id,
        user_id=current_user.id,
        min_confidence=req.min_confidence,
        high_confidence=req.high_confidence,
    )

    summary = pii_service.get_document_pii(db=db, document_id=doc.id)
    items = []
    has_full_view = _enforce_pii_view_access(doc, current_user)

    for d in summary["items"]:
        orig = d.original_text if has_full_view else d.mask_preview
        box = None
        if d.bounding_box:
            try:
                box = json.loads(d.bounding_box) if isinstance(d.bounding_box, str) else d.bounding_box
            except Exception:
                pass

        items.append(
            PIIDetectionItemResponse(
                id=d.id,
                document_id=d.document_id,
                pii_type=d.pii_type,
                original_text=orig,
                redacted_text=d.redacted_text,
                mask_preview=d.mask_preview,
                start_char=d.start_char,
                end_char=d.end_char,
                page_number=d.page_number,
                confidence=d.confidence,
                is_redacted=d.is_redacted,
                status=d.status,
                detection_method=d.detection_method,
                bounding_box=box,
                field_name=d.field_name,
                notes=d.notes,
                created_at=d.created_at,
            )
        )

    return PIIDetectionListResponse(
        document_id=doc.document_id,
        filename=doc.filename,
        has_pii=summary["has_pii"],
        pii_status=summary["pii_status"],
        total_detections=summary["total_detections"],
        by_type=summary["by_type"],
        by_status=summary["by_status"],
        redacted_file_available=summary["redacted_file_available"],
        redaction_verified=summary["redaction_verified"],
        items=items,
    )


@router.get(
    "/documents/{id}/pii",
    response_model=PIIDetectionListResponse,
    summary="Get PII Detections for Document",
    description="Retrieves all detected PII entities with category breakdowns and masking based on role.",
)
def get_pii_detections(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.PII_VIEW)),
):
    doc = _resolve_document_or_404(id, db)
    summary = pii_service.get_document_pii(db=db, document_id=doc.id)
    has_full_view = _enforce_pii_view_access(doc, current_user)

    items = []
    for d in summary["items"]:
        orig = d.original_text if has_full_view else d.mask_preview
        box = None
        if d.bounding_box:
            try:
                box = json.loads(d.bounding_box) if isinstance(d.bounding_box, str) else d.bounding_box
            except Exception:
                pass

        items.append(
            PIIDetectionItemResponse(
                id=d.id,
                document_id=d.document_id,
                pii_type=d.pii_type,
                original_text=orig,
                redacted_text=d.redacted_text,
                mask_preview=d.mask_preview,
                start_char=d.start_char,
                end_char=d.end_char,
                page_number=d.page_number,
                confidence=d.confidence,
                is_redacted=d.is_redacted,
                status=d.status,
                detection_method=d.detection_method,
                bounding_box=box,
                field_name=d.field_name,
                notes=d.notes,
                created_at=d.created_at,
            )
        )

    return PIIDetectionListResponse(
        document_id=doc.document_id,
        filename=doc.filename,
        has_pii=summary["has_pii"],
        pii_status=summary["pii_status"],
        total_detections=summary["total_detections"],
        by_type=summary["by_type"],
        by_status=summary["by_status"],
        redacted_file_available=summary["redacted_file_available"],
        redaction_verified=summary["redaction_verified"],
        items=items,
    )


@router.post(
    "/documents/{id}/pii/redact",
    response_model=PIIRedactedResponse,
    summary="Generate Redacted Artifact",
    description="Produces a separate pixel-burned visual artifact (flattened PDF or image) without modifying the original.",
)
def generate_redacted_artifact(
    id: str,
    req: PIIRedactRequest = PIIRedactRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.PII_MANAGE)),
):
    doc = _resolve_document_or_404(id, db)
    result = pii_service.generate_redacted_artifact(
        db=db,
        document_id=doc.id,
        user_id=current_user.id,
        custom_mask=req.custom_mask,
    )
    return PIIRedactedResponse(**result)


@router.get(
    "/documents/{id}/pii/preview",
    response_model=PIISanitizedPreviewResponse,
    summary="Get Sanitized Text Preview",
    description="Returns text preview with identified PII tokens masked with categorical labels.",
)
def get_sanitized_preview(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.PII_VIEW)),
):
    doc = _resolve_document_or_404(id, db)
    preview = pii_service.get_sanitized_preview(db=db, document_id=doc.id)
    return PIISanitizedPreviewResponse(**preview)


@router.get(
    "/documents/{id}/redacted-file",
    summary="Download Redacted Document File",
    description="Streams the safe, pixel-redacted document artifact from isolated storage.",
)
def download_redacted_file(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.PII_VIEW)),
):
    doc = _resolve_document_or_404(id, db)
    if not doc.redacted_file_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No redacted artifact has been generated for this document yet. Please request redaction first.",
        )

    clean_filename = Path(doc.redacted_file_path).name
    try:
        file_path = storage_service.get_file_path(clean_filename, subfolder="redacted")
    except (FileNotFoundError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The redacted file artifact was not found in storage.",
        )

    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The redacted file artifact is missing from storage.",
        )

    media_type = doc.file_type or "application/octet-stream"
    return FileResponse(
        path=str(file_path),
        filename=clean_filename,
        media_type=media_type,
    )


@router.patch(
    "/documents/{id}/pii/{detection_id}",
    response_model=PIIDetectionItemResponse,
    summary="Review or Update PII Detection",
    description="Allows authorized reviewer to confirm detection, flag false positive, or update PII category.",
)
def update_pii_detection(
    id: str,
    detection_id: int,
    req: PIIDetectionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.PII_MANAGE)),
):
    doc = _resolve_document_or_404(id, db)
    det = pii_service.update_detection(
        db=db,
        detection_id=detection_id,
        status=req.status,
        pii_type=req.pii_type,
        notes=req.notes,
        reviewer_id=current_user.id,
    )

    box = None
    if det.bounding_box:
        try:
            box = json.loads(det.bounding_box) if isinstance(det.bounding_box, str) else det.bounding_box
        except Exception:
            pass

    has_full_view = _enforce_pii_view_access(doc, current_user)
    orig = det.original_text if has_full_view else det.mask_preview

    return PIIDetectionItemResponse(
        id=det.id,
        document_id=det.document_id,
        pii_type=det.pii_type,
        original_text=orig,
        redacted_text=det.redacted_text,
        mask_preview=det.mask_preview,
        start_char=det.start_char,
        end_char=det.end_char,
        page_number=det.page_number,
        confidence=det.confidence,
        is_redacted=det.is_redacted,
        status=det.status,
        detection_method=det.detection_method,
        bounding_box=box,
        field_name=det.field_name,
        notes=det.notes,
        created_at=det.created_at,
    )
