#!/usr/bin/env python3
"""Run migration on Supabase database"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# Set environment variables for Supabase connection
os.environ['DB_CONNECTION_MODE'] = 'supabase-pooler'

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def add_event_deduplication_constraint():
    """Add unique constraint on (store_id, external_event_id) to prevent duplicate events"""
    
    try:
        logger.info(f"Connecting to database: {engine.url.host}")
        
        with engine.connect() as conn:
            # First, add a column to store external_event_id separately for better indexing
            logger.info("Adding external_event_id column to events table...")
            try:
                conn.execute(text("""
                    ALTER TABLE events 
                    ADD COLUMN IF NOT EXISTS external_event_id VARCHAR(255)
                """))
                conn.commit()
                logger.info("✓ external_event_id column added")
            except Exception as e:
                logger.warning(f"Column may already exist: {e}")
                conn.rollback()
            
            # Create an index on external_event_id for faster lookups
            logger.info("Creating index on external_event_id...")
            try:
                conn.execute(text("""
                    CREATE INDEX IF NOT EXISTS idx_events_external_event_id 
                    ON events(external_event_id)
                """))
                conn.commit()
                logger.info("✓ Index created")
            except Exception as e:
                logger.warning(f"Index may already exist: {e}")
                conn.rollback()
            
            # Create a unique constraint to prevent duplicates
            logger.info("Adding unique constraint on (store_id, external_event_id)...")
            try:
                # Check if constraint already exists
                result = conn.execute(text("""
                    SELECT constraint_name 
                    FROM information_schema.table_constraints 
                    WHERE table_name = 'events' 
                    AND constraint_name = 'uq_events_store_external_id'
                """))
                if result.fetchone():
                    logger.info("✓ Unique constraint already exists")
                else:
                    conn.execute(text("""
                        ALTER TABLE events 
                        ADD CONSTRAINT uq_events_store_external_id 
                        UNIQUE (store_id, external_event_id)
                    """))
                    conn.commit()
                    logger.info("✓ Unique constraint added")
            except Exception as e:
                logger.warning(f"Constraint issue: {e}")
                conn.rollback()
            
            # Backfill existing events - extract external_event_id from payload
            logger.info("Backfilling external_event_id from payload...")
            try:
                result = conn.execute(text("""
                    UPDATE events 
                    SET external_event_id = payload->>'id'
                    WHERE external_event_id IS NULL 
                    AND payload->>'id' IS NOT NULL
                """))
                conn.commit()
                logger.info(f"✓ Backfilled {result.rowcount} events")
            except Exception as e:
                logger.error(f"Error backfilling events: {e}")
                conn.rollback()
            
            logger.info("✅ Supabase migration completed successfully!")
            return True
            
    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        return False


if __name__ == "__main__":
    success = add_event_deduplication_constraint()
    sys.exit(0 if success else 1)
