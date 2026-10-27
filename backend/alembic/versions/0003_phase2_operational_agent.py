"""Phase 2: Operational Agent Backend and Tool Registry

Revision ID: 0003_phase2_operational_agent
Revises: 0002_phase1_ap_matching
Create Date: 2026-10-23 18:35:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0003_phase2_operational_agent'
down_revision = '0002_phase1_ap_matching'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Agent Conversations
    op.create_table(
        'agent_conversations',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('conversation_uuid', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column('title', sa.String(length=255), nullable=False, server_default='New Conversation'),
        sa.Column('system_prompt_override', sa.Text(), nullable=True),
        sa.Column('is_archived', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('metadata_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_agent_conversations_id', 'agent_conversations', ['id'])
    op.create_index('ix_agent_conversations_conversation_uuid', 'agent_conversations', ['conversation_uuid'], unique=True)
    op.create_index('ix_agent_conversations_user_id', 'agent_conversations', ['user_id'])
    op.create_index('ix_agent_conversations_tenant_id', 'agent_conversations', ['tenant_id'])
    op.create_index('ix_agent_conversations_is_archived', 'agent_conversations', ['is_archived'])

    # 2. Agent Messages
    op.create_table(
        'agent_messages',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('message_uuid', sa.String(length=64), nullable=False),
        sa.Column('conversation_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.Enum('USER', 'ASSISTANT', 'SYSTEM', 'TOOL', name='agentmessagerole'), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('thought_process', sa.Text(), nullable=True),
        sa.Column('citations_json', sa.Text(), nullable=True),
        sa.Column('tool_calls_json', sa.Text(), nullable=True),
        sa.Column('tool_results_json', sa.Text(), nullable=True),
        sa.Column('tokens_used', sa.Integer(), nullable=True),
        sa.Column('latency_ms', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['conversation_id'], ['agent_conversations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_agent_messages_id', 'agent_messages', ['id'])
    op.create_index('ix_agent_messages_message_uuid', 'agent_messages', ['message_uuid'], unique=True)
    op.create_index('ix_agent_messages_conversation_id', 'agent_messages', ['conversation_id'])
    op.create_index('ix_agent_messages_role', 'agent_messages', ['role'])

    # 3. Agent Tasks
    op.create_table(
        'agent_tasks',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('task_uuid', sa.String(length=64), nullable=False),
        sa.Column('conversation_id', sa.Integer(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column('task_type', sa.String(length=100), nullable=False, server_default='OPERATIONAL_INVESTIGATION'),
        sa.Column('status', sa.Enum('PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED', name='agenttaskstatus'), nullable=False),
        sa.Column('input_payload_json', sa.Text(), nullable=True),
        sa.Column('result_json', sa.Text(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('iterations_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('duration_ms', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['conversation_id'], ['agent_conversations.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_agent_tasks_id', 'agent_tasks', ['id'])
    op.create_index('ix_agent_tasks_task_uuid', 'agent_tasks', ['task_uuid'], unique=True)
    op.create_index('ix_agent_tasks_conversation_id', 'agent_tasks', ['conversation_id'])
    op.create_index('ix_agent_tasks_user_id', 'agent_tasks', ['user_id'])
    op.create_index('ix_agent_tasks_tenant_id', 'agent_tasks', ['tenant_id'])
    op.create_index('ix_agent_tasks_task_type', 'agent_tasks', ['task_type'])
    op.create_index('ix_agent_tasks_status', 'agent_tasks', ['status'])


def downgrade() -> None:
    op.drop_table('agent_tasks')
    op.drop_table('agent_messages')
    op.drop_table('agent_conversations')
