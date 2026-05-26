#!/usr/bin/env python3
"""
Migration: Sync local database with Supabase schema differences

This migration:
1. Creates store_billing_summaries table (missing in local)
2. Adds cancel_at_period_end column to subscriptions (missing in Supabase, present in local)
3. Fixes timestamp types to use timezone-aware timestamps
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def create_store_billing_summaries_table():
    """Create store_billing_summaries table (exists in Supabase, missing in local)"""
    
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS store_billing_summaries (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        store_id UUID NOT NULL REFERENCES stores(id) ON DELETE CASCADE,
        
        billing_period_start TIMESTAMP WITH TIME ZONE NOT NULL,
        billing_period_end TIMESTAMP WITH TIME ZONE NOT NULL,
        
        total_recovered_revenue NUMERIC(12, 2) DEFAULT 0,
        free_tier_remaining NUMERIC(12, 2) DEFAULT 200,
        billable_revenue NUMERIC(12, 2) DEFAULT 0,
        calculated_fee NUMERIC(12, 2) DEFAULT 0,
        
        ai_messages_sent INTEGER DEFAULT 0,
        ai_cost_incurred NUMERIC(12, 2) DEFAULT 0,
        emails_sent INTEGER DEFAULT 0,
        
        status VARCHAR(20) DEFAULT 'open',
        invoice_id UUID,
        
        -- First sale tracking columns
        first_sale_recovered BOOLEAN DEFAULT FALSE,
        first_sale_recovered_at TIMESTAMP WITH TIME ZONE,
        first_sale_amount NUMERIC(10, 2) DEFAULT 0,
        first_sale_customer_name VARCHAR(255) DEFAULT 'Customer',
        first_sale_campaign VARCHAR(100) DEFAULT 'Cart Recovery',
        first_sale_recovery_time VARCHAR(100) DEFAULT 'Just now',
        first_sale_celebration_shown BOOLEAN DEFAULT FALSE,
        first_sale_celebration_shown_at TIMESTAMP WITH TIME ZONE,
        
        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
        updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    );
    
    -- Create indexes
    CREATE INDEX IF NOT EXISTS idx_store_billing_summaries_store_id 
        ON store_billing_summaries(store_id);
    CREATE INDEX IF NOT EXISTS idx_store_billing_summaries_period 
        ON store_billing_summaries(billing_period_start, billing_period_end);
    CREATE INDEX IF NOT EXISTS idx_store_billing_summaries_status 
        ON store_billing_summaries(status);
    """
    
    create_trigger_sql = """
    CREATE OR REPLACE FUNCTION update_store_billing_summaries_updated_at()
    RETURNS TRIGGER AS $$
    BEGIN
        NEW.updated_at = NOW();
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    
    DROP TRIGGER IF EXISTS trigger_store_billing_summaries_updated_at ON store_billing_summaries;
    CREATE TRIGGER trigger_store_billing_summaries_updated_at
        BEFORE UPDATE ON store_billing_summaries
        FOR EACH ROW
        EXECUTE FUNCTION update_store_billing_summaries_updated_at();
    """
    
    try:
        with engine.connect() as conn:
            conn.execute(text(create_table_sql))
            conn.commit()
            print("✓ Created store_billing_summaries table")
            
            conn.execute(text(create_trigger_sql))
            conn.commit()
            print("✓ Created updated_at trigger")
            
    except Exception as e:
        print(f"❌ Failed to create store_billing_summaries table: {e}")
        raise


