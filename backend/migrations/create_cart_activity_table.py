"""
Migration: Create cart_activity table for CartActivityTracker

This migration creates the cart_activity table for tracking last cart activity
timestamp per customer per store. Used by CartActivityTracker service.
"""

import asyncio
import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def create_cart_activity_table():
    """Create the cart_activity table"""

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cart_activity (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        customer_id UUID NOT NULL,
        store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
        cart_token VARCHAR(255),
        last_activity_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
    );

    -- Create indexes for common queries
    CREATE INDEX IF NOT EXISTS idx_cart_activity_customer_store
        ON cart_activity(customer_id, store_id);
    CREATE INDEX IF NOT EXISTS idx_cart_activity_last_activity
        ON cart_activity(last_activity_at);
    CREATE INDEX IF NOT EXISTS idx_cart_activity_store_id
        ON cart_activity(store_id);
    """

    try:
        with engine.connect() as conn:
            # Create table
            conn.execute(text(create_table_sql))
            conn.commit()
            print("✓ Created cart_activity table with indexes")

            print("\n✅ Migration completed successfully!")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise


async def drop_cart_activity_table():
    """Drop the cart_activity table (for rollback)"""

    drop_sql = """
    DROP TABLE IF EXISTS cart_activity;
    """

    try:
        with engine.connect() as conn:
            conn.execute(text(drop_sql))
            conn.commit()
            print("✅ Rollback completed successfully!")

    except Exception as e:
        print(f"❌ Rollback failed: {e}")
        raise


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Manage cart_activity table migration")
    parser.add_argument(
        "action",
        choices=["up", "down"],
        help="'up' to create table, 'down' to drop table"
    )

    args = parser.parse_args()

    if args.action == "up":
        asyncio.run(create_cart_activity_table())
    else:
        asyncio.run(drop_cart_activity_table())
