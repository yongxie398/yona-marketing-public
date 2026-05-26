#!/usr/bin/env python3
"""Add customer_id, customer_email, customer_name, message_status, revenue_amount columns to ai_decisions table."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def add_ai_decisions_customer_columns():
    try:
        logger.info(f"Connecting to database: {engine.url.host}")

        with engine.connect() as conn:
            logger.info("Adding customer_id column to ai_decisions...")
            conn.execute(text("""
                ALTER TABLE ai_decisions
                ADD COLUMN IF NOT EXISTS customer_id UUID
            """))
            conn.commit()
            logger.info("✓ customer_id column added")

            logger.info("Adding customer_email column to ai_decisions...")
            conn.execute(text("""
                ALTER TABLE ai_decisions
                ADD COLUMN IF NOT EXISTS customer_email VARCHAR(255)
            """))
            conn.commit()
            logger.info("✓ customer_email column added")

            logger.info("Adding customer_name column to ai_decisions...")
            conn.execute(text("""
                ALTER TABLE ai_decisions
                ADD COLUMN IF NOT EXISTS customer_name VARCHAR(255)
            """))
            conn.commit()
            logger.info("✓ customer_name column added")

            logger.info("Adding message_status column to ai_decisions...")
            conn.execute(text("""
                ALTER TABLE ai_decisions
                ADD COLUMN IF NOT EXISTS message_status VARCHAR(50)
            """))
            conn.commit()
            logger.info("✓ message_status column added")

            logger.info("Adding revenue_amount column to ai_decisions...")
            conn.execute(text("""
                ALTER TABLE ai_decisions
                ADD COLUMN IF NOT EXISTS revenue_amount DECIMAL(10, 2)
            """))
            conn.commit()
            logger.info("✓ revenue_amount column added")

            logger.info("Creating index on customer_id...")
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_ai_decisions_customer_id
                ON ai_decisions(customer_id)
            """))
            conn.commit()
            logger.info("✓ Index idx_ai_decisions_customer_id created")

            logger.info("Creating index on message_status...")
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_ai_decisions_message_status
                ON ai_decisions(message_status)
            """))
            conn.commit()
            logger.info("✓ Index idx_ai_decisions_message_status created")

            logger.info("✅ ai_decisions customer columns migration completed successfully!")
            return True

    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        return False


if __name__ == "__main__":
    success = add_ai_decisions_customer_columns()
    sys.exit(0 if success else 1)