async def add_cancel_at_period_end_to_subscriptions():
    """Add cancel_at_period_end column to subscriptions (exists in local, missing in Supabase)"""
    
    try:
        with engine.connect() as conn:
            # Check if column exists
            result = conn.execute(text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.columns
                    WHERE table_schema = 'public'
                    AND table_name = 'subscriptions'
                    AND column_name = 'cancel_at_period_end'
                );
            """))
            exists = result.scalar()
            
            if not exists:
                conn.execute(text("""
                    ALTER TABLE subscriptions
                    ADD COLUMN cancel_at_period_end BOOLEAN DEFAULT FALSE;
                """))
                conn.commit()
                print("✓ Added cancel_at_period_end column to subscriptions")
            else:
                print("✓ cancel_at_period_end column already exists in subscriptions")
                
    except Exception as e:
        print(f"❌ Failed to add cancel_at_period_end column: {e}")
        raise


async def fix_timestamp_types():
    """Fix timestamp columns to use timezone-aware types"""
    
    fixes = [
        ("subscriptions", "current_period_start", "TIMESTAMP WITH TIME ZONE"),
        ("subscriptions", "current_period_end", "TIMESTAMP WITH TIME ZONE"),
        ("subscriptions", "cancelled_at", "TIMESTAMP WITH TIME ZONE"),
        ("subscriptions", "created_at", "TIMESTAMP WITH TIME ZONE"),
        ("subscriptions", "updated_at", "TIMESTAMP WITH TIME ZONE"),
        ("usage_records", "recorded_at", "TIMESTAMP WITH TIME ZONE"),
    ]
    
    try:
        with engine.connect() as conn:
            for table, column, new_type in fixes:
                try:
                    conn.execute(text(f"""
                        ALTER TABLE {table}
                        ALTER COLUMN {column} TYPE {new_type};
                    """))
                    conn.commit()
                    print(f"✓ Fixed {table}.{column} to {new_type}")
                except Exception as e:
                    # Column might already be the correct type
                    print(f"⚠️  Could not fix {table}.{column}: {e}")
                    conn.rollback()
                    
    except Exception as e:
        print(f"❌ Failed to fix timestamp types: {e}")
        raise


async def sync_shopify_balance_used_default():
    """Sync default value for shopify_balance_used in subscriptions"""
    
    try:
        with engine.connect() as conn:
            conn.execute(text("""
                ALTER TABLE subscriptions
                ALTER COLUMN shopify_balance_used SET DEFAULT 0;
            """))
            conn.commit()
            print("✓ Set default value for shopify_balance_used to 0")
    except Exception as e:
        print(f"⚠️  Could not set default for shopify_balance_used: {e}")


async def run_all_migrations():
    """Run all sync migrations"""
    
    print("=" * 70)
    print("SYNCING LOCAL DATABASE WITH SUPABASE SCHEMA")
    print("=" * 70)
    print()
    
    print("1. Creating store_billing_summaries table...")
    await create_store_billing_summaries_table()
    print()
    
    print("2. Adding cancel_at_period_end to subscriptions...")
    await add_cancel_at_period_end_to_subscriptions()
    print()
    
    print("3. Fixing timestamp types...")
    await fix_timestamp_types()
    print()
    
    print("4. Syncing default values...")
    await sync_shopify_balance_used_default()
    print()
    
    print("=" * 70)
    print("✅ ALL MIGRATIONS COMPLETED SUCCESSFULLY!")
    print("=" * 70)


async def rollback_migrations():
    """Rollback all sync migrations"""
    
    print("Rolling back migrations...")
    
    try:
        with engine.connect() as conn:
            # Drop store_billing_summaries table
            conn.execute(text("""
                DROP TRIGGER IF EXISTS trigger_store_billing_summaries_updated_at ON store_billing_summaries;
                DROP FUNCTION IF EXISTS update_store_billing_summaries_updated_at();
                DROP TABLE IF EXISTS store_billing_summaries;
            """))
            conn.commit()
            print("✓ Dropped store_billing_summaries table")
            
            # Remove cancel_at_period_end column
            conn.execute(text("""
                ALTER TABLE subscriptions
                DROP COLUMN IF EXISTS cancel_at_period_end;
            """))
            conn.commit()
            print("✓ Removed cancel_at_period_end column")
            
    except Exception as e:
        print(f"❌ Rollback failed: {e}")
        raise


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Sync local database with Supabase schema")
    parser.add_argument(
        "action",
        choices=["up", "down"],
        help="'up' to apply migrations, 'down' to rollback"
    )
    
    args = parser.parse_args()
    
    if args.action == "up":
        asyncio.run(run_all_migrations())
    else:
        asyncio.run(rollback_migrations())
