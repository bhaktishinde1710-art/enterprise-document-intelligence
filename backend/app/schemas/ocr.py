from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class OCRTextElementResponse(BaseModel):
    """Extracted text element with bounding box and confidence score."""
    text: str = Field(..., description="Extracted textual line or word")
    confidence: float = Field(..., ge=0.0, le=1.0, description="OCR confidence score")
    bbox: List[float] = Field(..., description="Bounding box [x1, y1, x2, y2] in pixels")
    polygon: Optional[List[List[float]]] = Field(
        default=None, description="Detailed 4-point polygon [[x1, y1], [x2, y2], [x3, y3], [x4, y4]]"
    )
    page: int = Field(default=1, ge=1, description="Page index (1-based)")

    model_config = ConfigDict(from_attributes=True)


class OCRPageResponse(BaseModel):
    """Page-level OCR extraction result."""
    page_number: int = Field(..., ge=1, description="Page number (1-based)")
    width: int = Field(default=0, ge=0, description="Page width in pixels")
    height: int = Field(default=0, ge=0, description="Page height in pixels")
    elements: List[OCRTextElementResponse] = Field(default_factory=list)
    page_text: str = Field(default="", description="Aggregated text for this page")
    average_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    processing_time_ms: float = Field(default=0.0, ge=0.0)

    model_config = ConfigDict(from_attributes=True)


class OCRDocumentResponse(BaseModel):
    """Complete document-level OCR result with page and element hierarchies."""
    document_id: str = Field(..., description="Unique document ID (doc_...)")
    status: str = Field(..., description="OCR processing status (OCR_COMPLETED, OCR_FAILED, etc.)")
    full_text: str = Field(default="", description="Consolidated document text across all pages")
    page_count: int = Field(default=1, ge=1, description="Total pages processed")
    average_confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="Average OCR confidence")
    processing_time_ms: float = Field(default=0.0, ge=0.0, description="Total OCR processing time in ms")
    ocr_engine: str = Field(default="PaddleOCR", description="OCR engine identifier")
    ocr_engine_version: str = Field(default="2.9.1", description="OCR engine version")
    pages: List[OCRPageResponse] = Field(default_factory=list)
    elements_count: int = Field(default=0, ge=0, description="Total count of text bounding boxes detected")
    characters_count: int = Field(default=0, ge=0, description="Total count of characters extracted")
    pages_succeeded: int = Field(default=0, ge=0)
    pages_failed: int = Field(default=0, ge=0)
    error_message: Optional[str] = Field(default=None)
    created_at: datetime = Field(..., description="Timestamp of OCR completion")

    model_config = ConfigDict(from_attributes=True)
