"""
Migration: Create product_view_sessions table for ProductViewSessionTracker

This migration creates the product_view_sessions table for tracking customer
product view sessions with aggregated product IDs.
"""

import asyncio
import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def create_product_view_sessions_table():
    """Create the product_view_sessions table"""

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS product_view_sessions (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        customer_id UUID NOT NULL,
        store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
        session_started_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        last_activity_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        product_ids JSONB DEFAULT '[]'::jsonb
    );

    -- Create indexes for common queries
    CREATE INDEX IF NOT EXISTS idx_product_view_sessions_customer_store
        ON product_view_sessions(customer_id, store_id);
    CREATE INDEX IF NOT EXISTS idx_product_view_sessions_last_activity
        ON product_view_sessions(last_activity_at);
    CREATE INDEX IF NOT EXISTS idx_product_view_sessions_store_id
        ON product_view_sessions(store_id);
    """

    try:
        with engine.connect() as conn:
            # Create table
            conn.execute(text(create_table_sql))
            conn.commit()
            print("✓ Created product_view_sessions table with indexes")

            print("\n✅ Migration completed successfully!")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise


async def drop_product_view_sessions_table():
    """Drop the product_view_sessions table (for rollback)"""

    drop_sql = """
    DROP TABLE IF EXISTS product_view_sessions;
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

    parser = argparse.ArgumentParser(description="Manage product_view_sessions table migration")
    parser.add_argument(
        "action",
        choices=["up", "down"],
        help="'up' to create table, 'down' to drop table"
    )

    args = parser.parse_args()

    if args.action == "up":
        asyncio.run(create_product_view_sessions_table())
    else:
        asyncio.run(drop_product_view_sessions_table())
