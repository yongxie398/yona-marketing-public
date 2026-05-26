#!/usr/bin/env python3
"""
Migration to add:
1. Unique constraint on (store_id, external_customer_id)
2. updated_at column to customers table
3. Index on external_customer_id
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


async def migrate():
    """Apply the migration"""
    print("Starting migration: Add customer constraints and updated_at column")
    
    with engine.connect() as conn:
        # 1. Add updated_at column if not exists
        print("\n1. Adding updated_at column to customers table...")
        conn.execute(text("""
            ALTER TABLE customers 
            ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        """))
        print("   ✓ updated_at column added")
        
        # 2. Add unique constraint if not exists
        print("\n2. Adding unique constraint on (store_id, external_customer_id)...")
        conn.execute(text("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint 
                    WHERE conname = 'unique_customer_per_store'
                ) THEN
                    ALTER TABLE customers 
                    ADD CONSTRAINT unique_customer_per_store 
                    UNIQUE (store_id, external_customer_id);
                END IF;
            END $$;
        """))
        print("   ✓ Unique constraint added")
        
        # 3. Add index on external_customer_id if not exists
        print("\n3. Adding index on external_customer_id...")
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_customers_external_customer_id 
            ON customers(external_customer_id)
        """))
        print("   ✓ Index added")
        
        # Commit all changes
        conn.commit()
    
    print("\n✅ Migration completed successfully!")


async def rollback():
    """Rollback the migration"""
    print("Starting rollback...")
    
    with engine.connect() as conn:
        # Remove unique constraint
        conn.execute(text("""
            ALTER TABLE customers 
            DROP CONSTRAINT IF EXISTS unique_customer_per_store
        """))
        
        # Remove index
        conn.execute(text("""
            DROP INDEX IF EXISTS idx_customers_external_customer_id
        """))
        
        # Remove updated_at column
        conn.execute(text("""
            ALTER TABLE customers 
            DROP COLUMN IF EXISTS updated_at
        """))
        
        conn.commit()
    
    print("Rollback completed!")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Migrate customer table constraints')
    parser.add_argument('--rollback', action='store_true', help='Rollback the migration')
    args = parser.parse_args()
    
    if args.rollback:
        asyncio.run(rollback())
    else:
        asyncio.run(migrate())
