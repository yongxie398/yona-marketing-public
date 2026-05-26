#!/usr/bin/env python3
"""
Revert specific column additions from local database
"""

import os
import sys
from pathlib import Path
from sqlalchemy import create_engine, text

# Local database URL
local_url = 'postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing'

def revert_changes():
    """Revert the column additions that were made to local database"""
    
    print("Reverting column additions from local database...")
    print("=" * 60)
    
    try:
        engine = create_engine(local_url)
        with engine.connect() as conn:
            
            # 1. Remove columns from orders table
            print("\n1. Reverting orders table...")
            try:
                conn.execute(text("ALTER TABLE orders DROP COLUMN IF EXISTS total_price;"))
                print("   ✅ Dropped total_price from orders")
            except Exception as e:
                print(f"   ⚠️  total_price may not exist: {e}")
            
            try:
                conn.execute(text("ALTER TABLE orders DROP COLUMN IF EXISTS order_id;"))
                print("   ✅ Dropped order_id from orders")
            except Exception as e:
                print(f"   ⚠️  order_id may not exist: {e}")
            
            # 2. Remove columns from ai_contexts table
            print("\n2. Reverting ai_contexts table...")
            try:
                conn.execute(text("ALTER TABLE ai_contexts DROP COLUMN IF EXISTS context_data;"))
                print("   ✅ Dropped context_data from ai_contexts")
            except Exception as e:
                print(f"   ⚠️  context_data may not exist: {e}")
            
            # 3. Remove columns from fatigue_state table
            print("\n3. Reverting fatigue_state table...")
            try:
                conn.execute(text("ALTER TABLE fatigue_state DROP COLUMN IF EXISTS communication_type;"))
                print("   ✅ Dropped communication_type from fatigue_state")
            except Exception as e:
                print(f"   ⚠️  communication_type may not exist: {e}")
            
            try:
                conn.execute(text("ALTER TABLE fatigue_state DROP COLUMN IF EXISTS last_sent;"))
                print("   ✅ Dropped last_sent from fatigue_state")
            except Exception as e:
                print(f"   ⚠️  last_sent may not exist: {e}")
            
            # 4. Remove columns from revenue_attributions table
            print("\n4. Reverting revenue_attributions table...")
            try:
                conn.execute(text("ALTER TABLE revenue_attributions DROP CONSTRAINT IF EXISTS fk_revenue_attributions_store;"))
                conn.execute(text("ALTER TABLE revenue_attributions DROP COLUMN IF EXISTS store_id;"))
                print("   ✅ Dropped store_id from revenue_attributions")
            except Exception as e:
                print(f"   ⚠️  store_id may not exist: {e}")
            
            try:
                conn.execute(text("ALTER TABLE revenue_attributions DROP COLUMN IF EXISTS campaign_id;"))
                print("   ✅ Dropped campaign_id from revenue_attributions")
            except Exception as e:
                print(f"   ⚠️  campaign_id may not exist: {e}")
            
            try:
                conn.execute(text("ALTER TABLE revenue_attributions DROP COLUMN IF EXISTS attributed_revenue;"))
                print("   ✅ Dropped attributed_revenue from revenue_attributions")
            except Exception as e:
                print(f"   ⚠️  attributed_revenue may not exist: {e}")
            
            # 5. Drop campaigns table if it was created
            print("\n5. Reverting campaigns table...")
            try:
                conn.execute(text("DROP TABLE IF EXISTS campaigns CASCADE;"))
                print("   ✅ Dropped campaigns table")
            except Exception as e:
                print(f"   ⚠️  campaigns table may not exist: {e}")
            
            conn.commit()
            
        print("\n" + "=" * 60)
        print("✅ Revert completed successfully!")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    revert_changes()
