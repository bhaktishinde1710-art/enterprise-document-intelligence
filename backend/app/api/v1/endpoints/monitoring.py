import logging
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.models.user import User, UserRole
from app.schemas.monitoring import (
    DriftReportResponse,
    DriftHistoryResponse,
    TriggerDriftCheckRequest,
    OperationalMetricsSummary,
)
from app.services.monitoring.service import monitoring_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/drift",
    response_model=DriftReportResponse,
    summary="Get comprehensive data and model drift report",
)
def get_drift_report(
    window_days: int = Query(7, ge=1, le=365, description="Rolling time window in days"),
    model_version: Optional[str] = Query(None, description="Optional target model version tag"),
    save_to_db: bool = Query(False, description="Whether to persist computed metrics and trigger alerts"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Computes statistical drift metrics across production inference records:
    - Prediction Drift (Document type PSI & Chi-Square, Classification confidence KS-test)
    - Input Data Drift (OCR quality score KS-test)
    - Operational Failures (Validation failures, Review escalation rate, Latency p95)
    - Model Performance (Measured strictly on human-verified ground-truth labels)
    
    Respects minimum sample size policy (N >= 30). Does not fabricate metrics.
    """
    try:
        return monitoring_service.generate_drift_report(
            db=db,
            window_days=window_days,
            model_version=model_version,
            save_to_db=save_to_db,
        )
    except Exception as exc:
        logger.error(f"Error computing drift report: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate drift report: {str(exc)}",
        )


@router.post(
    "/drift/calculate",
    response_model=DriftReportResponse,
    summary="Trigger on-demand drift calculation and persist alerts (Admin / Reviewer)",
)
def calculate_drift_on_demand(
    payload: TriggerDriftCheckRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
):
    """
    Triggers an immediate evaluation of drift metrics against the configured reference distribution.
    Persists findings to the drift_metrics table and raises in-app alerts if drift is detected.
    Does NOT auto-deploy or replace the active production model.
    """
    try:
        return monitoring_service.generate_drift_report(
            db=db,
            window_days=payload.window_days or 7,
            model_version=payload.model_version,
            save_to_db=payload.save_to_db if payload.save_to_db is not None else True,
        )
    except Exception as exc:
        logger.error(f"Error triggering on-demand drift calculation: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Drift calculation failed: {str(exc)}",
        )


@router.get(
    "/drift/history",
    response_model=DriftHistoryResponse,
    summary="Get historical recorded drift metrics and alerts",
)
def get_drift_history(
    limit: int = Query(50, ge=1, le=500),
    metric_name: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns time-series history of computed drift metrics and past alert triggers.
    """
    try:
        return monitoring_service.get_drift_history(db=db, limit=limit, metric_name=metric_name)
    except Exception as exc:
        logger.error(f"Error fetching drift history: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch drift history: {str(exc)}",
        )


@router.get(
    "/reference",
    summary="Get stored reference baseline distributions",
)
def get_reference_distributions(
    current_user: User = Depends(get_current_user),
):
    """
    Returns the baseline reference distributions associated with dataset version
    (v1.0.0-synthetic-base) and model version (v1.0.0).
    """
    try:
        return monitoring_service.get_reference_distributions()
    except Exception as exc:
        logger.error(f"Error fetching reference distributions: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch reference distributions: {str(exc)}",
        )


@router.get(
    "/metrics",
    response_model=OperationalMetricsSummary,
    summary="Get production operational and processing latency summary",
)
def get_operational_metrics(
    window_days: int = Query(7, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns system operational telemetry: OCR success rate, extraction success rate,
    validation pass rate, review escalation rate, and inference latency percentiles.
    """
    try:
        report = monitoring_service.generate_drift_report(
            db=db, window_days=window_days, save_to_db=False
        )
        return report.operational_metrics
    except Exception as exc:
        logger.error(f"Error fetching operational metrics: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch operational metrics: {str(exc)}",
        )
