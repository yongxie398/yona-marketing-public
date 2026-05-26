"""Check for line items tables."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text

def check_line_items():
    with engine.connect() as conn:
        # Check for line item tables
        print("=== TABLES WITH 'LINE' IN NAME ===")
        result = conn.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public'
            AND (table_name LIKE '%line%' OR table_name LIKE '%item%')
            ORDER BY table_name
        """))
        for row in result:
            print(f"  - {row[0]}")
        
        # Check for order_line_items or similar
        print("\n=== ALL TABLES (for reference) ===")
        result = conn.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public'
            ORDER BY table_name
        """))
        for row in result:
            print(f"  - {row[0]}")
        
        # Check events table (might have cart data)
        print("\n=== EVENTS TABLE COLUMNS ===")
        result = conn.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'events'
            ORDER BY ordinal_position
        """))
        for row in result:
            print(f"  - {row[0]}: {row[1]}")
        
        # Check messages table
        print("\n=== MESSAGES TABLE COLUMNS ===")
        result = conn.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'messages'
            ORDER BY ordinal_position
        """))
        for row in result:
            print(f"  - {row[0]}: {row[1]}")

check_line_items()
