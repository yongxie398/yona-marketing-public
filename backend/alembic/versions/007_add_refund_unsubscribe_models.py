"""Add refund and unsubscribe models

Revision ID: 007
Revises: db02f82206bd
Create Date: 2026-04-07 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
import uuid

# revision identifiers, used by Alembic.
revision: str = '007'
down_revision: Union[str, None] = 'db02f82206bd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create refund_requests table
    op.create_table(
        'refund_requests',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('store_id', UUID(as_uuid=True), sa.ForeignKey('stores.id'), nullable=False),
        sa.Column('invoice_id', UUID(as_uuid=True), sa.ForeignKey('invoices.id'), nullable=False),
        sa.Column('amount_requested', sa.Numeric(10, 2), nullable=False),
        sa.Column('amount_approved', sa.Numeric(10, 2), nullable=True),
        sa.Column('currency', sa.String(3), default='USD'),
        sa.Column('reason_category', sa.String(50), nullable=True),
        sa.Column('reason_details', sa.Text, nullable=True),
        sa.Column('status', sa.String(20), default='pending'),
        sa.Column('eligibility_status', sa.String(20), nullable=True),
        sa.Column('shopify_refund_id', sa.String(255), nullable=True),
        sa.Column('shopify_credit_id', sa.String(255), nullable=True),
        sa.Column('admin_notes', sa.Text, nullable=True),
        sa.Column('requested_by', UUID(as_uuid=True), nullable=True),
        sa.Column('reviewed_by', UUID(as_uuid=True), nullable=True),
        sa.Column('reviewed_at', sa.DateTime, nullable=True),
        sa.Column('completed_at', sa.DateTime, nullable=True),
        sa.Column('processed_at', sa.DateTime, nullable=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )

    # Create refund_policies table
    op.create_table(
        'refund_policies',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('plan_slug', sa.String(50), nullable=False),
        sa.Column('auto_refund_days', sa.Integer, default=14),
        sa.Column('auto_refund_max_amount', sa.Numeric(10, 2), default=100.00),
        sa.Column('prorated_refund_enabled', sa.Boolean, default=True),
        sa.Column('is_active', sa.Boolean, default=True),
        sa.Column('effective_from', sa.DateTime, nullable=False, default=sa.func.now()),
        sa.Column('effective_to', sa.DateTime, nullable=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )

    # Create cancellation_requests table
    op.create_table(
        'cancellation_requests',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('store_id', UUID(as_uuid=True), sa.ForeignKey('stores.id'), nullable=False),
        sa.Column('subscription_id', UUID(as_uuid=True), sa.ForeignKey('subscriptions.id'), nullable=False),
        sa.Column('reason_category', sa.String(50), nullable=True),
        sa.Column('reason_details', sa.Text, nullable=True),
        sa.Column('experience_rating', sa.Integer, nullable=True),
        sa.Column('nps_score', sa.Integer, nullable=True),
        sa.Column('status', sa.String(20), default='pending'),
        sa.Column('effective_date', sa.DateTime, nullable=True),
        sa.Column('retention_offer_shown', sa.Boolean, default=False),
        sa.Column('retention_offer_accepted', sa.Boolean, default=False),
        sa.Column('retention_offer_type', sa.String(50), nullable=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('processed_at', sa.DateTime, nullable=True),
        sa.Column('processed_by', UUID(as_uuid=True), nullable=True),
    )

    # Create email_preferences table
    op.create_table(
        'email_preferences',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('customer_id', UUID(as_uuid=True), sa.ForeignKey('customers.id'), nullable=False),
        sa.Column('store_id', UUID(as_uuid=True), sa.ForeignKey('stores.id'), nullable=False),
        sa.Column('cart_abandonment', sa.Boolean, default=True),
        sa.Column('browse_abandonment', sa.Boolean, default=True),
        sa.Column('post_purchase', sa.Boolean, default=True),
        sa.Column('repeat_purchase', sa.Boolean, default=True),
        sa.Column('marketing', sa.Boolean, default=True),
        sa.Column('all_marketing', sa.Boolean, default=True),
        sa.Column('unsubscribed_at', sa.DateTime, nullable=True),
        sa.Column('unsubscribe_reason', sa.Text, nullable=True),
        sa.Column('unsubscribe_source', sa.String(50), nullable=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
        sa.UniqueConstraint('customer_id', 'store_id', name='unique_customer_store_preferences'),
    )

    # Create unsubscribe_logs table
    op.create_table(
        'unsubscribe_logs',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
        sa.Column('customer_id', UUID(as_uuid=True), sa.ForeignKey('customers.id'), nullable=False),
        sa.Column('store_id', UUID(as_uuid=True), sa.ForeignKey('stores.id'), nullable=False),
        sa.Column('action', sa.String(20), nullable=False),
        sa.Column('source', sa.String(50), nullable=False),
        sa.Column('ip_address', sa.String(45), nullable=True),
        sa.Column('user_agent', sa.Text, nullable=True),
        sa.Column('previous_preferences', sa.Text, nullable=True),
        sa.Column('new_preferences', sa.Text, nullable=True),
        sa.Column('reason', sa.Text, nullable=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
    )

    # Create indexes for better query performance
    op.create_index('ix_refund_requests_store_id', 'refund_requests', ['store_id'])
    op.create_index('ix_refund_requests_invoice_id', 'refund_requests', ['invoice_id'])
    op.create_index('ix_refund_requests_status', 'refund_requests', ['status'])
    op.create_index('ix_cancellation_requests_store_id', 'cancellation_requests', ['store_id'])
    op.create_index('ix_email_preferences_customer_id', 'email_preferences', ['customer_id'])
    op.create_index('ix_unsubscribe_logs_customer_id', 'unsubscribe_logs', ['customer_id'])
    op.create_index('ix_unsubscribe_logs_created_at', 'unsubscribe_logs', ['created_at'])


def downgrade() -> None:
    # Drop indexes
    op.drop_index('ix_unsubscribe_logs_created_at', table_name='unsubscribe_logs')
    op.drop_index('ix_unsubscribe_logs_customer_id', table_name='unsubscribe_logs')
    op.drop_index('ix_email_preferences_customer_id', table_name='email_preferences')
    op.drop_index('ix_cancellation_requests_store_id', table_name='cancellation_requests')
    op.drop_index('ix_refund_requests_status', table_name='refund_requests')
    op.drop_index('ix_refund_requests_invoice_id', table_name='refund_requests')
    op.drop_index('ix_refund_requests_store_id', table_name='refund_requests')

    # Drop tables
    op.drop_table('unsubscribe_logs')
    op.drop_table('email_preferences')
    op.drop_table('cancellation_requests')
    op.drop_table('refund_policies')
    op.drop_table('refund_requests')
