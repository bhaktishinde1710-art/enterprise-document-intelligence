"""Phase 5: Public API, Webhooks and External Integration Foundation

Revision ID: 0005_phase5_integrations_and_webhooks
Revises: 0004_phase4_approval_workflows
Create Date: 2026-10-23 20:55:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0005_phase5_integrations_and_webhooks'
down_revision = '0004_phase4_approval_workflows'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. API Keys
    op.create_table(
        'api_keys',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('key_prefix', sa.String(length=16), nullable=False),
        sa.Column('hashed_key', sa.String(length=255), nullable=False),
        sa.Column('tenant_id', sa.String(length=50), nullable=False, server_default='default_tenant'),
        sa.Column('role', sa.String(length=50), nullable=False, server_default='SERVICE'),
        sa.Column('scopes', sa.JSON(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by_user_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_api_keys_id', 'api_keys', ['id'])
    op.create_index('ix_api_keys_key_prefix', 'api_keys', ['key_prefix'])
    op.create_index('ix_api_keys_tenant_id', 'api_keys', ['tenant_id'])
    op.create_index('ix_api_keys_is_active', 'api_keys', ['is_active'])

    # 2. Webhook Subscriptions
    op.create_table(
        'webhook_subscriptions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('subscription_uuid', sa.String(length=50), nullable=False),
        sa.Column('tenant_id', sa.String(length=50), nullable=False, server_default='default_tenant'),
        sa.Column('target_url', sa.String(length=1000), nullable=False),
        sa.Column('secret_key', sa.String(length=128), nullable=False),
        sa.Column('event_types', sa.JSON(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('consecutive_failure_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_consecutive_failures', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('disabled_reason', sa.String(length=255), nullable=True),
        sa.Column('description', sa.String(length=255), nullable=True),
        sa.Column('created_by_user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_webhook_subscriptions_id', 'webhook_subscriptions', ['id'])
    op.create_index('ix_webhook_subscriptions_subscription_uuid', 'webhook_subscriptions', ['subscription_uuid'], unique=True)
    op.create_index('ix_webhook_subscriptions_tenant_id', 'webhook_subscriptions', ['tenant_id'])
    op.create_index('ix_webhook_subscriptions_is_active', 'webhook_subscriptions', ['is_active'])

    # 3. Webhook Delivery Attempts
    op.create_table(
        'webhook_delivery_attempts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('delivery_uuid', sa.String(length=50), nullable=False),
        sa.Column('subscription_id', sa.Integer(), nullable=False),
        sa.Column('event_id', sa.String(length=50), nullable=False),
        sa.Column('event_type', sa.String(length=100), nullable=False),
        sa.Column('attempt_number', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='PENDING'),
        sa.Column('http_status_code', sa.Integer(), nullable=True),
        sa.Column('request_headers', sa.JSON(), nullable=True),
        sa.Column('request_payload', sa.JSON(), nullable=True),
        sa.Column('response_headers', sa.JSON(), nullable=True),
        sa.Column('response_body_preview', sa.Text(), nullable=True),
        sa.Column('latency_ms', sa.Float(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['subscription_id'], ['webhook_subscriptions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_webhook_delivery_attempts_id', 'webhook_delivery_attempts', ['id'])
    op.create_index('ix_webhook_delivery_attempts_delivery_uuid', 'webhook_delivery_attempts', ['delivery_uuid'], unique=True)
    op.create_index('ix_webhook_delivery_attempts_subscription_id', 'webhook_delivery_attempts', ['subscription_id'])
    op.create_index('ix_webhook_delivery_attempts_event_id', 'webhook_delivery_attempts', ['event_id'])
    op.create_index('ix_webhook_delivery_attempts_event_type', 'webhook_delivery_attempts', ['event_type'])
    op.create_index('ix_webhook_delivery_attempts_status', 'webhook_delivery_attempts', ['status'])

    # 4. Idempotency Records
    op.create_table(
        'idempotency_records',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('idempotency_key', sa.String(length=128), nullable=False),
        sa.Column('tenant_id', sa.String(length=50), nullable=False, server_default='default_tenant'),
        sa.Column('request_path', sa.String(length=255), nullable=False),
        sa.Column('request_method', sa.String(length=10), nullable=False),
        sa.Column('request_payload_hash', sa.String(length=64), nullable=False),
        sa.Column('response_status_code', sa.Integer(), nullable=False),
        sa.Column('response_headers', sa.JSON(), nullable=True),
        sa.Column('response_body', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'idempotency_key', name='uq_tenant_idempotency_key'),
    )
    op.create_index('ix_idempotency_records_id', 'idempotency_records', ['id'])
    op.create_index('ix_idempotency_records_idempotency_key', 'idempotency_records', ['idempotency_key'])
    op.create_index('ix_idempotency_records_tenant_id', 'idempotency_records', ['tenant_id'])
    op.create_index('ix_idempotency_records_expires_at', 'idempotency_records', ['expires_at'])


def downgrade() -> None:
    op.drop_table('idempotency_records')
    op.drop_table('webhook_delivery_attempts')
    op.drop_table('webhook_subscriptions')
    op.drop_table('api_keys')
