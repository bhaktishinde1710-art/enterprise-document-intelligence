from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query, Path, status, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.deps import require_permissions, get_current_active_user
from app.core.rbac import Permission
from app.core.config import settings
from app.models.user import User, UserRole
from app.schemas.notification import (
    DeadlineListResponse,
    DeadlineSummaryResponse,
    DeadlineSettingsResponse,
    DeadlineSettingsUpdate,
)
from app.services.deadline.service import deadline_service
from app.services.deadline.scheduler import deadline_scheduler

router = APIRouter()


@router.get(
    "",
    response_model=DeadlineListResponse,
    summary="List Tracked Deadlines",
    description="Retrieves deadlines for invoices, contracts, forms, and notice periods with status classification.",
)
def list_deadlines(
    status: Optional[str] = Query(None, description="Filter by status: OVERDUE, UPCOMING, COMPLETED, UNCERTAIN, or ALL"),
    document_type: Optional[str] = Query(None, description="Filter by document type: invoice, contract, form, or all"),
    date_from: Optional[date] = Query(None, description="Earliest deadline date"),
    date_to: Optional[date] = Query(None, description="Latest deadline date"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=200, description="Page size"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DEADLINE_TRACKING)),
):
    return deadline_service.extract_deadlines(
        db=db,
        current_user=current_user,
        status_filter=status,
        document_type_filter=document_type,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/summary",
    response_model=DeadlineSummaryResponse,
    summary="Get Deadlines Summary Metrics",
    description="Calculates summary counts for overdue items, upcoming deadlines (7/30 days), completed, and uncertain items.",
)
def get_deadlines_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DEADLINE_TRACKING)),
):
    return deadline_service.get_deadlines_summary(db=db, current_user=current_user)


@router.post(
    "/check",
    summary="Trigger Manual Deadline & Reminder Scan",
    description="Manually triggers the deadline verification sweep and generates required in-app / email notifications.",
)
def trigger_deadline_check(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DEADLINE_TRACKING)),
):
    # Enforce role: Reviewer or Admin can trigger sweeps
    stats = deadline_service.check_and_dispatch_reminders(db=db, admin_or_system_user=current_user)
    return {
        "status": "success",
        "message": "Deadline check completed successfully",
        "stats": stats,
    }


@router.patch(
    "/{document_id}/complete",
    summary="Mark Deadline as Completed",
    description="Marks a document's deadline as completed / acknowledged.",
)
def mark_deadline_completed(
    document_id: str = Path(..., description="Document ID or string code"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.DEADLINE_TRACKING)),
):
    success = deadline_service.mark_deadline_completed(
        db=db,
        document_id=document_id,
        current_user=current_user,
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document with ID '{document_id}' not found or access denied",
        )
    return {"status": "success", "message": f"Deadline for document '{document_id}' marked as completed"}


@router.get(
    "/settings",
    response_model=DeadlineSettingsResponse,
    summary="Get Deadline & Reminder Settings",
    description="Returns active reminder intervals, email alert configuration, and scheduler telemetry.",
)
def get_deadline_settings(
    current_user: User = Depends(require_permissions(Permission.DEADLINE_TRACKING)),
):
    scheduler_status = deadline_scheduler.get_status()
    return DeadlineSettingsResponse(
        reminder_intervals=deadline_service.reminder_intervals,
        email_alerts_enabled=settings.ENABLE_EMAIL_ALERTS,
        scheduler_enabled=settings.ENABLE_DEADLINE_SCHEDULER,
        scheduler_interval_minutes=settings.DEADLINE_SCHEDULER_INTERVAL_MINUTES,
        scheduler_running=scheduler_status["is_running"],
        last_run_at=deadline_scheduler.last_run_at,
        next_run_at=deadline_scheduler.next_run_at,
    )


@router.put(
    "/settings",
    response_model=DeadlineSettingsResponse,
    summary="Update Deadline & Reminder Settings",
    description="Configures custom reminder intervals and email dispatching preferences.",
)
def update_deadline_settings(
    update: DeadlineSettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.SYSTEM_CONFIGURATION)),
):
    if update.reminder_intervals is not None:
        # Sort intervals descending
        sorted_intervals = sorted(list(set(update.reminder_intervals)), reverse=True)
        deadline_service.reminder_intervals = sorted_intervals

    if update.email_alerts_enabled is not None:
        settings.ENABLE_EMAIL_ALERTS = update.email_alerts_enabled

    from app.services.audit import audit_service, AuditEvent
    audit_service.log_event(
        db=db,
        action=AuditEvent.SYSTEM_CONFIGURATION_UPDATED,
        resource_type="system_settings",
        resource_id="deadline_settings",
        actor=current_user,
        outcome="SUCCESS",
        details={
            "reminder_intervals": deadline_service.reminder_intervals,
            "email_alerts_enabled": settings.ENABLE_EMAIL_ALERTS,
        },
    )

    scheduler_status = deadline_scheduler.get_status()
    return DeadlineSettingsResponse(
        reminder_intervals=deadline_service.reminder_intervals,
        email_alerts_enabled=settings.ENABLE_EMAIL_ALERTS,
        scheduler_enabled=settings.ENABLE_DEADLINE_SCHEDULER,
        scheduler_interval_minutes=settings.DEADLINE_SCHEDULER_INTERVAL_MINUTES,
        scheduler_running=scheduler_status["is_running"],
        last_run_at=deadline_scheduler.last_run_at,
        next_run_at=deadline_scheduler.next_run_at,
    )
