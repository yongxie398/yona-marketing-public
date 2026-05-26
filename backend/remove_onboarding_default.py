#!/usr/bin/env python3
"""
Remove default value from onboarding_step column
"""

import os
import sys
from pathlib import Path
from sqlalchemy import create_engine, text

# Local database URL
local_url = 'postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing'

def remove_default():
    """Remove default value from onboarding_step column"""
    
    print("Removing default value from onboarding_step column...")
    print("=" * 60)
    
    try:
        engine = create_engine(local_url)
        with engine.connect() as conn:
            
            # Remove the default value
            conn.execute(text("""
                ALTER TABLE stores 
                ALTER COLUMN onboarding_step DROP DEFAULT
            """))
            
            conn.commit()
            
            print("✅ Removed default value from 'onboarding_step' column")
            print("   - Column: onboarding_step")
            print("   - Default: None (NULL)")
            
        print("\n" + "=" * 60)
        print("🎉 Default value removed successfully!")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    remove_default()
