"""Phase 4: AP Approval Workflows, State Machine, and Controlled Agent Actions

Revision ID: 0004_phase4_approval_workflows
Revises: 0003_phase2_operational_agent
Create Date: 2026-10-23 19:40:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0004_phase4_approval_workflows'
down_revision = '0003_phase2_operational_agent'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. AP Approval Policies
    op.create_table(
        'ap_approval_policies',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('policy_name', sa.String(length=100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('min_amount', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
        sa.Column('max_amount', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('max_price_variance_percentage', sa.Numeric(precision=7, scale=4), nullable=False, server_default='0.00'),
        sa.Column('max_quantity_variance_percentage', sa.Numeric(precision=7, scale=4), nullable=False, server_default='0.00'),
        sa.Column('allow_non_po', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('require_grn_for_goods', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('require_vendor_verification', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('required_approver_role', sa.Enum('ADMIN', 'REVIEWER', 'EMPLOYEE', 'AUDITOR', name='userrole'), nullable=False, server_default='REVIEWER'),
        sa.Column('required_approvals_count', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('prevent_self_approval', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('escalation_timeout_hours', sa.Integer(), nullable=False, server_default='48'),
        sa.Column('auto_escalate_role', sa.Enum('ADMIN', 'REVIEWER', 'EMPLOYEE', 'AUDITOR', name='userrole'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_ap_approval_policies_id', 'ap_approval_policies', ['id'])
    op.create_index('ix_ap_approval_policies_policy_name', 'ap_approval_policies', ['policy_name'], unique=True)
    op.create_index('ix_ap_approval_policies_tenant_id', 'ap_approval_policies', ['tenant_id'])
    op.create_index('ix_ap_approval_policies_is_active', 'ap_approval_policies', ['is_active'])

    # 2. Workflow Cases
    op.create_table(
        'ap_workflow_cases',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('case_number', sa.String(length=100), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column('created_by_user_id', sa.Integer(), nullable=True),
        sa.Column('invoice_id', sa.Integer(), nullable=False),
        sa.Column('reconciliation_run_id', sa.Integer(), nullable=True),
        sa.Column('policy_id', sa.Integer(), nullable=True),
        sa.Column(
            'current_state',
            sa.Enum(
                'RECEIVED', 'EXTRACTED', 'RECONCILED', 'REVIEW_REQUIRED',
                'READY_FOR_APPROVAL', 'APPROVED', 'REJECTED', 'MISSING_INFO',
                'FAILED', 'CANCELLED', 'DUPLICATE_SUSPECTED', 'SYNC_PENDING',
                'SYNC_FAILED', 'CLOSED',
                name='workflowstate'
            ),
            nullable=False,
            server_default='RECEIVED'
        ),
        sa.Column('previous_state', sa.String(length=50), nullable=True),
        sa.Column('assigned_to_user_id', sa.Integer(), nullable=True),
        sa.Column('severity', sa.Enum('INFO', 'WARNING', 'ERROR', 'CRITICAL', name='findingseverity'), nullable=False, server_default='INFO'),
        sa.Column('priority', sa.String(length=20), nullable=False, server_default='MEDIUM'),
        sa.Column('total_amount', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
        sa.Column('currency', sa.String(length=10), nullable=False, server_default='INR'),
        sa.Column('total_variance_amount', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
        sa.Column('required_approvals_count', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('approvals_received_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('required_role', sa.String(length=50), nullable=False, server_default='REVIEWER'),
        sa.Column('evidence_snapshot', sa.JSON(), nullable=True),
        sa.Column('discrepancy_refs', sa.JSON(), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('escalated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoice_details.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reconciliation_run_id'], ['reconciliation_runs.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['policy_id'], ['ap_approval_policies.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['assigned_to_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_ap_workflow_cases_id', 'ap_workflow_cases', ['id'])
    op.create_index('ix_ap_workflow_cases_case_number', 'ap_workflow_cases', ['case_number'], unique=True)
    op.create_index('ix_ap_workflow_cases_tenant_id', 'ap_workflow_cases', ['tenant_id'])
    op.create_index('ix_ap_workflow_cases_invoice_id', 'ap_workflow_cases', ['invoice_id'])
    op.create_index('ix_ap_workflow_cases_current_state', 'ap_workflow_cases', ['current_state'])

    # 3. Workflow Events (Audit Trail)
    op.create_table(
        'ap_workflow_events',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('workflow_case_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('actor_type', sa.String(length=50), nullable=False, server_default='USER'),
        sa.Column('from_state', sa.String(length=50), nullable=False),
        sa.Column('to_state', sa.String(length=50), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('rationale', sa.Text(), nullable=False),
        sa.Column('evidence_refs', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['workflow_case_id'], ['ap_workflow_cases.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_ap_workflow_events_id', 'ap_workflow_events', ['id'])
    op.create_index('ix_ap_workflow_events_workflow_case_id', 'ap_workflow_events', ['workflow_case_id'])

    # 4. Transactional Outbox (Reliable Notifications)
    op.create_table(
        'workflow_outbox',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('case_id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column('event_type', sa.String(length=100), nullable=False),
        sa.Column('recipient_role', sa.String(length=50), nullable=True),
        sa.Column('recipient_user_id', sa.Integer(), nullable=True),
        sa.Column('deduplication_key', sa.String(length=255), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column(
            'status',
            sa.Enum('PENDING', 'SENT', 'FAILED', 'DEAD_LETTER', name='outboxstatus'),
            nullable=False,
            server_default='PENDING'
        ),
        sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_retries', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('next_retry_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['case_id'], ['ap_workflow_cases.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_workflow_outbox_id', 'workflow_outbox', ['id'])
    op.create_index('ix_workflow_outbox_case_id', 'workflow_outbox', ['case_id'])
    op.create_index('ix_workflow_outbox_deduplication_key', 'workflow_outbox', ['deduplication_key'], unique=True)
    op.create_index('ix_workflow_outbox_status', 'workflow_outbox', ['status'])
    op.create_index('ix_workflow_outbox_next_retry_at', 'workflow_outbox', ['next_retry_at'])


def downgrade() -> None:
    op.drop_table('workflow_outbox')
    op.drop_table('ap_workflow_events')
    op.drop_table('ap_workflow_cases')
    op.drop_table('ap_approval_policies')
    op.execute("DROP TYPE IF EXISTS outboxstatus;")
    op.execute("DROP TYPE IF EXISTS workflowstate;")
