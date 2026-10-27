from datetime import date
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.services.extraction.invoice.base import ExtractedFieldValue


class ExtractedFormFieldItem(BaseModel):
    """
    Encapsulates a single extracted structured form field with
    type deduction, explicit required-status, completion state,
    spatial coordinates, and confidence.
    """
    field_label: str
    field_value: Optional[str] = None
    raw_value: Optional[str] = None
    field_type: str = "text"  # text, email, phone, date, number, checkbox, address
    is_required: bool = False
    completion_status: str = "FILLED"  # FILLED, EMPTY, UNREADABLE, AMBIGUOUS
    confidence: float = 1.0
    page_number: int = 1
    bounding_box: Optional[List[float]] = None  # [ymin, xmin, ymax, xmax]
    extraction_method: str = "spatial_proximity"  # colon_delimiter, adjacent_line, checkbox_marker, etc.


class FormExtractionResult(BaseModel):
    """
    Comprehensive structured form intelligence extraction outcome.
    Stores high-level metadata, person & org identifiers, discrete structured fields,
    and granular completion analysis metrics.
    """
    document_id: str

    # Form Metadata
    form_name: Optional[ExtractedFieldValue] = None
    form_type: Optional[ExtractedFieldValue] = None
    form_number: Optional[ExtractedFieldValue] = None
    organization_name: Optional[ExtractedFieldValue] = None
    form_date: Optional[ExtractedFieldValue] = None
    submission_deadline: Optional[ExtractedFieldValue] = None
    reference_number: Optional[ExtractedFieldValue] = None

    # Person and Organization Fields
    person_name: Optional[ExtractedFieldValue] = None
    email: Optional[ExtractedFieldValue] = None
    phone: Optional[ExtractedFieldValue] = None
    address: Optional[ExtractedFieldValue] = None
    department: Optional[ExtractedFieldValue] = None
    designation: Optional[ExtractedFieldValue] = None

    # Structured Form Fields List
    structured_fields: List[ExtractedFormFieldItem] = Field(default_factory=list)

    # Completion Analysis & Verification
    completion_status: str = "COMPLETE"  # COMPLETE, INCOMPLETE, NEEDS_REVIEW, UNREADABLE
    overall_confidence: float = 0.0
    field_confidences: Dict[str, float] = Field(default_factory=dict)
    requires_review: bool = False
    review_reasons: List[str] = Field(default_factory=list)
    missing_fields: List[str] = Field(default_factory=list)
    unreadable_fields: List[str] = Field(default_factory=list)
    unmapped_fields: List[str] = Field(default_factory=list)
    extraction_warnings: List[str] = Field(default_factory=list)
    processing_time_ms: float = 0.0
