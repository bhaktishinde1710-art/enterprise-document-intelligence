import uuid
import json
from datetime import datetime
from typing import List, Optional, Dict, Any
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Header,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy.orm import Session
from sqlalchemy import select, desc

from app.api.deps import (
    get_current_active_user,
    get_db,
    require_permissions,
    require_roles,
)
from app.core.rbac import Permission
from app.models.user import User, UserRole
from app.models.integration import (
    APIKey,
    WebhookSubscription,
    WebhookDeliveryAttempt,
)
from app.schemas.integration import (
    APIKeyCreateRequest,
    APIKeyResponse,
    APIKeyCreatedResponse,
    WebhookSubscriptionCreateRequest,
    WebhookSubscriptionUpdateRequest,
    WebhookSubscriptionResponse,
    WebhookDeliveryAttemptResponse,
    ERPConnectorInfo,
    ERPSyncRequest,
    ERPSyncResponse,
)
from app.services.integrations.security import (
    SSRFValidator,
    HMACSigner,
    SSRFProtectionError,
    replay_guard,
)
from app.services.integrations.idempotency import (
    IdempotencyService,
    IdempotencyConflictError,
)
from app.services.integrations.rate_limiter import integration_rate_limiter
from app.services.integrations.api_key_service import APIKeyService
from app.services.integrations.webhook_service import WebhookService
from app.services.integrations.connectors.registry import connector_registry
from app.services.integrations.connectors.base import ERPConnectorError
import logging

logger = logging.getLogger("enterprise_document_intelligence.integrations_api")
router = APIRouter()


def apply_api_standards(
    request: Request,
    response: Response,
    tenant_id: str = "default_tenant",
) -> str:
    """
    Enforces standardized correlation ID tracking and rate limits across integration endpoints.
    Sets X-Correlation-ID and X-RateLimit-* response headers.
    """
    correlation_id = (
        request.headers.get("X-Correlation-ID")
        or request.headers.get("X-Request-ID")
        or f"req_{uuid.uuid4().hex[:16]}"
    )
    response.headers["X-Correlation-ID"] = correlation_id
    response.headers["X-Request-ID"] = correlation_id

    # Rate limiting
    client_ip = request.client.host if request.client else "127.0.0.1"
    rate_key = f"{tenant_id}:{client_ip}"
    allowed, remaining, reset_secs = integration_rate_limiter.check_rate_limit(rate_key, limit=120)

    response.headers["X-RateLimit-Limit"] = "120"
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    response.headers["X-RateLimit-Reset"] = str(reset_secs)

    if not allowed:
        response.headers["Retry-After"] = str(reset_secs)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Maximum 120 requests per minute allowed. Retry in {reset_secs} seconds.",
            headers={"Retry-After": str(reset_secs)},
        )

    return correlation_id


# -------------------------------------------------------------------------
# 1. INTEGRATION GATEWAY & HEALTH STATUS
# -------------------------------------------------------------------------

@router.get(
    "/status",
    summary="Integration Gateway & Connector Health Status",
)
def get_integration_status(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> Dict[str, Any]:
    """Returns integration layer telemetry, connector registry, and active webhook metrics."""
    apply_api_standards(request, response, tenant_id="default_tenant")

    connectors = connector_registry.list_connectors()
    active_webhooks = db.execute(
        select(WebhookSubscription).where(WebhookSubscription.is_active == True)
    ).scalars().all()

    return {
        "status": "operational",
        "api_version": "v1",
        "supported_protocols": ["REST", "Webhooks", "HMAC-SHA256", "ERP-Connectors"],
        "rate_limiting": {"limit_per_minute": 120, "window_seconds": 60},
        "idempotency_enabled": True,
        "ssrf_protection_enabled": True,
        "registered_connectors": connectors,
        "active_webhook_subscriptions_count": len(active_webhooks),
    }


# -------------------------------------------------------------------------
# 2. API KEY MANAGEMENT
# -------------------------------------------------------------------------

@router.post(
    "/api-keys",
    response_model=APIKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate API Key for System-to-System Integration",
)
def create_api_key(
    payload: APIKeyCreateRequest,
    request: Request,
    response: Response,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> Any:
    apply_api_standards(request, response, tenant_id=payload.tenant_id)

    # Check idempotency
    if idempotency_key:
        try:
            cached = IdempotencyService.check_idempotency(
                db=db,
                key=idempotency_key,
                tenant_id=payload.tenant_id,
                path=request.url.path,
                method=request.method,
                payload=payload.model_dump(),
            )
            if cached:
                cached_status, cached_headers, cached_body = cached
                response.status_code = cached_status
                response.headers["Idempotent-Replayed"] = "true"
                return json.loads(cached_body)
        except IdempotencyConflictError as err:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err))

    record, raw_key = APIKeyService.create_api_key(
        db=db,
        name=payload.name,
        tenant_id=payload.tenant_id,
        role=payload.role,
        scopes=payload.scopes,
        expires_in_days=payload.expires_in_days,
        created_by_user_id=current_user.id,
    )

    result_data = {
        "id": record.id,
        "name": record.name,
        "key_prefix": record.key_prefix,
        "tenant_id": record.tenant_id,
        "role": record.role,
        "scopes": record.scopes,
        "is_active": record.is_active,
        "expires_at": record.expires_at.isoformat() if record.expires_at else None,
        "created_at": record.created_at.isoformat(),
        "last_used_at": record.last_used_at.isoformat() if record.last_used_at else None,
        "raw_key": raw_key,
    }

    if idempotency_key:
        IdempotencyService.record_response(
            db=db,
            key=idempotency_key,
            tenant_id=payload.tenant_id,
            path=request.url.path,
            method=request.method,
            payload=payload.model_dump(),
            status_code=status.HTTP_201_CREATED,
            body=json.dumps(result_data),
        )

    return result_data


