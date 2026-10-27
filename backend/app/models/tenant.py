from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Boolean,
    DateTime,
    Text,
    JSON,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database.base_class import Base


class Tenant(Base):
    """
    SaaS Organization / Tenant Model.
    Provides strict logical tenancy boundary, resource quotas, and lifecycle states.
    """
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    tenant_id = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, index=True, nullable=False)
    deployment_profile = Column(String(50), default="SAAS", nullable=False)  # SAAS or PRIVATE
    is_active = Column(Boolean, default=True, index=True, nullable=False)
    is_suspended = Column(Boolean, default=False, index=True, nullable=False)
    suspension_reason = Column(Text, nullable=True)
    max_users = Column(Integer, default=50, nullable=False)
    max_documents_per_month = Column(Integer, default=10000, nullable=False)
    max_storage_bytes = Column(BigInteger, default=53687091200, nullable=False)  # 50 GB default
    rate_limit_per_minute = Column(Integer, default=120, nullable=False)
    data_retention_days = Column(Integer, default=365, nullable=False)  # 0 = infinite
    settings = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    memberships = relationship("TenantMembership", back_populates="tenant", cascade="all, delete-orphan")
    policies = relationship("TenantPolicy", back_populates="tenant", cascade="all, delete-orphan")
    support_sessions = relationship("SupportAccessSession", back_populates="tenant", cascade="all, delete-orphan")


class TenantMembership(Base):
    """
    Associates users with tenants and defines their tenant-scoped authority.
    A user can belong to multiple tenants, with one marked as default.
    """
    __tablename__ = "tenant_memberships"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    tenant_id = Column(String(64), ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    tenant_role = Column(String(50), default="TENANT_MEMBER", nullable=False)  # TENANT_ADMIN, TENANT_REVIEWER, TENANT_MEMBER, TENANT_AUDITOR
    is_default = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_tenant_user_membership"),
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="memberships")
    user = relationship("User", foreign_keys=[user_id])


class SupportAccessSession(Base):
    """
    Audited, time-bounded emergency/maintenance access session for Global Admins
    to access customer tenant data. Prevents unauthorized global admin data peeking.
    """
    __tablename__ = "support_access_sessions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_uuid = Column(String(64), unique=True, index=True, nullable=False)
    tenant_id = Column(String(64), ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True, nullable=False)
    admin_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    reason = Column(Text, nullable=False)
    ticket_reference = Column(String(100), nullable=True)
    authorized_by = Column(String(150), nullable=True)
    is_active = Column(Boolean, default=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    tenant = relationship("Tenant", back_populates="support_sessions")
    admin_user = relationship("User", foreign_keys=[admin_user_id])
    revoked_by_user = relationship("User", foreign_keys=[revoked_by_user_id])


class TenantPolicy(Base):
    """
    Tenant-level policy definitions (retention rules, workflow configurations,
    security requirements, and custom AP thresholds).
    """
    __tablename__ = "tenant_policies"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    tenant_id = Column(String(64), ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True, nullable=False)
    policy_type = Column(String(50), nullable=False, index=True)  # WORKFLOW, RETENTION, SECURITY, INTEGRATION
    policy_data = Column(JSON, nullable=False, default=dict)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="policies")
