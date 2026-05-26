"""Merge all heads for 018

Revision ID: 018_merge_all_heads
Revises: 017_add_server_defaults_store_metrics, 012, 59dfb5ad6c33
Create Date: 2026-05-04

"""
from typing import Sequence, Union

from alembic import op


revision: str = '018_merge_all_heads'
down_revision: Union[str, None] = ('017_add_server_defaults_store_metrics', '012', '59dfb5ad6c33')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
