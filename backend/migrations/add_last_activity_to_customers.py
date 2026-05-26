"""Migration: Add last_activity_at to customers table

This migration adds tracking columns for customer activity
to support the re-engagement campaign trigger mechanism.

Revision ID: add_last_activity_to_customers
Revises: 
Create Date: 2026-04-03
"""

from sqlalchemy import text
from app.db import engine
import logging

logger = logging.getLogger(__name__)


def upgrade():
    """Add last_activity_at and last_order_at columns to customers table."""
    try:
        with engine.connect() as conn:
            # Add last_activity_at column
            conn.execute(text("""
                ALTER TABLE customers 
                ADD COLUMN IF NOT EXISTS last_activity_at timestamp with time zone
            """))
            logger.info("Added last_activity_at column to customers table")
            
            # Add last_order_at column for more precise tracking
            conn.execute(text("""
                ALTER TABLE customers 
                ADD COLUMN IF NOT EXISTS last_order_at timestamp with time zone
            """))
            logger.info("Added last_order_at column to customers table")
            
            # Create index for efficient querying of inactive customers
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_customers_last_activity 
                ON customers(last_activity_at) 
                WHERE last_activity_at IS NOT NULL
            """))
            logger.info("Created idx_customers_last_activity index")
            
            # Create index for last_order_at
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_customers_last_order 
                ON customers(last_order_at) 
                WHERE last_order_at IS NOT NULL
            """))
            logger.info("Created idx_customers_last_order index")
            
            # Create a composite index for re-engagement queries
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_customers_re_engagement 
                ON customers(email_opt_in, last_activity_at, id) 
                WHERE email_opt_in = true
            """))
            logger.info("Created idx_customers_re_engagement index")
            
            conn.commit()
            logger.info("Migration completed successfully: Added last_activity_at and last_order_at to customers")
            
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        raise


def downgrade():
    """Remove the columns added in upgrade."""
    try:
        with engine.connect() as conn:
            # Drop indexes first
            conn.execute(text("""
                DROP INDEX IF EXISTS idx_customers_re_engagement
            """))
            conn.execute(text("""
                DROP INDEX IF EXISTS idx_customers_last_order
            """))
            conn.execute(text("""
                DROP INDEX IF EXISTS idx_customers_last_activity
            """))
            
            # Drop columns
            conn.execute(text("""
                ALTER TABLE customers 
                DROP COLUMN IF EXISTS last_activity_at
            """))
            conn.execute(text("""
                ALTER TABLE customers 
                DROP COLUMN IF EXISTS last_order_at
            """))
            
            conn.commit()
            logger.info("Downgrade completed: Removed last_activity_at and last_order_at from customers")
            
    except Exception as e:
        logger.error(f"Downgrade failed: {e}")
        raise


if __name__ == "__main__":
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run upgrade
    upgrade()
