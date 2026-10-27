"""Phase 9 / Multi-Agent Evolution: Multi-Agent Enterprise Finance, Procurement & Risk Intelligence Platform

Revision ID: 0007_phase9_multi_agent_intelligence
Revises: 0006_phase6_saas_tenancy
Create Date: 2026-10-27 20:55:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0007_phase9_multi_agent_intelligence'
down_revision = '0006_phase6_saas_tenancy'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing findingseverity enum in PostgreSQL
    findingseverity_enum = postgresql.ENUM(
        'INFO',
        'WARNING',
        'ERROR',
        'CRITICAL',
        name='findingseverity',
        create_type=False
    )

    # 1. multi_agent_sessions table
    op.create_table(
        'multi_agent_sessions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_uuid', sa.String(length=64), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column('case_id', sa.Integer(), nullable=True),
        sa.Column('document_id', sa.Integer(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column(
            'status',
            sa.Enum('INITIATED', 'ANALYZING', 'SYNTHESIZING', 'COMPLETED', 'FAILED', name='multiagentsessionstatus'),
            nullable=False,
            server_default='INITIATED'
        ),
        sa.Column('composite_risk_score', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column(
            'risk_level',
            sa.Enum('LOW', 'MEDIUM', 'HIGH', 'CRITICAL', name='risklevel'),
            nullable=False,
            server_default='LOW'
        ),
        sa.Column('confidence_score', sa.Float(), nullable=False, server_default='1.0'),
        sa.Column(
            'recommendation',
            sa.Enum('AUTO_APPROVE', 'HUMAN_REVIEW', 'ESCALATE_LEGAL', 'REJECT_FRAUD', name='recommendationtype'),
            nullable=False,
            server_default='HUMAN_REVIEW'
        ),
        sa.Column('executive_summary', sa.Text(), nullable=True),
        sa.Column('reconciliation_risk_score', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('procurement_risk_score', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('fraud_risk_score', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('operational_risk_score', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('risk_breakdown_json', sa.Text(), nullable=True),
        sa.Column('consensus_notes', sa.Text(), nullable=True),
        sa.Column('iterations_count', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('duration_ms', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['case_id'], ['ap_workflow_cases.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_multi_agent_sessions_id', 'multi_agent_sessions', ['id'])
    op.create_index('ix_multi_agent_sessions_session_uuid', 'multi_agent_sessions', ['session_uuid'], unique=True)
    op.create_index('ix_multi_agent_sessions_tenant_id', 'multi_agent_sessions', ['tenant_id'])
    op.create_index('ix_multi_agent_sessions_case_id', 'multi_agent_sessions', ['case_id'])
    op.create_index('ix_multi_agent_sessions_document_id', 'multi_agent_sessions', ['document_id'])
    op.create_index('ix_multi_agent_sessions_status', 'multi_agent_sessions', ['status'])
    op.create_index('ix_multi_agent_sessions_risk_level', 'multi_agent_sessions', ['risk_level'])
    op.create_index('ix_multi_agent_sessions_recommendation', 'multi_agent_sessions', ['recommendation'])

    # 2. specialist_agent_findings table
    op.create_table(
        'specialist_agent_findings',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('finding_uuid', sa.String(length=64), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column(
            'persona',
            sa.Enum('CHIEF_CONTROLLER', 'RECONCILIATION_SPECIALIST', 'PROCUREMENT_SPECIALIST', 'FRAUD_RISK_SPECIALIST', name='agentpersona'),
            nullable=False
        ),
        sa.Column('finding_type', sa.String(length=100), nullable=False),
        sa.Column('severity', findingseverity_enum, nullable=False, server_default='INFO'),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=False, server_default='1.0'),
        sa.Column('financial_impact', sa.Float(), nullable=True),
        sa.Column('evidence_citations_json', sa.Text(), nullable=True),
        sa.Column('metrics_payload_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['session_id'], ['multi_agent_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_specialist_agent_findings_id', 'specialist_agent_findings', ['id'])
    op.create_index('ix_specialist_agent_findings_finding_uuid', 'specialist_agent_findings', ['finding_uuid'], unique=True)
    op.create_index('ix_specialist_agent_findings_session_id', 'specialist_agent_findings', ['session_id'])
    op.create_index('ix_specialist_agent_findings_tenant_id', 'specialist_agent_findings', ['tenant_id'])
    op.create_index('ix_specialist_agent_findings_persona', 'specialist_agent_findings', ['persona'])
    op.create_index('ix_specialist_agent_findings_finding_type', 'specialist_agent_findings', ['finding_type'])
    op.create_index('ix_specialist_agent_findings_severity', 'specialist_agent_findings', ['severity'])

    # 3. agent_delegation_messages table
    op.create_table(
        'agent_delegation_messages',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('message_uuid', sa.String(length=64), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column(
            'from_persona',
            postgresql.ENUM('CHIEF_CONTROLLER', 'RECONCILIATION_SPECIALIST', 'PROCUREMENT_SPECIALIST', 'FRAUD_RISK_SPECIALIST', name='agentpersona', create_type=False),
            nullable=False
        ),
        sa.Column(
            'to_persona',
            postgresql.ENUM('CHIEF_CONTROLLER', 'RECONCILIATION_SPECIALIST', 'PROCUREMENT_SPECIALIST', 'FRAUD_RISK_SPECIALIST', name='agentpersona', create_type=False),
            nullable=False
        ),
        sa.Column(
            'message_type',
            sa.Enum('DELEGATION', 'RESPONSE', 'CHALLENGE', 'CONSENSUS', name='delegationmessagetype'),
            nullable=False,
            server_default='DELEGATION'
        ),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('structured_payload_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['session_id'], ['multi_agent_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_agent_delegation_messages_id', 'agent_delegation_messages', ['id'])
    op.create_index('ix_agent_delegation_messages_message_uuid', 'agent_delegation_messages', ['message_uuid'], unique=True)
    op.create_index('ix_agent_delegation_messages_session_id', 'agent_delegation_messages', ['session_id'])
    op.create_index('ix_agent_delegation_messages_tenant_id', 'agent_delegation_messages', ['tenant_id'])
    op.create_index('ix_agent_delegation_messages_from_persona', 'agent_delegation_messages', ['from_persona'])
    op.create_index('ix_agent_delegation_messages_to_persona', 'agent_delegation_messages', ['to_persona'])


def downgrade() -> None:
    op.drop_table('agent_delegation_messages')
    op.drop_table('specialist_agent_findings')
    op.drop_table('multi_agent_sessions')

    op.execute('DROP TYPE IF EXISTS delegationmessagetype CASCADE')
    op.execute('DROP TYPE IF EXISTS recommendationtype CASCADE')
    op.execute('DROP TYPE IF EXISTS risklevel CASCADE')
    op.execute('DROP TYPE IF EXISTS multiagentsessionstatus CASCADE')
    op.execute('DROP TYPE IF EXISTS agentpersona CASCADE')
