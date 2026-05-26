#!/usr/bin/env python3
"""Add first_sale columns to stores table"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_columns():
    """Add first_sale columns to stores table"""
    
    columns_sql = """
    ALTER TABLE stores 
    ADD COLUMN IF NOT EXISTS first_sale_customer_name VARCHAR(255) DEFAULT 'Customer',
    ADD COLUMN IF NOT EXISTS first_sale_recovery_time VARCHAR(100) DEFAULT 'Just now',
    ADD COLUMN IF NOT EXISTS first_sale_campaign VARCHAR(100) DEFAULT 'Cart Recovery';
    """
    
    try:
        with engine.connect() as conn:
            conn.execute(text(columns_sql))
            conn.commit()
            print("✅ Added first_sale string columns to stores table")
    except Exception as e:
        print(f"❌ Failed: {e}")
        raise


if __name__ == "__main__":
    add_columns()
