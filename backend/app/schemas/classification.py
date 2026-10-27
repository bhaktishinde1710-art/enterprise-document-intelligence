import json
from datetime import datetime
from typing import Dict, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models.document import DocumentType


class ClassificationResponse(BaseModel):
    id: Optional[int] = None
    document_id: int
    predicted_class: Optional[str] = Field(default=None, description="Uppercase document class: INVOICE, CONTRACT, FORM, UNKNOWN")
    predicted_type: DocumentType = Field(..., description="DocumentType enum value")
    confidence: float = Field(..., description="Model confidence score (0.0 to 1.0)")
    probabilities: Optional[Dict[str, float]] = Field(default_factory=dict, description="Class probability distribution")
    model_name: str = Field(default="document-classifier-tfidf-lr", description="Name of the classification model")
    model_version: str = Field(..., description="Version of the classification model")
    status: str = Field(default="CLASSIFIED", description="Classification status: CLASSIFIED, REVIEW_REQUIRED, FAILED")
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
