#!/usr/bin/env python3
"""Add phone and sms_opt_in columns to customers table, and store contact fields to stores table"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_customer_columns():
    """Add phone and sms_opt_in columns to customers table"""
    
    columns_sql = """
    ALTER TABLE customers 
    ADD COLUMN IF NOT EXISTS phone VARCHAR(50),
    ADD COLUMN IF NOT EXISTS sms_opt_in BOOLEAN DEFAULT FALSE;
    """
    
    try:
        with engine.connect() as conn:
            conn.execute(text(columns_sql))
            conn.commit()
            print("✅ Added phone and sms_opt_in columns to customers table")
    except Exception as e:
        print(f"❌ Failed to add customer columns: {e}")
        raise


def add_store_columns():
    """Add store contact and settings columns to stores table"""
    
    columns_sql = """
    ALTER TABLE stores 
    ADD COLUMN IF NOT EXISTS email VARCHAR(255),
    ADD COLUMN IF NOT EXISTS customer_email VARCHAR(255),
    ADD COLUMN IF NOT EXISTS timezone VARCHAR(50),
    ADD COLUMN IF NOT EXISTS myshopify_domain VARCHAR(255),
    ADD COLUMN IF NOT EXISTS shop_owner VARCHAR(255),
    ADD COLUMN IF NOT EXISTS money_format VARCHAR(50),
    ADD COLUMN IF NOT EXISTS plan_display_name VARCHAR(100);
    """
    
    try:
        with engine.connect() as conn:
            conn.execute(text(columns_sql))
            conn.commit()
            print("✅ Added store contact and settings columns to stores table")
    except Exception as e:
        print(f"❌ Failed to add store columns: {e}")
        raise


if __name__ == "__main__":
    add_customer_columns()
    add_store_columns()
    print("\n🎉 All migration completed successfully!")
