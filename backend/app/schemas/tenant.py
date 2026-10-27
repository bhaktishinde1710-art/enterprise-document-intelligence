from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict, EmailStr


class TenantBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=100)
    deployment_profile: str = Field("SAAS", max_length=50)
    max_users: int = Field(50, ge=1)
    max_documents_per_month: int = Field(10000, ge=1)
    max_storage_bytes: int = Field(53687091200, ge=1048576)  # Min 1 MB
    rate_limit_per_minute: int = Field(120, ge=10)
    data_retention_days: int = Field(365, ge=0)
    settings: Dict[str, Any] = Field(default_factory=dict)


class TenantCreate(TenantBase):
    tenant_id: str = Field(..., min_length=3, max_length=64)
    initial_admin_user_id: Optional[int] = None
    initial_admin_email: Optional[EmailStr] = None


class TenantUpdate(BaseModel):
    name: Optional[str] = None
    max_users: Optional[int] = None
    max_documents_per_month: Optional[int] = None
    max_storage_bytes: Optional[int] = None
    rate_limit_per_minute: Optional[int] = None
    data_retention_days: Optional[int] = None
    settings: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None


class TenantSuspendRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class TenantResponse(TenantBase):
    id: int
    tenant_id: str
    is_active: bool
    is_suspended: bool
    suspension_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenantListResponse(BaseModel):
    items: List[TenantResponse]
    total: int


class TenantUsageMetrics(BaseModel):
    tenant_id: str
    tenant_name: str
    total_documents_count: int
    monthly_documents_count: int
    max_documents_per_month: int
    total_storage_bytes: int
    max_storage_bytes: int
    storage_usage_percent: float
    active_users_count: int
    max_users: int
    is_suspended: bool
    rate_limit_per_minute: int
    data_retention_days: int


class TenantMembershipCreate(BaseModel):
    user_id: Optional[int] = None
    username_or_email: Optional[str] = None
    tenant_role: str = Field("TENANT_MEMBER", description="TENANT_ADMIN, TENANT_REVIEWER, TENANT_MEMBER, TENANT_AUDITOR")
    is_default: bool = True


class TenantMembershipResponse(BaseModel):
    id: int
    tenant_id: str
    user_id: int
    username: str
    email: str
    tenant_role: str
    is_default: bool
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SupportAccessRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=500)
    ticket_reference: Optional[str] = Field(None, max_length=100)
    duration_minutes: int = Field(60, ge=5, le=480)  # Max 8 hours


class SupportAccessSessionResponse(BaseModel):
    id: int
    session_uuid: str
    tenant_id: str
    admin_user_id: int
    admin_username: str
    reason: str
    ticket_reference: Optional[str] = None
    is_active: bool
    expires_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RetentionPurgeRequest(BaseModel):
    dry_run: bool = True


class RetentionPurgeResponse(BaseModel):
    tenant_id: str
    dry_run: bool
    retention_threshold_days: int
    cutoff_timestamp: datetime
    eligible_documents_count: int
    purged_documents_count: int
