from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query, Path, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.deps import require_permissions, get_current_user
from app.core.tenant import get_tenant_context, TenantContext
from app.core.rbac import Permission
from app.models.user import User
from app.models.audit import AuditLog
from app.schemas.audit import AuditLogResponse, AuditLogListResponse, AuditLogSummaryResponse
from app.services.audit.service import audit_service

router = APIRouter()


@router.get(
    "",
    response_model=AuditLogListResponse,
    summary="List Audit Logs",
    description="Retrieves a paginated list of immutable compliance audit events with granular filters.",
)
def list_audit_logs(
    actor_id: Optional[int] = Query(None, description="Filter by user ID of the actor"),
    actor_username: Optional[str] = Query(None, description="Filter by actor username"),
    action: Optional[str] = Query(None, description="Filter by event action (e.g., USER_LOGIN, DOCUMENT_UPLOADED)"),
    resource_type: Optional[str] = Query(None, description="Filter by resource type (e.g., document, user, review)"),
    resource_id: Optional[str] = Query(None, description="Filter by resource ID"),
    outcome: Optional[str] = Query(None, description="Filter by outcome (SUCCESS, FAILURE, DENIED, ERROR)"),
    correlation_id: Optional[str] = Query(None, description="Filter by request or correlation ID"),
    date_from: Optional[datetime] = Query(None, description="Filter events after UTC datetime"),
    date_to: Optional[datetime] = Query(None, description="Filter events before UTC datetime"),
    search: Optional[str] = Query(None, description="Search keyword in action, resource, or details"),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(50, ge=1, le=200, description="Items per page"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AUDIT_LOG_VIEW)),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    return audit_service.list_audit_logs(
        db=db,
        actor_id=actor_id,
        actor_username=actor_username,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        correlation_id=correlation_id,
        date_from=date_from,
        date_to=date_to,
        search=search,
        page=page,
        page_size=page_size,
        tenant_id=tenant_context.tenant_id,
    )


@router.get(
    "/summary",
    response_model=AuditLogSummaryResponse,
    summary="Get Audit Log Summary Metrics",
    description="Aggregates high-level compliance telemetry across outcomes, failure counts, and top actions.",
)
def get_audit_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AUDIT_LOG_VIEW)),
):
    return audit_service.get_audit_summary(db=db)


@router.get(
    "/{id}",
    response_model=AuditLogResponse,
    summary="Get Specific Audit Log",
    description="Retrieves a single compliance audit record by its unique database ID.",
)
def get_audit_log_by_id(
    id: int = Path(..., description="Audit log ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AUDIT_LOG_VIEW)),
    tenant_context: TenantContext = Depends(get_tenant_context),
):
    log_entry = db.query(AuditLog).filter(AuditLog.id == id).first()
    if not log_entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit log entry with ID '{id}' was not found",
        )

    if hasattr(log_entry, "tenant_id") and log_entry.tenant_id:
        if log_entry.tenant_id != tenant_context.tenant_id and not tenant_context.is_support_session:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access Denied: Audit log entry belongs to another organization.",
            )

    username = log_entry.actor_username
    if not username and log_entry.user:
        username = log_entry.user.username

    return AuditLogResponse(
        id=log_entry.id,
        user_id=log_entry.user_id,
        actor_username=username,
        action=log_entry.action,
        resource_type=log_entry.resource_type,
        resource_id=log_entry.resource_id,
        outcome=log_entry.outcome,
        correlation_id=log_entry.correlation_id,
        details=log_entry.details,
        ip_address=log_entry.ip_address,
        user_agent=log_entry.user_agent,
        timestamp=log_entry.timestamp,
    )


@router.delete(
    "/{id}",
    summary="Delete Audit Log (Disallowed)",
    description="Compliance audit logs are strictly append-only and cannot be deleted.",
)
def delete_audit_log_disallowed(
    id: int = Path(...),
    current_user: User = Depends(get_current_user),
):
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail="Compliance audit logs are append-only. Deletion is strictly prohibited by security policy.",
    )


@router.put(
    "/{id}",
    summary="Update Audit Log (Disallowed)",
    description="Compliance audit logs are strictly append-only and cannot be modified.",
)
def update_audit_log_disallowed(
    id: int = Path(...),
    current_user: User = Depends(get_current_user),
):
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail="Compliance audit logs are append-only. Modification is strictly prohibited by security policy.",
    )
