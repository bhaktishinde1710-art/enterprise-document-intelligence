from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.document import Document


@dataclass
class ValidationRuleResult:
    """Represents the outcome of a single deterministic or heuristic validation rule."""
    rule_id: str
    validation_type: str
    message: str
    status: str  # PASS, WARNING, REVIEW_REQUIRED, ERROR
    severity: str  # LOW, MEDIUM, HIGH, CRITICAL
    field_name: Optional[str] = None
    affected_fields: List[str] = field(default_factory=list)
    observed_value: Optional[str] = None
    expected_value: Optional[str] = None
    evidence: Optional[str] = None
    rule_set_version: str = "1.0.0"
    requires_review: bool = False
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class ValidationExecutionResult:
    """Aggregates all evaluated rules for a document into a cohesive validation run."""
    document_id: str
    document_type: str
    overall_status: str  # PASS, WARNING, REVIEW_REQUIRED, ERROR
    rule_set_version: str
    total_rules: int
    passed_rules: int
    warning_rules: int
    review_required_rules: int
    error_rules: int
    requires_review: bool
    results: List[ValidationRuleResult] = field(default_factory=list)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class BaseValidator(ABC):
    """Abstract base class for document type validators."""

    RULE_SET_VERSION = "1.0.0"

    @abstractmethod
    def validate(self, doc: Document, db: Session) -> ValidationExecutionResult:
        """
        Executes domain validation checks on the given document and its extracted entities.
        Must not modify original OCR text or extracted source values.
        """
        pass

    def _compile_run_result(
        self,
        document_id: str,
        document_type: str,
        rule_results: List[ValidationRuleResult],
    ) -> ValidationExecutionResult:
        """Computes summary metrics and composite status across all executed rules."""
        total = len(rule_results)
        passed = sum(1 for r in rule_results if r.status == "PASS")
        warnings = sum(1 for r in rule_results if r.status == "WARNING")
        review_req = sum(1 for r in rule_results if r.status == "REVIEW_REQUIRED")
        errors = sum(1 for r in rule_results if r.status == "ERROR")

        # Determine overall status hierarchically: ERROR > REVIEW_REQUIRED > WARNING > PASS
        if errors > 0:
            overall_status = "ERROR"
        elif review_req > 0:
            overall_status = "REVIEW_REQUIRED"
        elif warnings > 0:
            overall_status = "WARNING"
        else:
            overall_status = "PASS"

        requires_review = (
            overall_status in ["ERROR", "REVIEW_REQUIRED", "WARNING"]
            or any(r.requires_review for r in rule_results)
        )

        return ValidationExecutionResult(
            document_id=document_id,
            document_type=document_type,
            overall_status=overall_status,
            rule_set_version=self.RULE_SET_VERSION,
            total_rules=total,
            passed_rules=passed,
            warning_rules=warnings,
            review_required_rules=review_req,
            error_rules=errors,
            requires_review=requires_review,
            results=rule_results,
        )
