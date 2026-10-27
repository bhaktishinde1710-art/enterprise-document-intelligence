import time
import json
import pytest
from unittest.mock import patch, MagicMock
from fastapi import status
from fastapi.testclient import TestClient

from app.main import app
from app.models.user import UserRole
from app.models.integration import (
    APIKey,
    WebhookSubscription,
    WebhookDeliveryAttempt,
    IdempotencyRecord,
)
from app.services.integrations.security import (
    SSRFValidator,
    HMACSigner,
    SSRFProtectionError,
    ReplayProtection,
)
from app.services.integrations.idempotency import IdempotencyService, IdempotencyConflictError
from app.services.integrations.rate_limiter import RateLimiter
from app.services.integrations.webhook_service import WebhookService
from app.services.integrations.connectors.mock import MockERPConnector
from app.services.integrations.connectors.base import (
    ERPTimeoutError,
    ERPRateLimitError,
    ERPConnectorError,
)
from app.core.security import create_access_token, get_password_hash
import uuid
from app.models.user import User


@pytest.fixture
def test_client(client):
    return client


@pytest.fixture
def integration_users(db_session):
    u_suffix = uuid.uuid4().hex[:6]
    admin = User(
        email=f"admin_integ_{u_suffix}@enterprise.io",
        username=f"admin_integ_{u_suffix}",
        hashed_password=get_password_hash("AdminPass123!"),
        role=UserRole.ADMIN,
        is_active=True,
        is_superuser=True,
    )
    employee = User(
        email=f"emp_integ_{u_suffix}@enterprise.io",
        username=f"emp_integ_{u_suffix}",
        hashed_password=get_password_hash("EmpPass123!"),
        role=UserRole.EMPLOYEE,
        is_active=True,
    )
    db_session.add_all([admin, employee])
    db_session.commit()
    db_session.refresh(admin)
    db_session.refresh(employee)
    return {"admin": admin, "employee": employee}


@pytest.fixture
def admin_headers(integration_users):
    user = integration_users["admin"]
    token = create_access_token(subject=str(user.id), claims={"role": user.role.value})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def employee_headers(integration_users):
    user = integration_users["employee"]
    token = create_access_token(subject=str(user.id), claims={"role": user.role.value})
    return {"Authorization": f"Bearer {token}"}


# -------------------------------------------------------------------------
# 1. SSRF PROTECTION SUITE
# -------------------------------------------------------------------------

def test_ssrf_validator_blocks_internal_and_cloud_metadata():
    """Verifies that SSRF validator rejects private IPs, loopback, and cloud metadata."""
    forbidden_targets = [
        "http://127.0.0.1:8000/webhook",
        "http://localhost:5000/callback",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal/api",
        "http://192.168.1.100/admin",
        "http://172.16.0.50/metrics",
        "ftp://example.com/file",
        "file:///etc/passwd",
    ]

    for target in forbidden_targets:
        with pytest.raises(SSRFProtectionError):
            SSRFValidator.validate_target_url(target, allow_local_for_testing=False)


def test_ssrf_validator_allows_public_urls():
    """Verifies that standard public hostnames pass SSRF validation."""
    public_url = "https://example.com/api/v1/webhook-receiver"
    validated = SSRFValidator.validate_target_url(public_url, allow_local_for_testing=False)
    assert validated == public_url


# -------------------------------------------------------------------------
# 2. HMAC CRYPTOGRAPHIC SIGNATURES & REPLAY PROTECTION
# -------------------------------------------------------------------------

def test_hmac_signature_generation_and_verification():
    secret = "whsec_0123456789abcdef0123456789abcdef"
    payload = b'{"event_id":"evt_123","event_type":"document.uploaded"}'
    now = int(time.time())

    sig = HMACSigner.sign_payload(secret, now, payload)
    assert len(sig) == 64  # SHA-256 hex string

    # Exact match passes
    assert HMACSigner.verify_signature(secret, now, payload, sig, max_drift_seconds=300) is True

    # Tampered payload fails
    tampered = b'{"event_id":"evt_123","event_type":"document.tampered"}'
    assert HMACSigner.verify_signature(secret, now, tampered, sig, max_drift_seconds=300) is False

    # Skewed timestamp (> 300s) fails
    old_time = now - 301
    assert HMACSigner.verify_signature(secret, old_time, payload, sig, max_drift_seconds=300) is False


def test_replay_protection_sliding_window():
    guard = ReplayProtection(ttl_seconds=5)
    sig_id = "sig_unique_998877"

    # First attempt: allowed
    assert guard.is_replayed(sig_id) is False

    # Second attempt: blocked as replay
    assert guard.is_replayed(sig_id) is True


# -------------------------------------------------------------------------
# 3. IDEMPOTENCY ENGINE
# -------------------------------------------------------------------------

