import json
import math
import uuid
from typing import Optional
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_user,
    require_permissions,
)
from app.core.tenant import get_tenant_context, TenantContext
from app.services.tenant.service import tenant_service
from app.services.security.malware_scanner import scan_file_for_malware
from app.core.rbac import Permission
from app.database.session import get_db
from app.models.audit import AuditLog
from app.models.classification import Classification
from app.models.document import Document, DocumentStatus, DocumentType, DocumentVersion
from app.models.user import User, UserRole
from app.schemas.document import DocumentListResponse, DocumentResponse
from app.schemas.classification import ClassificationResponse
from app.schemas.ocr import OCRDocumentResponse
from app.schemas.layout import DocumentLayoutResponse
from app.schemas.extraction import (
    InvoiceExtractionResponse,
    ContractExtractionResponse,
    FormExtractionResponse,
)
from app.schemas.validation import (
    ValidationRunResponse,
    ValidationHistoryResponse,
)
from app.services.file_validator import sanitize_filename, validate_file_content
from app.services.storage import get_storage_service
from app.services.ocr import get_ocr_service
from app.services.classification import get_classification_service
from app.services.layout.service import get_layout_service
from app.services.extraction import (
    get_invoice_extraction_service,
    get_contract_extraction_service,
    get_form_extraction_service,
)
from app.services.validation import get_validation_service

