"""Initial migration

Revision ID: 001
Revises: 
Create Date: 2026-02-27 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create initial tables."""
    
    # Create tenants table
    op.create_table(
        'tenants',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(255)),
        sa.Column('plan', sa.String(50), default='free'),
        sa.Column('status', sa.String(20), default='active'),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
    )
    
    # Create stores table
    op.create_table(
        'stores',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True)),
        sa.Column('platform', sa.String(50), default='shopify'),
        sa.Column('platform_store_id', sa.String(255)),
        sa.Column('domain', sa.String(255)),
        sa.Column('name', sa.String(255)),
        sa.Column('currency', sa.String(3), default='USD'),
        sa.Column('brand_tone', sa.String(50), default='friendly'),
        sa.Column('status', sa.String(20), default='active'),
        sa.Column('installed_at', sa.DateTime, default=sa.func.now()),
        sa.Column('frequency_caps', sa.JSON, default={'daily': 1, 'weekly': 3}),
        sa.Column('paused', sa.Boolean, default=False),
        sa.Column('access_token', sa.String(500)),
        sa.Column('hmac_secret', sa.String(500)),
        sa.Column('config_updated_at', sa.DateTime),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
    )
    
    # Create plans table
    op.create_table(
        'plans',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('slug', sa.String(100), unique=True, nullable=False),
        sa.Column('description', sa.Text),
        sa.Column('price_monthly', sa.Numeric(10, 2), default=0),
        sa.Column('revenue_share_percentage', sa.Numeric(5, 2), nullable=False),
        sa.Column('first_month_free', sa.Boolean, default=False),
        sa.Column('is_active', sa.Boolean, default=True),
        sa.Column('is_recommended', sa.Boolean, default=False),
        sa.Column('features', sa.Text),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create subscriptions table
    op.create_table(
        'subscriptions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('plan_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('shopify_subscription_id', sa.String(255)),
        sa.Column('shopify_recurring_charge_id', sa.String(255)),
        sa.Column('status', sa.String(20), default='active'),
        sa.Column('billing_cycle', sa.String(20), default='monthly'),
        sa.Column('current_period_start', sa.DateTime),
        sa.Column('current_period_end', sa.DateTime),
        sa.Column('cancelled_at', sa.DateTime),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create payments table
    op.create_table(
        'payments',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('subscription_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('shopify_payment_id', sa.String(255)),
        sa.Column('amount', sa.Numeric(10, 2), nullable=False),
        sa.Column('currency', sa.String(3), default='USD'),
        sa.Column('status', sa.String(20), default='pending'),
        sa.Column('payment_type', sa.String(20)),
        sa.Column('processed_at', sa.DateTime),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create usage_records table
    op.create_table(
        'usage_records',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('subscription_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('metric', sa.String(100), nullable=False),
        sa.Column('quantity', sa.Integer, default=0),
        sa.Column('recorded_at', sa.DateTime, default=sa.func.now()),
    )
    
    # Create invoices table
    op.create_table(
        'invoices',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('subscription_id', postgresql.UUID(as_uuid=True)),
        sa.Column('shopify_usage_charge_id', sa.String(255)),
        sa.Column('shopify_recurring_charge_id', sa.String(255)),
        sa.Column('shopify_billing_on', sa.DateTime),
        sa.Column('number', sa.String(50), unique=True, nullable=False),
        sa.Column('status', sa.String(20), default='pending'),
        sa.Column('amount', sa.Numeric(10, 2), nullable=False),
        sa.Column('currency', sa.String(3), default='USD'),
        sa.Column('description', sa.Text),
        sa.Column('order_reference', sa.String(255)),
        sa.Column('recovered_amount', sa.Numeric(12, 2)),
        sa.Column('fee_percentage', sa.Numeric(5, 2)),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create billing_events table
    op.create_table(
        'billing_events',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('order_id', postgresql.UUID(as_uuid=True)),
        sa.Column('message_id', postgresql.UUID(as_uuid=True)),
        sa.Column('revenue_amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('fee_percentage', sa.Numeric(5, 2), nullable=False),
        sa.Column('calculated_fee', sa.Numeric(12, 2), nullable=False),
        sa.Column('plan_type', sa.String(20), default='starter'),
        sa.Column('attribution_window_days', sa.Integer, default=7),
        sa.Column('billing_status', sa.String(20), default='pending'),
        sa.Column('billed_at', sa.DateTime, default=sa.func.now()),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
    )
    
    # Create store_billing_summaries table
    op.create_table(
        'store_billing_summaries',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('billing_period_start', sa.DateTime, nullable=False),
        sa.Column('billing_period_end', sa.DateTime, nullable=False),
        sa.Column('total_recovered_revenue', sa.Numeric(12, 2), default=0),
        sa.Column('free_tier_remaining', sa.Numeric(12, 2), default=200),
        sa.Column('billable_revenue', sa.Numeric(12, 2), default=0),
        sa.Column('calculated_fee', sa.Numeric(12, 2), default=0),
        sa.Column('ai_messages_sent', sa.Integer, default=0),
        sa.Column('ai_cost_incurred', sa.Numeric(10, 2), default=0),
        sa.Column('emails_sent', sa.Integer, default=0),
        sa.Column('status', sa.String(20), default='open'),
        sa.Column('invoice_id', postgresql.UUID(as_uuid=True)),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create store_billing_quotas table
    op.create_table(
        'store_billing_quotas',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('monthly_budget', sa.Numeric(10, 2), default=10.00),
        sa.Column('current_monthly_spent', sa.Numeric(10, 2), default=0),
        sa.Column('current_monthly_recovered', sa.Numeric(12, 2), default=0),
        sa.Column('reset_date', sa.DateTime),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create platform_safety_settings table
    op.create_table(
        'platform_safety_settings',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('platform', sa.String(50), nullable=False),
        sa.Column('setting_key', sa.String(100), nullable=False),
        sa.Column('setting_value', sa.Text),
        sa.Column('is_enabled', sa.Boolean, default=True),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # Create revenue_attributions table
    op.create_table(
        'revenue_attributions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('order_id', postgresql.UUID(as_uuid=True)),
        sa.Column('message_id', postgresql.UUID(as_uuid=True)),
        sa.Column('customer_id', postgresql.UUID(as_uuid=True)),
        sa.Column('attributed_amount', sa.Numeric(12, 2)),
        sa.Column('attribution_model', sa.String(50), default='last_ai_touch'),
        sa.Column('attribution_window_days', sa.Integer, default=7),
        sa.Column('attribution_reason', sa.String),
        sa.Column('is_billable', sa.Boolean, default=True),
        sa.Column('attributed_at', sa.DateTime, default=sa.func.now()),
        sa.Column('created_at', sa.DateTime, default=sa.func.now()),
    )
    
    # Create indexes
    op.create_index('idx_stores_domain', 'stores', ['domain'])
    op.create_index('idx_stores_tenant_id', 'stores', ['tenant_id'])
    op.create_index('idx_subscriptions_store_id', 'subscriptions', ['store_id'])
    op.create_index('idx_billing_events_store_id', 'billing_events', ['store_id'])
    op.create_index('idx_invoices_store_id', 'invoices', ['store_id'])
    op.create_index('idx_payments_store_id', 'payments', ['store_id'])
    op.create_index('idx_revenue_attributions_order_id', 'revenue_attributions', ['order_id'])
    op.create_index('idx_revenue_attributions_message_id', 'revenue_attributions', ['message_id'])


def downgrade() -> None:
    """Drop all tables."""
    op.drop_table('revenue_attributions')
    op.drop_table('platform_safety_settings')
    op.drop_table('store_billing_quotas')
    op.drop_table('store_billing_summaries')
    op.drop_table('billing_events')
    op.drop_table('invoices')
    op.drop_table('usage_records')
    op.drop_table('payments')
    op.drop_table('subscriptions')
    op.drop_table('plans')
    op.drop_table('stores')
    op.drop_table('tenants')