def test_idempotency_service_caches_and_detects_conflicts(db_session):
    key = "idem_key_test_001"
    tenant = "tenant_alpha"
    path = "/api/v1/integrations/webhooks/subscriptions"
    method = "POST"
    payload1 = {"target_url": "https://example.com/hook", "event_types": ["document.uploaded"]}

    # No record initially
    assert IdempotencyService.check_idempotency(db_session, key, tenant, path, method, payload1) is None

    # Record response
    IdempotencyService.record_response(
        db=db_session,
        key=key,
        tenant_id=tenant,
        path=path,
        method=method,
        payload=payload1,
        status_code=201,
        body='{"id": 1, "status": "created"}',
    )

    # Identical replay returns cached response
    cached = IdempotencyService.check_idempotency(db_session, key, tenant, path, method, payload1)
    assert cached is not None
    code, headers, body = cached
    assert code == 201
    assert "created" in body

    # Reused key with different payload raises conflict
    payload_diff = {"target_url": "https://different.com/hook", "event_types": ["*"]}
    with pytest.raises(IdempotencyConflictError):
        IdempotencyService.check_idempotency(db_session, key, tenant, path, method, payload_diff)


# -------------------------------------------------------------------------
# 4. RATE LIMITING ENGINE
# -------------------------------------------------------------------------

def test_rate_limiter_enforces_threshold():
    limiter = RateLimiter(default_limit=3, window_seconds=10)
    key = "test_tenant:127.0.0.1"

    # 3 allowed
    ok1, rem1, _ = limiter.check_rate_limit(key)
    ok2, rem2, _ = limiter.check_rate_limit(key)
    ok3, rem3, _ = limiter.check_rate_limit(key)
    assert ok1 and ok2 and ok3
    assert rem3 == 0

    # 4th blocked
    ok4, rem4, reset_secs = limiter.check_rate_limit(key)
    assert ok4 is False
    assert rem4 == 0
    assert reset_secs > 0


# -------------------------------------------------------------------------
# 5. WEBHOOK SUBSCRIPTION API & DELIVERIES
# -------------------------------------------------------------------------

