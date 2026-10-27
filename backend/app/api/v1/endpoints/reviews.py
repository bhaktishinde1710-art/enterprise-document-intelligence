from datetime import datetime
from typing import List, Optional, Union
from fastapi import APIRouter, Depends, Query, Path, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.deps import require_permissions, get_current_user
from app.core.rbac import Permission
from app.models.user import User, UserRole
from app.models.review import ReviewPriority
from app.services.review import ReviewQueueService
from app.schemas.review import (
    ReviewQueueItemResponse,
    ReviewQueueListResponse,
    ReviewQueueStatsResponse,
    ReviewDetailResponse,
    ReviewCorrectionCreate,
    ReviewCorrectionResponse,
    ReviewHistoryItemResponse,
    ReviewAssignRequest,
    ReviewCommentRequest,
    ReviewApproveRequest,
    ReviewRejectRequest,
)

router = APIRouter()


@router.get("", response_model=ReviewQueueListResponse)
def list_reviews(
    document_type: Optional[str] = Query(None, description="Filter by document type (invoice, contract, form, or all)"),
    status: Optional[str] = Query(None, description="Filter by review status (PENDING, IN_REVIEW, APPROVED, REJECTED, or ALL)"),
    priority: Optional[str] = Query(None, description="Filter by priority (LOW, MEDIUM, HIGH, CRITICAL, or ALL)"),
    assigned_to: Optional[str] = Query(None, description="Filter by assigned reviewer ID, 'unassigned', or 'me'"),
    date_from: Optional[datetime] = Query(None, description="Filter items created on or after UTC datetime"),
    date_to: Optional[datetime] = Query(None, description="Filter items created on or before UTC datetime"),
    search: Optional[str] = Query(None, description="Search term matching filename, document UUID, or reason"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_VIEW)),
):
    """
    Retrieves a paginated list of documents in the Human-in-the-Loop review queue.
    Supports filtering by document type, status, priority, date, and assigned reviewer.
    """
    assigned_val: Optional[Union[int, str]] = assigned_to
    if assigned_to and assigned_to.lower() == "me":
        assigned_val = current_user.id

    return ReviewQueueService.list_reviews(
        db=db,
        document_type=document_type,
        status=status,
        priority=priority,
        assigned_to_id=assigned_val,
        date_from=date_from,
        date_to=date_to,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/stats", response_model=ReviewQueueStatsResponse)
def get_review_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_VIEW)),
):
    """
    Returns real-time aggregated metrics for the Human-in-the-Loop review queue.
    """
    return ReviewQueueService.get_review_stats(db=db)


@router.post("/queue/{document_id}", response_model=ReviewQueueItemResponse)
def queue_document(
    document_id: str = Path(..., description="Document UUID string or integer ID"),
    reason: Optional[str] = Query(None, description="Explicit review routing reason"),
    priority: Optional[ReviewPriority] = Query(None, description="Explicit priority level"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_DECISION)),
):
    """
    Evaluates and enqueues a document for human review.
    Enforces idempotency and prevents duplicate active queue items for the same issue.
    """
    item = ReviewQueueService.evaluate_and_enqueue_document(
        db=db,
        document_id=document_id,
        reason=reason,
        priority=priority,
        trigger_type="MANUAL_ROUTING" if reason else None,
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Document '{document_id}' does not require human review under current confidence and validation rules.",
        )
    return ReviewQueueService.to_item_response(item)


@router.get("/{id}", response_model=ReviewDetailResponse)
def get_review_detail(
    id: int = Path(..., description="Review Queue item ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_VIEW)),
):
    """
    Retrieves comprehensive review item details for the reviewer workspace, including
    document scan metadata, raw OCR text, structured extractions, validation results, and historical corrections.
    """
    return ReviewQueueService.get_review_detail(db=db, review_id=id)


@router.post("/{id}/assign", response_model=ReviewQueueItemResponse)
def assign_review(
    request: ReviewAssignRequest,
    id: int = Path(..., description="Review Queue item ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_DECISION)),
):
    """
    Assigns or re-assigns a review queue item to a designated reviewer or self-assigns.
    """
    return ReviewQueueService.assign_review(
        db=db,
        review_id=id,
        request=request,
        current_user=current_user,
    )


@router.post("/{id}/correct", response_model=ReviewCorrectionResponse)
def apply_field_correction(
    data: ReviewCorrectionCreate,
    id: int = Path(..., description="Review Queue item ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_DECISION)),
):
    """
    Applies a verified human correction to an extracted field.
    Safely updates underlying domain records and preserves full audit history and rationale.
    """
    return ReviewQueueService.apply_correction(
        db=db,
        review_id=id,
        data=data,
        current_user=current_user,
    )


@router.post("/{id}/comment", response_model=ReviewQueueItemResponse)
def add_review_comment(
    request: ReviewCommentRequest,
    id: int = Path(..., description="Review Queue item ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_DECISION)),
):
    """
    Appends a collaboration note or comment to the review timeline.
    """
    return ReviewQueueService.add_comment(
        db=db,
        review_id=id,
        request=request,
        current_user=current_user,
    )


@router.post("/{id}/approve", response_model=ReviewQueueItemResponse)
def approve_review(
    request: ReviewApproveRequest,
    id: int = Path(..., description="Review Queue item ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_DECISION)),
):
    """
    Approves a document review item.
    Enforces auditable resolution rules: Cannot approve documents with unresolved
    critical validation errors without an explicit, documented resolution explanation.
    """
    return ReviewQueueService.approve_review(
        db=db,
        review_id=id,
        request=request,
        current_user=current_user,
    )


@router.post("/{id}/reject", response_model=ReviewQueueItemResponse)
def reject_review(
    request: ReviewRejectRequest,
    id: int = Path(..., description="Review Queue item ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_DECISION)),
):
    """
    Rejects a document review item. Requires a detailed rejection reason.
    """
    return ReviewQueueService.reject_review(
        db=db,
        review_id=id,
        request=request,
        current_user=current_user,
    )


@router.get("/{id}/history", response_model=List[ReviewHistoryItemResponse])
def get_review_history(
    id: int = Path(..., description="Review Queue item ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.REVIEW_QUEUE_VIEW)),
):
    """
    Retrieves the chronological audit history and all state transitions for a review item.
    """
    return ReviewQueueService.get_review_history(db=db, review_id=id)
