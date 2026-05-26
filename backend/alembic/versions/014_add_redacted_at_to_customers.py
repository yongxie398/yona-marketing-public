"""Add redacted_at and missing PII columns to customers

Revision ID: 014_add_redacted_at
Revises: db02f82206bd
Create Date: 2026-04-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '014_add_redacted_at'
down_revision: Union[str, None] = 'db02f82206bd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def column_exists(table_name: str, column_name: str) -> bool:
    from sqlalchemy import inspect
    bind = op.get_context().bind
    insp = inspect(bind)
    columns = [c['name'] for c in insp.get_columns(table_name)]
    return column_name in columns


def table_exists(table_name: str) -> bool:
    from sqlalchemy import inspect
    bind = op.get_context().bind
    insp = inspect(bind)
    return table_name in insp.get_table_names()


def upgrade() -> None:
    if not table_exists('customers'):
        return

    if not column_exists('customers', 'redacted_at'):
        op.add_column('customers', sa.Column('redacted_at', sa.DateTime(timezone=True), nullable=True))

    if not column_exists('customers', 'phone'):
        op.add_column('customers', sa.Column('phone', sa.String(50), nullable=True))

    if not column_exists('customers', 'address_data'):
        op.add_column('customers', sa.Column('address_data', sa.JSON, nullable=True))

    if not column_exists('customers', 'platform_customer_id'):
        op.add_column('customers', sa.Column('platform_customer_id', sa.String(255), nullable=True))

    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_customers_redacted_at
        ON customers (redacted_at)
        WHERE redacted_at IS NOT NULL
    """)


def downgrade() -> None:
    if not table_exists('customers'):
        return

    op.execute("DROP INDEX IF EXISTS idx_customers_redacted_at")

    if column_exists('customers', 'platform_customer_id'):
        op.drop_column('customers', 'platform_customer_id')

    if column_exists('customers', 'address_data'):
        op.drop_column('customers', 'address_data')

    if column_exists('customers', 'phone'):
        op.drop_column('customers', 'phone')

    if column_exists('customers', 'redacted_at'):
        op.drop_column('customers', 'redacted_at')