def test_webhook_subscription_lifecycle_and_rbac(test_client, admin_headers, employee_headers):
    # 1. Non-admin / non-manager blocked by RBAC
    resp = test_client.post(
        "/api/v1/integrations/webhooks/subscriptions",
        json={"target_url": "https://example.com/receiver", "event_types": ["document.uploaded"]},
        headers=employee_headers,
    )
    assert resp.status_code == status.HTTP_403_FORBIDDEN

    # 2. SSRF check blocks internal target
    resp = test_client.post(
        "/api/v1/integrations/webhooks/subscriptions",
        json={"target_url": "http://127.0.0.1:8000/evil", "event_types": ["document.uploaded"]},
        headers=admin_headers,
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert "SSRF" in resp.json()["detail"]

    # 3. Create valid subscription
    resp = test_client.post(
        "/api/v1/integrations/webhooks/subscriptions",
        json={
            "target_url": "https://example.com/webhook-sink",
            "event_types": ["document.uploaded", "approval.requested"],
            "description": "Enterprise Event Receiver",
        },
        headers={**admin_headers, "Idempotency-Key": "sub_create_key_1"},
    )
    assert resp.status_code == status.HTTP_201_CREATED
    data = resp.json()
    assert data["subscription_uuid"].startswith("sub_")
    assert data["secret_key"].startswith("whsec_")
    sub_id = data["id"]

    # 4. List subscriptions
    resp = test_client.get("/api/v1/integrations/webhooks/subscriptions", headers=admin_headers)
    assert resp.status_code == status.HTTP_200_OK
    assert any(s["id"] == sub_id for s in resp.json())

    # 5. Patch subscription
    resp = test_client.patch(
        f"/api/v1/integrations/webhooks/subscriptions/{sub_id}",
        json={"is_active": False, "description": "Temporarily disabled"},
        headers=admin_headers,
    )
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["is_active"] is False


def test_webhook_auto_disable_after_consecutive_failures(db_session):
    """Verifies that consecutive failed deliveries automatically disable the subscription."""
    sub = WebhookService.create_subscription(
        db=db_session,
        tenant_id="tenant_fail_test",
        target_url="https://example.com/failing-endpoint",
        event_types=["*"],
        allow_local_for_testing=True,
    )
    sub.max_consecutive_failures = 3
    db_session.commit()

    # Simulate 3 consecutive 500 errors
    with patch("httpx.Client.post") as mock_post:
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_resp.text = "Internal Server Error"
        mock_resp.headers = {"Content-Type": "text/plain"}
        mock_post.return_value = mock_resp

        payload = {"event_id": "evt_test_1", "event_type": "workflow.failed", "data": {}}

        attempt1 = WebhookService.deliver_payload(db_session, sub, payload)
        assert attempt1.status == "FAILED"
        assert sub.consecutive_failure_count == 1
        assert sub.is_active is True

        attempt2 = WebhookService.deliver_payload(db_session, sub, payload)
        assert attempt2.status == "FAILED"
        assert sub.consecutive_failure_count == 2
        assert sub.is_active is True

        attempt3 = WebhookService.deliver_payload(db_session, sub, payload)
        assert attempt3.status == "FAILED"
        assert sub.consecutive_failure_count == 3
        # Auto-disabled!
        assert sub.is_active is False
        assert "Disabled automatically" in sub.disabled_reason


# -------------------------------------------------------------------------
# 6. ERP CONNECTOR ABSTRACTION SUITE
# -------------------------------------------------------------------------

def test_mock_erp_connector_operations():
    connector = MockERPConnector()
    assert connector.is_mock is True
    assert connector.ping() is True

    # Vendor sync
    vendors = connector.sync_vendors("tenant_mock")
    assert len(vendors) >= 2
    assert "tax_id" in vendors[0]

    # PO sync
    pos = connector.sync_purchase_orders("tenant_mock")
    assert len(pos) >= 1
    assert "lines" in pos[0]

    # Invoice posting
    post_res = connector.post_invoice("tenant_mock", {"invoice_number": "INV-MOCK-99", "total_amount": 500.0})
    assert post_res["status"] == "POSTED"
    assert "erp_reference" in post_res

    # Fault injection testing
    connector.configure_simulation(simulate_timeout=True)
    with pytest.raises(ERPTimeoutError):
        connector.ping()

    connector.configure_simulation(simulate_timeout=False, simulate_rate_limit=True)
    with pytest.raises(ERPRateLimitError):
        connector.sync_vendors("tenant_mock")

    connector.configure_simulation(simulate_rate_limit=False, simulate_error=True)
    with pytest.raises(ERPConnectorError):
        connector.post_invoice("tenant_mock", {})


def test_erp_connector_api_endpoints(test_client, admin_headers):
    # List connectors
    resp = test_client.get("/api/v1/integrations/connectors", headers=admin_headers)
    assert resp.status_code == status.HTTP_200_OK
    assert any(c["connector_id"] == "mock_erp" for c in resp.json())

    # Trigger ERP sync
    resp = test_client.post(
        "/api/v1/integrations/connectors/mock_erp/sync",
        json={"sync_type": "all"},
        headers=admin_headers,
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["connector_id"] == "mock_erp"
    assert data["records_synced"] > 0
    assert "vendors_synced" in data["details"]


# -------------------------------------------------------------------------
# 7. INBOUND WEBHOOK SIGNATURE VERIFICATION ENDPOINT
# -------------------------------------------------------------------------

def test_inbound_webhook_verification_endpoint(test_client):
    secret = "whsec_partner_secret_12345"
    payload = {"event": "payment.succeeded", "amount": 1250.00}
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    now = int(time.time())
    sig = HMACSigner.sign_payload(secret, now, payload_bytes)

    # Valid signature passes
    resp = test_client.post(
        f"/api/v1/integrations/inbound/verify?secret_key={secret}",
        json=payload,
        headers={
            "X-Webhook-Signature": f"t={now},v1={sig}",
            "X-Webhook-Timestamp": str(now),
        },
    )
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["status"] == "verified"

    # Replay of the exact same signature blocked
    resp_replay = test_client.post(
        f"/api/v1/integrations/inbound/verify?secret_key={secret}",
        json=payload,
        headers={
            "X-Webhook-Signature": f"t={now},v1={sig}",
            "X-Webhook-Timestamp": str(now),
        },
    )
    assert resp_replay.status_code == status.HTTP_400_BAD_REQUEST
    assert "Replay" in resp_replay.json()["detail"]


# -------------------------------------------------------------------------
# 8. API KEY GENERATION & CORRELATION IDS
# -------------------------------------------------------------------------

def test_api_key_generation_and_correlation_headers(test_client, admin_headers):
    req_corr_id = "test-corr-uuid-4455"
    resp = test_client.post(
        "/api/v1/integrations/api-keys",
        json={
            "name": "ERP Automation Worker",
            "tenant_id": "tenant_api_test",
            "scopes": ["document:read", "ap:review"],
            "expires_in_days": 30,
        },
        headers={**admin_headers, "X-Correlation-ID": req_corr_id},
    )
    assert resp.status_code == status.HTTP_201_CREATED
    assert resp.headers.get("X-Correlation-ID") == req_corr_id
    assert resp.headers.get("X-RateLimit-Limit") == "120"
    data = resp.json()
    assert data["raw_key"].startswith("edip_live_")
    assert data["key_prefix"].startswith("edip_live_")
    assert data["name"] == "ERP Automation Worker"
