"""Add shopify billing period columns to invoices

Revision ID: 011
Revises: 010
Create Date: 2026-04-15

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '011'
down_revision = '010'
branch_labels = None
depends_on = None


def upgrade():
    # Add new columns to invoices table
    op.add_column('invoices', sa.Column('shopify_billing_period_end', sa.DateTime(), nullable=True))
    op.add_column('invoices', sa.Column('shopify_billed_at', sa.DateTime(), nullable=True))
    op.add_column('invoices', sa.Column('shopify_invoice_id', sa.String(length=255), nullable=True))
    
    # Create index for efficient querying
    op.create_index('idx_invoices_billing_period', 'invoices', 
                    ['store_id', 'status', 'shopify_billing_period_end'], unique=False)
    
    # Backfill existing invoices with approximate billing period end
    # For existing invoices, we'll set the billing period end to the end of the month
    # This is an approximation - in production, you may want to derive this from subscription data
    op.execute("""
        UPDATE invoices 
        SET shopify_billing_period_end = DATE_TRUNC('month', created_at) + INTERVAL '1 month' - INTERVAL '1 day'
        WHERE shopify_billing_period_end IS NULL
    """)


def downgrade():
    # Remove index
    op.drop_index('idx_invoices_billing_period', table_name='invoices')
    
    # Remove columns
    op.drop_column('invoices', 'shopify_invoice_id')
    op.drop_column('invoices', 'shopify_billed_at')
    op.drop_column('invoices', 'shopify_billing_period_end')
