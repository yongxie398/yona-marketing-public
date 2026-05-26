#!/usr/bin/env python3
"""Add ordered_at column to billing_events and backfill from orders table."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def add_ordered_at_column():
    """Add ordered_at column to billing_events and backfill from orders."""

    try:
        logger.info(f"Connecting to database: {engine.url.host}")

        with engine.connect() as conn:
            # Check if column already exists
            result = conn.execute(text("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_name = 'billing_events'
                AND column_name = 'ordered_at'
            """))
            if result.fetchone():
                logger.info("ordered_at column already exists, skipping creation")
            else:
                logger.info("Adding ordered_at column to billing_events...")
                conn.execute(text("""
                    ALTER TABLE billing_events
                    ADD COLUMN ordered_at TIMESTAMP WITH TIME ZONE
                """))
                conn.commit()
                logger.info("✓ ordered_at column added")

            # Create index for efficient date-based queries
            logger.info("Creating index on ordered_at...")
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_billing_events_ordered_at
                ON billing_events(ordered_at)
            """))
            conn.commit()
            logger.info("✓ Index idx_billing_events_ordered_at created")

            # Backfill ordered_at from orders table
            logger.info("Backfilling ordered_at from orders table...")
            result = conn.execute(text("""
                UPDATE billing_events be
                SET ordered_at = o.ordered_at
                FROM orders o
                WHERE be.order_id = o.id
                AND be.ordered_at IS NULL
            """))
            conn.commit()
            updated_rows = result.rowcount if hasattr(result, 'rowcount') else 0
            logger.info(f"✓ Backfilled {updated_rows} billing_events with ordered_at")

            # Log any remaining NULLs
            result = conn.execute(text("""
                SELECT COUNT(*) FROM billing_events WHERE ordered_at IS NULL
            """))
            null_count = result.scalar()
            if null_count > 0:
                logger.warning(f"⚠ {null_count} billing_events still have NULL ordered_at (no matching order)")

            logger.info("✅ ordered_at migration completed successfully!")
            return True

    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        return False


if __name__ == "__main__":
    success = add_ordered_at_column()
    sys.exit(0 if success else 1)
