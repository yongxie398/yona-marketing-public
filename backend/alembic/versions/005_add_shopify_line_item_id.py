"""Add shopify_line_item_id to subscriptions table

Revision ID: 005_shopify
Revises: 003
Create Date: 2026-03-26

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '005_shopify'
down_revision = '003'
branch_labels = None
depends_on = None


def upgrade():
    # Add shopify_line_item_id column to subscriptions table
    op.add_column('subscriptions', sa.Column('shopify_line_item_id', sa.String(255), nullable=True))
    
    # Create index for faster lookups
    op.create_index(
        'ix_subscriptions_shopify_line_item_id',
        'subscriptions',
        ['shopify_line_item_id']
    )
    
    # Update billing_events billing_status to use 'pending' as default for new records
    # Existing 'charged' records will remain as-is
    op.execute("""
        ALTER TABLE billing_events 
        ALTER COLUMN billing_status SET DEFAULT 'pending'
    """)


def downgrade():
    # Drop index
    op.drop_index('ix_subscriptions_shopify_line_item_id', table_name='subscriptions')
    
    # Drop column
    op.drop_column('subscriptions', 'shopify_line_item_id')
