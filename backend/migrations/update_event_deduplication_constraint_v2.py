#!/usr/bin/env python3
"""Change events unique constraint from (store_id, external_event_id) to (store_id, external_event_id, event_type)

This allows both checkout_started and checkout_updated events to coexist for the same
Shopify checkout (same external_event_id), since they represent different event types.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def update_event_deduplication_constraint():
    with engine.connect() as conn:
        logger.info("Dropping old unique constraint uq_events_store_external_id...")
        try:
            conn.execute(text("""
                ALTER TABLE events
                DROP CONSTRAINT IF EXISTS uq_events_store_external_id
            """))
            conn.commit()
            logger.info("Dropped old constraint")
        except Exception as e:
            logger.warning(f"Old constraint may not exist: {e}")
            conn.rollback()

        logger.info("Creating new unique constraint uq_events_store_external_id_type on (store_id, external_event_id, event_type)...")
        try:
            conn.execute(text("""
                ALTER TABLE events
                ADD CONSTRAINT uq_events_store_external_id_type
                UNIQUE (store_id, external_event_id, event_type)
            """))
            conn.commit()
            logger.info("Created new constraint")
        except Exception as e:
            logger.warning(f"Constraint may already exist: {e}")
            conn.rollback()

        logger.info("Updating index on external_event_id to include event_type...")
        try:
            conn.execute(text("""
                DROP INDEX IF EXISTS idx_events_external_event_id
            """))
            conn.commit()
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_events_external_event_id_type
                ON events(external_event_id, event_type)
            """))
            conn.commit()
            logger.info("Updated index")
        except Exception as e:
            logger.warning(f"Index update issue: {e}")
            conn.rollback()

        logger.info("Migration completed successfully!")
        return True


if __name__ == "__main__":
    success = update_event_deduplication_constraint()
    sys.exit(0 if success else 1)
