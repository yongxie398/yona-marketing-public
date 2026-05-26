"""
Migration: Add pause columns to subscriptions table

This migration adds pause_start and pause_end columns to the subscriptions table
to support subscription pause functionality.
"""

from sqlalchemy import create_engine, text
from app.core.config import settings
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def run_migration():
    """Add pause columns to subscriptions table."""
    engine = create_engine(settings.DATABASE_URL)
    
    with engine.connect() as conn:
        # Check if columns already exist
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'subscriptions' 
            AND column_name IN ('pause_start', 'pause_end')
        """))
        existing_columns = {row[0] for row in result}
        
        # Add pause_start column if it doesn't exist
        if 'pause_start' not in existing_columns:
            logger.info("Adding pause_start column to subscriptions table...")
            conn.execute(text("""
                ALTER TABLE subscriptions 
                ADD COLUMN pause_start TIMESTAMP WITHOUT TIME ZONE
            """))
            conn.commit()
            logger.info("✅ pause_start column added successfully")
        else:
            logger.info("pause_start column already exists, skipping...")
        
        # Add pause_end column if it doesn't exist
        if 'pause_end' not in existing_columns:
            logger.info("Adding pause_end column to subscriptions table...")
            conn.execute(text("""
                ALTER TABLE subscriptions 
                ADD COLUMN pause_end TIMESTAMP WITHOUT TIME ZONE
            """))
            conn.commit()
            logger.info("✅ pause_end column added successfully")
        else:
            logger.info("pause_end column already exists, skipping...")
        
        logger.info("Migration completed successfully!")


if __name__ == "__main__":
    run_migration()
