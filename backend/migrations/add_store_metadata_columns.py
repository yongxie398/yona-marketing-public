#!/usr/bin/env python3
"""Add store metadata columns (email, customer_email, timezone, etc.) to stores table"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy import text
from app.db import engine


def add_store_metadata_columns():
    """Add store metadata columns that are missing from the stores table"""
    
    columns_to_add = [
        ("email", "VARCHAR(255)"),
        ("customer_email", "VARCHAR(255)"),
        ("timezone", "VARCHAR(50)"),
        ("myshopify_domain", "VARCHAR(255)"),
        ("shop_owner", "VARCHAR(255)"),
        ("money_format", "VARCHAR(50)"),
        ("plan_display_name", "VARCHAR(100)"),
    ]
    
    with engine.begin() as conn:
        for column_name, data_type in columns_to_add:
            try:
                conn.execute(text(f"""
                    ALTER TABLE stores 
                    ADD COLUMN IF NOT EXISTS {column_name} {data_type}
                """))
                print(f"✅ Added column: {column_name}")
            except Exception as e:
                print(f"❌ Error adding column {column_name}: {e}")
                raise
    
    print("\n🎉 Store metadata columns migration completed successfully!")


if __name__ == "__main__":
    add_store_metadata_columns()