router = APIRouter()


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload Document",
    description="Upload a document (PDF, PNG, JPG/JPEG) up to 25MB for processing.",
)
async def upload_document(
    request: Request,
    file: UploadFile = File(..., description="Document file to upload (PDF, PNG, JPG/JPEG)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_UPLOAD)),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    """
    Accepts multipart document file upload.
    Validates file extension, MIME type, size limit, and magic byte signatures.
    Computes SHA-256 hash, stores file in secure storage, records DB entry and audit log.
    """
    original_name = file.filename or "uploaded_document"
    content = await file.read()

    # Check tenant upload quota (storage capacity and monthly limits)
    quota_ok, quota_err = tenant_service.check_upload_quota(db, tenant_context.tenant_id, len(content))
    if not quota_ok:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=quota_err,
        )

    # Validate file content, size, and header magic bytes
    is_valid, safe_ext, mime_type, file_hash, error_msg = validate_file_content(
        content=content,
        original_filename=original_name,
        declared_content_type=file.content_type,
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error_msg,
        )

    # Malware & threat inspection
    scan_res = scan_file_for_malware(content, original_name)
    if not scan_res.is_clean:
        client_ip = request.client.host if request.client else None
        audit_entry = AuditLog(
            user_id=current_user.id,
            tenant_id=tenant_context.tenant_id,
            action="MALWARE_DETECTED",
            resource_type="document",
            resource_id=None,
            details=json.dumps({
                "filename": original_name,
                "threat": scan_res.virus_name,
                "scanner": scan_res.scanner_name,
            }),
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent"),
        )
        db.add(audit_entry)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Security Threat Detected: File contains malicious payload ({scan_res.virus_name}). Upload rejected.",
        )

    # Sanitize original filename and construct unique storage identifier
    safe_original_name = sanitize_filename(original_name)
    doc_uuid = uuid.uuid4().hex[:12]
    document_id = f"doc_{doc_uuid}"
    stored_filename = f"{document_id}_{safe_original_name}"

    # Persist file content to disk / storage backend
    storage_service = get_storage_service()
    relative_path = storage_service.save_file(
        content=content,
        destination_filename=stored_filename,
        subfolder="documents",
    )

    # Create Document record
    new_doc = Document(
        document_id=document_id,
        tenant_id=tenant_context.tenant_id,
        filename=stored_filename,
        original_filename=safe_original_name,
        file_path=relative_path,
        file_size_bytes=len(content),
        file_type=mime_type,
        file_hash=file_hash,
        status=DocumentStatus.UPLOADED,
        uploader_id=current_user.id,
        ocr_page_count=1,
    )
    db.add(new_doc)
    db.flush()  # Populates new_doc.id

    # Create initial DocumentVersion
    doc_version = DocumentVersion(
        document_id=new_doc.id,
        version_number=1,
        file_path=relative_path,
        change_summary="Initial document upload",
        created_by_id=current_user.id,
    )
    db.add(doc_version)

    # Create AuditLog record
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    audit_entry = AuditLog(
        user_id=current_user.id,
        tenant_id=tenant_context.tenant_id,
        action="DOCUMENT_UPLOADED",
        resource_type="document",
        resource_id=new_doc.document_id,
        details=json.dumps({
            "original_filename": safe_original_name,
            "file_size_bytes": len(content),
            "file_hash": file_hash,
            "file_type": mime_type,
        }),
        ip_address=client_ip,
        user_agent=user_agent,
    )
    db.add(audit_entry)

    db.commit()
    db.refresh(new_doc)

    return new_doc


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List Documents",
    description="List documents with pagination, keyword search, status/type filters, and role-based scoping.",
)
def list_documents(
    page: int = Query(1, ge=1, description="Page number starting at 1"),
    page_size: int = Query(20, ge=1, le=100, description="Page size (1 to 100)"),
    search: Optional[str] = Query(None, description="Search by document ID or original filename"),
    status: Optional[DocumentStatus] = Query(None, description="Filter by document status"),
    document_type: Optional[DocumentType] = Query(None, description="Filter by classified document type"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    """
    Lists documents with role-scoping:
    - Strictly scoped to the authenticated tenant context.
    - EMPLOYEE users can only view their own uploaded documents.
    - ADMIN, REVIEWER, AUDITOR can view all documents within their tenant.
    """
    query = db.query(Document).filter(Document.tenant_id == tenant_context.tenant_id)

    # Scoping: EMPLOYEE users see only their own uploads
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        query = query.filter(Document.uploader_id == current_user.id)

    # Search filter: original_filename or document_id
    if search:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Document.original_filename.ilike(search_term),
                Document.document_id.ilike(search_term),
            )
        )

    # Status filter
    if status:
        query = query.filter(Document.status == status)

    # Document type filter (via classification table)
    if document_type:
        query = query.join(Document.classification).filter(
            Classification.predicted_type == document_type
        )

    total = query.count()
    total_pages = math.ceil(total / page_size) if total > 0 else 1

    items = (
        query.order_by(Document.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return DocumentListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def _find_document_or_404(doc_identifier: str, db: Session) -> Document:
    """Finds document by integer ID or document_id string."""
    doc = None
    if doc_identifier.isdigit():
        doc = db.query(Document).filter(Document.id == int(doc_identifier)).first()
    if not doc:
        doc = db.query(Document).filter(Document.document_id == doc_identifier).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{doc_identifier}' not found.",
        )
    return doc


def _enforce_document_access(
    doc: Document,
    user: User,
    tenant_context: Optional[TenantContext] = None,
) -> None:
    """Verifies that the user has permission and tenant authorization to access the document."""
    # 1. Tenant boundary enforcement
    if tenant_context:
        if hasattr(doc, "tenant_id") and doc.tenant_id:
            if doc.tenant_id != tenant_context.tenant_id and not tenant_context.is_support_session:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Access Denied: Document '{doc.document_id}' belongs to another organization.",
                )

    # 2. RBAC within tenant
    if user.is_superuser or user.role in {UserRole.ADMIN, UserRole.REVIEWER, UserRole.AUDITOR}:
        return
    if user.role == UserRole.EMPLOYEE and doc.uploader_id == user.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this document.",
    )


@router.get(
    "/{id}",
    response_model=DocumentResponse,
    summary="Get Document Details",
    description="Retrieve detailed metadata for a specific document.",
)
def get_document_details(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    """Retrieves document details by ID or document_id, with access control enforcement."""
    doc = _find_document_or_404(id, db)
    _enforce_document_access(doc, current_user, tenant_context)

    # Audit log entry for document view
    client_ip = request.client.host if request.client else None
    audit_entry = AuditLog(
        user_id=current_user.id,
        tenant_id=tenant_context.tenant_id,
        action="DOCUMENT_VIEWED",
        resource_type="document",
        resource_id=doc.document_id,
        details=json.dumps({"document_id": doc.document_id, "filename": doc.original_filename}),
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(audit_entry)
    db.commit()

    return doc


@router.get(
    "/{id}/file",
    summary="Download or Preview Document File",
    description="Stream/download the raw document binary file.",
)
def get_document_file(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    """Streams the stored document file with appropriate MIME headers."""
    doc = _find_document_or_404(id, db)
    _enforce_document_access(doc, current_user, tenant_context)

    storage_service = get_storage_service()
    try:
        file_path = storage_service.get_file_path(doc.filename, subfolder="documents")
    except (FileNotFoundError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The requested file was not found in storage.",
        )

    # Audit log entry for document download
    client_ip = request.client.host if request.client else None
    audit_entry = AuditLog(
        user_id=current_user.id,
        tenant_id=tenant_context.tenant_id,
        action="DOCUMENT_DOWNLOADED",
        resource_type="document",
        resource_id=doc.document_id,
        details=json.dumps({
            "original_filename": doc.original_filename,
            "file_size_bytes": doc.file_size_bytes,
        }),
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(audit_entry)
    db.commit()

    safe_download_name = sanitize_filename(doc.original_filename or "document.pdf")
    security_headers = {
        "Content-Disposition": f'attachment; filename="{safe_download_name}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Content-Security-Policy": "default-src 'none'",
        "X-Frame-Options": "DENY",
    }
    return FileResponse(
        path=str(file_path),
        media_type=doc.file_type or "application/octet-stream",
        filename=safe_download_name,
        headers=security_headers,
    )


@router.delete(
    "/{id}",
    summary="Delete Document",
    description="Delete a document and its stored file. Permitted for Admins or the original uploader.",
)
def delete_document(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    """Deletes document record, associated child records via cascade, and physical storage file."""
    doc = _find_document_or_404(id, db)
    _enforce_document_access(doc, current_user, tenant_context)

    # Only ADMIN / superuser or original uploader can delete
    is_owner = doc.uploader_id == current_user.id
    is_admin = current_user.is_superuser or current_user.role == UserRole.ADMIN
    if not (is_owner or is_admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators or the original uploader can delete this document.",
        )

    # Remove physical file from storage
    storage_service = get_storage_service()
    storage_service.delete_file(doc.filename, subfolder="documents")

    # Record audit log before deleting record
    client_ip = request.client.host if request.client else None
    audit_entry = AuditLog(
        user_id=current_user.id,
        tenant_id=tenant_context.tenant_id,
        action="DOCUMENT_DELETED",
        resource_type="document",
        resource_id=doc.document_id,
        details=json.dumps({
            "deleted_document_id": doc.document_id,
            "original_filename": doc.original_filename,
        }),
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(audit_entry)

    # Delete Document (cascades to DocumentVersion, etc.)
    db.delete(doc)
    db.commit()

    return {
        "success": True,
        "message": f"Document '{doc.original_filename}' ({doc.document_id}) successfully deleted.",
        "document_id": doc.document_id,
    }


@router.post(
    "/{id}/ocr",
    response_model=OCRDocumentResponse,
    summary="Execute OCR on Document",
    description="Runs PaddleOCR text and spatial layout extraction on the uploaded PDF or image document.",
)
def run_document_ocr(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Synchronously extracts text, word/line coordinates, and confidence scores from document pages.
    Updates Document status, saves spatial bounding boxes to database, and records audit logs.
    """
    doc = _find_document_or_404(id, db)
    _enforce_document_access(doc, current_user)

    storage_service = get_storage_service()
    try:
        file_bytes = storage_service.get_file_bytes(doc.filename, subfolder="documents")
    except (FileNotFoundError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Stored document file '{doc.filename}' could not be located in storage.",
        )

    # 1. Update status to OCR_PROCESSING
    doc.status = DocumentStatus.OCR_PROCESSING
    db.commit()

    # 2. Record OCR_STARTED audit log
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    audit_start = AuditLog(
        user_id=current_user.id,
        action="OCR_STARTED",
        resource_type="document",
        resource_id=doc.document_id,
        details=json.dumps({
            "original_filename": doc.original_filename,
            "file_type": doc.file_type,
            "engine": "PaddleOCR",
        }),
        ip_address=client_ip,
        user_agent=user_agent,
    )
    db.add(audit_start)
    db.commit()

    # 3. Process document through OCR Pipeline
    ocr_service = get_ocr_service()
    ocr_result = ocr_service.process_document(
        file_bytes=file_bytes,
        original_filename=doc.original_filename,
        document_id=doc.document_id,
        file_type=doc.file_type,
    )

    # 4. Persist results in DB & Storage
    ocr_service.persist_ocr_results(db, doc, ocr_result, storage_service)

    # 5. Record OCR_COMPLETED or OCR_FAILED audit log
    audit_end = AuditLog(
        user_id=current_user.id,
        action="OCR_COMPLETED" if ocr_result.status == "OCR_COMPLETED" else "OCR_FAILED",
        resource_type="document",
        resource_id=doc.document_id,
        details=json.dumps({
            "status": ocr_result.status,
            "page_count": ocr_result.page_count,
            "average_confidence": ocr_result.average_confidence,
            "elements_count": ocr_result.elements_count,
            "characters_count": ocr_result.characters_count,
            "processing_time_ms": ocr_result.processing_time_ms,
            "error_message": ocr_result.error_message,
        }),
        ip_address=client_ip,
        user_agent=user_agent,
    )
    db.add(audit_end)
    db.commit()

    return ocr_result


@router.get(
    "/{id}/ocr",
    response_model=OCRDocumentResponse,
    summary="Get Document OCR Results",
    description="Retrieve structured OCR text extraction, confidence metrics, and spatial bounding boxes.",
)
def get_document_ocr(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """Retrieves full structured OCR results for a document."""
    doc = _find_document_or_404(id, db)
    _enforce_document_access(doc, current_user)

    storage_service = get_storage_service()
    json_filename = f"{doc.document_id}_ocr.json"

    ocr_result = None
    if storage_service.file_exists(json_filename, subfolder="processed"):
        try:
            raw_bytes = storage_service.get_file_bytes(json_filename, subfolder="processed")
            data = json.loads(raw_bytes.decode("utf-8"))
            ocr_result = OCRDocumentResponse(**data)
        except Exception:
            ocr_result = None

    if not ocr_result:
        # Fallback to database reconstruction
        from app.models.document import DocumentOCRResult
        from app.schemas.ocr import OCRPageResponse, OCRTextElementResponse

        ocr_elements = (
            db.query(DocumentOCRResult)
            .filter(DocumentOCRResult.document_id == doc.id)
            .order_by(DocumentOCRResult.page_number, DocumentOCRResult.id)
            .all()
        )

        if not ocr_elements and not doc.ocr_raw_text:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"OCR processing has not yet been executed for document '{doc.document_id}'.",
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
                OCRTextElementResponse(
                    text=el.text,
                    confidence=el.confidence,
                    bbox=bbox_list,
                    page=pg,
                )
            )

        pages_resp = []
        for pg_num in sorted(pages_dict.keys()):
            el_list = pages_dict[pg_num]
            pg_text = "\n".join(e.text for e in el_list)
            pg_avg_conf = sum(e.confidence for e in el_list) / len(el_list) if el_list else 1.0
            pages_resp.append(
                OCRPageResponse(
                    page_number=pg_num,
                    elements=el_list,
                    page_text=pg_text,
                    average_confidence=round(pg_avg_conf, 4),
                    processing_time_ms=0.0,
                )
            )

        ocr_result = OCRDocumentResponse(
            document_id=doc.document_id,
            status=doc.status.value if "OCR" in doc.status.value else "OCR_COMPLETED",
            full_text=doc.ocr_raw_text or "",
            page_count=doc.ocr_page_count or 1,
            average_confidence=doc.ocr_confidence or 0.0,
            processing_time_ms=doc.ocr_processing_time_ms or 0.0,
            ocr_engine="PaddleOCR",
            ocr_engine_version="2.9.1",
            pages=pages_resp,
            elements_count=len(ocr_elements),
            characters_count=len(doc.ocr_raw_text or ""),
            pages_succeeded=len(pages_resp),
            pages_failed=0,
            created_at=doc.updated_at or doc.created_at,
        )

    # Record OCR_VIEWED audit log
    client_ip = request.client.host if request.client else None
    audit_entry = AuditLog(
        user_id=current_user.id,
        action="OCR_VIEWED",
        resource_type="document",
        resource_id=doc.document_id,
        details=json.dumps({"document_id": doc.document_id}),
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(audit_entry)
    db.commit()

    return ocr_result


@router.post(
    "/{id}/classify",
    response_model=ClassificationResponse,
    summary="Classify Document",
    description="Runs ML document classification on OCR text to categorize document into INVOICE, CONTRACT, or FORM.",
)
def classify_document(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Classifies a document using the trained ML classifier.
    Prerequisites: Document must have completed OCR.
    Updates document status, creates/updates classification record, and emits compliance audit log.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    # Scoping check: EMPLOYEE can only classify their own documents
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to classify this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_classification_service()
    return service.classify_document(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.get(
    "/{id}/classification",
    response_model=ClassificationResponse,
    summary="Get Document Classification",
    description="Retrieves the machine learning classification result, confidence, and class probabilities for a document.",
)
def get_document_classification(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Retrieves stored classification result for a document including confidence and probabilities.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view classification for this document.",
            )

    service = get_classification_service()
    return service.get_classification(db=db, document_id=id)


@router.post(
    "/{id}/layout",
    response_model=DocumentLayoutResponse,
    summary="Execute Layout Analysis on Document",
    description="Analyzes spatial layout, reconstructs logical reading order, detects tables and key-value associations.",
)
def run_document_layout(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Executes layout analysis using OCR text and bounding boxes.
    Prerequisites: Document must have completed OCR processing.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    # Scoping check: EMPLOYEE can only analyze their own documents
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to run layout analysis on this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_layout_service()
    return service.analyze_document(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.get(
    "/{id}/layout",
    response_model=DocumentLayoutResponse,
    summary="Get Document Layout Results",
    description="Retrieves structured spatial layout elements, reading order, table regions, and key-value associations.",
)
def get_document_layout(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Retrieves stored layout analysis results for a document.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view layout results for this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_layout_service()
    return service.get_layout(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.post(
    "/{id}/extract/invoice",
    response_model=InvoiceExtractionResponse,
    summary="Extract Structured Invoice Information",
    description="Extracts metadata, dates, monetary totals, and line items from an invoice document.",
)
def extract_invoice_information(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Executes information extraction on an invoice document.
    Prerequisites: Document must be classified as INVOICE, and have OCR results.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    # Scoping check: EMPLOYEE can only extract from their own documents
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to extract information from this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_invoice_extraction_service()
    return service.extract_invoice(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.get(
    "/{id}/extraction",
    response_model=InvoiceExtractionResponse,
    summary="Get Extracted Information for Document",
    description="Retrieves structured extracted fields, invoice details, and line items.",
)
def get_document_extraction(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Retrieves stored extraction results for a document.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view extraction results for this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_invoice_extraction_service()
    return service.get_extraction(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.post(
    "/{id}/extract/contract",
    response_model=ContractExtractionResponse,
    summary="Extract Structured Contract Information",
    description="Extracts metadata, parties, key dates, governing law, commercial terms, clauses, and risk indicators from a contract document.",
)
def extract_contract_information(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Executes information extraction and clause intelligence on a contract document.
    Prerequisites: Document must be classified as CONTRACT, and have OCR results.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    # Scoping check: EMPLOYEE can only extract from their own documents
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to extract information from this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_contract_extraction_service()
    return service.extract_contract(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.get(
    "/{id}/contract",
    response_model=ContractExtractionResponse,
    summary="Get Extracted Contract Information for Document",
    description="Retrieves structured contract details, parties, key dates, and detected clauses.",
)
def get_document_contract(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Retrieves stored contract extraction results for a document.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view extraction results for this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_contract_extraction_service()
    return service.get_contract(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.post(
    "/{id}/extract/form",
    response_model=FormExtractionResponse,
    summary="Extract Structured Form Information",
    description="Extracts metadata, person/org identities, and structured field-value mappings with completion analysis from a form document.",
)
def extract_form_information(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Executes information extraction and field detection on a form document.
    Prerequisites: Document must be classified as FORM, and have OCR results.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    # Scoping check: EMPLOYEE can only extract from their own documents
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to extract information from this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_form_extraction_service()
    return service.extract_form(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.get(
    "/{id}/form",
    response_model=FormExtractionResponse,
    summary="Get Extracted Form Information for Document",
    description="Retrieves structured form details, metadata, person/org identities, and structured fields.",
)
def get_document_form(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Retrieves stored form extraction results for a document.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view extraction results for this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_form_extraction_service()
    return service.get_form(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.post(
    "/{id}/validate",
    response_model=ValidationRunResponse,
    summary="Validate Document Extraction Data",
    description="Executes deterministic and heuristic consistency checks across extracted document information.",
)
def validate_document_data(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Validates extracted invoice, contract, or form data using the domain-specific validation engine.
    Prerequisites: Document must have completed classification and information extraction.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    # Scoping check: EMPLOYEE can only validate their own documents
    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to validate this document.",
            )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = get_validation_service()
    return service.validate_document(
        db=db,
        document_id=id,
        user_id=current_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.get(
    "/{id}/validation",
    response_model=ValidationRunResponse,
    summary="Get Latest Document Validation Results",
    description="Retrieves the latest active validation run and rule outcomes for a document.",
)
def get_document_validation(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Retrieves the latest validation run and individual rule evaluation results for a document.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view validation results for this document.",
            )

    service = get_validation_service()
    return service.get_latest_validation(
        db=db,
        document_id=id,
        user_id=current_user.id,
    )


@router.get(
    "/{id}/validation/history",
    response_model=ValidationHistoryResponse,
    summary="Get Document Validation History",
    description="Retrieves all prior validation runs for a document.",
)
def get_document_validation_history(
    id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DOCUMENT_VIEW)),
):
    """
    Retrieves the chronological list of all previous validation runs executed for a document.
    """
    doc = db.query(Document).filter(
        (Document.document_id == id) | (Document.id == int(id) if id.isdigit() else False)
    ).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{id}' not found.",
        )

    if current_user.role == UserRole.EMPLOYEE and not current_user.is_superuser:
        if doc.uploader_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view validation history for this document.",
            )

    service = get_validation_service()
    return service.get_validation_history(
        db=db,
        document_id=id,
        user_id=current_user.id,
    )