@router.get(
    "/api-keys",
    response_model=List[APIKeyResponse],
    summary="List API Keys for Tenant",
)
def list_api_keys(
    request: Request,
    response: Response,
    tenant_id: str = Query("default_tenant"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> List[APIKey]:
    apply_api_standards(request, response, tenant_id=tenant_id)
    return APIKeyService.list_api_keys(db, tenant_id=tenant_id, skip=skip, limit=limit)


@router.delete(
    "/api-keys/{key_id}",
    summary="Revoke API Key",
)
def revoke_api_key(
    key_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> Dict[str, Any]:
    apply_api_standards(request, response)
    revoked = APIKeyService.revoke_api_key(db, key_id=key_id)
    if not revoked:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"API key {key_id} not found.")
    return {"status": "revoked", "key_id": key_id}


# -------------------------------------------------------------------------
# 3. WEBHOOK SUBSCRIPTION MANAGEMENT
# -------------------------------------------------------------------------

@router.post(
    "/webhooks/subscriptions",
    response_model=WebhookSubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Authorized Webhook Subscription",
)
def create_webhook_subscription(
    payload: WebhookSubscriptionCreateRequest,
    request: Request,
    response: Response,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> Any:
    apply_api_standards(request, response, tenant_id=payload.tenant_id)

    # Check idempotency
    if idempotency_key:
        try:
            cached = IdempotencyService.check_idempotency(
                db=db,
                key=idempotency_key,
                tenant_id=payload.tenant_id,
                path=request.url.path,
                method=request.method,
                payload=payload.model_dump(),
            )
            if cached:
                cached_status, cached_headers, cached_body = cached
                response.status_code = cached_status
                response.headers["Idempotent-Replayed"] = "true"
                return json.loads(cached_body)
        except IdempotencyConflictError as err:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err))

    try:
        sub = WebhookService.create_subscription(
            db=db,
            tenant_id=payload.tenant_id,
            target_url=payload.target_url,
            event_types=payload.event_types,
            description=payload.description,
            created_by_user_id=current_user.id,
        )
    except SSRFProtectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SSRF Policy Violation: {str(exc)}",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    res_model = WebhookSubscriptionResponse.model_validate(sub)
    if idempotency_key:
        IdempotencyService.record_response(
            db=db,
            key=idempotency_key,
            tenant_id=payload.tenant_id,
            path=request.url.path,
            method=request.method,
            payload=payload.model_dump(),
            status_code=status.HTTP_201_CREATED,
            body=json.dumps(res_model.model_dump(), default=str),
        )

    return res_model


@router.get(
    "/webhooks/subscriptions",
    response_model=List[WebhookSubscriptionResponse],
    summary="List Webhook Subscriptions",
)
def list_webhook_subscriptions(
    request: Request,
    response: Response,
    tenant_id: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> List[WebhookSubscriptionResponse]:
    apply_api_standards(request, response, tenant_id=tenant_id or "default_tenant")
    subs = WebhookService.list_subscriptions(
        db, tenant_id=tenant_id, is_active=is_active, skip=skip, limit=limit
    )
    return [WebhookSubscriptionResponse.model_validate(s) for s in subs]


@router.get(
    "/webhooks/subscriptions/{subscription_id}",
    response_model=WebhookSubscriptionResponse,
    summary="Get Webhook Subscription Details",
)
def get_webhook_subscription(
    subscription_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> WebhookSubscriptionResponse:
    apply_api_standards(request, response)
    sub = WebhookService.get_subscription(db, subscription_id)
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Webhook subscription {subscription_id} not found.",
        )
    return WebhookSubscriptionResponse.model_validate(sub)


@router.patch(
    "/webhooks/subscriptions/{subscription_id}",
    response_model=WebhookSubscriptionResponse,
    summary="Update or Re-Enable Webhook Subscription",
)
def update_webhook_subscription(
    subscription_id: int,
    payload: WebhookSubscriptionUpdateRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> WebhookSubscriptionResponse:
    apply_api_standards(request, response)
    sub = WebhookService.get_subscription(db, subscription_id)
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Webhook subscription {subscription_id} not found.",
        )

    try:
        updated = WebhookService.update_subscription(
            db=db,
            subscription=sub,
            is_active=payload.is_active,
            target_url=payload.target_url,
            event_types=payload.event_types,
            description=payload.description,
        )
    except SSRFProtectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SSRF Policy Violation: {str(exc)}",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    return WebhookSubscriptionResponse.model_validate(updated)


@router.delete(
    "/webhooks/subscriptions/{subscription_id}",
    summary="Delete Webhook Subscription",
)
def delete_webhook_subscription(
    subscription_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> Dict[str, Any]:
    apply_api_standards(request, response)
    sub = WebhookService.get_subscription(db, subscription_id)
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Webhook subscription {subscription_id} not found.",
        )
    WebhookService.delete_subscription(db, sub)
    return {"status": "deleted", "subscription_id": subscription_id}


@router.post(
    "/webhooks/subscriptions/{subscription_id}/ping",
    response_model=WebhookDeliveryAttemptResponse,
    summary="Trigger Test Ping Delivery for Webhook Subscription",
)
def ping_webhook_subscription(
    subscription_id: int,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> WebhookDeliveryAttemptResponse:
    apply_api_standards(request, response)
    sub = WebhookService.get_subscription(db, subscription_id)
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Webhook subscription {subscription_id} not found.",
        )

    test_payload = {
        "event_id": f"evt_ping_{uuid.uuid4().hex[:12]}",
        "event_type": "subscription.ping",
        "api_version": "v1",
        "tenant_id": sub.tenant_id,
        "created_at": datetime.utcnow().isoformat(),
        "resource_type": "subscription",
        "resource_id": str(sub.id),
        "data": {
            "message": "Webhook ping delivery verification from Enterprise Document Platform.",
            "subscription_uuid": sub.subscription_uuid,
        },
    }

    attempt = WebhookService.deliver_payload(
        db=db,
        subscription=sub,
        payload_dict=test_payload,
        timeout_seconds=5.0,
        attempt_number=1,
    )
    return WebhookDeliveryAttemptResponse.model_validate(attempt)


# -------------------------------------------------------------------------
# 4. WEBHOOK DELIVERY LOGS & MANUAL RETRY
# -------------------------------------------------------------------------

@router.get(
    "/webhooks/deliveries",
    response_model=List[WebhookDeliveryAttemptResponse],
    summary="List Webhook Delivery Attempts History",
)
def list_webhook_deliveries(
    request: Request,
    response: Response,
    subscription_id: Optional[int] = Query(None),
    event_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> List[WebhookDeliveryAttemptResponse]:
    apply_api_standards(request, response)
    query = select(WebhookDeliveryAttempt)
    if subscription_id:
        query = query.where(WebhookDeliveryAttempt.subscription_id == subscription_id)
    if event_type:
        query = query.where(WebhookDeliveryAttempt.event_type == event_type)
    if status:
        query = query.where(WebhookDeliveryAttempt.status == status.upper())

    query = query.order_by(desc(WebhookDeliveryAttempt.created_at)).offset(skip).limit(limit)
    attempts = db.execute(query).scalars().all()
    return [WebhookDeliveryAttemptResponse.model_validate(a) for a in attempts]


@router.post(
    "/webhooks/deliveries/{delivery_id}/retry",
    response_model=WebhookDeliveryAttemptResponse,
    summary="Manually Retry Failed Webhook Delivery",
)
def retry_webhook_delivery(
    delivery_id: int,
    request: Request,
    response: Response,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> Any:
    apply_api_standards(request, response)

    if idempotency_key:
        try:
            cached = IdempotencyService.check_idempotency(
                db=db,
                key=idempotency_key,
                tenant_id="default_tenant",
                path=request.url.path,
                method=request.method,
                payload={"delivery_id": delivery_id},
            )
            if cached:
                cached_status, cached_headers, cached_body = cached
                response.status_code = cached_status
                response.headers["Idempotent-Replayed"] = "true"
                return json.loads(cached_body)
        except IdempotencyConflictError as err:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err))

    try:
        new_attempt = WebhookService.retry_delivery(db, delivery_id=delivery_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    res_model = WebhookDeliveryAttemptResponse.model_validate(new_attempt)

    if idempotency_key:
        IdempotencyService.record_response(
            db=db,
            key=idempotency_key,
            tenant_id="default_tenant",
            path=request.url.path,
            method=request.method,
            payload={"delivery_id": delivery_id},
            status_code=status.HTTP_200_OK,
            body=json.dumps(res_model.model_dump(), default=str),
        )

    return res_model


# -------------------------------------------------------------------------
# 5. ERP & ACCOUNTING CONNECTOR ENDPOINTS
# -------------------------------------------------------------------------

@router.get(
    "/connectors",
    response_model=List[ERPConnectorInfo],
    summary="List Registered ERP & Accounting Connectors",
)
def list_erp_connectors(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_active_user),
) -> List[ERPConnectorInfo]:
    apply_api_standards(request, response)
    connectors = connector_registry.list_connectors()
    return [ERPConnectorInfo(**c) for c in connectors]


@router.post(
    "/connectors/{connector_id}/sync",
    response_model=ERPSyncResponse,
    summary="Trigger ERP Vendor & Purchase Order Synchronization",
)
def sync_erp_data(
    connector_id: str,
    payload: ERPSyncRequest,
    request: Request,
    response: Response,
    tenant_id: str = Query("default_tenant"),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions(Permission.AP_INTEGRATION_MANAGE)),
) -> Any:
    apply_api_standards(request, response, tenant_id=tenant_id)

    if idempotency_key:
        try:
            cached = IdempotencyService.check_idempotency(
                db=db,
                key=idempotency_key,
                tenant_id=tenant_id,
                path=request.url.path,
                method=request.method,
                payload=payload.model_dump(),
            )
            if cached:
                cached_status, cached_headers, cached_body = cached
                response.status_code = cached_status
                response.headers["Idempotent-Replayed"] = "true"
                return json.loads(cached_body)
        except IdempotencyConflictError as err:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err))

    connector = connector_registry.get_connector(connector_id)
    if not connector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ERP connector '{connector_id}' is not registered.",
        )

    try:
        details: Dict[str, Any] = {}
        total_records = 0

        if payload.sync_type in ("vendors", "all"):
            vendors = connector.sync_vendors(tenant_id=tenant_id)
            details["vendors_synced"] = len(vendors)
            total_records += len(vendors)

        if payload.sync_type in ("purchase_orders", "all"):
            pos = connector.sync_purchase_orders(tenant_id=tenant_id, filters=payload.filters)
            details["purchase_orders_synced"] = len(pos)
            total_records += len(pos)

    except ERPConnectorError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"External ERP sync failed: {str(exc)}",
        )

    sync_result = {
        "connector_id": connector_id,
        "tenant_id": tenant_id,
        "sync_type": payload.sync_type,
        "records_synced": total_records,
        "details": details,
        "synced_at": datetime.utcnow().isoformat(),
    }

    if idempotency_key:
        IdempotencyService.record_response(
            db=db,
            key=idempotency_key,
            tenant_id=tenant_id,
            path=request.url.path,
            method=request.method,
            payload=payload.model_dump(),
            status_code=status.HTTP_200_OK,
            body=json.dumps(sync_result),
        )

    return sync_result


