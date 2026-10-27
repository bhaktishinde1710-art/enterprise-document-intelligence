from datetime import datetime, timedelta, timezone
import logging
import uuid
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import func, select, or_

from app.models.tenant import Tenant, TenantMembership, SupportAccessSession, TenantPolicy
from app.models.document import Document
from app.models.user import User, UserRole
from app.models.audit import AuditLog
from app.schemas.tenant import (
    TenantCreate,
    TenantUpdate,
    TenantUsageMetrics,
    TenantMembershipCreate,
    SupportAccessRequest,
    RetentionPurgeResponse,
)

logger = logging.getLogger("enterprise_document_intelligence.tenant_service")


class TenantService:
    """
    Central service for SaaS tenant lifecycle management, usage tracking,
    membership administration, and audited support sessions.
    """

    def list_tenants(
        self,
        db: Session,
        skip: int = 0,
        limit: int = 50,
        is_active: Optional[bool] = None,
    ) -> Tuple[List[Tenant], int]:
        query = db.query(Tenant)
        if is_active is not None:
            query = query.filter(Tenant.is_active == is_active)
        total = query.count()
        tenants = query.order_by(Tenant.created_at.desc()).offset(skip).limit(limit).all()
        return tenants, total

    def get_tenant_by_id(self, db: Session, tenant_identifier: str) -> Optional[Tenant]:
        if tenant_identifier.isdigit():
            tenant = db.query(Tenant).filter(Tenant.id == int(tenant_identifier)).first()
            if tenant:
                return tenant
        return (
            db.query(Tenant)
            .filter(or_(Tenant.tenant_id == tenant_identifier, Tenant.slug == tenant_identifier))
            .first()
        )

    def provision_tenant(
        self,
        db: Session,
        data: TenantCreate,
        creator: Optional[User] = None,
    ) -> Tenant:
        # Check uniqueness of tenant_id and slug
        if db.query(Tenant).filter(Tenant.tenant_id == data.tenant_id).first():
            raise ValueError(f"Organization identifier '{data.tenant_id}' already exists.")
        if db.query(Tenant).filter(Tenant.slug == data.slug).first():
            raise ValueError(f"Organization slug '{data.slug}' already exists.")

        tenant = Tenant(
            tenant_id=data.tenant_id,
            name=data.name,
            slug=data.slug,
            deployment_profile=data.deployment_profile,
            is_active=True,
            is_suspended=False,
            max_users=data.max_users,
            max_documents_per_month=data.max_documents_per_month,
            max_storage_bytes=data.max_storage_bytes,
            rate_limit_per_minute=data.rate_limit_per_minute,
            data_retention_days=data.data_retention_days,
            settings=data.settings,
        )
        db.add(tenant)
        db.flush()

        # Assign initial admin membership if specified or creator
        admin_user_id = data.initial_admin_user_id
        if not admin_user_id and data.initial_admin_email:
            user = db.query(User).filter(User.email == data.initial_admin_email.lower()).first()
            if user:
                admin_user_id = user.id
        if not admin_user_id and creator:
            admin_user_id = creator.id

        if admin_user_id:
            membership = TenantMembership(
                tenant_id=tenant.tenant_id,
                user_id=admin_user_id,
                tenant_role="TENANT_ADMIN",
                is_default=True,
                is_active=True,
            )
            db.add(membership)

        db.commit()
        db.refresh(tenant)
        logger.info(f"Provisioned new organization tenant '{tenant.tenant_id}' ({tenant.name}).")
        return tenant

    def update_tenant(
        self,
        db: Session,
        tenant: Tenant,
        data: TenantUpdate,
    ) -> Tenant:
        if data.name is not None:
            tenant.name = data.name
        if data.max_users is not None:
            tenant.max_users = data.max_users
        if data.max_documents_per_month is not None:
            tenant.max_documents_per_month = data.max_documents_per_month
        if data.max_storage_bytes is not None:
            tenant.max_storage_bytes = data.max_storage_bytes
        if data.rate_limit_per_minute is not None:
            tenant.rate_limit_per_minute = data.rate_limit_per_minute
        if data.data_retention_days is not None:
            tenant.data_retention_days = data.data_retention_days
        if data.settings is not None:
            tenant.settings = data.settings
        if data.is_active is not None:
            tenant.is_active = data.is_active

        db.commit()
        db.refresh(tenant)
        return tenant

    def suspend_tenant(self, db: Session, tenant: Tenant, reason: str, actor: User) -> Tenant:
        tenant.is_suspended = True
        tenant.suspension_reason = reason
        db.commit()
        db.refresh(tenant)
        logger.warning(f"Tenant '{tenant.tenant_id}' suspended by {actor.username}: {reason}")
        return tenant

    def activate_tenant(self, db: Session, tenant: Tenant, actor: User) -> Tenant:
        tenant.is_suspended = False
        tenant.suspension_reason = None
        tenant.is_active = True
        db.commit()
        db.refresh(tenant)
        logger.info(f"Tenant '{tenant.tenant_id}' reactivated by {actor.username}.")
        return tenant

    def get_tenant_usage_metrics(self, db: Session, tenant: Tenant) -> TenantUsageMetrics:
        # 1. Total documents and storage bytes
        doc_stats = db.query(
            func.count(Document.id),
            func.coalesce(func.sum(Document.file_size_bytes), 0)
        ).filter(Document.tenant_id == tenant.tenant_id).first()

        total_docs = doc_stats[0] or 0
        total_storage = int(doc_stats[1] or 0)

        # 2. Monthly documents count (last 30 days)
        thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
        monthly_docs = db.query(func.count(Document.id)).filter(
            Document.tenant_id == tenant.tenant_id,
            Document.created_at >= thirty_days_ago
        ).scalar() or 0

        # 3. Active users count
        active_users = db.query(func.count(TenantMembership.id)).filter(
            TenantMembership.tenant_id == tenant.tenant_id,
            TenantMembership.is_active == True
        ).scalar() or 0

        storage_percent = 0.0
        if tenant.max_storage_bytes > 0:
            storage_percent = round((total_storage / tenant.max_storage_bytes) * 100, 2)

        return TenantUsageMetrics(
            tenant_id=tenant.tenant_id,
            tenant_name=tenant.name,
            total_documents_count=total_docs,
            monthly_documents_count=monthly_docs,
            max_documents_per_month=tenant.max_documents_per_month,
            total_storage_bytes=total_storage,
            max_storage_bytes=tenant.max_storage_bytes,
            storage_usage_percent=storage_percent,
            active_users_count=active_users,
            max_users=tenant.max_users,
            is_suspended=tenant.is_suspended,
            rate_limit_per_minute=tenant.rate_limit_per_minute,
            data_retention_days=tenant.data_retention_days,
        )

    def check_upload_quota(
        self,
        db: Session,
        tenant_id: str,
        incoming_file_size_bytes: int,
    ) -> Tuple[bool, Optional[str]]:
        """
        Validates whether the tenant has capacity for an incoming file upload.
        """
        tenant = db.query(Tenant).filter(Tenant.tenant_id == tenant_id).first()
        if not tenant:
            return True, None

        if tenant.is_suspended:
            return False, f"Organization '{tenant.name}' is suspended."

        # Check total storage limit
        current_storage = db.query(func.coalesce(func.sum(Document.file_size_bytes), 0)).filter(
            Document.tenant_id == tenant_id
        ).scalar() or 0

        if (current_storage + incoming_file_size_bytes) > tenant.max_storage_bytes:
            limit_mb = round(tenant.max_storage_bytes / (1024 * 1024), 1)
            return False, f"Organization storage quota exceeded (Limit: {limit_mb} MB)."

        # Check monthly document limit
        thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
        monthly_docs = db.query(func.count(Document.id)).filter(
            Document.tenant_id == tenant_id,
            Document.created_at >= thirty_days_ago
        ).scalar() or 0

        if monthly_docs >= tenant.max_documents_per_month:
            return False, f"Monthly document processing limit reached ({tenant.max_documents_per_month} docs)."

        return True, None

    def add_tenant_member(
        self,
        db: Session,
        tenant: Tenant,
        data: TenantMembershipCreate,
    ) -> TenantMembership:
        user_id = data.user_id
        if not user_id and data.username_or_email:
            identifier = data.username_or_email.strip().lower()
            user = db.query(User).filter(
                or_(User.email == identifier, User.username == data.username_or_email.strip())
            ).first()
            if not user:
                raise ValueError(f"User '{data.username_or_email}' does not exist.")
            user_id = user.id

        if not user_id:
            raise ValueError("Must provide user_id or username_or_email.")

        # Check capacity
        active_count = db.query(func.count(TenantMembership.id)).filter(
            TenantMembership.tenant_id == tenant.tenant_id,
            TenantMembership.is_active == True,
        ).scalar() or 0

        if active_count >= tenant.max_users:
            raise ValueError(f"Organization user seat limit reached ({tenant.max_users} users).")

        existing = db.query(TenantMembership).filter(
            TenantMembership.tenant_id == tenant.tenant_id,
            TenantMembership.user_id == user_id,
        ).first()

        if existing:
            existing.tenant_role = data.tenant_role
            existing.is_active = True
            existing.is_default = data.is_default
            db.commit()
            db.refresh(existing)
            return existing

        membership = TenantMembership(
            tenant_id=tenant.tenant_id,
            user_id=user_id,
            tenant_role=data.tenant_role,
            is_default=data.is_default,
            is_active=True,
        )
        db.add(membership)
        db.commit()
        db.refresh(membership)
        return membership

    def list_tenant_members(self, db: Session, tenant_id: str) -> List[Tuple[TenantMembership, User]]:
        results = (
            db.query(TenantMembership, User)
            .join(User, TenantMembership.user_id == User.id)
            .filter(TenantMembership.tenant_id == tenant_id)
            .all()
        )
        return results

    def remove_tenant_member(self, db: Session, tenant_id: str, user_id: int) -> bool:
        membership = db.query(TenantMembership).filter(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.user_id == user_id,
        ).first()
        if not membership:
            return False
        db.delete(membership)
        db.commit()
        return True

    def create_support_access_session(
        self,
        db: Session,
        tenant: Tenant,
        admin_user: User,
        data: SupportAccessRequest,
    ) -> SupportAccessSession:
        """
        Creates an emergency, audited support access session allowing a Global Admin
        to inspect customer tenant resources for a bounded duration.
        """
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=data.duration_minutes)
        session = SupportAccessSession(
            session_uuid=f"supp_{uuid.uuid4().hex[:16]}",
            tenant_id=tenant.tenant_id,
            admin_user_id=admin_user.id,
            reason=data.reason,
            ticket_reference=data.ticket_reference,
            authorized_by=admin_user.username,
            is_active=True,
            expires_at=expires_at,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        logger.warning(
            f"Support Access Session created: {session.session_uuid} for tenant '{tenant.tenant_id}' "
            f"by Admin '{admin_user.username}'. Expires: {expires_at.isoformat()}"
        )
        return session

    def revoke_support_access_session(
        self,
        db: Session,
        session_uuid: str,
        revoker: User,
    ) -> bool:
        session = db.query(SupportAccessSession).filter(
            SupportAccessSession.session_uuid == session_uuid
        ).first()
        if not session:
            return False
        session.is_active = False
        session.revoked_at = datetime.now(timezone.utc)
        session.revoked_by_user_id = revoker.id
        db.commit()
        logger.info(f"Support Access Session '{session_uuid}' revoked by {revoker.username}.")
        return True

    def purge_expired_documents(
        self,
        db: Session,
        tenant: Tenant,
        dry_run: bool = True,
    ) -> RetentionPurgeResponse:
        """
        Applies tenant-specific document retention policy, identifying or deleting
        documents that exceed data_retention_days.
        """
        if tenant.data_retention_days <= 0:
            return RetentionPurgeResponse(
                tenant_id=tenant.tenant_id,
                dry_run=dry_run,
                retention_threshold_days=0,
                cutoff_timestamp=datetime.now(timezone.utc),
                eligible_documents_count=0,
                purged_documents_count=0,
            )

        cutoff = datetime.now(timezone.utc) - timedelta(days=tenant.data_retention_days)
        eligible_query = db.query(Document).filter(
            Document.tenant_id == tenant.tenant_id,
            Document.created_at < cutoff,
        )
        count = eligible_query.count()

        purged = 0
        if not dry_run and count > 0:
            # Delete eligible documents (cascades to related details)
            docs = eligible_query.all()
            for d in docs:
                db.delete(d)
                purged += 1
            db.commit()
            logger.info(f"Purged {purged} documents older than {tenant.data_retention_days} days for tenant '{tenant.tenant_id}'.")

        return RetentionPurgeResponse(
            tenant_id=tenant.tenant_id,
            dry_run=dry_run,
            retention_threshold_days=tenant.data_retention_days,
            cutoff_timestamp=cutoff,
            eligible_documents_count=count,
            purged_documents_count=purged,
        )


tenant_service = TenantService()
