"""Add unique order_id constraint to revenue_attributions

Revision ID: 006
Revises: b6f638426f22
Create Date: 2026-03-10 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '006'
down_revision: Union[str, None] = 'b6f638426f22'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add unique constraint on order_id to enforce One Order → One Attribution rule."""
    
    # First, handle any existing duplicate order_ids
    # Keep only the most recent attribution for each order_id
    op.execute("""
        DELETE FROM revenue_attributions
        WHERE id NOT IN (
            SELECT DISTINCT ON (order_id) id
            FROM revenue_attributions
            WHERE order_id IS NOT NULL
            ORDER BY order_id, attributed_at DESC
        )
        AND order_id IS NOT NULL
    """)
    
    # Check if constraint already exists before creating
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint 
                WHERE conname = 'unique_revenue_attribution_order_id'
                AND conrelid = 'revenue_attributions'::regclass
            ) THEN
                ALTER TABLE revenue_attributions 
                ADD CONSTRAINT unique_revenue_attribution_order_id 
                UNIQUE (order_id);
            END IF;
        END $$;
    """)
    
    # Add comment explaining the constraint
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM pg_constraint 
                WHERE conname = 'unique_revenue_attribution_order_id'
                AND conrelid = 'revenue_attributions'::regclass
            ) THEN
                COMMENT ON CONSTRAINT unique_revenue_attribution_order_id ON revenue_attributions 
                IS 'Enforces One Order → One Attribution rule: each order can only be attributed to one email/message';
            END IF;
        END $$;
    """)


def downgrade() -> None:
    """Remove unique constraint on order_id."""
    op.drop_constraint(
        'unique_revenue_attribution_order_id',
        'revenue_attributions',
        type_='unique'
    )
