#!/usr/bin/env python3
"""Drop fatigue_state table - dead code for V1, fatigue is computed on-the-fly from messages table."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def drop_fatigue_state_table():
    try:
        logger.info(f"Connecting to database: {engine.url.host}")

        with engine.connect() as conn:
            logger.info("Dropping fatigue_state table...")
            conn.execute(text("DROP TABLE IF EXISTS fatigue_state CASCADE"))
            conn.commit()
            logger.info("✓ fatigue_state table dropped")

            logger.info("✅ fatigue_state table removal migration completed successfully!")
            return True

    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        return False


if __name__ == "__main__":
    success = drop_fatigue_state_table()
    sys.exit(0 if success else 1)
