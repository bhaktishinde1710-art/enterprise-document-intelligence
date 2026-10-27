from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field
from app.models.validation import ValidationStatus


class ValidationResultItemResponse(BaseModel):
    id: Optional[int] = None
    rule_id: str
    validation_type: str
    field_name: Optional[str] = None
    affected_fields: List[str] = Field(default_factory=list)
    status: str
    severity: str
    message: str
    observed_value: Optional[str] = None
    expected_value: Optional[str] = None
    evidence: Optional[str] = None
    rule_set_version: str = "1.0.0"
    requires_review: bool = False
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ValidationResultResponse(BaseModel):
    id: int
    document_id: int
    status: ValidationStatus
    validation_type: str
    field_name: Optional[str] = None
    message: str
    severity: str
    is_resolved: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ValidationRunResponse(BaseModel):
    run_id: str
    document_id: str
    document_type: str
    overall_status: str
    rule_set_version: str = "1.0.0"
    total_rules: int
    passed_rules: int
    warning_rules: int
    review_required_rules: int
    error_rules: int
    requires_review: bool
    results: List[ValidationResultItemResponse] = Field(default_factory=list)
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ValidationHistoryResponse(BaseModel):
    document_id: str
    total_runs: int
    runs: List[ValidationRunResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
