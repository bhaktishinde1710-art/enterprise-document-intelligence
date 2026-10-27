import json
import time
import uuid
import secrets
from datetime import datetime
from typing import Dict, Any, List, Optional
import httpx
from sqlalchemy.orm import Session
from sqlalchemy import select, desc

from app.models.integration import WebhookSubscription, WebhookDeliveryAttempt
from app.services.integrations.security import SSRFValidator, HMACSigner, SSRFProtectionError
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

SUPPORTED_EVENT_TYPES = {
    "document.uploaded",
    "document.processed",
    "invoice.extracted",
    "invoice.reconciliation.completed",
    "invoice.discrepancy.detected",
    "approval.requested",
    "approval.completed",
    "workflow.failed",
}


def sanitize_webhook_data(data: Any) -> Any:
    """
    Strips raw document binary bytes, raw OCR text dumps, passwords,
    and private secrets from webhook payloads to prevent data leakage.
    """
    if not isinstance(data, dict):
        return data

    sanitized = {}
    forbidden_keys = {
        "raw_text", "ocr_raw_text", "full_text", "password", "hashed_password",
        "secret", "secret_key", "token", "access_token", "file_bytes",
    }

    for key, value in data.items():
        if key.lower() in forbidden_keys:
            continue
        if isinstance(value, dict):
            sanitized[key] = sanitize_webhook_data(value)
        elif isinstance(value, list):
            sanitized[key] = [
                sanitize_webhook_data(v) if isinstance(v, dict) else v
                for v in value
            ]
        elif isinstance(value, str) and len(value) > 2000:
            sanitized[key] = value[:2000] + "... [TRUNCATED]"
        else:
            sanitized[key] = value

    return sanitized


