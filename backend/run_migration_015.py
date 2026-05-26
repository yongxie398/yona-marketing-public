#!/usr/bin/env python3
"""
Run migration 015_fix_concurrent_refresh_indexes.sql against the database
"""

import logging
import sys
import os

# Add the app directory to the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def run_migration():
    """Run the migration SQL file"""
    migration_file = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        'migrations',
        '015_fix_concurrent_refresh_indexes.sql'
    )
    
    logger.info(f"Reading migration file: {migration_file}")
    
    if not os.path.exists(migration_file):
        logger.error(f"Migration file not found: {migration_file}")
        return False
    
    with open(migration_file, 'r') as f:
        sql_content = f.read()
    
    logger.info("Migration SQL content:")
    logger.info("-" * 60)
    logger.info(sql_content)
    logger.info("-" * 60)
    
    logger.info(f"Connecting to database: {engine.url}")
    
    with Session(engine) as session:
        try:
            # Split SQL statements and execute them one by one
            # This handles multiple statements better
            statements = [
                """CREATE UNIQUE INDEX IF NOT EXISTS idx_store_revenue_analytics_unique
ON store_revenue_analytics_daily (store_id, date, COALESCE(campaign_type, ''));""",
                """CREATE UNIQUE INDEX IF NOT EXISTS idx_store_analytics_daily_unique
ON store_analytics_daily (store_id, date);""",
                """CREATE UNIQUE INDEX IF NOT EXISTS idx_campaign_perf_daily_unique
ON campaign_performance_daily (store_id, campaign_type, date);"""
            ]
            
            for i, stmt in enumerate(statements, 1):
                logger.info(f"Executing statement {i}/{len(statements)}...")
                session.execute(text(stmt))
                session.commit()
                logger.info(f"  Statement {i} executed successfully")
            
            logger.info("")
            logger.info("=" * 60)
            logger.info("Migration completed successfully!")
            logger.info("=" * 60)
            return True
            
        except Exception as e:
            logger.error(f"Migration failed: {e}", exc_info=True)
            session.rollback()
            return False


if __name__ == "__main__":
    success = run_migration()
    sys.exit(0 if success else 1)
