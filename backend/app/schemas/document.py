import json
from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, ConfigDict, field_validator
from app.models.document import DocumentStatus, DocumentType


class DocumentBase(BaseModel):
    filename: str
    original_filename: str
    file_type: str
    file_size_bytes: int


class DocumentVersionResponse(BaseModel):
    id: int
    document_id: int
    version_number: int
    change_summary: Optional[str] = None
    created_by_id: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ClassificationResponse(BaseModel):
    id: Optional[int] = None
    document_id: int
    predicted_type: DocumentType
    predicted_class: Optional[str] = None
    confidence: float
    model_name: Optional[str] = "document-classifier-tfidf-lr"
    model_version: str
    probabilities: Optional[Dict[str, float]] = None
    status: Optional[str] = "CLASSIFIED"
    is_overridden: bool = False
    override_type: Optional[str] = None
    inference_time_ms: Optional[float] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    @field_validator("probabilities", mode="before")
    @classmethod
    def parse_probabilities(cls, v):
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return {}
        return v


class DocumentResponse(DocumentBase):
    id: int
    document_id: str
    status: DocumentStatus
    uploader_id: Optional[int] = None
    ocr_page_count: int = 1
    ocr_confidence: Optional[float] = None
    ocr_raw_text: Optional[str] = None
    ocr_processing_time_ms: Optional[float] = None
    processing_latency_ms: Optional[float] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    classification: Optional[ClassificationResponse] = None

    model_config = ConfigDict(from_attributes=True)


class DocumentListResponse(BaseModel):
    items: List[DocumentResponse]
    total: int
    page: int
    page_size: int
    total_pages: int

    model_config = ConfigDict(from_attributes=True)
