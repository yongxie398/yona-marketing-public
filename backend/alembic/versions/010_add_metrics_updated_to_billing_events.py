"""Add metrics_updated to billing_events

Revision ID: 010
Revises: 009
Create Date: 2026-04-14 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '010'
down_revision: Union[str, None] = '009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add metrics_updated column to billing_events table."""
    
    # Add metrics_updated column
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'billing_events') THEN
                -- Add metrics_updated column if it doesn't exist
                IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                               WHERE table_schema = 'public' 
                               AND table_name = 'billing_events' 
                               AND column_name = 'metrics_updated') THEN
                    ALTER TABLE billing_events 
                    ADD COLUMN metrics_updated BOOLEAN DEFAULT FALSE;
                END IF;
            END IF;
        END $$;
    """)
    
    # Create index for efficient querying
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'billing_events') THEN
                CREATE INDEX IF NOT EXISTS idx_billing_events_metrics_updated 
                ON billing_events (metrics_updated) 
                WHERE metrics_updated = FALSE;
            END IF;
        END $$;
    """)
    
    # Backfill existing data: mark already processed events as metrics_updated = TRUE
    # Events with billing_status in ('billed', 'charged', 'first_month_free') are considered processed
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'billing_events') THEN
                UPDATE billing_events 
                SET metrics_updated = TRUE 
                WHERE billing_status IN ('billed', 'charged', 'first_month_free')
                AND (metrics_updated IS NULL OR metrics_updated = FALSE);
            END IF;
        END $$;
    """)


def downgrade() -> None:
    """Remove metrics_updated column from billing_events table."""
    
    # Drop index
    op.execute("DROP INDEX IF EXISTS idx_billing_events_metrics_updated")
    
    # Drop column
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM information_schema.tables 
                       WHERE table_schema = 'public' 
                       AND table_name = 'billing_events') THEN
                IF EXISTS (SELECT 1 FROM information_schema.columns 
                           WHERE table_schema = 'public' 
                           AND table_name = 'billing_events' 
                           AND column_name = 'metrics_updated') THEN
                    ALTER TABLE billing_events 
                    DROP COLUMN metrics_updated;
                END IF;
            END IF;
        END $$;
    """)
