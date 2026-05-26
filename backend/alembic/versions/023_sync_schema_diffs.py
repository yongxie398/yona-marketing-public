"""sync schema diffs between local and production

Revision ID: 023_sync_schema_diffs
Revises: 022_migrate_timestamp_types
Create Date: 2026-05-20

Fixes all schema differences identified between local and production:
1. Add plans.capped_amount column (missing in production)
2. Add tenants.updated_at column (missing in local)
3. Update events unique constraint to include event_type
4. Remove duplicate unique constraints from local
5. Add missing performance index idx_stores_token_needs_reauth
"""
from alembic import op
import sqlalchemy as sa


revision = '023_sync_schema_diffs'
down_revision = '022_migrate_timestamp_types'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE plans ADD COLUMN IF NOT EXISTS capped_amount NUMERIC(10, 2) DEFAULT 500.00;
        UPDATE plans SET capped_amount = 500.00 WHERE slug = 'starter' AND capped_amount IS NULL;
        UPDATE plans SET capped_amount = 1000.00 WHERE slug = 'growth' AND capped_amount IS NULL;
    """)

    op.execute("""
        ALTER TABLE tenants ADD COLUMN IF NOT EXISTS updated_at timestamp with time zone DEFAULT now();
    """)

    op.execute("""
        ALTER TABLE events DROP CONSTRAINT IF EXISTS uq_events_store_external_id;
    """)
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'uq_events_store_external_id_type'
            ) THEN
                ALTER TABLE events ADD CONSTRAINT uq_events_store_external_id_type
                    UNIQUE (store_id, external_event_id, event_type);
            END IF;
        END $$;
    """)

    op.execute("""
        ALTER TABLE customers DROP CONSTRAINT IF EXISTS unique_customer_per_store;
    """)
    op.execute("""
        ALTER TABLE store_billing_summaries DROP CONSTRAINT IF EXISTS store_billing_summaries_store_id_billing_period_start_key;
    """)

    connection = op.get_bind()
    connection.execute(sa.text("COMMIT"))
    connection.execute(sa.text("""
        CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_stores_token_needs_reauth
        ON stores (token_needs_reauth)
        WHERE (token_needs_reauth = true)
    """))


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_stores_token_needs_reauth")

    op.execute("""
        ALTER TABLE store_billing_summaries ADD CONSTRAINT store_billing_summaries_store_id_billing_period_start_key
            UNIQUE (store_id, billing_period_start);
    """)
    op.execute("""
        ALTER TABLE customers ADD CONSTRAINT unique_customer_per_store
            UNIQUE (store_id, external_customer_id);
    """)

    op.execute("""
        ALTER TABLE events DROP CONSTRAINT IF EXISTS uq_events_store_external_id_type;
    """)
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'uq_events_store_external_id'
            ) THEN
                ALTER TABLE events ADD CONSTRAINT uq_events_store_external_id
                    UNIQUE (store_id, external_event_id);
            END IF;
        END $$;
    """)

    op.execute("""
        ALTER TABLE tenants DROP COLUMN IF EXISTS updated_at;
    """)

    op.execute("""
        ALTER TABLE plans DROP COLUMN IF EXISTS capped_amount;
    """)
