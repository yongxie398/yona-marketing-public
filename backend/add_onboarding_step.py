#!/usr/bin/env python3
"""
Add onboarding_step column back to stores table
"""

import os
import sys
from pathlib import Path
from sqlalchemy import create_engine, text

# Local database URL
local_url = 'postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing'

def add_onboarding_step():
    """Add onboarding_step column to stores table"""
    
    print("Adding onboarding_step column to stores table...")
    print("=" * 60)
    
    try:
        engine = create_engine(local_url)
        with engine.connect() as conn:
            
            # Check if column exists
            result = conn.execute(text("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = 'stores' AND column_name = 'onboarding_step'
            """))
            
            if result.fetchone():
                print("⚠️  onboarding_step column already exists in stores table")
                return
            
            # Add the column
            conn.execute(text("""
                ALTER TABLE stores 
                ADD COLUMN onboarding_step VARCHAR(50) DEFAULT 'plan_selection'
            """))
            
            conn.commit()
            
            print("✅ Added 'onboarding_step' column to stores table")
            print("   - Type: VARCHAR(50)")
            print("   - Default: 'plan_selection'")
            
        print("\n" + "=" * 60)
        print("🎉 Column added successfully!")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    add_onboarding_step()
