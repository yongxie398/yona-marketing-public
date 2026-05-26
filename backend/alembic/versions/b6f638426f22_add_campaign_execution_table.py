"""Add_campaign_execution_table

Revision ID: b6f638426f22
Revises: 004
Create Date: 2026-03-04 10:41:52.396198

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'b6f638426f22'
down_revision: Union[str, None] = '004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create campaign_execution table
    op.create_table(
        'campaign_execution',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('decision_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ai_decisions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('stores.id', ondelete='SET NULL'), nullable=True),
        sa.Column('customer_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('customers.id', ondelete='SET NULL'), nullable=True),
        sa.Column('campaign_type', sa.String(50), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='pending'),
        sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('message_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('messages.id', ondelete='SET NULL'), nullable=True),
        sa.Column('context_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('ai_contexts.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'))
    )
    
    # Create indexes
    op.create_index('idx_campaign_execution_status', 'campaign_execution', ['status'])
    op.create_index('idx_campaign_execution_scheduled', 'campaign_execution', ['scheduled_at'], 
                    postgresql_where=sa.text("status = 'pending'"))
    op.create_index('idx_campaign_execution_store', 'campaign_execution', ['store_id'])
    op.create_index('idx_campaign_execution_decision', 'campaign_execution', ['decision_id'])


def downgrade() -> None:
    op.drop_table('campaign_execution')
