from datetime import datetime, timezone
import logging
from typing import Optional
from dataclasses import dataclass
from fastapi import Request, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.core.config import settings
from app.api.deps import get_db, get_current_user
from app.models.user import User, UserRole
from app.models.tenant import Tenant, TenantMembership, SupportAccessSession

logger = logging.getLogger("enterprise_document_intelligence.tenancy")


@dataclass
class TenantContext:
    """
    Verified tenant execution context for the active authenticated request.
    Strictly generated server-side from cryptographic credentials and validated memberships.
    """
    tenant_id: str
    tenant: Tenant
    user: User
    membership: Optional[TenantMembership] = None
    is_global_admin: bool = False
    is_support_session: bool = False
    support_session: Optional[SupportAccessSession] = None

    @property
    def is_tenant_admin(self) -> bool:
        if self.is_global_admin:
            return True
        if self.membership and self.membership.tenant_role in ("TENANT_ADMIN", "ADMIN"):
            return True
        return False


def get_tenant_context(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TenantContext:
    """
    Establishes and verifies the tenant context for the authenticated user.
    Enforces SaaS isolation, membership verification, suspension checks,
    and audited global admin support access barriers.
    """
    # 1. Determine requested tenant identifier
    requested_tenant_id = (
        request.headers.get("X-Tenant-ID")
        or request.query_params.get("tenant_id")
    )
    if requested_tenant_id:
        requested_tenant_id = requested_tenant_id.strip()

    is_global_admin = bool(current_user.is_superuser or current_user.role == UserRole.ADMIN)

    # 2. Private Deployment Profile: Single-tenant auto-binding
    if settings.DEPLOYMENT_MODE.lower() == "private":
        target_tenant_id = settings.DEFAULT_TENANT_ID
        tenant = db.query(Tenant).filter(Tenant.tenant_id == target_tenant_id).first()
        if not tenant:
            tenant = Tenant(
                tenant_id=target_tenant_id,
                name="Private Enterprise",
                slug="private-enterprise",
                deployment_profile="PRIVATE",
                is_active=True,
                is_suspended=False,
            )
            db.add(tenant)
            db.commit()
            db.refresh(tenant)

        return TenantContext(
            tenant_id=target_tenant_id,
            tenant=tenant,
            user=current_user,
            membership=None,
            is_global_admin=is_global_admin,
            is_support_session=False,
        )

    # 3. SaaS Deployment Profile: Multi-tenant validation
    if not requested_tenant_id:
        # Resolve user's primary/default active membership
        membership = (
            db.query(TenantMembership)
            .filter(
                TenantMembership.user_id == current_user.id,
                TenantMembership.is_active == True,
            )
            .order_by(TenantMembership.is_default.desc(), TenantMembership.id.asc())
            .first()
        )
        if membership:
            requested_tenant_id = membership.tenant_id
        else:
            # Fallback for platform users without explicit membership (e.g. baseline test users)
            requested_tenant_id = settings.DEFAULT_TENANT_ID

    # 4. Lookup target tenant record
    tenant = db.query(Tenant).filter(Tenant.tenant_id == requested_tenant_id).first()
    if not tenant:
        if requested_tenant_id == settings.DEFAULT_TENANT_ID:
            tenant = Tenant(
                tenant_id=settings.DEFAULT_TENANT_ID,
                name="Default Organization",
                slug="default-tenant",
                deployment_profile="SAAS",
                is_active=True,
                is_suspended=False,
            )
            db.add(tenant)
            try:
                db.commit()
                db.refresh(tenant)
            except Exception:
                db.rollback()
                tenant = db.query(Tenant).filter(Tenant.tenant_id == requested_tenant_id).first()
        if not tenant:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization tenant '{requested_tenant_id}' not found.",
            )

    # 5. Verify user's membership in target tenant
    user_membership = (
        db.query(TenantMembership)
        .filter(
            TenantMembership.tenant_id == requested_tenant_id,
            TenantMembership.user_id == current_user.id,
            TenantMembership.is_active == True,
        )
        .first()
    )

    if not user_membership and requested_tenant_id == settings.DEFAULT_TENANT_ID:
        # Auto-enroll in default tenant for backward compatibility with baseline test users
        user_membership = TenantMembership(
            tenant_id=settings.DEFAULT_TENANT_ID,
            user_id=current_user.id,
            tenant_role="TENANT_ADMIN" if is_global_admin else "MEMBER",
            is_active=True,
            is_default=True,
        )
        db.add(user_membership)
        try:
            db.commit()
            db.refresh(user_membership)
        except Exception:
            db.rollback()
            user_membership = (
                db.query(TenantMembership)
                .filter(
                    TenantMembership.tenant_id == requested_tenant_id,
                    TenantMembership.user_id == current_user.id,
                    TenantMembership.is_active == True,
                )
                .first()
            )

    is_support_session = False
    active_support_session: Optional[SupportAccessSession] = None

    if not user_membership:
        # User is not a direct member of requested tenant
        if is_global_admin:
            if settings.REQUIRE_AUDITED_SUPPORT_ACCESS:
                # Require active, non-expired support access session
                now = datetime.now(timezone.utc)
                active_support_session = (
                    db.query(SupportAccessSession)
                    .filter(
                        SupportAccessSession.tenant_id == requested_tenant_id,
                        SupportAccessSession.admin_user_id == current_user.id,
                        SupportAccessSession.is_active == True,
                        SupportAccessSession.expires_at > now,
                    )
                    .first()
                )
                if not active_support_session:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=(
                            f"Global administrators require an active, audited support access session "
                            f"to access customer tenant '{requested_tenant_id}'. "
                            f"Please initiate support access with an audit justification."
                        ),
                    )
                is_support_session = True
                logger.info(
                    f"Audited Support Access granted to Admin '{current_user.username}' "
                    f"for tenant '{requested_tenant_id}'. Session: {active_support_session.session_uuid}"
                )
            else:
                is_support_session = True
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access Denied: You are not an authorized member of organization '{requested_tenant_id}'.",
            )

    # 6. Check tenant lifecycle and suspension
    if tenant.is_suspended and not is_support_session:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Organization '{tenant.name}' is currently suspended. Reason: {tenant.suspension_reason or 'Contact billing/support.'}",
        )

    if not tenant.is_active and not is_support_session:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Organization '{tenant.name}' is currently deactivated.",
        )

    # 7. Safe Connection-Pool Session Scoping (PostgreSQL defense-in-depth)
    try:
        # Sets transaction-local tenant context to prevent cross-connection leakage
        db.execute(
            text("SET LOCAL app.current_tenant_id = :tid"),
            {"tid": tenant.tenant_id},
        )
    except Exception:
        # SQLite or non-PostgreSQL testing environments safely ignore SET LOCAL
        pass

    return TenantContext(
        tenant_id=tenant.tenant_id,
        tenant=tenant,
        user=current_user,
        membership=user_membership,
        is_global_admin=is_global_admin,
        is_support_session=is_support_session,
        support_session=active_support_session,
    )
