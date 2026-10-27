from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# -------------------------------------------------------------------------
# API KEY SCHEMAS
# -------------------------------------------------------------------------

class APIKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Descriptive identifier for this key")
    tenant_id: str = Field("default_tenant", description="Tenant isolation boundary")
    role: str = Field("SERVICE", description="Role identifier assigned to operations using this key")
    scopes: List[str] = Field(
        default=["document:read", "document:upload", "ap:review"],
        description="Allowed permission scopes",
    )
    expires_in_days: Optional[int] = Field(None, ge=1, le=365, description="Optional validity duration in days")


class APIKeyResponse(BaseModel):
    id: int
    name: str
    key_prefix: str
    tenant_id: str
    role: str
    scopes: List[str]
    is_active: bool
    expires_at: Optional[datetime]
    created_at: datetime
    last_used_at: Optional[datetime]

    model_config = {"from_attributes": True}


class APIKeyCreatedResponse(APIKeyResponse):
    raw_key: str = Field(..., description="Full secret API key. Displayed once upon creation.")


# -------------------------------------------------------------------------
# WEBHOOK SCHEMAS
# -------------------------------------------------------------------------

class WebhookSubscriptionCreateRequest(BaseModel):
    target_url: str = Field(..., description="HTTPS or HTTP endpoint to receive event payloads")
    event_types: List[str] = Field(
        ...,
        min_length=1,
        description="List of domain event names to subscribe to, or ['*'] for all events",
    )
    tenant_id: str = Field("default_tenant", description="Tenant isolation scope")
    description: Optional[str] = Field(None, max_length=255, description="Optional description")


class WebhookSubscriptionUpdateRequest(BaseModel):
    target_url: Optional[str] = None
    event_types: Optional[List[str]] = None
    is_active: Optional[bool] = None
    description: Optional[str] = None


class WebhookSubscriptionResponse(BaseModel):
    id: int
    subscription_uuid: str
    tenant_id: str
    target_url: str
    secret_key: str
    event_types: List[str]
    is_active: bool
    consecutive_failure_count: int
    max_consecutive_failures: int
    disabled_reason: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WebhookDeliveryAttemptResponse(BaseModel):
    id: int
    delivery_uuid: str
    subscription_id: int
    event_id: str
    event_type: str
    attempt_number: int
    status: str
    http_status_code: Optional[int] = None
    latency_ms: Optional[float] = None
    error_message: Optional[str] = None
    created_at: datetime
    request_payload: Optional[Dict[str, Any]] = None
    response_body_preview: Optional[str] = None

    model_config = {"from_attributes": True}


# -------------------------------------------------------------------------
# CONNECTOR SCHEMAS
# -------------------------------------------------------------------------

class ERPConnectorInfo(BaseModel):
    connector_id: str
    display_name: str
    is_mock: bool


class ERPSyncRequest(BaseModel):
    sync_type: str = Field("all", description="Entity type to synchronize ('vendors', 'purchase_orders', or 'all')")
    filters: Optional[Dict[str, Any]] = Field(None, description="Optional query or date filters for external ERP")


class ERPSyncResponse(BaseModel):
    connector_id: str
    tenant_id: str
    sync_type: str
    records_synced: int
    details: Dict[str, Any]
    synced_at: datetime = Field(default_factory=datetime.utcnow)
