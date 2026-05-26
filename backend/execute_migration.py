#!/usr/bin/env python3
"""
Robust database migration script for PostgreSQL.
Executes a SQL file safely, handling multi-statement scripts and DDL.
"""

import sys
from pathlib import Path
import logging

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from app.core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def execute_migration(sql_file_path: Path) -> bool:
    """Execute a database migration from a SQL file."""

    # Check if the SQL file exists
    if not sql_file_path.exists():
        logger.error(f"SQL file not found: {sql_file_path}")
        return False

    try:
        with open(sql_file_path, "r", encoding="utf-8") as f:
            sql_script = f.read()
    except Exception as e:
        logger.error(f"Failed to read SQL file: {e}")
        return False

    db_url = settings.DATABASE_URL
    logger.info(f"Connecting to database: {db_url}")

    try:
        engine = create_engine(db_url)
        conn = engine.raw_connection()  # raw_connection() is NOT a context manager
        try:
            cur = conn.cursor()
            try:
                logger.info(f"Executing migration: {sql_file_path.name}")
                cur.execute(sql_script)  # executes entire SQL script at once
                conn.commit()
                logger.info("✅ Migration executed successfully!")
            except Exception as stmt_err:
                conn.rollback()
                logger.error(f"❌ Failed to execute SQL script: {stmt_err}")
                return False
            finally:
                cur.close()
        finally:
            conn.close()
        engine.dispose()
        return True

    except SQLAlchemyError as db_err:
        logger.error(f"Database connection error: {db_err}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return False


if __name__ == "__main__":
    # Use command-line argument if provided, else default migration file
    if len(sys.argv) > 1:
        migration_file = Path(sys.argv[1])
    else:
        migration_file = Path(__file__).parent / "migrate_marketing_consent_fields.sql"

    success = execute_migration(migration_file)
    if success:
        print("✅ Database migration executed successfully!")
        sys.exit(0)
    else:
        print("❌ Failed to execute database migration!")
        sys.exit(1)