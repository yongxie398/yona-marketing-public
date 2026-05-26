"""drop_email_delivery_logs_and_checkouts_tables

Revision ID: b0a196eca52d
Revises: 008
Create Date: 2026-04-08 20:57:26.551548

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b0a196eca52d'
down_revision: Union[str, None] = '008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop email_delivery_logs and checkouts tables."""
    
    # Drop email_delivery_logs table
    # First drop foreign key constraint if exists
    op.execute("""
        DO $$ 
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.table_constraints 
                WHERE constraint_name = 'email_delivery_logs_message_id_fkey'
                AND table_name = 'email_delivery_logs'
            ) THEN
                ALTER TABLE email_delivery_logs 
                DROP CONSTRAINT email_delivery_logs_message_id_fkey;
            END IF;
        END $$;
    """)
    
    # Drop the table
    op.drop_table('email_delivery_logs')
    
    # Drop checkouts table
    # First drop foreign key constraints if exist
    op.execute("""
        DO $$ 
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.table_constraints 
                WHERE constraint_name = 'checkouts_store_id_fkey'
                AND table_name = 'checkouts'
            ) THEN
                ALTER TABLE checkouts 
                DROP CONSTRAINT checkouts_store_id_fkey;
            END IF;
        END $$;
    """)
    
    op.execute("""
        DO $$ 
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.table_constraints 
                WHERE constraint_name = 'checkouts_customer_id_fkey'
                AND table_name = 'checkouts'
            ) THEN
                ALTER TABLE checkouts 
                DROP CONSTRAINT checkouts_customer_id_fkey;
            END IF;
        END $$;
    """)
    
    # Drop the table
    op.drop_table('checkouts')


def downgrade() -> None:
    """Recreate email_delivery_logs and checkouts tables."""
    
    # Recreate email_delivery_logs table
    op.create_table(
        'email_delivery_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('message_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('delivered', sa.Boolean(), nullable=True),
        sa.Column('opened', sa.Boolean(), nullable=True),
        sa.Column('clicked', sa.Boolean(), nullable=True),
        sa.Column('unsubscribed', sa.Boolean(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Recreate foreign key for email_delivery_logs
    op.create_foreign_key(
        'email_delivery_logs_message_id_fkey',
        'email_delivery_logs',
        'messages',
        ['message_id'],
        ['id']
    )
    
    # Recreate checkouts table
    op.create_table(
        'checkouts',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('store_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('customer_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('cart_value', sa.Numeric(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed', sa.Boolean(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Recreate foreign keys for checkouts
    op.create_foreign_key(
        'checkouts_store_id_fkey',
        'checkouts',
        'stores',
        ['store_id'],
        ['id']
    )
    op.create_foreign_key(
        'checkouts_customer_id_fkey',
        'checkouts',
        'customers',
        ['customer_id'],
        ['id']
    )
