import json
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database.session import get_db
from app.models.retraining import RetrainingJob
from app.models.user import User, UserRole
from app.schemas.retraining import (
    ApproveCandidateRequest,
    CorrectionsSummaryResponse,
    RejectCandidateRequest,
    RetrainingJobListResponse,
    RetrainingJobResponse,
    RollbackModelRequest,
    TriggerRetrainingRequest,
)
from app.services.retraining.service import RetrainingManager, RetrainingService

logger = logging.getLogger(__name__)

router = APIRouter()
retraining_service = RetrainingService()
retraining_manager = RetrainingManager.get_instance()


def format_job_response(job: RetrainingJob) -> RetrainingJobResponse:
    def parse_json(val: Optional[str]):
        if not val:
            return None
        try:
            return json.loads(val)
        except Exception:
            return None

    return RetrainingJobResponse(
        id=job.id,
        job_id=job.job_id,
        model_name=job.model_name,
        base_version_tag=job.base_version_tag,
        candidate_version_tag=job.candidate_version_tag,
        dataset_version=job.dataset_version,
        include_review_corrections=job.include_review_corrections,
        corrections_count=job.corrections_count,
        status=job.status,
        current_step=job.current_step,
        parameters=parse_json(job.parameters),
        validation_report=parse_json(job.validation_report),
        evaluation_metrics=parse_json(job.evaluation_metrics),
        baseline_comparison=parse_json(job.baseline_comparison),
        acceptance_status=job.acceptance_status,
        approval_status=job.approval_status,
        approval_notes=job.approval_notes,
        rejection_reason=job.rejection_reason,
        approved_by_id=job.approved_by_id,
        approved_at=job.approved_at,
        error_message=job.error_message,
        mlflow_run_id=job.mlflow_run_id,
        duration_seconds=job.duration_seconds,
        triggered_by_id=job.triggered_by_id,
        created_at=job.created_at,
        updated_at=getattr(job, "updated_at", None),
        completed_at=getattr(job, "completed_at", None),
    )


@router.post(
    "/trigger",
    response_model=RetrainingJobResponse,
    summary="Trigger controlled model retraining pipeline",
)
def trigger_retraining(
    payload: TriggerRetrainingRequest,
    sync: bool = Query(default=False, description="Whether to run pipeline synchronously (useful for verification/tests)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """
    Triggers a controlled retraining job with pre-training validation,
    incorporation of reviewed human corrections, MLflow tracking, and objective baseline evaluation.
    Rejects concurrent runs with 409 Conflict.
    """
    job = retraining_manager.trigger_retraining(
        db=db,
        user=current_user,
        request=payload,
        sync=sync,
    )
    return format_job_response(job)


@router.get(
    "/jobs",
    response_model=RetrainingJobListResponse,
    summary="List all retraining jobs with status filtering",
)
def list_retraining_jobs(
    status_filter: Optional[str] = Query(default=None, alias="status", description="Filter by job status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(RetrainingJob)
    if status_filter:
        query = query.where(RetrainingJob.status == status_filter.upper())

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    jobs = db.execute(
        query.order_by(desc(RetrainingJob.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    return RetrainingJobListResponse(
        total=total,
        items=[format_job_response(j) for j in jobs],
    )


@router.get(
    "/jobs/{job_id}",
    response_model=RetrainingJobResponse,
    summary="Get detailed retraining job status, metrics, and comparisons",
)
def get_retraining_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.execute(
        select(RetrainingJob).where(RetrainingJob.job_id == job_id)
    ).scalar_one_or_none()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Retraining job '{job_id}' not found.",
        )
    return format_job_response(job)


@router.get(
    "/corrections-summary",
    response_model=CorrectionsSummaryResponse,
    summary="Summary of reviewed human corrections eligible for retraining",
)
def get_corrections_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Summarizes approved human review corrections eligible for dataset integration,
    and identifies excluded sensitive or PII-laden records.
    """
    return retraining_service.get_corrections_summary(db)


@router.post(
    "/jobs/{job_id}/approve",
    response_model=RetrainingJobResponse,
    summary="Admin approval gate to promote candidate model to production",
)
def approve_candidate(
    job_id: str,
    payload: Optional[ApproveCandidateRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """
    Requires ADMIN role.
    Explicit human approval gate required by non-auto-deploy policy.
    Promotes candidate model to ACTIVE in the registry and hot-reloads runtime inference.
    """
    notes = payload.approval_notes if payload else None
    job = retraining_service.approve_candidate_job(
        db=db,
        job_id=job_id,
        user=current_user,
        approval_notes=notes,
    )
    return format_job_response(job)


@router.post(
    "/jobs/{job_id}/reject",
    response_model=RetrainingJobResponse,
    summary="Admin rejection gate to reject candidate model",
)
def reject_candidate(
    job_id: str,
    payload: RejectCandidateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """
    Requires ADMIN role.
    Rejects the retrained candidate model and archives its version in the registry.
    """
    job = retraining_service.reject_candidate_job(
        db=db,
        job_id=job_id,
        user=current_user,
        rejection_reason=payload.rejection_reason,
    )
    return format_job_response(job)


@router.post(
    "/rollback",
    summary="Rollback production model to previous approved version",
)
def rollback_model(
    payload: RollbackModelRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    """
    Requires ADMIN role.
    Reverts active model serving to target or previous approved version with audit logging.
    """
    return retraining_service.rollback_model(
        db=db,
        user=current_user,
        request=payload,
    )
