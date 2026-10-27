import enum
from datetime import datetime
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field


class DriftStatus(str, enum.Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    DRIFT_DETECTED = "DRIFT_DETECTED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    NO_DATA = "NO_DATA"


class DriftCategory(str, enum.Enum):
    INPUT_DATA_DRIFT = "INPUT_DATA_DRIFT"
    PREDICTION_DRIFT = "PREDICTION_DRIFT"
    OPERATIONAL_FAILURE = "OPERATIONAL_FAILURE"
    PERFORMANCE_DEGRADATION = "PERFORMANCE_DEGRADATION"


class MetricDistributionPoint(BaseModel):
    label: str
    reference_prop: float
    target_prop: float
    reference_count: Optional[int] = None
    target_count: Optional[int] = None


class DriftMetricResult(BaseModel):
    metric_name: str
    metric_type: str  # PSI, KS_TEST, CHI_SQUARE, THRESHOLD
    category: DriftCategory
    status: DriftStatus
    calculated_value: Optional[float] = None
    threshold: float
    p_value: Optional[float] = None
    sample_count: int
    min_sample_size: int
    is_drift_detected: bool
    baseline_version: str
    target_window: str
    message: str
    distribution_comparison: Optional[List[MetricDistributionPoint]] = None
    details: Optional[Dict[str, Any]] = None


class OperationalMetricsSummary(BaseModel):
    total_documents_processed: int
    ocr_success_rate: float
    extraction_success_rate: float
    validation_pass_rate: float
    review_queue_rate: float
    avg_ocr_confidence: Optional[float] = None
    avg_classification_confidence: Optional[float] = None
    avg_inference_latency_ms: Optional[float] = None
    p95_inference_latency_ms: Optional[float] = None
    avg_ocr_latency_ms: Optional[float] = None


class PerformanceDegradationSummary(BaseModel):
    labeled_ground_truth_samples: int
    ground_truth_available: bool
    measured_accuracy: Optional[float] = None
    baseline_accuracy: float = 1.0
    accuracy_drop: Optional[float] = None
    explanation: str


class DriftReportResponse(BaseModel):
    window_days: int
    start_date: datetime
    end_date: datetime
    model_version: str
    dataset_version: str
    total_samples: int
    overall_drift_status: DriftStatus
    active_alerts_count: int
    operational_metrics: OperationalMetricsSummary
    metrics: List[DriftMetricResult]
    performance: PerformanceDegradationSummary
    reference_version_info: Dict[str, Any]


class DriftMetricItemResponse(BaseModel):
    id: int
    metric_name: str
    metric_type: str
    category: Optional[str] = None
    calculated_value: Optional[float] = None
    threshold: float
    p_value: Optional[float] = None
    status: str
    baseline_window: Optional[str] = None
    target_window: Optional[str] = None
    sample_count: int
    created_at: datetime

    class Config:
        from_attributes = True


class DriftHistoryResponse(BaseModel):
    total: int
    items: List[DriftMetricItemResponse]


class TriggerDriftCheckRequest(BaseModel):
    window_days: Optional[int] = 7
    save_to_db: Optional[bool] = True
    model_version: Optional[str] = None
