"""merge_heads_for_010

Revision ID: 59dfb5ad6c33
Revises: 010, b0a196eca52d
Create Date: 2026-04-14 19:46:13.870169

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '59dfb5ad6c33'
down_revision: Union[str, None] = ('010', 'b0a196eca52d')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
