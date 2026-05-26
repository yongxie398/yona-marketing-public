"""Fix store_metrics_daily table schema

Revision ID: 008
Revises: 007
Create Date: 2026-04-08 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

# revision identifiers, used by Alembic.
revision: str = '008'
down_revision: Union[str, None] = '007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Fix store_metrics_daily table with proper schema."""
    
    # Drop existing table if exists (to recreate with proper schema)
    op.execute("DROP TABLE IF EXISTS store_metrics_daily CASCADE")
    
    # Create store_metrics_daily table with proper schema
    op.create_table(
        'store_metrics_daily',
        sa.Column('store_id', UUID(as_uuid=True), sa.ForeignKey('stores.id', ondelete='CASCADE'), nullable=False),
        sa.Column('date', sa.Date, nullable=False),
        sa.Column('messages_sent', sa.Integer, default=0, nullable=False),
        sa.Column('emails_sent', sa.Integer, default=0, nullable=False),
        sa.Column('ai_messages_sent', sa.Integer, default=0, nullable=False),
        sa.Column('revenue_attributed', sa.Numeric(12, 2), default=0.00, nullable=False),
        sa.Column('billable_revenue', sa.Numeric(12, 2), default=0.00, nullable=False),
        sa.Column('calculated_fee', sa.Numeric(12, 2), default=0.00, nullable=False),
        sa.Column('ai_cost_incurred', sa.Numeric(10, 2), default=0.00, nullable=False),
        sa.Column('product_views', sa.Integer, default=0, nullable=False),
        sa.Column('cart_adds', sa.Integer, default=0, nullable=False),
        sa.PrimaryKeyConstraint('store_id', 'date', name='pk_store_metrics_daily'),
    )
    
    # Create indexes for common query patterns
    op.create_index('idx_store_metrics_date', 'store_metrics_daily', ['date'])
    op.create_index('idx_store_metrics_store_date', 'store_metrics_daily', ['store_id', 'date'])
    op.create_index('idx_store_metrics_revenue', 'store_metrics_daily', ['revenue_attributed'])
    
    # Add check constraints for non-negative values
    op.create_check_constraint(
        'chk_messages_sent_non_negative',
        'store_metrics_daily',
        'messages_sent >= 0'
    )
    op.create_check_constraint(
        'chk_revenue_non_negative',
        'store_metrics_daily',
        'revenue_attributed >= 0'
    )
    op.create_check_constraint(
        'chk_ai_cost_non_negative',
        'store_metrics_daily',
        'ai_cost_incurred >= 0'
    )


def downgrade() -> None:
    """Revert store_metrics_daily table changes."""
    
    # Drop indexes
    op.drop_index('idx_store_metrics_revenue', table_name='store_metrics_daily')
    op.drop_index('idx_store_metrics_store_date', table_name='store_metrics_daily')
    op.drop_index('idx_store_metrics_date', table_name='store_metrics_daily')
    
    # Drop table
    op.drop_table('store_metrics_daily')
    
    # Recreate original table (minimal schema)
    op.create_table(
        'store_metrics_daily',
        sa.Column('store_id', UUID(as_uuid=True), nullable=False),
        sa.Column('date', sa.Date, nullable=False),
        sa.Column('messages_sent', sa.Integer, default=0),
        sa.Column('revenue_attributed', sa.Numeric, default=0.00),
    )