# -------------------------------------------------------------------------
# 6. INBOUND WEBHOOK SIGNATURE & REPLAY VERIFICATION
# -------------------------------------------------------------------------

@router.post(
    "/inbound/verify",
    summary="Cryptographic Signature & Replay Verification for Inbound Webhooks",
)
def verify_inbound_webhook(
    request: Request,
    response: Response,
    x_webhook_signature: str = Header(..., alias="X-Webhook-Signature"),
    x_webhook_timestamp: int = Header(..., alias="X-Webhook-Timestamp"),
    secret_key: str = Query(..., description="Configured tenant webhook signing secret"),
    body: Dict[str, Any] = None,
) -> Dict[str, Any]:
    """
    Validates inbound partner webhooks with HMAC-SHA256 signature verification,
    timestamp drift checking (<= 300s), and replay protection.
    """
    apply_api_standards(request, response)

    # 1. Parse signature header (supports 't=...,v1=...' or raw hex)
    raw_sig = x_webhook_signature
    if "v1=" in x_webhook_signature:
        for part in x_webhook_signature.split(","):
            if part.startswith("v1="):
                raw_sig = part[3:]
                break

    # 2. Replay check
    if replay_guard.is_replayed(raw_sig):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Replay attack detected: This signature was previously received.",
        )

    # 3. Payload serialization
    payload_bytes = json.dumps(body or {}, separators=(",", ":")).encode("utf-8")

    # 4. Signature verification
    is_valid = HMACSigner.verify_signature(
        secret_key=secret_key,
        timestamp=x_webhook_timestamp,
        payload_bytes=payload_bytes,
        signature=raw_sig,
        max_drift_seconds=300,
    )

    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook HMAC signature or timestamp drift exceeds 300 seconds.",
        )

    return {
        "status": "verified",
        "timestamp": x_webhook_timestamp,
        "message": "Signature verified successfully. Payload is genuine and protected against replay.",
    }
