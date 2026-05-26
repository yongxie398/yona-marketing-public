#!/usr/bin/env python3
"""Backfill email_preferences for customers missing them.

Root cause: create_default_email_preferences() was missing the `id` column,
causing a silent NOT NULL violation. This migration backfills all customers
that were created without email_preferences records.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def backfill_email_preferences():
    with engine.connect() as conn:
        logger.info("Counting customers without email_preferences...")
        result = conn.execute(text("""
            SELECT COUNT(*)
            FROM customers c
            WHERE NOT EXISTS (
                SELECT 1 FROM email_preferences ep
                WHERE ep.customer_id = c.id AND ep.store_id = c.store_id
            )
        """))
        missing_count = result.fetchone()[0]
        logger.info(f"Found {missing_count} customers without email_preferences")

        if missing_count > 0:
            logger.info("Backfilling email_preferences...")
            result = conn.execute(text("""
                INSERT INTO email_preferences (
                    id, customer_id, store_id,
                    cart_abandonment, browse_abandonment, post_purchase,
                    repeat_purchase, marketing, all_marketing,
                    created_at, updated_at
                )
                SELECT
                    gen_random_uuid(),
                    c.id, c.store_id,
                    true, true, true, true, true, true,
                    c.created_at, c.created_at
                FROM customers c
                WHERE NOT EXISTS (
                    SELECT 1 FROM email_preferences ep
                    WHERE ep.customer_id = c.id AND ep.store_id = c.store_id
                )
                ON CONFLICT (customer_id, store_id) DO NOTHING
            """))
            conn.commit()
            logger.info(f"Backfilled {result.rowcount} email_preferences records")
        else:
            logger.info("No backfill needed")

        logger.info("Migration completed successfully!")
        return True


if __name__ == "__main__":
    success = backfill_email_preferences()
    sys.exit(0 if success else 1)
