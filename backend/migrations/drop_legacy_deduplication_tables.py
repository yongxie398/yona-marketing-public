"""
Migration: Drop legacy deduplication tables

This migration drops the cart_activity and campaign_triggers tables
that are no longer used after the simplified deduplication system
was implemented.

Tables being dropped:
- cart_activity: Used by legacy CartActivityTracker
- campaign_triggers: Used by legacy CampaignDeduplicationService

Note: These tables contained only transient operational data for
cooldown-based deduplication which has been replaced by event-based
superseding.
"""

import asyncio
import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def drop_legacy_tables():
    """Drop the legacy deduplication tables"""
    
    drop_tables_sql = """
    -- Drop cart_activity table and its indexes
    DROP TABLE IF EXISTS cart_activity CASCADE;
    
    -- Drop campaign_triggers table and its indexes
    DROP TABLE IF EXISTS campaign_triggers CASCADE;
    """
    
    try:
        with engine.connect() as conn:
            # Drop tables
            conn.execute(text(drop_tables_sql))
            conn.commit()
            print("✓ Dropped cart_activity table")
            print("✓ Dropped campaign_triggers table")
            
            print("\n✅ Migration completed successfully!")
            print("\nNote: Legacy deduplication tables have been removed.")
            print("The simplified deduplication system (event-based superseding)")
            print("is now the only deduplication mechanism.")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
        raise


async def recreate_legacy_tables():
    """Recreate the legacy deduplication tables (for rollback)"""
    
    recreate_sql = """
    -- Recreate cart_activity table
    CREATE TABLE IF NOT EXISTS cart_activity (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        customer_id UUID NOT NULL,
        store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
        cart_token VARCHAR(255),
        last_activity_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
    );
    
    CREATE INDEX IF NOT EXISTS idx_cart_activity_customer_store
        ON cart_activity(customer_id, store_id);
    CREATE INDEX IF NOT EXISTS idx_cart_activity_last_activity
        ON cart_activity(last_activity_at);
    CREATE INDEX IF NOT EXISTS idx_cart_activity_store_id
        ON cart_activity(store_id);
    
    -- Recreate campaign_triggers table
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
            conn.execute(text(recreate_sql))
            conn.commit()
            print("✓ Recreated cart_activity table with indexes")
            print("✓ Recreated campaign_triggers table with indexes")
            print("\n✅ Rollback completed successfully!")

    except Exception as e:
        print(f"❌ Rollback failed: {e}")
        raise


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Manage legacy deduplication tables migration"
    )
    parser.add_argument(
        "action",
        choices=["up", "down"],
        help="'up' to drop tables, 'down' to recreate tables"
    )

    args = parser.parse_args()

    if args.action == "up":
        print("Dropping legacy deduplication tables...")
        print("=" * 50)
        asyncio.run(drop_legacy_tables())
    else:
        print("Recreating legacy deduplication tables...")
        print("=" * 50)
        asyncio.run(recreate_legacy_tables())
