from datetime import datetime
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, ConfigDict, Field
from app.models.review import ReviewPriority, ReviewStatus, ReviewActionType


class ReviewQueueResponse(BaseModel):
    id: int
    document_id: int
    priority: ReviewPriority
    reason: str
    status: ReviewStatus
    assigned_to_id: Optional[int] = None
    reviewed_by_id: Optional[int] = None
    reviewer_comments: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ReviewQueueItemResponse(BaseModel):
    id: int
    document_id: int
    document_uuid: str
    filename: str
    document_type: str = "unknown"
    priority: ReviewPriority
    reason: str
    status: ReviewStatus
    trigger_type: str = "CONFIDENCE_OR_VALIDATION"
    confidence_score: Optional[float] = None
    assigned_to_id: Optional[int] = None
    assigned_to_name: Optional[str] = None
    reviewed_by_id: Optional[int] = None
    reviewed_by_name: Optional[str] = None
    reviewer_comments: Optional[str] = None
    rejection_reason: Optional[str] = None
    resolution_notes: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    corrections_count: int = 0
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ReviewQueueListResponse(BaseModel):
    items: List[ReviewQueueItemResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReviewCorrectionCreate(BaseModel):
    field_name: str = Field(..., min_length=1, max_length=100)
    original_value: Optional[str] = None
    corrected_value: str = Field(..., min_length=1)
    reason: Optional[str] = Field(None, max_length=500)
    is_training_candidate: bool = True


class ReviewCorrectionResponse(BaseModel):
    id: int
    review_id: int
    document_id: int
    field_name: str
    original_value: Optional[str] = None
    corrected_value: str
    reason: Optional[str] = None
    reviewer_id: int
    reviewer_name: Optional[str] = None
    is_training_candidate: bool
    exported_to_dataset: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewHistoryItemResponse(BaseModel):
    id: int
    review_id: int
    document_id: int
    action: ReviewActionType
    actor_id: Optional[int] = None
    actor_name: Optional[str] = None
    previous_status: Optional[str] = None
    new_status: Optional[str] = None
    notes: Optional[str] = None
    details: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewAssignRequest(BaseModel):
    reviewer_id: Optional[int] = None
    self_assign: bool = False


class ReviewCommentRequest(BaseModel):
    comment: str = Field(..., min_length=1, max_length=2000)


class ReviewApproveRequest(BaseModel):
    comments: Optional[str] = Field(None, max_length=2000)
    resolution_notes: Optional[str] = Field(None, max_length=2000)


class ReviewRejectRequest(BaseModel):
    rejection_reason: str = Field(..., min_length=5, max_length=2000)
    comments: Optional[str] = Field(None, max_length=2000)


class ReviewDecisionRequest(BaseModel):
    comments: Optional[str] = None
    override_type: Optional[str] = None


class ReviewQueueStatsResponse(BaseModel):
    pending_count: int
    in_review_count: int
    approved_count: int
    rejected_count: int
    total_active: int
    critical_priority_count: int
    high_priority_count: int
    medium_priority_count: int
    low_priority_count: int
    avg_confidence: float
    corrections_count: int


class ReviewDetailResponse(BaseModel):
    review: ReviewQueueItemResponse
    document: Dict[str, Any]
    ocr_raw_text: Optional[str] = None
    classification: Optional[Dict[str, Any]] = None
    extraction: Optional[Dict[str, Any]] = None
    validation: Optional[Dict[str, Any]] = None
    corrections: List[ReviewCorrectionResponse] = Field(default_factory=list)
    history: List[ReviewHistoryItemResponse] = Field(default_factory=list)
    pii_detections: Optional[List[Dict[str, Any]]] = None

    model_config = ConfigDict(from_attributes=True)
