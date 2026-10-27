from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict
from app.models.pii import PIIType, PIIStatus


class PIIDetectionItemResponse(BaseModel):
    id: int
    document_id: int
    pii_type: PIIType
    original_text: Optional[str] = None
    redacted_text: str
    mask_preview: Optional[str] = None
    start_char: Optional[int] = None
    end_char: Optional[int] = None
    page_number: int = 1
    confidence: float
    is_redacted: bool
    status: PIIStatus
    detection_method: str
    bounding_box: Optional[List[float]] = None
    field_name: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PIIDetectionListResponse(BaseModel):
    document_id: str
    filename: str
    has_pii: bool
    pii_status: str
    total_detections: int
    by_type: Dict[str, int]
    by_status: Dict[str, int]
    redacted_file_available: bool
    redaction_verified: bool
    items: List[PIIDetectionItemResponse]


class PIIDetectRequest(BaseModel):
    min_confidence: Optional[float] = Field(0.50, ge=0.0, le=1.0)
    high_confidence: Optional[float] = Field(0.75, ge=0.0, le=1.0)


class PIIRedactRequest(BaseModel):
    custom_mask: Optional[str] = None


class PIIRedactedResponse(BaseModel):
    document_id: str
    original_filename: str
    redacted_filename: str
    is_fully_redacted: bool
    total_redactions: int
    redacted_text_preview: Optional[str] = None
    warnings: List[str] = []


class PIISanitizedPreviewResponse(BaseModel):
    document_id: str
    original_filename: str
    has_pii: bool
    pii_status: str
    is_fully_redacted: bool
    total_detections: int
    sanitized_text: str
    redacted_file_available: bool


class PIIDetectionUpdateRequest(BaseModel):
    status: Optional[PIIStatus] = None
    pii_type: Optional[PIIType] = None
    notes: Optional[str] = None


# Backward-compatible aliases
PIIDetectionResponse = PIIDetectionItemResponse
RedactionRequest = PIIRedactRequest
