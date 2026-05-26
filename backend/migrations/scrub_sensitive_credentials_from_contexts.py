#!/usr/bin/env python3
"""Scrub access_token and hmac_secret from ai_contexts.context_payload.

These sensitive credentials should never have been persisted in the context JSONB.
This migration strips them from all existing records.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def scrub_sensitive_credentials():
    try:
        logger.info(f"Connecting to database: {engine.url.host}")

        with engine.connect() as conn:
            count_result = conn.execute(text(
                "SELECT COUNT(*) FROM ai_contexts "
                "WHERE context_payload->'store'->>'access_token' IS NOT NULL "
                "OR context_payload->'store'->>'hmac_secret' IS NOT NULL"
            ))
            affected = count_result.scalar()
            logger.info(f"Found {affected} ai_contexts records with sensitive credentials")

            if affected == 0:
                logger.info("No records to scrub, migration complete")
                return True

            conn.execute(text(
                "UPDATE ai_contexts "
                "SET context_payload = "
                "  CASE "
                "    WHEN context_payload ? 'store' THEN "
                "      context_payload || jsonb_build_object("
                "        'store', (context_payload->'store') - 'access_token' - 'hmac_secret'"
                "      )"
                "    ELSE context_payload "
                "  END "
                "WHERE context_payload->'store'->>'access_token' IS NOT NULL "
                "OR context_payload->'store'->>'hmac_secret' IS NOT NULL"
            ))
            conn.commit()
            logger.info(f"Scrubbed access_token/hmac_secret from {affected} ai_contexts records")
            logger.info("Migration completed successfully!")
            return True

    except Exception as e:
        logger.error(f"Migration failed: {e}")
        return False


if __name__ == "__main__":
    success = scrub_sensitive_credentials()
    sys.exit(0 if success else 1)
