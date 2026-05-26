"""merge_multiple_heads

Revision ID: ec950c35da2c
Revises: 006, 5d411b6ffec0
Create Date: 2026-04-07 20:55:21.011163

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ec950c35da2c'
down_revision: Union[str, None] = ('006', '5d411b6ffec0')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
