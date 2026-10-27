"""Phase 10: Investigation Workflow, Case Resolution, and Specialist Expansion

Revision ID: 0008_phase10_investigation_workflow
Revises: 0007_phase9_multi_agent_intelligence
Create Date: 2026-10-27 21:38:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0008_phase10_investigation_workflow'
down_revision = '0007_phase9_multi_agent_intelligence'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Expand agentpersona enum in PostgreSQL if running on postgresql
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        new_personas = [
            'FINANCE_MATCHING_AGENT',
            'SUPPLIER_INTELLIGENCE_AGENT',
            'CONTRACT_COMPLIANCE_AGENT',
            'FRAUD_ANOMALY_AGENT',
            'FORECASTING_BI_AGENT',
            'WORKFLOW_RESOLUTION_AGENT',
        ]
        for p in new_personas:
            op.execute(sa.text(f"ALTER TYPE agentpersona ADD VALUE IF NOT EXISTS '{p}'"))

    # 2. Add workflow & case resolution columns to multi_agent_sessions
    op.add_column(
        'multi_agent_sessions',
        sa.Column('assigned_to_user_id', sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        'fk_multi_agent_sessions_assigned_to_user_id',
        'multi_agent_sessions',
        'users',
        ['assigned_to_user_id'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_index(
        'ix_multi_agent_sessions_assigned_to_user_id',
        'multi_agent_sessions',
        ['assigned_to_user_id']
    )

    op.add_column(
        'multi_agent_sessions',
        sa.Column('resolution_status', sa.String(length=50), nullable=False, server_default='OPEN')
    )
    op.create_index(
        'ix_multi_agent_sessions_resolution_status',
        'multi_agent_sessions',
        ['resolution_status']
    )

    op.add_column(
        'multi_agent_sessions',
        sa.Column('resolution_decision', sa.String(length=50), nullable=True)
    )

    op.add_column(
        'multi_agent_sessions',
        sa.Column('resolution_notes', sa.Text(), nullable=True)
    )

    op.add_column(
        'multi_agent_sessions',
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True)
    )

    op.add_column(
        'multi_agent_sessions',
        sa.Column('resolved_by_user_id', sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        'fk_multi_agent_sessions_resolved_by_user_id',
        'multi_agent_sessions',
        'users',
        ['resolved_by_user_id'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_index(
        'ix_multi_agent_sessions_resolved_by_user_id',
        'multi_agent_sessions',
        ['resolved_by_user_id']
    )

    op.add_column(
        'multi_agent_sessions',
        sa.Column('agent_execution_statuses_json', sa.Text(), nullable=True)
    )

    op.add_column(
        'multi_agent_sessions',
        sa.Column('tasks_json', sa.Text(), nullable=True)
    )

    op.add_column(
        'multi_agent_sessions',
        sa.Column('audit_trail_json', sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_index('ix_multi_agent_sessions_resolved_by_user_id', table_name='multi_agent_sessions')
    op.drop_constraint('fk_multi_agent_sessions_resolved_by_user_id', 'multi_agent_sessions', type_='foreignkey')
    op.drop_index('ix_multi_agent_sessions_resolution_status', table_name='multi_agent_sessions')
    op.drop_index('ix_multi_agent_sessions_assigned_to_user_id', table_name='multi_agent_sessions')
    op.drop_constraint('fk_multi_agent_sessions_assigned_to_user_id', 'multi_agent_sessions', type_='foreignkey')

    op.drop_column('multi_agent_sessions', 'audit_trail_json')
    op.drop_column('multi_agent_sessions', 'tasks_json')
    op.drop_column('multi_agent_sessions', 'agent_execution_statuses_json')
    op.drop_column('multi_agent_sessions', 'resolved_by_user_id')
    op.drop_column('multi_agent_sessions', 'resolved_at')
    op.drop_column('multi_agent_sessions', 'resolution_notes')
    op.drop_column('multi_agent_sessions', 'resolution_decision')
    op.drop_column('multi_agent_sessions', 'resolution_status')
    op.drop_column('multi_agent_sessions', 'assigned_to_user_id')
