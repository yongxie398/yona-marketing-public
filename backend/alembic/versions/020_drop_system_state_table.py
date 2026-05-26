"""Drop system_state table

Revision ID: 020_drop_system_state_table
Revises: 019_create_system_flags_table
Create Date: 2026-05-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '020_drop_system_state_table'
down_revision: Union[str, None] = '019_create_system_flags_table'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table('system_state')


def downgrade() -> None:
    op.create_table(
        'system_state',
        sa.Column('key', sa.String(), primary_key=True),
        sa.Column('value', sa.Text(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
