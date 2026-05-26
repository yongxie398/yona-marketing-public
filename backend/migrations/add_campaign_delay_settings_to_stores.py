"""
Migration: Add campaign_delay_settings column to stores table

This migration adds a JSON column for store-specific campaign delay configuration.
"""

import asyncio
import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def add_campaign_delay_settings_column():
    """Add campaign_delay_settings column to stores table"""

    add_column_sql = """
    ALTER TABLE stores
    ADD COLUMN IF NOT EXISTS campaign_delay_settings JSONB DEFAULT '{}'::jsonb;
    """

    try:
        with engine.connect() as conn:
            conn.execute(text(add_column_sql))
            conn.commit()
            print("✓ Added campaign_delay_settings column to stores table")

            print("\n✅ Migration completed successfully!")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise


async def remove_campaign_delay_settings_column():
    """Remove campaign_delay_settings column from stores table (for rollback)"""

    remove_column_sql = """
    ALTER TABLE stores
    DROP COLUMN IF EXISTS campaign_delay_settings;
    """

    try:
        with engine.connect() as conn:
            conn.execute(text(remove_column_sql))
            conn.commit()
            print("✅ Rollback completed successfully!")

    except Exception as e:
        print(f"❌ Rollback failed: {e}")
        raise


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Manage campaign_delay_settings column migration")
    parser.add_argument(
        "action",
        choices=["up", "down"],
        help="'up' to add column, 'down' to remove column"
    )

    args = parser.parse_args()

    if args.action == "up":
        asyncio.run(add_campaign_delay_settings_column())
    else:
        asyncio.run(remove_campaign_delay_settings_column())
