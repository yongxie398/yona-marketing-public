#!/usr/bin/env python3
"""Deduplicate events and add unique constraint on (store_id, external_event_id, event_type)

Previous migration (update_event_deduplication_constraint_v2.py) failed because duplicate
rows existed. This migration:
1. Removes duplicate rows (keeps the earliest one)
2. Creates the unique constraint
3. Replaces the old non-unique index with a composite one
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def deduplicate_and_add_constraint():
    with engine.connect() as conn:
        logger.info("Step 1: Counting duplicate groups...")
        result = conn.execute(text("""
            SELECT COUNT(*) FROM (
                SELECT store_id, external_event_id, event_type
                FROM events
                WHERE external_event_id IS NOT NULL
                GROUP BY store_id, external_event_id, event_type
                HAVING COUNT(*) > 1
            ) sub
        """))
        dup_count = result.fetchone()[0]
        logger.info(f"Found {dup_count} duplicate groups")

        if dup_count > 0:
            logger.info("Step 2: Removing duplicate rows (keeping earliest per group)...")
            result = conn.execute(text("""
                DELETE FROM events e1
                USING events e2
                WHERE e1.store_id = e2.store_id
                  AND e1.external_event_id = e2.external_event_id
                  AND e1.event_type = e2.event_type
                  AND e1.external_event_id IS NOT NULL
                  AND e1.created_at > e2.created_at
            """))
            conn.commit()
            logger.info(f"Deleted {result.rowcount} duplicate rows")

            result = conn.execute(text("""
                DELETE FROM events e1
                USING events e2
                WHERE e1.store_id = e2.store_id
                  AND e1.external_event_id = e2.external_event_id
                  AND e1.event_type = e2.event_type
                  AND e1.external_event_id IS NOT NULL
                  AND e1.created_at = e2.created_at
                  AND e1.id > e2.id
            """))
            conn.commit()
            logger.info(f"Deleted {result.rowcount} additional duplicate rows (same timestamp)")
        else:
            logger.info("Step 2: No duplicates found, skipping dedup")

        logger.info("Step 3: Dropping old unique constraint if exists...")
        try:
            conn.execute(text("""
                ALTER TABLE events
                DROP CONSTRAINT IF EXISTS uq_events_store_external_id
            """))
            conn.commit()
            logger.info("Dropped old constraint uq_events_store_external_id")
        except Exception as e:
            logger.warning(f"Old constraint may not exist: {e}")
            conn.rollback()

        logger.info("Step 4: Creating unique constraint uq_events_store_external_id_type...")
        try:
            conn.execute(text("""
                ALTER TABLE events
                ADD CONSTRAINT uq_events_store_external_id_type
                UNIQUE (store_id, external_event_id, event_type)
            """))
            conn.commit()
            logger.info("Created unique constraint uq_events_store_external_id_type")
        except Exception as e:
            logger.error(f"Failed to create constraint: {e}")
            conn.rollback()
            return False

        logger.info("Step 5: Updating index on external_event_id...")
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
    success = deduplicate_and_add_constraint()
    sys.exit(0 if success else 1)
