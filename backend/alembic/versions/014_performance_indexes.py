"""add performance indexes

Revision ID: 014_performance_indexes
Revises: db02f82206bd
Create Date: 2026-04-27
"""
from alembic import op
import sqlalchemy as sa


revision = '014_performance_indexes'
down_revision = 'db02f82206bd'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS idx_events_store_type ON events (store_id, event_type)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_events_store_created ON events (store_id, created_at DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_customers_store_external ON customers (store_id, external_customer_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_customers_store_email ON customers (store_id, email)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_messages_store_sent ON messages (store_id, sent_at DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_messages_customer ON messages (customer_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_orders_customer_ordered ON orders (customer_id, ordered_at DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_orders_store ON orders (store_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_ai_decisions_store_created ON ai_decisions (store_id, created_at DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_billing_summaries_store_period ON store_billing_summaries (store_id, billing_period_start, billing_period_end)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_billing_events_store_date ON billing_events (store_id, ordered_at)")
    op.execute("DO $$ BEGIN IF EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'fatigue_states') THEN CREATE INDEX IF NOT EXISTS idx_fatigue_state_store_customer ON fatigue_states (store_id, customer_id); END IF; END $$")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_events_store_type")
    op.execute("DROP INDEX IF EXISTS idx_events_store_created")
    op.execute("DROP INDEX IF EXISTS idx_customers_store_external")
    op.execute("DROP INDEX IF EXISTS idx_customers_store_email")
    op.execute("DROP INDEX IF EXISTS idx_messages_store_sent")
    op.execute("DROP INDEX IF EXISTS idx_messages_customer")
    op.execute("DROP INDEX IF EXISTS idx_orders_customer_ordered")
    op.execute("DROP INDEX IF EXISTS idx_orders_store")
    op.execute("DROP INDEX IF EXISTS idx_ai_decisions_store_created")
    op.execute("DROP INDEX IF EXISTS idx_billing_summaries_store_period")
    op.execute("DROP INDEX IF EXISTS idx_billing_events_store_date")
    op.execute("DROP INDEX IF EXISTS idx_fatigue_state_store_customer")
