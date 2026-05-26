"""
Migration: Create campaign_triggers table for CampaignDeduplicationService

This migration creates the campaign_triggers table for tracking campaign trigger
deduplication and cooldown management per customer.
"""

import asyncio
import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def create_campaign_triggers_table():
    """Create the campaign_triggers table"""

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS campaign_triggers (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        customer_id UUID NOT NULL,
        store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
        event_type VARCHAR(100) NOT NULL,
        campaign_type VARCHAR(100) NOT NULL,
        triggered_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        cooldown_until TIMESTAMP WITH TIME ZONE,
        status VARCHAR(50) NOT NULL DEFAULT 'active'
    );

    -- Create indexes for common queries
    CREATE INDEX IF NOT EXISTS idx_campaign_triggers_customer_campaign_status
        ON campaign_triggers(customer_id, campaign_type, status);
    CREATE INDEX IF NOT EXISTS idx_campaign_triggers_customer_event_triggered
        ON campaign_triggers(customer_id, event_type, triggered_at);
    CREATE INDEX IF NOT EXISTS idx_campaign_triggers_store_id
        ON campaign_triggers(store_id);
    CREATE INDEX IF NOT EXISTS idx_campaign_triggers_cooldown_until
        ON campaign_triggers(cooldown_until);
    """

    try:
        with engine.connect() as conn:
            # Create table
            conn.execute(text(create_table_sql))
            conn.commit()
            print("✓ Created campaign_triggers table with indexes")

            print("\n✅ Migration completed successfully!")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise


async def drop_campaign_triggers_table():
    """Drop the campaign_triggers table (for rollback)"""

    drop_sql = """
    DROP TABLE IF EXISTS campaign_triggers;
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

    parser = argparse.ArgumentParser(description="Manage campaign_triggers table migration")
    parser.add_argument(
        "action",
        choices=["up", "down"],
        help="'up' to create table, 'down' to drop table"
    )

    args = parser.parse_args()

    if args.action == "up":
        asyncio.run(create_campaign_triggers_table())
    else:
        asyncio.run(drop_campaign_triggers_table())
