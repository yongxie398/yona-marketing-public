"""add stores domain index and email_preferences composite index

Revision ID: 016_add_domain_and_composite_indexes
Revises: 015_merge_014_heads
Create Date: 2026-04-30

"""
from alembic import op


revision = '016_add_domain_and_composite_indexes'
down_revision = '015_merge_014_heads'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        'ix_stores_domain',
        'stores',
        ['domain'],
        unique=False,
    )
    op.create_index(
        'ix_email_preferences_customer_id_store_id',
        'email_preferences',
        ['customer_id', 'store_id'],
        unique=False,
    )
    op.create_index(
        'ix_unsubscribe_logs_store_id',
        'unsubscribe_logs',
        ['store_id'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_unsubscribe_logs_store_id', table_name='unsubscribe_logs')
    op.drop_index('ix_email_preferences_customer_id_store_id', table_name='email_preferences')
    op.drop_index('ix_stores_domain', table_name='stores')
