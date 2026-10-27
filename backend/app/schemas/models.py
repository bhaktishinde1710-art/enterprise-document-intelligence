from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field


class ModelLifecycleState(str, Enum):
    CANDIDATE = "CANDIDATE"
    APPROVED = "APPROVED"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class ModelMetrics(BaseModel):
    accuracy: Optional[float] = None
    macro_precision: Optional[float] = None
    macro_recall: Optional[float] = None
    macro_f1: Optional[float] = None
    inference_latency_ms: Optional[float] = None
    per_class: Optional[Dict[str, Any]] = None


class ModelValidationCheck(BaseModel):
    check_name: str
    status: str  # "PASSED" | "FAILED"
    detail: Optional[str] = None


class ModelValidationResult(BaseModel):
    model_name: str
    version: str
    passed: bool
    checks: List[ModelValidationCheck]
    errors: List[str]
    latency_ms: Optional[float] = None


class ModelVersionResponse(BaseModel):
    model_name: str
    version: str
    lifecycle_state: ModelLifecycleState
    is_active: bool
    created_at: str
    run_id: Optional[str] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    metrics: Optional[ModelMetrics] = None
    metrics_available: bool
    dataset_version: Optional[str] = None
    dataset_note: Optional[str] = None
    tags: Dict[str, str] = Field(default_factory=dict)
    artifact_uri: Optional[str] = None
    validation_status: Optional[str] = None


class ModelSummaryResponse(BaseModel):
    model_name: str
    task_type: str
    description: str
    active_version: Optional[str] = None
    candidate_version: Optional[str] = None
    total_versions: int
    framework: str
    active_metrics: Optional[ModelMetrics] = None
    dataset_version: Optional[str] = None
    evaluation_disclaimer: str


class ModelListResponse(BaseModel):
    total: int
    models: List[ModelSummaryResponse]


class ModelVersionListResponse(BaseModel):
    model_name: str
    total_versions: int
    active_version: Optional[str] = None
    versions: List[ModelVersionResponse]


class ModelPromotionRequest(BaseModel):
    target_state: ModelLifecycleState = ModelLifecycleState.ACTIVE
    reason: Optional[str] = "Model verified and authorized for deployment"


class ModelRollbackRequest(BaseModel):
    target_version: str
    reason: Optional[str] = "Reverting to previous stable model version"


class ModelTrainRequest(BaseModel):
    dataset_version: Optional[str] = None
    c_parameter: Optional[float] = None
    max_features: Optional[int] = None
    description: Optional[str] = None
