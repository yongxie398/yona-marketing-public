#!/usr/bin/env python3
"""Verify migration columns were added correctly"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def verify_columns():
    """Verify all migration columns exist"""
    
    with engine.connect() as conn:
        # Check customers table
        result = conn.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'customers' 
            AND column_name IN ('phone', 'sms_opt_in')
        """))
        print('Customers table columns:')
        rows = list(result)
        if rows:
            for row in rows:
                print(f'  ✅ {row[0]}: {row[1]}')
        else:
            print('  ❌ No columns found!')
        
        # Check stores table
        result = conn.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'stores' 
            AND column_name IN ('email', 'customer_email', 'timezone', 'myshopify_domain', 'shop_owner', 'money_format', 'plan_display_name')
        """))
        print('\nStores table columns:')
        rows = list(result)
        if rows:
            for row in rows:
                print(f'  ✅ {row[0]}: {row[1]}')
        else:
            print('  ❌ No columns found!')
        
        # Verify counts
        result = conn.execute(text("""
            SELECT COUNT(*) 
            FROM information_schema.columns 
            WHERE table_name = 'customers' 
            AND column_name IN ('phone', 'sms_opt_in')
        """))
        customer_count = result.scalar()
        
        result = conn.execute(text("""
            SELECT COUNT(*) 
            FROM information_schema.columns 
            WHERE table_name = 'stores' 
            AND column_name IN ('email', 'customer_email', 'timezone', 'myshopify_domain', 'shop_owner', 'money_format', 'plan_display_name')
        """))
        store_count = result.scalar()
        
        print(f'\n📊 Summary:')
        print(f'  Customer columns added: {customer_count}/2')
        print(f'  Store columns added: {store_count}/7')
        
        if customer_count == 2 and store_count == 7:
            print('\n🎉 All columns verified successfully!')
            return True
        else:
            print('\n⚠️  Some columns are missing!')
            return False


if __name__ == "__main__":
    success = verify_columns()
    sys.exit(0 if success else 1)
