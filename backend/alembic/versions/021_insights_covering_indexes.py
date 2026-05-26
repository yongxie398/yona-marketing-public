"""add insights covering indexes

Revision ID: 021_insights_covering_indexes
Revises: 020_drop_system_state_table
Create Date: 2026-05-10
"""
from alembic import op
import sqlalchemy as sa


revision = '021_insights_covering_indexes'
down_revision = '020_drop_system_state_table'
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("COMMIT"))
    connection.execute(sa.text("""
        CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_ai_decisions_insights_covering
        ON ai_decisions (store_id, created_at DESC, decision_type)
        INCLUDE (decision_reason)
    """))
    connection.execute(sa.text("""
        CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_revenue_attr_store_sent_covering
        ON revenue_attributions (store_id, attributed_at DESC)
        INCLUDE (attributed_amount, order_id, message_id)
    """))


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_ai_decisions_insights_covering")
    op.execute("DROP INDEX IF EXISTS idx_revenue_attr_store_sent_covering")
