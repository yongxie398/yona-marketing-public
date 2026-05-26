#!/usr/bin/env python3
"""Recreate ai_generations table for AI generation logging."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def recreate_ai_generations_table():
    """Recreate the ai_generations table with proper indexes."""
    
    try:
        logger.info(f"Connecting to database: {engine.url.host}")
        
        with engine.connect() as conn:
            # Create the ai_generations table
            logger.info("Creating ai_generations table...")
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS ai_generations (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    decision_id UUID NOT NULL,
                    model VARCHAR(100) NOT NULL DEFAULT 'unknown',
                    prompt TEXT NOT NULL DEFAULT '',
                    generated_subject TEXT NOT NULL DEFAULT '',
                    generated_body TEXT NOT NULL DEFAULT '',
                    latency_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                )
            """))
            conn.commit()
            logger.info("✓ ai_generations table created")
            
            # Create index on decision_id for fast lookups
            logger.info("Creating index on decision_id...")
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_ai_generations_decision_id 
                ON ai_generations(decision_id)
            """))
            conn.commit()
            logger.info("✓ Index idx_ai_generations_decision_id created")
            
            # Create index on created_at for time-range queries
            logger.info("Creating index on created_at...")
            conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_ai_generations_created_at 
                ON ai_generations(created_at)
            """))
            conn.commit()
            logger.info("✓ Index idx_ai_generations_created_at created")
            
            logger.info("✅ ai_generations table migration completed successfully!")
            return True
            
    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        return False


if __name__ == "__main__":
    success = recreate_ai_generations_table()
    sys.exit(0 if success else 1)
