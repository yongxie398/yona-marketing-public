#!/usr/bin/env python3
"""Backfill ai_decisions records with customer_id, customer_email, customer_name, and message_status."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def backfill_ai_decisions():
    try:
        with engine.connect() as conn:
            logger.info("Backfilling customer_id, customer_email, customer_name for ai_decisions...")

            result1 = conn.execute(text("""
                UPDATE ai_decisions d
                SET customer_id = ce.customer_id,
                    customer_email = c.email,
                    customer_name = CONCAT(COALESCE(c.first_name, ''), ' ', COALESCE(c.last_name, ''))
                FROM campaign_execution ce
                JOIN customers c ON c.id = ce.customer_id
                WHERE d.id = ce.decision_id
                AND d.customer_id IS NULL
                AND ce.customer_id IS NOT NULL
            """))
            conn.commit()
            logger.info(f"✓ Backfilled customer fields for {result1.rowcount} ai_decisions records")

            logger.info("Backfilling message_status for completed ai_decisions...")

            result2 = conn.execute(text("""
                UPDATE ai_decisions d
                SET message_status = m.status
                FROM messages m
                WHERE d.id = m.decision_id
                AND d.message_status IS NULL
                AND m.status IN ('sent', 'delivered', 'opened', 'clicked', 'failed', 'bounced')
            """))
            conn.commit()
            logger.info(f"✓ Backfilled message_status for {result2.rowcount} ai_decisions records")

            logger.info("Setting message_status='cancelled' for superseded campaigns...")
            result3 = conn.execute(text("""
                UPDATE ai_decisions d
                SET message_status = 'cancelled'
                FROM campaign_execution ce
                WHERE d.id = ce.decision_id
                AND d.message_status IS NULL
                AND ce.status = 'cancelled'
            """))
            conn.commit()
            logger.info(f"✓ Set message_status='cancelled' for {result3.rowcount} ai_decisions records")

            logger.info("✅ Backfill completed successfully!")
            return True

    except Exception as e:
        logger.error(f"❌ Backfill failed: {e}")
        return False


if __name__ == "__main__":
    success = backfill_ai_decisions()
    sys.exit(0 if success else 1)
