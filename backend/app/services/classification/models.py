from typing import Dict, Optional
from pydantic import BaseModel, Field
from app.models.document import DocumentType


class ClassificationResult(BaseModel):
    """
    Standardized result contract returned by ML classification engines.
    """
    predicted_class: str = Field(..., description="Predicted class name (e.g. INVOICE, CONTRACT, FORM, UNKNOWN)")
    predicted_type: DocumentType = Field(..., description="Mapped DocumentType enum")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score between 0.0 and 1.0")
    probabilities: Dict[str, float] = Field(..., description="Calibrated probabilities per class")
    model_name: str = Field(..., description="Classification model name")
    model_version: str = Field(..., description="Classification model version")
    status: str = Field(..., description="CLASSIFIED, REVIEW_REQUIRED, or FAILED")
    inference_time_ms: float = Field(..., ge=0.0, description="Inference latency in milliseconds")