class WebhookService:
    """
    Manages tenant webhook subscriptions, secure payload delivery,
    HMAC cryptographic signatures, automatic retry backoff, and failure disablement.
    """

    @staticmethod
    def create_subscription(
        db: Session,
        tenant_id: str,
        target_url: str,
        event_types: List[str],
        description: Optional[str] = None,
        created_by_user_id: Optional[int] = None,
        allow_local_for_testing: bool = False,
    ) -> WebhookSubscription:
        """
        Creates and registers a new webhook subscription.
        Validates target_url against SSRF policies.
        """
        # Validate SSRF
        SSRFValidator.validate_target_url(
            target_url,
            allow_local_for_testing=allow_local_for_testing or settings.TESTING,
        )

        # Validate event types
        if not event_types:
            raise ValueError("Must specify at least one event type.")

        for ev in event_types:
            if ev != "*" and ev not in SUPPORTED_EVENT_TYPES:
                raise ValueError(
                    f"Unsupported event type '{ev}'. Supported: {sorted(list(SUPPORTED_EVENT_TYPES))}"
                )

        subscription_uuid = f"sub_{uuid.uuid4().hex[:16]}"
        secret_key = f"whsec_{secrets.token_hex(24)}"

        subscription = WebhookSubscription(
            subscription_uuid=subscription_uuid,
            tenant_id=tenant_id,
            target_url=target_url.strip(),
            secret_key=secret_key,
            event_types=event_types,
            is_active=True,
            consecutive_failure_count=0,
            max_consecutive_failures=5,
            description=description,
            created_by_user_id=created_by_user_id,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        db.add(subscription)
        db.commit()
        db.refresh(subscription)

        logger.info(
            f"Created webhook subscription {subscription_uuid} for tenant '{tenant_id}' -> {target_url}"
        )
        return subscription

    @staticmethod
    def list_subscriptions(
        db: Session,
        tenant_id: Optional[str] = None,
        is_active: Optional[bool] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> List[WebhookSubscription]:
        """Lists subscriptions with optional tenant and active status filtering."""
        query = select(WebhookSubscription)
        if tenant_id:
            query = query.where(WebhookSubscription.tenant_id == tenant_id)
        if is_active is not None:
            query = query.where(WebhookSubscription.is_active == is_active)

        query = query.order_by(desc(WebhookSubscription.created_at)).offset(skip).limit(limit)
        return list(db.execute(query).scalars().all())

    @staticmethod
    def get_subscription(db: Session, subscription_id: int) -> Optional[WebhookSubscription]:
        """Retrieves subscription by integer ID."""
        return db.get(WebhookSubscription, subscription_id)

    @staticmethod
    def get_subscription_by_uuid(db: Session, subscription_uuid: str) -> Optional[WebhookSubscription]:
        """Retrieves subscription by public UUID."""
        return db.execute(
            select(WebhookSubscription).where(
                WebhookSubscription.subscription_uuid == subscription_uuid
            )
        ).scalars().first()

    @staticmethod
    def update_subscription(
        db: Session,
        subscription: WebhookSubscription,
        is_active: Optional[bool] = None,
        target_url: Optional[str] = None,
        event_types: Optional[List[str]] = None,
        description: Optional[str] = None,
        allow_local_for_testing: bool = False,
    ) -> WebhookSubscription:
        """Updates subscription properties."""
        if target_url is not None:
            SSRFValidator.validate_target_url(
                target_url,
                allow_local_for_testing=allow_local_for_testing or settings.TESTING,
            )
            subscription.target_url = target_url.strip()

        if event_types is not None:
            for ev in event_types:
                if ev != "*" and ev not in SUPPORTED_EVENT_TYPES:
                    raise ValueError(f"Unsupported event type '{ev}'.")
            subscription.event_types = event_types

        if is_active is not None:
            subscription.is_active = is_active
            if is_active:
                subscription.consecutive_failure_count = 0
                subscription.disabled_reason = None

        if description is not None:
            subscription.description = description

        subscription.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(subscription)
        return subscription

    @staticmethod
    def delete_subscription(db: Session, subscription: WebhookSubscription) -> None:
        """Permanently deletes subscription and its delivery logs."""
        db.delete(subscription)
        db.commit()

    @staticmethod
    def deliver_payload(
        db: Session,
        subscription: WebhookSubscription,
        payload_dict: Dict[str, Any],
        timeout_seconds: float = 5.0,
        attempt_number: int = 1,
    ) -> WebhookDeliveryAttempt:
        """
        Executes HTTP delivery of a signed webhook payload to the subscription target URL.
        Logs delivery attempt, measures latency, and handles consecutive failure disablement.
        """
        event_id = payload_dict.get("event_id", f"evt_{uuid.uuid4().hex[:16]}")
        event_type = payload_dict.get("event_type", "unknown")
        delivery_uuid = f"del_{uuid.uuid4().hex[:16]}"
        timestamp = int(time.time())

        # Serialize payload
        payload_bytes = json.dumps(payload_dict, separators=(",", ":")).encode("utf-8")
        signature = HMACSigner.sign_payload(subscription.secret_key, timestamp, payload_bytes)

        headers = {
            "Content-Type": "application/json",
            "User-Agent": "EnterpriseDocumentIntelligence-Webhooks/1.0",
            "X-Webhook-ID": event_id,
            "X-Webhook-Timestamp": str(timestamp),
            "X-Webhook-Signature": f"t={timestamp},v1={signature}",
            "X-Hub-Signature-256": f"sha256={signature}",
            "X-Correlation-ID": event_id,
        }

        start_time = time.time()
        status_code: Optional[int] = None
        response_headers: Optional[Dict[str, str]] = None
        response_body: Optional[str] = None
        error_msg: Optional[str] = None
        attempt_status = "FAILED"

        try:
            with httpx.Client(timeout=timeout_seconds, follow_redirects=False) as client:
                resp = client.post(
                    subscription.target_url,
                    content=payload_bytes,
                    headers=headers,
                )
                status_code = resp.status_code
                response_headers = dict(resp.headers)
                response_body = resp.text[:1000] if resp.text else ""

                if 200 <= status_code < 300:
                    attempt_status = "SUCCESS"
                else:
                    error_msg = f"HTTP {status_code}: {response_body[:200]}"
        except httpx.TimeoutException:
            error_msg = f"Connection timed out after {timeout_seconds}s."
        except Exception as exc:
            error_msg = f"Delivery failed: {str(exc)}"

        latency_ms = round((time.time() - start_time) * 1000, 2)

        # Update subscription failure counters
        if attempt_status == "SUCCESS":
            subscription.consecutive_failure_count = 0
            subscription.disabled_reason = None
        else:
            subscription.consecutive_failure_count += 1
            if subscription.consecutive_failure_count >= subscription.max_consecutive_failures:
                subscription.is_active = False
                subscription.disabled_reason = (
                    f"Disabled automatically after {subscription.consecutive_failure_count} consecutive delivery failures."
                )
                logger.warning(
                    f"Webhook subscription {subscription.subscription_uuid} auto-disabled: {subscription.disabled_reason}"
                )
            # Record Prometheus webhook failure telemetry
            try:
                from app.core.metrics import record_webhook_failure
                fail_reason = "http_error" if status_code else "connection_or_timeout"
                record_webhook_failure(event_type=event_type, reason=fail_reason)
            except Exception:
                pass

        delivery_attempt = WebhookDeliveryAttempt(
            delivery_uuid=delivery_uuid,
            subscription_id=subscription.id,
            event_id=event_id,
            event_type=event_type,
            attempt_number=attempt_number,
            status=attempt_status,
            http_status_code=status_code,
            request_headers=headers,
            request_payload=payload_dict,
            response_headers=response_headers,
            response_body_preview=response_body,
            latency_ms=latency_ms,
            error_message=error_msg,
            created_at=datetime.utcnow(),
        )
        db.add(delivery_attempt)
        db.commit()
        db.refresh(delivery_attempt)
        return delivery_attempt

    @staticmethod
    def dispatch_event(
        db: Session,
        event_type: str,
        tenant_id: str,
        resource_type: str,
        resource_id: Any,
        data: Dict[str, Any],
        custom_event_id: Optional[str] = None,
        timeout_seconds: float = 5.0,
    ) -> List[WebhookDeliveryAttempt]:
        """
        Dispatches domain event to all active matching subscriptions for the tenant.
        """
        if event_type not in SUPPORTED_EVENT_TYPES:
            logger.warning(f"Dispatching untracked event type: '{event_type}'")

        event_id = custom_event_id or f"evt_{uuid.uuid4().hex[:16]}"
        sanitized_data = sanitize_webhook_data(data)

        payload_dict = {
            "event_id": event_id,
            "event_type": event_type,
            "api_version": "v1",
            "tenant_id": tenant_id,
            "created_at": datetime.utcnow().isoformat(),
            "resource_type": resource_type,
            "resource_id": str(resource_id),
            "data": sanitized_data,
        }

        # Find matching active subscriptions
        subscriptions = db.execute(
            select(WebhookSubscription).where(
                WebhookSubscription.tenant_id == tenant_id,
                WebhookSubscription.is_active == True,
            )
        ).scalars().all()

        matching_subs = [
            s for s in subscriptions
            if "*" in (s.event_types or []) or event_type in (s.event_types or [])
        ]

        logger.info(
            f"Dispatching event '{event_type}' ({event_id}) for tenant '{tenant_id}' to {len(matching_subs)} subscriptions."
        )

        attempts = []
        for sub in matching_subs:
            try:
                attempt = WebhookService.deliver_payload(
                    db=db,
                    subscription=sub,
                    payload_dict=payload_dict,
                    timeout_seconds=timeout_seconds,
                    attempt_number=1,
                )
                attempts.append(attempt)
            except Exception as exc:
                logger.error(f"Error delivering to subscription {sub.subscription_uuid}: {exc}")

        return attempts

    @staticmethod
    def retry_delivery(
        db: Session,
        delivery_id: int,
        timeout_seconds: float = 5.0,
    ) -> WebhookDeliveryAttempt:
        """
        Manually re-triggers delivery for a previously recorded delivery attempt.
        """
        orig_attempt = db.get(WebhookDeliveryAttempt, delivery_id)
        if not orig_attempt:
            raise ValueError(f"Webhook delivery attempt with ID {delivery_id} not found.")

        subscription = orig_attempt.subscription
        if not subscription:
            raise ValueError("Associated subscription has been deleted.")

        # Deliver payload again
        return WebhookService.deliver_payload(
            db=db,
            subscription=subscription,
            payload_dict=orig_attempt.request_payload or {},
            timeout_seconds=timeout_seconds,
            attempt_number=orig_attempt.attempt_number + 1,
        )
