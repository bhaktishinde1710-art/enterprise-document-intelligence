"""Phase 11: Private Enterprise Finance Copilot & Document RAG Indexing

Revision ID: 0009_phase11_finance_copilot_rag
Revises: 0008_phase10_investigation_workflow
Create Date: 2026-10-28 20:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0009_phase11_finance_copilot_rag'
down_revision = '0008_phase10_investigation_workflow'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Create CopilotMessageRole enum in PostgreSQL if dialect is postgresql
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        op.execute(sa.text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'copilotmessagerole') THEN
                    CREATE TYPE copilotmessagerole AS ENUM ('user', 'assistant', 'system', 'tool');
                END IF;
            END$$;
        """))

    # 2. Create copilot_conversations table
    op.create_table(
        'copilot_conversations',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('conversation_uuid', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column('title', sa.String(length=255), nullable=False, server_default='New Finance Chat'),
        sa.Column('system_prompt_override', sa.Text(), nullable=True),
        sa.Column('is_archived', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_copilot_conversations_id', 'copilot_conversations', ['id'])
    op.create_index('ix_copilot_conversations_conversation_uuid', 'copilot_conversations', ['conversation_uuid'], unique=True)
    op.create_index('ix_copilot_conversations_user_id', 'copilot_conversations', ['user_id'])
    op.create_index('ix_copilot_conversations_tenant_id', 'copilot_conversations', ['tenant_id'])
    op.create_index('ix_copilot_conversations_is_archived', 'copilot_conversations', ['is_archived'])

    # 3. Create copilot_messages table
    if bind.dialect.name == 'postgresql':
        role_type = postgresql.ENUM('user', 'assistant', 'system', 'tool', name='copilotmessagerole', create_type=False)
    else:
        role_type = sa.Enum('user', 'assistant', 'system', 'tool', name='copilotmessagerole')
    op.create_table(
        'copilot_messages',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('message_uuid', sa.String(length=64), nullable=False),
        sa.Column('conversation_id', sa.Integer(), nullable=False),
        sa.Column('role', role_type, nullable=False, server_default='user'),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('thought_process', sa.Text(), nullable=True),
        sa.Column('citations_json', sa.Text(), nullable=True),
        sa.Column('tool_calls_json', sa.Text(), nullable=True),
        sa.Column('tool_results_json', sa.Text(), nullable=True),
        sa.Column('evidence_json', sa.Text(), nullable=True),
        sa.Column('agent_executions_json', sa.Text(), nullable=True),
        sa.Column('tokens_used', sa.Integer(), nullable=True),
        sa.Column('latency_ms', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['conversation_id'], ['copilot_conversations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_copilot_messages_id', 'copilot_messages', ['id'])
    op.create_index('ix_copilot_messages_message_uuid', 'copilot_messages', ['message_uuid'], unique=True)
    op.create_index('ix_copilot_messages_conversation_id', 'copilot_messages', ['conversation_id'])
    op.create_index('ix_copilot_messages_role', 'copilot_messages', ['role'])

    # 4. Create document_chunks table
    op.create_table(
        'document_chunks',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('chunk_uuid', sa.String(length=64), nullable=False),
        sa.Column('document_id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), nullable=False, server_default='default_tenant'),
        sa.Column('page_number', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('chunk_index', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('section_heading', sa.String(length=255), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('document_type', sa.String(length=50), nullable=True),
        sa.Column('source_record_type', sa.String(length=50), nullable=True),
        sa.Column('source_record_id', sa.String(length=100), nullable=True),
        sa.Column('embedding_json', sa.Text(), nullable=True),
        sa.Column('metadata_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_document_chunks_id', 'document_chunks', ['id'])
    op.create_index('ix_document_chunks_chunk_uuid', 'document_chunks', ['chunk_uuid'], unique=True)
    op.create_index('ix_document_chunks_document_id', 'document_chunks', ['document_id'])
    op.create_index('ix_document_chunks_tenant_id', 'document_chunks', ['tenant_id'])
    op.create_index('ix_document_chunks_tenant_doc', 'document_chunks', ['tenant_id', 'document_id'])
    op.create_index('ix_document_chunks_tenant_created', 'document_chunks', ['tenant_id', 'created_at'])


def downgrade() -> None:
    op.drop_table('document_chunks')
    op.drop_table('copilot_messages')
    op.drop_table('copilot_conversations')
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        op.execute(sa.text("DROP TYPE IF EXISTS copilotmessagerole"))
