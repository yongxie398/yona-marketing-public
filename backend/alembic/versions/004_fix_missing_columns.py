"""Fix missing columns

Revision ID: 004
Revises: 003
Create Date: 2026-02-27 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '004'
down_revision: Union[str, None] = '003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add missing columns."""
    
    # Add missing columns to billing_events
    op.add_column('billing_events', sa.Column('calculated_fee', sa.Numeric(12, 2), nullable=False, server_default='0'))
    op.add_column('billing_events', sa.Column('plan_type', sa.String(20), server_default='starter'))
    op.add_column('billing_events', sa.Column('billing_status', sa.String(20), server_default='pending'))
    op.add_column('billing_events', sa.Column('created_at', sa.DateTime, server_default=sa.func.now()))
    op.add_column('billing_events', sa.Column('message_id', postgresql.UUID(as_uuid=True)))
    op.add_column('billing_events', sa.Column('order_id', postgresql.UUID(as_uuid=True)))
    op.add_column('billing_events', sa.Column('attribution_window_days', sa.Integer, server_default='7'))
    
    # Add missing columns to revenue_attributions
    op.add_column('revenue_attributions', sa.Column('customer_id', postgresql.UUID(as_uuid=True)))
    op.add_column('revenue_attributions', sa.Column('is_billable', sa.Boolean, server_default='true'))
    op.add_column('revenue_attributions', sa.Column('attribution_reason', sa.String))
    op.add_column('revenue_attributions', sa.Column('created_at', sa.DateTime, server_default=sa.func.now()))
    op.add_column('revenue_attributions', sa.Column('attribution_window_days', sa.Integer, server_default='7'))


def downgrade() -> None:
    """Remove columns."""
    # Drop columns from revenue_attributions
    op.drop_column('revenue_attributions', 'attribution_window_days')
    op.drop_column('revenue_attributions', 'created_at')
    op.drop_column('revenue_attributions', 'attribution_reason')
    op.drop_column('revenue_attributions', 'is_billable')
    op.drop_column('revenue_attributions', 'customer_id')
    
    # Drop columns from billing_events
    op.drop_column('billing_events', 'attribution_window_days')
    op.drop_column('billing_events', 'order_id')
    op.drop_column('billing_events', 'message_id')
    op.drop_column('billing_events', 'created_at')
    op.drop_column('billing_events', 'billing_status')
    op.drop_column('billing_events', 'plan_type')
    op.drop_column('billing_events', 'calculated_fee')
