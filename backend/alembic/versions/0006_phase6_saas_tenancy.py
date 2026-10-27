"""Phase 6: SaaS Tenancy and Private Deployment

Revision ID: 0006_phase6_saas_tenancy
Revises: 0005_phase5_integrations_and_webhooks
Create Date: 2026-10-23 21:50:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from datetime import datetime, timezone

# revision identifiers, used by Alembic.
revision = '0006_phase6_saas_tenancy'
down_revision = '0005_phase5_integrations_and_webhooks'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Create tenants table
    op.create_table(
        'tenants',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('slug', sa.String(length=100), nullable=False),
        sa.Column('deployment_profile', sa.String(length=50), server_default='SAAS', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('is_suspended', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('suspension_reason', sa.Text(), nullable=True),
        sa.Column('max_users', sa.Integer(), server_default='50', nullable=False),
        sa.Column('max_documents_per_month', sa.Integer(), server_default='10000', nullable=False),
        sa.Column('max_storage_bytes', sa.BigInteger(), server_default='53687091200', nullable=False),
        sa.Column('rate_limit_per_minute', sa.Integer(), server_default='120', nullable=False),
        sa.Column('data_retention_days', sa.Integer(), server_default='365', nullable=False),
        sa.Column('settings', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id'),
        sa.UniqueConstraint('slug'),
    )
    op.create_index('ix_tenants_id', 'tenants', ['id'], unique=False)
    op.create_index('ix_tenants_tenant_id', 'tenants', ['tenant_id'], unique=True)
    op.create_index('ix_tenants_slug', 'tenants', ['slug'], unique=True)
    op.create_index('ix_tenants_is_active', 'tenants', ['is_active'], unique=False)
    op.create_index('ix_tenants_is_suspended', 'tenants', ['is_suspended'], unique=False)

    # 2. Create tenant_memberships table
    op.create_table(
        'tenant_memberships',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('tenant_role', sa.String(length=50), server_default='TENANT_MEMBER', nullable=False),
        sa.Column('is_default', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.tenant_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'user_id', name='uq_tenant_user_membership'),
    )
    op.create_index('ix_tenant_memberships_id', 'tenant_memberships', ['id'], unique=False)
    op.create_index('ix_tenant_memberships_tenant_id', 'tenant_memberships', ['tenant_id'], unique=False)
    op.create_index('ix_tenant_memberships_user_id', 'tenant_memberships', ['user_id'], unique=False)

    # 3. Create support_access_sessions table
    op.create_table(
        'support_access_sessions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_uuid', sa.String(length=64), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False),
        sa.Column('admin_user_id', sa.Integer(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('ticket_reference', sa.String(length=100), nullable=True),
        sa.Column('authorized_by', sa.String(length=150), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoked_by_user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.tenant_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['admin_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['revoked_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_uuid'),
    )
    op.create_index('ix_support_access_sessions_id', 'support_access_sessions', ['id'], unique=False)
    op.create_index('ix_support_access_sessions_session_uuid', 'support_access_sessions', ['session_uuid'], unique=True)
    op.create_index('ix_support_access_sessions_tenant_id', 'support_access_sessions', ['tenant_id'], unique=False)
    op.create_index('ix_support_access_sessions_admin_user_id', 'support_access_sessions', ['admin_user_id'], unique=False)
    op.create_index('ix_support_access_sessions_is_active', 'support_access_sessions', ['is_active'], unique=False)

    # 4. Create tenant_policies table
    op.create_table(
        'tenant_policies',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False),
        sa.Column('policy_type', sa.String(length=50), nullable=False),
        sa.Column('policy_data', sa.JSON(), server_default='{}', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.tenant_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_tenant_policies_id', 'tenant_policies', ['id'], unique=False)
    op.create_index('ix_tenant_policies_tenant_id', 'tenant_policies', ['tenant_id'], unique=False)
    op.create_index('ix_tenant_policies_policy_type', 'tenant_policies', ['policy_type'], unique=False)

    # 5. Add tenant_id to documents
    op.add_column('documents', sa.Column('tenant_id', sa.String(length=64), server_default='default_tenant', nullable=False))
    op.create_index('ix_documents_tenant_id', 'documents', ['tenant_id'], unique=False)

    # 6. Add tenant_id to audit_logs
    op.add_column('audit_logs', sa.Column('tenant_id', sa.String(length=64), server_default='default_tenant', nullable=False))
    op.create_index('ix_audit_logs_tenant_id', 'audit_logs', ['tenant_id'], unique=False)

    # 7. Add tenant_id to review_queue
    op.add_column('review_queue', sa.Column('tenant_id', sa.String(length=64), server_default='default_tenant', nullable=False))
    op.create_index('ix_review_queue_tenant_id', 'review_queue', ['tenant_id'], unique=False)

    # 8. Seed default tenant
    op.execute(
        """
        INSERT INTO tenants (tenant_id, name, slug, deployment_profile, is_active, is_suspended, max_users, max_documents_per_month, max_storage_bytes, rate_limit_per_minute, data_retention_days, settings, created_at, updated_at)
        VALUES ('default_tenant', 'Default Organization', 'default', 'SAAS', true, false, 50, 10000, 53687091200, 120, 365, '{}', NOW(), NOW())
        ON CONFLICT (tenant_id) DO NOTHING;
        """
    )

    # 9. Assign existing users to default tenant
    op.execute(
        """
        INSERT INTO tenant_memberships (tenant_id, user_id, tenant_role, is_default, is_active, created_at, updated_at)
        SELECT 'default_tenant', u.id, 
               CASE WHEN u.role = 'ADMIN' THEN 'TENANT_ADMIN' ELSE 'TENANT_MEMBER' END,
               true, true, NOW(), NOW()
        FROM users u
        ON CONFLICT (tenant_id, user_id) DO NOTHING;
        """
    )

    # 10. Ensure existing documents, audit_logs, and review_queue have tenant_id set
    op.execute("UPDATE documents SET tenant_id = 'default_tenant' WHERE tenant_id IS NULL OR tenant_id = '';")
    op.execute("UPDATE audit_logs SET tenant_id = 'default_tenant' WHERE tenant_id IS NULL OR tenant_id = '';")
    op.execute("UPDATE review_queue SET tenant_id = 'default_tenant' WHERE tenant_id IS NULL OR tenant_id = '';")


def downgrade() -> None:
    op.drop_index('ix_review_queue_tenant_id', table_name='review_queue')
    op.drop_column('review_queue', 'tenant_id')

    op.drop_index('ix_audit_logs_tenant_id', table_name='audit_logs')
    op.drop_column('audit_logs', 'tenant_id')

    op.drop_index('ix_documents_tenant_id', table_name='documents')
    op.drop_column('documents', 'tenant_id')

    op.drop_index('ix_tenant_policies_policy_type', table_name='tenant_policies')
    op.drop_index('ix_tenant_policies_tenant_id', table_name='tenant_policies')
    op.drop_index('ix_tenant_policies_id', table_name='tenant_policies')
    op.drop_table('tenant_policies')

    op.drop_index('ix_support_access_sessions_is_active', table_name='support_access_sessions')
    op.drop_index('ix_support_access_sessions_admin_user_id', table_name='support_access_sessions')
    op.drop_index('ix_support_access_sessions_tenant_id', table_name='support_access_sessions')
    op.drop_index('ix_support_access_sessions_session_uuid', table_name='support_access_sessions')
    op.drop_index('ix_support_access_sessions_id', table_name='support_access_sessions')
    op.drop_table('support_access_sessions')

    op.drop_index('ix_tenant_memberships_user_id', table_name='tenant_memberships')
    op.drop_index('ix_tenant_memberships_tenant_id', table_name='tenant_memberships')
    op.drop_index('ix_tenant_memberships_id', table_name='tenant_memberships')
    op.drop_table('tenant_memberships')

    op.drop_index('ix_tenants_is_suspended', table_name='tenants')
    op.drop_index('ix_tenants_is_active', table_name='tenants')
    op.drop_index('ix_tenants_slug', table_name='tenants')
    op.drop_index('ix_tenants_tenant_id', table_name='tenants')
    op.drop_index('ix_tenants_id', table_name='tenants')
    op.drop_table('tenants')
