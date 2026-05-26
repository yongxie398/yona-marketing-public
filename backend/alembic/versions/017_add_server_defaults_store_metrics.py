"""Add server defaults to store_metrics_daily NOT NULL columns

Revision ID: 017_add_server_defaults_store_metrics
Revises: 016_add_domain_and_composite_indexes
Create Date: 2026-05-03

"""
from typing import Sequence, Union

from alembic import op

revision: str = '017_add_server_defaults_store_metrics'
down_revision: Union[str, None] = '016_add_domain_and_composite_indexes'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN messages_sent SET DEFAULT 0")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN emails_sent SET DEFAULT 0")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN ai_messages_sent SET DEFAULT 0")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN revenue_attributed SET DEFAULT 0.00")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN billable_revenue SET DEFAULT 0.00")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN calculated_fee SET DEFAULT 0.00")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN ai_cost_incurred SET DEFAULT 0.00")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN product_views SET DEFAULT 0")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN cart_adds SET DEFAULT 0")


def downgrade() -> None:
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN messages_sent DROP DEFAULT")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN emails_sent DROP DEFAULT")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN ai_messages_sent DROP DEFAULT")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN revenue_attributed DROP DEFAULT")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN billable_revenue DROP DEFAULT")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN calculated_fee DROP DEFAULT")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN ai_cost_incurred DROP DEFAULT")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN product_views DROP DEFAULT")
    op.execute("ALTER TABLE store_metrics_daily ALTER COLUMN cart_adds DROP DEFAULT")
