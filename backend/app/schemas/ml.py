from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class MLModelResponse(BaseModel):
    id: int
    name: str
    task_type: str
    description: Optional[str] = None
    active_version_id: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ModelVersionResponse(BaseModel):
    id: int
    model_id: int
    version_tag: str
    artifact_uri: str
    framework: str
    hyperparameters: Optional[str] = None
    metrics: Optional[str] = None
    is_production: bool
    approval_status: str
    approved_by_id: Optional[int] = None
    approved_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExperimentResponse(BaseModel):
    id: int
    experiment_name: str
    run_id: str
    model_id: Optional[int] = None
    dataset_version: Optional[str] = None
    parameters: Optional[str] = None
    metrics: Optional[str] = None
    status: str
    duration_seconds: Optional[float] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DriftMetricResponse(BaseModel):
    id: int
    metric_name: str
    metric_type: str
    calculated_value: float
    threshold: float
    status: str
    baseline_window: Optional[str] = None
    target_window: Optional[str] = None
    sample_count: int
    details: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
