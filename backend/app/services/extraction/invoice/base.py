from datetime import date
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ExtractedFieldValue(BaseModel):
    """Encapsulates a single extracted entity with spatial provenance and confidence."""
    field_name: str
    value: Any
    raw_value: Optional[str] = None
    data_type: str = "string"  # "string", "date", "decimal", "currency"
    confidence: float = 0.5
    page_number: int = 1
    bounding_box: Optional[List[float]] = None  # [x1, y1, x2, y2]
    source_method: str = "heuristic"


class ExtractedLineItem(BaseModel):
    """Encapsulates an individual extracted invoice line item."""
    line_number: int = 1
    description: str
    quantity: float = 1.0
    unit_price: Optional[float] = None
    tax_rate: Optional[float] = None
    line_total: Optional[float] = None
    confidence: float = 0.8
    bounding_box: Optional[List[float]] = None


class InvoiceExtractionResult(BaseModel):
    """Comprehensive structured invoice extraction outcome."""
    document_id: str
    invoice_number: Optional[ExtractedFieldValue] = None
    vendor_name: Optional[ExtractedFieldValue] = None
    vendor_address: Optional[ExtractedFieldValue] = None
    customer_name: Optional[ExtractedFieldValue] = None
    customer_address: Optional[ExtractedFieldValue] = None
    invoice_date: Optional[ExtractedFieldValue] = None
    due_date: Optional[ExtractedFieldValue] = None
    subtotal: Optional[ExtractedFieldValue] = None
    tax_amount: Optional[ExtractedFieldValue] = None
    total_amount: Optional[ExtractedFieldValue] = None
    currency: Optional[ExtractedFieldValue] = None
    payment_terms: Optional[ExtractedFieldValue] = None
    line_items: List[ExtractedLineItem] = Field(default_factory=list)
    overall_confidence: float = 0.0
    field_confidences: Dict[str, float] = Field(default_factory=dict)
    requires_review: bool = False
    review_reasons: List[str] = Field(default_factory=list)
    processing_time_ms: float = 0.0
