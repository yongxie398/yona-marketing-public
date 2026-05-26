"""Add remaining schema gaps for Supabase

Revision ID: 5d411b6ffec0
Revises: 5c411b6ffeb9
Create Date: 2026-03-18 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '5d411b6ffec0'
down_revision: Union[str, None] = '5c411b6ffeb9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def column_exists(table_name: str, column_name: str) -> bool:
    """Check if a column exists in a table"""
    from sqlalchemy import inspect
    bind = op.get_context().bind
    insp = inspect(bind)
    columns = [c['name'] for c in insp.get_columns(table_name)]
    return column_name in columns


def table_exists(table_name: str) -> bool:
    """Check if a table exists"""
    from sqlalchemy import inspect
    bind = op.get_context().bind
    insp = inspect(bind)
    return table_name in insp.get_table_names()


def upgrade() -> None:
    """Add missing tables and columns for Supabase."""
    
    # 1. Add missing columns to 'stores' table
    if table_exists('stores'):
        if not column_exists('stores', 'onboarding_step'):
            op.add_column('stores', sa.Column('onboarding_step', sa.String(50), nullable=True))
            print("✅ Added 'onboarding_step' column to stores table")
    
    # 2. Add missing columns to 'orders' table
    if table_exists('orders'):
        if not column_exists('orders', 'total_price'):
            op.add_column('orders', sa.Column('total_price', sa.Numeric(10, 2), nullable=True))
            print("✅ Added 'total_price' column to orders table")
        
        if not column_exists('orders', 'order_id'):
            op.add_column('orders', sa.Column('order_id', sa.String(255), nullable=True))
            print("✅ Added 'order_id' column to orders table")
    
    # 3. Add missing columns to 'ai_contexts' table
    if table_exists('ai_contexts'):
        if not column_exists('ai_contexts', 'context_data'):
            op.add_column('ai_contexts', sa.Column('context_data', sa.JSON, nullable=True))
            print("✅ Added 'context_data' column to ai_contexts table")
    
    # 4. Add missing columns to 'fatigue_state' table
    if table_exists('fatigue_state'):
        if not column_exists('fatigue_state', 'communication_type'):
            op.add_column('fatigue_state', sa.Column('communication_type', sa.String(50), nullable=True))
            print("✅ Added 'communication_type' column to fatigue_state table")
        
        if not column_exists('fatigue_state', 'last_sent'):
            op.add_column('fatigue_state', sa.Column('last_sent', sa.DateTime, nullable=True))
            print("✅ Added 'last_sent' column to fatigue_state table")
    
    # 5. Add missing columns to 'revenue_attributions' table
    if table_exists('revenue_attributions'):
        if not column_exists('revenue_attributions', 'store_id'):
            op.add_column('revenue_attributions', sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=True))
            print("✅ Added 'store_id' column to revenue_attributions table")
        
        if not column_exists('revenue_attributions', 'campaign_id'):
            op.add_column('revenue_attributions', sa.Column('campaign_id', postgresql.UUID(as_uuid=True), nullable=True))
            print("✅ Added 'campaign_id' column to revenue_attributions table")
        
        if not column_exists('revenue_attributions', 'attributed_revenue'):
            op.add_column('revenue_attributions', sa.Column('attributed_revenue', sa.Numeric(10, 2), default=0))
            print("✅ Added 'attributed_revenue' column to revenue_attributions table")
    
    # 6. Create 'campaigns' table if it doesn't exist
    if not table_exists('campaigns'):
        op.create_table(
            'campaigns',
            sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('description', sa.Text),
            sa.Column('status', sa.String(20), default='draft'),
            sa.Column('trigger_type', sa.String(50), nullable=False),
            sa.Column('template_id', sa.String(255)),
            sa.Column('schedule_config', sa.JSON, default={}),
            sa.Column('filters', sa.JSON, default={}),
            sa.Column('created_at', sa.DateTime, default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime, default=sa.func.now(), onupdate=sa.func.now()),
            sa.Column('started_at', sa.DateTime),
            sa.Column('completed_at', sa.DateTime),
        )
        
        # Create foreign key
        op.create_foreign_key('fk_campaigns_store', 'campaigns', 'stores', ['store_id'], ['id'])
        
        # Create indexes
        op.create_index('idx_campaigns_store_id', 'campaigns', ['store_id'])
        op.create_index('idx_campaigns_status', 'campaigns', ['status'])
        op.create_index('idx_campaigns_trigger_type', 'campaigns', ['trigger_type'])
        
        print("✅ Created 'campaigns' table")
    
    print("\n🎉 Supabase schema sync completed successfully!")


def downgrade() -> None:
    """Remove added tables and columns."""
    
    # Drop campaigns table
    if table_exists('campaigns'):
        op.drop_table('campaigns')
        print("Dropped 'campaigns' table")
    
    # Remove columns from stores
    if table_exists('stores') and column_exists('stores', 'onboarding_step'):
        op.drop_column('stores', 'onboarding_step')
    
    # Remove columns from orders
    if table_exists('orders'):
        if column_exists('orders', 'order_id'):
            op.drop_column('orders', 'order_id')
        if column_exists('orders', 'total_price'):
            op.drop_column('orders', 'total_price')
    
    # Remove columns from ai_contexts
    if table_exists('ai_contexts') and column_exists('ai_contexts', 'context_data'):
        op.drop_column('ai_contexts', 'context_data')
    
    # Remove columns from fatigue_state
    if table_exists('fatigue_state'):
        if column_exists('fatigue_state', 'last_sent'):
            op.drop_column('fatigue_state', 'last_sent')
        if column_exists('fatigue_state', 'communication_type'):
            op.drop_column('fatigue_state', 'communication_type')
    
    # Remove columns from revenue_attributions
    if table_exists('revenue_attributions'):
        if column_exists('revenue_attributions', 'attributed_revenue'):
            op.drop_column('revenue_attributions', 'attributed_revenue')
        if column_exists('revenue_attributions', 'campaign_id'):
            op.drop_column('revenue_attributions', 'campaign_id')
        if column_exists('revenue_attributions', 'store_id'):
            op.drop_column('revenue_attributions', 'store_id')
