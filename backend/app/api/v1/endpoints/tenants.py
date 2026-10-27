from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.deps import get_current_user, require_roles
from app.models.user import User, UserRole
from app.services.tenant.service import tenant_service
from app.schemas.tenant import (
    TenantCreate,
    TenantUpdate,
    TenantResponse,
    TenantListResponse,
    TenantUsageMetrics,
    TenantSuspendRequest,
    TenantMembershipCreate,
    TenantMembershipResponse,
    SupportAccessRequest,
    SupportAccessSessionResponse,
    RetentionPurgeRequest,
    RetentionPurgeResponse,
)

router = APIRouter()


@router.get(
    "",
    response_model=TenantListResponse,
    summary="List all tenant organizations",
    description="Administrative listing of organizations with status, quotas, and profiles.",
)
def list_tenants(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    is_active: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> TenantListResponse:
    tenants, total = tenant_service.list_tenants(db, skip=skip, limit=limit, is_active=is_active)
    return TenantListResponse(
        items=[TenantResponse.model_validate(t) for t in tenants],
        total=total,
    )


@router.post(
    "",
    response_model=TenantResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Provision a new tenant organization",
    description="Creates a new logical tenant with default quotas and administrative mapping.",
)
def create_tenant(
    data: TenantCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> TenantResponse:
    try:
        tenant = tenant_service.provision_tenant(db, data, creator=current_user)
        return TenantResponse.model_validate(tenant)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/{tenant_identifier}",
    response_model=TenantResponse,
    summary="Get tenant organization details",
)
def get_tenant(
    tenant_identifier: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> TenantResponse:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization tenant '{tenant_identifier}' not found.",
        )
    return TenantResponse.model_validate(tenant)


@router.patch(
    "/{tenant_identifier}",
    response_model=TenantResponse,
    summary="Update tenant organization configuration",
)
def update_tenant(
    tenant_identifier: str,
    data: TenantUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> TenantResponse:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    updated = tenant_service.update_tenant(db, tenant, data)
    return TenantResponse.model_validate(updated)


@router.post(
    "/{tenant_identifier}/suspend",
    response_model=TenantResponse,
    summary="Suspend tenant organization",
)
def suspend_tenant(
    tenant_identifier: str,
    data: TenantSuspendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> TenantResponse:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    suspended = tenant_service.suspend_tenant(db, tenant, data.reason, current_user)
    return TenantResponse.model_validate(suspended)


@router.post(
    "/{tenant_identifier}/activate",
    response_model=TenantResponse,
    summary="Reactivate suspended tenant organization",
)
def activate_tenant(
    tenant_identifier: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> TenantResponse:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    activated = tenant_service.activate_tenant(db, tenant, current_user)
    return TenantResponse.model_validate(activated)


@router.get(
    "/{tenant_identifier}/usage",
    response_model=TenantUsageMetrics,
    summary="Get tenant usage metrics and resource quotas",
)
def get_tenant_usage(
    tenant_identifier: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> TenantUsageMetrics:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    return tenant_service.get_tenant_usage_metrics(db, tenant)


@router.get(
    "/{tenant_identifier}/members",
    response_model=List[TenantMembershipResponse],
    summary="List tenant organization members",
)
def list_tenant_members(
    tenant_identifier: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> List[TenantMembershipResponse]:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    results = tenant_service.list_tenant_members(db, tenant.tenant_id)
    return [
        TenantMembershipResponse(
            id=m.id,
            tenant_id=m.tenant_id,
            user_id=u.id,
            username=u.username,
            email=u.email,
            tenant_role=m.tenant_role,
            is_default=m.is_default,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m, u in results
    ]


@router.post(
    "/{tenant_identifier}/members",
    response_model=TenantMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add or update user membership in tenant",
)
def add_tenant_member(
    tenant_identifier: str,
    data: TenantMembershipCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> TenantMembershipResponse:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    try:
        membership = tenant_service.add_tenant_member(db, tenant, data)
        user = db.query(User).filter(User.id == membership.user_id).first()
        return TenantMembershipResponse(
            id=membership.id,
            tenant_id=membership.tenant_id,
            user_id=user.id,
            username=user.username,
            email=user.email,
            tenant_role=membership.tenant_role,
            is_default=membership.is_default,
            is_active=membership.is_active,
            created_at=membership.created_at,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.delete(
    "/{tenant_identifier}/members/{user_id}",
    summary="Remove user membership from tenant",
)
def remove_tenant_member(
    tenant_identifier: str,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    removed = tenant_service.remove_tenant_member(db, tenant.tenant_id, user_id)
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found.")
    return {"status": "success", "message": f"User {user_id} removed from tenant '{tenant.tenant_id}'."}


@router.post(
    "/{tenant_identifier}/support-access",
    response_model=SupportAccessSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Request audited emergency support access session",
    description="Allows Global Admin to access customer tenant data with mandatory justification and bounded expiry.",
)
def request_support_access(
    tenant_identifier: str,
    data: SupportAccessRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> SupportAccessSessionResponse:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    session = tenant_service.create_support_access_session(db, tenant, current_user, data)
    return SupportAccessSessionResponse(
        id=session.id,
        session_uuid=session.session_uuid,
        tenant_id=session.tenant_id,
        admin_user_id=current_user.id,
        admin_username=current_user.username,
        reason=session.reason,
        ticket_reference=session.ticket_reference,
        is_active=session.is_active,
        expires_at=session.expires_at,
        created_at=session.created_at,
    )


@router.delete(
    "/{tenant_identifier}/support-access/{session_uuid}",
    summary="Revoke audited emergency support access session",
)
def revoke_support_access(
    tenant_identifier: str,
    session_uuid: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
):
    revoked = tenant_service.revoke_support_access_session(db, session_uuid, current_user)
    if not revoked:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support session not found.")
    return {"status": "success", "message": f"Support access session '{session_uuid}' revoked."}


@router.post(
    "/{tenant_identifier}/retention/purge",
    response_model=RetentionPurgeResponse,
    summary="Trigger or dry-run tenant document retention purge",
)
def purge_retention_documents(
    tenant_identifier: str,
    data: RetentionPurgeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> RetentionPurgeResponse:
    tenant = tenant_service.get_tenant_by_id(db, tenant_identifier)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")
    return tenant_service.purge_expired_documents(db, tenant, dry_run=data.dry_run)
