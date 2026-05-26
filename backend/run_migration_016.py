#!/usr/bin/env python3
"""
Run migration 016_fix_mv_concurrent_refresh.sql against the database
This recreates the materialized view with a unique ID column
"""

import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import engine

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def run_migration():
    """Run the migration SQL file"""
    migration_file = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        'migrations',
        '016_fix_mv_concurrent_refresh.sql'
    )
    
    logger.info(f"Reading migration file: {migration_file}")
    
    if not os.path.exists(migration_file):
        logger.error(f"Migration file not found: {migration_file}")
        return False
    
    with open(migration_file, 'r') as f:
        sql_content = f.read()
    
    logger.info("Executing migration...")
    logger.info(f"Connecting to database: {engine.url}")
    
    with Session(engine) as session:
        try:
            # Execute the entire migration as a single transaction
            session.execute(text(sql_content))
            session.commit()
            
            logger.info("")
            logger.info("=" * 60)
            logger.info("Migration 016 completed successfully!")
            logger.info("=" * 60)
            logger.info("The materialized view has been recreated with:")
            logger.info("  - A unique 'id' column")
            logger.info("  - A unique index on 'id' for CONCURRENTLY refresh")
            return True
            
        except Exception as e:
            logger.error(f"Migration failed: {e}", exc_info=True)
            session.rollback()
            return False


if __name__ == "__main__":
    success = run_migration()
    sys.exit(0 if success else 1)
