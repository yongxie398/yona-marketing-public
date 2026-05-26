#!/usr/bin/env python3
"""
Migration to add updated_at auto-update trigger to the stores table.

This ensures stores.updated_at is automatically updated on every row modification,
matching the behavior of other tables (experiments, store_billing_summaries, etc.)
and complementing the ORM-level onupdate added to store_sqlalchemy.py.
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def migrate():
    """Apply the migration"""
    print("Starting migration: Add stores.updated_at auto-update trigger")

    with engine.connect() as conn:
        # 1. Add updated_at column if not exists
        print("\n1. Adding updated_at column to stores table if missing...")
        conn.execute(text("""
            ALTER TABLE stores
            ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        """))
        print("   ✓ updated_at column ensured")

        # 2. Create trigger function
        print("\n2. Creating trigger function...")
        conn.execute(text("""
            CREATE OR REPLACE FUNCTION update_stores_updated_at()
            RETURNS TRIGGER AS $$
            BEGIN
                NEW.updated_at = NOW();
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
        """))
        print("   ✓ Trigger function created")

        # 3. Create trigger
        print("\n3. Creating BEFORE UPDATE trigger on stores...")
        conn.execute(text("""
            DROP TRIGGER IF EXISTS trigger_stores_updated_at ON stores;
            CREATE TRIGGER trigger_stores_updated_at
                BEFORE UPDATE ON stores
                FOR EACH ROW
                EXECUTE FUNCTION update_stores_updated_at();
        """))
        print("   ✓ Trigger created")

        # Commit all changes
        conn.commit()

    print("\n✅ Migration completed successfully!")


async def rollback():
    """Rollback the migration"""
    print("Starting rollback...")

    with engine.connect() as conn:
        # Drop trigger
        conn.execute(text("""
            DROP TRIGGER IF EXISTS trigger_stores_updated_at ON stores;
        """))
        print("   ✓ Trigger dropped")

        # Drop function
        conn.execute(text("""
            DROP FUNCTION IF EXISTS update_stores_updated_at();
        """))
        print("   ✓ Trigger function dropped")

        # Note: We intentionally do NOT drop the updated_at column
        # to avoid data loss. The column can remain safely.

        conn.commit()

    print("Rollback completed!")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description='Add stores.updated_at auto-update trigger')
    parser.add_argument('--rollback', action='store_true', help='Rollback the migration')
    args = parser.parse_args()

    if args.rollback:
        asyncio.run(rollback())
    else:
        asyncio.run(migrate())
