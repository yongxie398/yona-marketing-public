"""merge_all_heads

Revision ID: db02f82206bd
Revises: ec950c35da2c, 005_shopify
Create Date: 2026-04-07 20:59:43.744684

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'db02f82206bd'
down_revision: Union[str, None] = ('ec950c35da2c', '005_shopify')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
