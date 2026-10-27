from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    Float,
    DateTime,
    Text,
    JSON,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database.base_class import Base


class APIKey(Base):
    """
    API Keys for system-to-system integrations, enterprise ERP connectors,
    and external automated pipelines.
    """
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    key_prefix = Column(String(16), nullable=False, index=True)
    hashed_key = Column(String(255), nullable=False)
    tenant_id = Column(String(50), nullable=False, default="default_tenant", index=True)
    role = Column(String(50), nullable=False, default="SERVICE")
    scopes = Column(JSON, nullable=False, default=list)
    is_active = Column(Boolean, default=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Relationships
    created_by = relationship("User", foreign_keys=[created_by_user_id])


class WebhookSubscription(Base):
    """
    Authorized webhook subscription for tenant-specific domain events.
    Enforces secret-based HMAC signing and SSRF-validated target endpoints.
    """
    __tablename__ = "webhook_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    subscription_uuid = Column(String(50), unique=True, index=True, nullable=False)
    tenant_id = Column(String(50), nullable=False, default="default_tenant", index=True)
    target_url = Column(String(1000), nullable=False)
    secret_key = Column(String(128), nullable=False)
    event_types = Column(JSON, nullable=False, default=list)
    is_active = Column(Boolean, default=True, index=True)
    consecutive_failure_count = Column(Integer, default=0, nullable=False)
    max_consecutive_failures = Column(Integer, default=5, nullable=False)
    disabled_reason = Column(String(255), nullable=True)
    description = Column(String(255), nullable=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    deliveries = relationship(
        "WebhookDeliveryAttempt",
        back_populates="subscription",
        cascade="all, delete-orphan",
        order_by="desc(WebhookDeliveryAttempt.created_at)",
    )


class WebhookDeliveryAttempt(Base):
    """
    Detailed audit log of outbound webhook delivery attempts.
    Tracks status codes, payloads, latency, and error responses for operational transparency.
    """
    __tablename__ = "webhook_delivery_attempts"

    id = Column(Integer, primary_key=True, index=True)
    delivery_uuid = Column(String(50), unique=True, index=True, nullable=False)
    subscription_id = Column(
        Integer,
        ForeignKey("webhook_subscriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_id = Column(String(50), nullable=False, index=True)
    event_type = Column(String(100), nullable=False, index=True)
    attempt_number = Column(Integer, default=1, nullable=False)
    status = Column(String(20), nullable=False, default="PENDING", index=True)  # SUCCESS, FAILED, PENDING
    http_status_code = Column(Integer, nullable=True)
    request_headers = Column(JSON, nullable=True)
    request_payload = Column(JSON, nullable=True)
    response_headers = Column(JSON, nullable=True)
    response_body_preview = Column(Text, nullable=True)
    latency_ms = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    # Relationships
    subscription = relationship("WebhookSubscription", back_populates="deliveries")


class IdempotencyRecord(Base):
    """
    Transactional idempotency registry ensuring requests that trigger operations
    or register resources can be safely retried by clients without duplicate side-effects.
    """
    __tablename__ = "idempotency_records"

    id = Column(Integer, primary_key=True, index=True)
    idempotency_key = Column(String(128), nullable=False, index=True)
    tenant_id = Column(String(50), nullable=False, default="default_tenant", index=True)
    request_path = Column(String(255), nullable=False)
    request_method = Column(String(10), nullable=False)
    request_payload_hash = Column(String(64), nullable=False)
    response_status_code = Column(Integer, nullable=False)
    response_headers = Column(JSON, nullable=True)
    response_body = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_tenant_idempotency_key"),
    )
