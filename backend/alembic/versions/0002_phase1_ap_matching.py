"""Phase 1: Accounts Payable domain model and three-way matching

Revision ID: 0002_phase1_ap_matching
Revises: 0001_initial
Create Date: 2026-10-23 17:45:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0002_phase1_ap_matching'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Vendors
    op.create_table(
        'vendors',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('vendor_code', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('tax_id', sa.String(length=50), nullable=True),
        sa.Column('address', sa.Text(), nullable=True),
        sa.Column('contact_email', sa.String(length=255), nullable=True),
        sa.Column('contact_phone', sa.String(length=50), nullable=True),
        sa.Column('currency', sa.String(length=10), nullable=False, server_default='INR'),
        sa.Column('payment_terms', sa.String(length=100), nullable=True, server_default='NET30'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('tenant_id', sa.String(length=64), nullable=True, server_default='default_tenant'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_vendors_id'), 'vendors', ['id'], unique=False)
    op.create_index(op.f('ix_vendors_vendor_code'), 'vendors', ['vendor_code'], unique=True)
    op.create_index(op.f('ix_vendors_name'), 'vendors', ['name'], unique=False)
    op.create_index(op.f('ix_vendors_tax_id'), 'vendors', ['tax_id'], unique=False)

    # 2. Purchase Orders
    op.create_table(
        'purchase_orders',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('po_number', sa.String(length=100), nullable=False),
        sa.Column('vendor_id', sa.Integer(), nullable=True),
        sa.Column('vendor_name', sa.String(length=255), nullable=False),
        sa.Column('order_date', sa.Date(), nullable=False),
        sa.Column('expected_delivery_date', sa.Date(), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='ISSUED'),
        sa.Column('currency', sa.String(length=10), nullable=False, server_default='INR'),
        sa.Column('subtotal', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('tax_amount', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
        sa.Column('freight_amount', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
        sa.Column('discount_amount', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
        sa.Column('total_amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('payment_terms', sa.String(length=100), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=True, server_default='default_tenant'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['vendor_id'], ['vendors.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_purchase_orders_id'), 'purchase_orders', ['id'], unique=False)
    op.create_index(op.f('ix_purchase_orders_po_number'), 'purchase_orders', ['po_number'], unique=True)
    op.create_index(op.f('ix_purchase_orders_vendor_id'), 'purchase_orders', ['vendor_id'], unique=False)

    # 3. Purchase Order Lines
    op.create_table(
        'purchase_order_lines',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('po_id', sa.Integer(), nullable=False),
        sa.Column('line_number', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('item_code', sa.String(length=100), nullable=True),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('quantity', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('unit_price', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('uom', sa.String(length=20), nullable=False, server_default='EA'),
        sa.Column('line_total', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('tax_rate', sa.Numeric(precision=5, scale=2), nullable=True, server_default='0.00'),
        sa.Column('discount_amount', sa.Numeric(precision=14, scale=2), nullable=True, server_default='0.00'),
        sa.Column('received_quantity', sa.Numeric(precision=10, scale=2), nullable=False, server_default='0.00'),
        sa.Column('invoiced_quantity', sa.Numeric(precision=10, scale=2), nullable=False, server_default='0.00'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['po_id'], ['purchase_orders.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_purchase_order_lines_id'), 'purchase_order_lines', ['id'], unique=False)
    op.create_index(op.f('ix_purchase_order_lines_po_id'), 'purchase_order_lines', ['po_id'], unique=False)

    # 4. Goods Receipts
    op.create_table(
        'goods_receipts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('grn_number', sa.String(length=100), nullable=False),
        sa.Column('po_id', sa.Integer(), nullable=True),
        sa.Column('po_number', sa.String(length=100), nullable=True),
        sa.Column('vendor_id', sa.Integer(), nullable=True),
        sa.Column('vendor_name', sa.String(length=255), nullable=True),
        sa.Column('receipt_date', sa.Date(), nullable=False),
        sa.Column('carrier_tracking_number', sa.String(length=100), nullable=True),
        sa.Column('delivery_note_ref', sa.String(length=100), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='RECEIVED'),
        sa.Column('received_by_user_id', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=True, server_default='default_tenant'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['po_id'], ['purchase_orders.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['vendor_id'], ['vendors.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['received_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_goods_receipts_id'), 'goods_receipts', ['id'], unique=False)
    op.create_index(op.f('ix_goods_receipts_grn_number'), 'goods_receipts', ['grn_number'], unique=True)

    # 5. Goods Receipt Lines
    op.create_table(
        'goods_receipt_lines',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('grn_id', sa.Integer(), nullable=False),
        sa.Column('po_line_id', sa.Integer(), nullable=True),
        sa.Column('line_number', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('item_code', sa.String(length=100), nullable=True),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('received_quantity', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('accepted_quantity', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('rejected_quantity', sa.Numeric(precision=10, scale=2), nullable=False, server_default='0.00'),
        sa.Column('uom', sa.String(length=20), nullable=False, server_default='EA'),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['grn_id'], ['goods_receipts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['po_line_id'], ['purchase_order_lines.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_goods_receipt_lines_id'), 'goods_receipt_lines', ['id'], unique=False)
    op.create_index(op.f('ix_goods_receipt_lines_grn_id'), 'goods_receipt_lines', ['grn_id'], unique=False)

    # 6. Allocations
    op.create_table(
        'invoice_po_allocations',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('invoice_id', sa.Integer(), nullable=False),
        sa.Column('po_id', sa.Integer(), nullable=False),
        sa.Column('allocated_amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoice_details.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['po_id'], ['purchase_orders.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'invoice_line_allocations',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('invoice_line_id', sa.Integer(), nullable=False),
        sa.Column('po_line_id', sa.Integer(), nullable=True),
        sa.Column('grn_line_id', sa.Integer(), nullable=True),
        sa.Column('allocated_quantity', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('allocated_amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('match_type', sa.String(length=50), nullable=False, server_default='EXACT_CODE'),
        sa.Column('confidence_score', sa.Numeric(precision=5, scale=4), nullable=False, server_default='1.0000'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['invoice_line_id'], ['invoice_line_items.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['po_line_id'], ['purchase_order_lines.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['grn_line_id'], ['goods_receipt_lines.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )

    # 7. Reconciliation Runs & Findings
    op.create_table(
        'reconciliation_runs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('run_number', sa.String(length=100), nullable=False),
        sa.Column('invoice_id', sa.Integer(), nullable=False),
        sa.Column('po_id', sa.Integer(), nullable=True),
        sa.Column('grn_id', sa.Integer(), nullable=True),
        sa.Column('match_mode', sa.String(length=50), nullable=False, server_default='THREE_WAY'),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='PENDING_MATCH'),
        sa.Column('ruleset_version', sa.String(length=50), nullable=False, server_default='v1.0.0'),
        sa.Column('rules_applied_snapshot', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('input_summary_snapshot', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('executed_by_user_id', sa.Integer(), nullable=True),
        sa.Column('execution_duration_ms', sa.Float(), nullable=True),
        sa.Column('summary', sa.Text(), nullable=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=True, server_default='default_tenant'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoice_details.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['po_id'], ['purchase_orders.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['grn_id'], ['goods_receipts.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['executed_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_reconciliation_runs_id'), 'reconciliation_runs', ['id'], unique=False)
    op.create_index(op.f('ix_reconciliation_runs_run_number'), 'reconciliation_runs', ['run_number'], unique=True)
    op.create_index(op.f('ix_reconciliation_runs_invoice_id'), 'reconciliation_runs', ['invoice_id'], unique=False)

    op.create_table(
        'reconciliation_findings',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('reconciliation_run_id', sa.Integer(), nullable=False),
        sa.Column('finding_code', sa.String(length=100), nullable=False),
        sa.Column('rule_id', sa.String(length=100), nullable=False),
        sa.Column('rule_version', sa.String(length=50), nullable=False, server_default='1.0'),
        sa.Column('severity', sa.String(length=50), nullable=False, server_default='ERROR'),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('invoice_id', sa.Integer(), nullable=True),
        sa.Column('invoice_line_id', sa.Integer(), nullable=True),
        sa.Column('po_id', sa.Integer(), nullable=True),
        sa.Column('po_line_id', sa.Integer(), nullable=True),
        sa.Column('grn_id', sa.Integer(), nullable=True),
        sa.Column('grn_line_id', sa.Integer(), nullable=True),
        sa.Column('expected_value', sa.Text(), nullable=True),
        sa.Column('actual_value', sa.Text(), nullable=True),
        sa.Column('variance_amount', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('variance_percentage', sa.Numeric(precision=7, scale=4), nullable=True),
        sa.Column('tolerance_threshold', sa.String(length=100), nullable=True),
        sa.Column('is_review_required', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('source_evidence', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('recommended_action', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['reconciliation_run_id'], ['reconciliation_runs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_reconciliation_findings_id'), 'reconciliation_findings', ['id'], unique=False)
    op.create_index(op.f('ix_reconciliation_findings_reconciliation_run_id'), 'reconciliation_findings', ['reconciliation_run_id'], unique=False)

    # 8. Approval Cases & Decision History
    op.create_table(
        'ap_approval_cases',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('case_number', sa.String(length=100), nullable=False),
        sa.Column('invoice_id', sa.Integer(), nullable=False),
        sa.Column('reconciliation_run_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='PENDING_APPROVAL'),
        sa.Column('approval_tier', sa.String(length=50), nullable=False, server_default='TIER_1_AP_CLERK'),
        sa.Column('required_approver_role', sa.String(length=50), nullable=False, server_default='REVIEWER'),
        sa.Column('total_variance_amount', sa.Numeric(precision=14, scale=2), nullable=False, server_default='0.00'),
        sa.Column('priority', sa.String(length=20), nullable=False, server_default='MEDIUM'),
        sa.Column('assigned_to_user_id', sa.Integer(), nullable=True),
        sa.Column('final_decision', sa.String(length=50), nullable=True),
        sa.Column('final_decision_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('final_decided_by_id', sa.Integer(), nullable=True),
        sa.Column('tenant_id', sa.String(length=64), nullable=True, server_default='default_tenant'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['invoice_id'], ['invoice_details.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reconciliation_run_id'], ['reconciliation_runs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['assigned_to_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['final_decided_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ap_approval_cases_id'), 'ap_approval_cases', ['id'], unique=False)
    op.create_index(op.f('ix_ap_approval_cases_case_number'), 'ap_approval_cases', ['case_number'], unique=True)
    op.create_index(op.f('ix_ap_approval_cases_reconciliation_run_id'), 'ap_approval_cases', ['reconciliation_run_id'], unique=True)

    op.create_table(
        'ap_decision_history',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('approval_case_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('comment', sa.Text(), nullable=False),
        sa.Column('justification_category', sa.String(length=100), nullable=True),
        sa.Column('previous_status', sa.String(length=50), nullable=False),
        sa.Column('new_status', sa.String(length=50), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['approval_case_id'], ['ap_approval_cases.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ap_decision_history_id'), 'ap_decision_history', ['id'], unique=False)
    op.create_index(op.f('ix_ap_decision_history_approval_case_id'), 'ap_decision_history', ['approval_case_id'], unique=False)


def downgrade() -> None:
    op.drop_table('ap_decision_history')
    op.drop_table('ap_approval_cases')
    op.drop_table('reconciliation_findings')
    op.drop_table('reconciliation_runs')
    op.drop_table('invoice_line_allocations')
    op.drop_table('invoice_po_allocations')
    op.drop_table('goods_receipt_lines')
    op.drop_table('goods_receipts')
    op.drop_table('purchase_order_lines')
    op.drop_table('purchase_orders')
    op.drop_table('vendors')
