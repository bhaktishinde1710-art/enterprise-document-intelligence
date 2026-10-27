from datetime import datetime, timezone
from typing import List, Optional
from pydantic import BaseModel, Field


class OCRTextElement(BaseModel):
    """Represents a single OCR text line or token with spatial and confidence data."""
    text: str = Field(..., description="Extracted textual content")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score from OCR engine")
    bbox: List[float] = Field(..., description="Bounding box [x1, y1, x2, y2] in pixel coordinates")
    polygon: Optional[List[List[float]]] = Field(
        default=None, description="Detailed 4-point polygon [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]"
    )
    page: int = Field(default=1, ge=1, description="1-indexed page number")


class OCRPageResult(BaseModel):
    """Represents OCR extraction results for a single document page."""
    page_number: int = Field(..., ge=1, description="1-indexed page number")
    width: int = Field(default=0, ge=0, description="Page width in pixels")
    height: int = Field(default=0, ge=0, description="Page height in pixels")
    elements: List[OCRTextElement] = Field(default_factory=list, description="Extracted text elements")
    page_text: str = Field(default="", description="Consolidated plain text for this page")
    average_confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="Average confidence of elements")
    processing_time_ms: float = Field(default=0.0, ge=0.0, description="Time taken to process page in ms")


class OCRDocumentResult(BaseModel):
    """Represents document-level OCR extraction results across all pages."""
    document_id: str = Field(..., description="Unique document ID (e.g. doc_...)")
    status: str = Field(..., description="Processing status (OCR_COMPLETED, OCR_FAILED)")
    full_text: str = Field(default="", description="Aggregated text across all document pages")
    page_count: int = Field(default=1, ge=1, description="Total pages processed")
    average_confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="Document-wide average confidence")
    processing_time_ms: float = Field(default=0.0, ge=0.0, description="Total OCR processing duration in ms")
    ocr_engine: str = Field(default="PaddleOCR", description="OCR engine identifier")
    ocr_engine_version: str = Field(default="3.7.0", description="OCR engine release version")
    pages: List[OCRPageResult] = Field(default_factory=list, description="Page-by-page results")
    elements_count: int = Field(default=0, ge=0, description="Total detected text elements")
    characters_count: int = Field(default=0, ge=0, description="Total characters extracted")
    pages_succeeded: int = Field(default=0, ge=0, description="Number of successfully processed pages")
    pages_failed: int = Field(default=0, ge=0, description="Number of failed pages")
    error_message: Optional[str] = Field(default=None, description="Error detail if processing failed")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc), description="Timestamp of OCR completion"
    )
