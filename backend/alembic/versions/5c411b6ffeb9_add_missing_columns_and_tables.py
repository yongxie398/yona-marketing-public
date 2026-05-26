"""Add_missing_columns_and_tables

Revision ID: 5c411b6ffeb9
Revises: b6f638426f22
Create Date: 2026-03-04 10:55:25.613948

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '5c411b6ffeb9'
down_revision: Union[str, None] = 'b6f638426f22'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def column_exists(table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table"""
    from alembic import context
    from sqlalchemy import inspect
    
    bind = op.get_context().bind
    insp = inspect(bind)
    columns = [c['name'] for c in insp.get_columns(table_name)]
    return column_name in columns


def table_exists(table_name: str) -> bool:
    """Check if a table exists"""
    from alembic import context
    from sqlalchemy import inspect
    
    bind = op.get_context().bind
    insp = inspect(bind)
    return table_name in insp.get_table_names()


def upgrade() -> None:
    # ============================================
    # Add missing columns to stores table
    # ============================================
    if not column_exists('stores', 'onboarding_complete'):
        op.add_column('stores', sa.Column('onboarding_complete', sa.Boolean(), nullable=True, server_default='false'))
    
    # ============================================
    # Add missing columns to content_templates table
    # ============================================
    if not column_exists('content_templates', 'brand_voice'):
        op.add_column('content_templates', sa.Column('brand_voice', sa.String(length=50), nullable=True))
    
    # ============================================
    # Add missing columns to messages table
    # ============================================
    if not column_exists('messages', 'clicked_at'):
        op.add_column('messages', sa.Column('clicked_at', sa.DateTime(timezone=True), nullable=True))
    if not column_exists('messages', 'opened_at'):
        op.add_column('messages', sa.Column('opened_at', sa.DateTime(timezone=True), nullable=True))
    
    # ============================================
    # Add missing columns to payments table
    # ============================================
    if not column_exists('payments', 'invoice_number'):
        op.add_column('payments', sa.Column('invoice_number', sa.String(length=255), nullable=True))
    if not column_exists('payments', 'invoice_url'):
        op.add_column('payments', sa.Column('invoice_url', sa.String(length=500), nullable=True))
    if not column_exists('payments', 'payment_intent_id'):
        op.add_column('payments', sa.Column('payment_intent_id', sa.String(length=255), nullable=True))
    if not column_exists('payments', 'payment_method'):
        op.add_column('payments', sa.Column('payment_method', sa.String(length=50), nullable=True))
    
    # ============================================
    # Add missing columns to plans table
    # ============================================
    if not column_exists('plans', 'ai_budget_monthly'):
        op.add_column('plans', sa.Column('ai_budget_monthly', sa.Numeric(precision=10, scale=2), nullable=True))
    if not column_exists('plans', 'ai_messages_limit'):
        op.add_column('plans', sa.Column('ai_messages_limit', sa.Integer(), nullable=True))
    if not column_exists('plans', 'free_tier_amount'):
        op.add_column('plans', sa.Column('free_tier_amount', sa.Numeric(precision=10, scale=2), nullable=True))
    if not column_exists('plans', 'price_annually'):
        op.add_column('plans', sa.Column('price_annually', sa.Numeric(precision=10, scale=2), nullable=True))
    
    # ============================================
    # Add missing columns to platform_safety_settings table
    # ============================================
    if not column_exists('platform_safety_settings', 'description'):
        op.add_column('platform_safety_settings', sa.Column('description', sa.Text(), nullable=True))
    if not column_exists('platform_safety_settings', 'updated_by'):
        op.add_column('platform_safety_settings', sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True))
    
    # ============================================
    # Add missing columns to subscriptions table
    # ============================================
    if not column_exists('subscriptions', 'shopify_balance_used'):
        op.add_column('subscriptions', sa.Column('shopify_balance_used', sa.Numeric(precision=10, scale=2), nullable=True))
    if not column_exists('subscriptions', 'shopify_capped_amount'):
        op.add_column('subscriptions', sa.Column('shopify_capped_amount', sa.Numeric(precision=10, scale=2), nullable=True))
    if not column_exists('subscriptions', 'shopify_status'):
        op.add_column('subscriptions', sa.Column('shopify_status', sa.String(length=50), nullable=True))
    if not column_exists('subscriptions', 'trial_ends_at'):
        op.add_column('subscriptions', sa.Column('trial_ends_at', sa.DateTime(timezone=True), nullable=True))
    
    # ============================================
    # Create missing ai_prompt_templates table
    # ============================================
    if not table_exists('ai_prompt_templates'):
        op.create_table(
            'ai_prompt_templates',
            sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
            sa.Column('name', sa.String(length=255), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('template_type', sa.String(length=50), nullable=False),
            sa.Column('content', sa.Text(), nullable=False),
            sa.Column('variables', sa.JSON(), nullable=True),
            sa.Column('is_active', sa.Boolean(), nullable=True, server_default='true'),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'))
        )
        
        # Create index on ai_prompt_templates
        op.create_index('idx_ai_prompt_templates_type', 'ai_prompt_templates', ['template_type'])
        op.create_index('idx_ai_prompt_templates_active', 'ai_prompt_templates', ['is_active'])


def downgrade() -> None:
    # Drop ai_prompt_templates table
    if table_exists('ai_prompt_templates'):
        op.drop_table('ai_prompt_templates')
    
    # Remove columns from subscriptions
    if column_exists('subscriptions', 'trial_ends_at'):
        op.drop_column('subscriptions', 'trial_ends_at')
    if column_exists('subscriptions', 'shopify_status'):
        op.drop_column('subscriptions', 'shopify_status')
    if column_exists('subscriptions', 'shopify_capped_amount'):
        op.drop_column('subscriptions', 'shopify_capped_amount')
    if column_exists('subscriptions', 'shopify_balance_used'):
        op.drop_column('subscriptions', 'shopify_balance_used')
    
    # Remove columns from platform_safety_settings
    if column_exists('platform_safety_settings', 'updated_by'):
        op.drop_column('platform_safety_settings', 'updated_by')
    if column_exists('platform_safety_settings', 'description'):
        op.drop_column('platform_safety_settings', 'description')
    
    # Remove columns from plans
    if column_exists('plans', 'price_annually'):
        op.drop_column('plans', 'price_annually')
    if column_exists('plans', 'free_tier_amount'):
        op.drop_column('plans', 'free_tier_amount')
    if column_exists('plans', 'ai_messages_limit'):
        op.drop_column('plans', 'ai_messages_limit')
    if column_exists('plans', 'ai_budget_monthly'):
        op.drop_column('plans', 'ai_budget_monthly')
    
    # Remove columns from payments
    if column_exists('payments', 'payment_method'):
        op.drop_column('payments', 'payment_method')
    if column_exists('payments', 'payment_intent_id'):
        op.drop_column('payments', 'payment_intent_id')
    if column_exists('payments', 'invoice_url'):
        op.drop_column('payments', 'invoice_url')
    if column_exists('payments', 'invoice_number'):
        op.drop_column('payments', 'invoice_number')
    
    # Remove columns from messages
    if column_exists('messages', 'opened_at'):
        op.drop_column('messages', 'opened_at')
    if column_exists('messages', 'clicked_at'):
        op.drop_column('messages', 'clicked_at')
    
    # Remove columns from content_templates
    if column_exists('content_templates', 'brand_voice'):
        op.drop_column('content_templates', 'brand_voice')
    
    # Remove columns from stores
    if column_exists('stores', 'onboarding_complete'):
        op.drop_column('stores', 'onboarding_complete')
