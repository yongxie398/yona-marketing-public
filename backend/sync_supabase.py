#!/usr/bin/env python3
"""
Sync Supabase database with local database schema
Adds missing onboarding_step column to stores table
"""

import os
import sys
from pathlib import Path
from sqlalchemy import create_engine, text

# Supabase database URL
supabase_url = 'postgresql://postgres.ivvqghlnnrxqcvqzslum:S9NWRp+WqxkeVa?@aws-1-us-east-1.pooler.supabase.com:5432/postgres'

def sync_supabase():
    """Sync Supabase schema with local database"""
    
    print("Syncing Supabase database with local schema...")
    print("=" * 60)
    
    try:
        engine = create_engine(supabase_url)
        with engine.connect() as conn:
            
            # Check if onboarding_step column exists in Supabase
            result = conn.execute(text("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = 'stores' AND column_name = 'onboarding_step'
            """))
            
            if result.fetchone():
                print("⚠️  onboarding_step column already exists in Supabase stores table")
                
                # Check if it has a default value and remove it
                result = conn.execute(text("""
                    SELECT column_default 
                    FROM information_schema.columns 
                    WHERE table_name = 'stores' AND column_name = 'onboarding_step'
                """))
                default_val = result.scalar()
                
                if default_val:
                    print("   Removing default value...")
                    conn.execute(text("""
                        ALTER TABLE stores 
                        ALTER COLUMN onboarding_step DROP DEFAULT
                    """))
                    conn.commit()
                    print("   ✅ Default value removed")
            else:
                # Add the column without default value
                print("📦 Adding onboarding_step column to Supabase stores table...")
                conn.execute(text("""
                    ALTER TABLE stores 
                    ADD COLUMN onboarding_step VARCHAR(50)
                """))
                conn.commit()
                print("✅ Added 'onboarding_step' column to Supabase stores table")
                print("   - Type: VARCHAR(50)")
                print("   - Default: None (NULL)")
            
        print("\n" + "=" * 60)
        print("🎉 Supabase sync completed successfully!")
        print("\nNote: Other columns (total_price, order_id, context_data, etc.)")
        print("were intentionally not synced as per your requirements.")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    sync_supabase()
