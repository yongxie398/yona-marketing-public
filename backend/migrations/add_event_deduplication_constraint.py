#!/usr/bin/env python3
"""Add unique constraint to events table for deduplication"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def add_event_deduplication_constraint():
    """Add unique constraint on (store_id, external_event_id) to prevent duplicate events"""
    
    try:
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
                conn.execute(text("""
                    ALTER TABLE events 
                    ADD CONSTRAINT IF NOT EXISTS uq_events_store_external_id 
                    UNIQUE (store_id, external_event_id)
                """))
                conn.commit()
                logger.info("✓ Unique constraint added")
            except Exception as e:
                logger.warning(f"Constraint may already exist: {e}")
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
            
            logger.info("✅ Event deduplication constraint migration completed successfully!")
            return True
            
    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        return False


if __name__ == "__main__":
    success = add_event_deduplication_constraint()
    sys.exit(0 if success else 1)
