from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class HyperparametersConfig(BaseModel):
    C: float = Field(default=1.0, ge=0.01, le=100.0, description="Inverse regularization strength")
    max_iter: int = Field(default=1000, ge=100, le=10000, description="Maximum iterations for solver")
    ngram_min: int = Field(default=1, ge=1, le=2)
    ngram_max: int = Field(default=2, ge=1, le=3)
    max_features: Optional[int] = Field(default=5000, ge=500, le=50000)


class TriggerRetrainingRequest(BaseModel):
    model_name: str = Field(default="document-classifier-tfidf-lr", description="Target model name")
    dataset_version: str = Field(default="v1.0.0-synthetic-base", description="DVC dataset version tag")
    include_review_corrections: bool = Field(default=True, description="Whether to include approved human review corrections")
    hyperparameters: Optional[HyperparametersConfig] = Field(default=None, description="Optional training hyperparameters")


class ApproveCandidateRequest(BaseModel):
    approval_notes: Optional[str] = Field(default=None, description="Governance justification / notes for promoting candidate")


class RejectCandidateRequest(BaseModel):
    rejection_reason: str = Field(..., min_length=3, description="Reason for rejecting candidate model")


class RollbackModelRequest(BaseModel):
    model_name: str = Field(default="document-classifier-tfidf-lr", description="Model name to rollback")
    target_version_tag: Optional[str] = Field(default=None, description="Specific previous version tag to restore, or auto-select previous")
    reason: str = Field(..., min_length=5, description="Governance audit reason for rolling back model")


class RetrainingJobResponse(BaseModel):
    id: int
    job_id: str
    model_name: str
    base_version_tag: str
    candidate_version_tag: Optional[str] = None
    dataset_version: str
    include_review_corrections: bool
    corrections_count: int
    status: str
    current_step: str
    parameters: Optional[Dict[str, Any]] = None
    validation_report: Optional[Dict[str, Any]] = None
    evaluation_metrics: Optional[Dict[str, Any]] = None
    baseline_comparison: Optional[Dict[str, Any]] = None
    acceptance_status: str
    approval_status: str
    approval_notes: Optional[str] = None
    rejection_reason: Optional[str] = None
    approved_by_id: Optional[int] = None
    approved_at: Optional[datetime] = None
    error_message: Optional[str] = None
    mlflow_run_id: Optional[str] = None
    duration_seconds: Optional[float] = None
    triggered_by_id: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class RetrainingJobListResponse(BaseModel):
    items: List[RetrainingJobResponse]
    total: int


class CorrectionsSummaryResponse(BaseModel):
    total_approved_corrections: int
    eligible_training_corrections: int
    by_document_type: Dict[str, int]
    by_field_name: Dict[str, int]
    sensitive_excluded_count: int
