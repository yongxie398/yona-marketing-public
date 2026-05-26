#!/usr/bin/env python3
"""Add ON DELETE CASCADE to email_preferences FK constraints.

Previously, email_preferences FK constraints had no ON DELETE action,
causing orphaned records when customers or stores were deleted.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def add_cascade_constraints():
    with engine.connect() as conn:
        logger.info("Dropping old FK constraint email_preferences_customer_id_fkey...")
        conn.execute(text("""
            ALTER TABLE email_preferences
            DROP CONSTRAINT IF EXISTS email_preferences_customer_id_fkey
        """))
        conn.commit()
        logger.info("Dropped old customer_id FK")

        logger.info("Adding new FK with ON DELETE CASCADE for customer_id...")
        conn.execute(text("""
            ALTER TABLE email_preferences
            ADD CONSTRAINT email_preferences_customer_id_fkey
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
        """))
        conn.commit()
        logger.info("Added customer_id FK with CASCADE")

        logger.info("Dropping old FK constraint email_preferences_store_id_fkey...")
        conn.execute(text("""
            ALTER TABLE email_preferences
            DROP CONSTRAINT IF EXISTS email_preferences_store_id_fkey
        """))
        conn.commit()
        logger.info("Dropped old store_id fk")

        logger.info("Adding new FK with ON DELETE CASCADE for store_id...")
        conn.execute(text("""
            ALTER TABLE email_preferences
            ADD CONSTRAINT email_preferences_store_id_fkey
            FOREIGN KEY (store_id) REFERENCES stores(id) ON DELETE CASCADE
        """))
        conn.commit()
        logger.info("Added store_id FK with CASCADE")

        logger.info("Migration completed successfully!")
        return True


if __name__ == "__main__":
    success = add_cascade_constraints()
    sys.exit(0 if success else 1)
