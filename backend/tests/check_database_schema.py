"""Check actual database schema."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.db import engine
from sqlalchemy import text

def check_schema():
    with engine.connect() as conn:
        # List all tables
        print("=== ALL TABLES ===")
        result = conn.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public'
            ORDER BY table_name
        """))
        for row in result:
            print(f"  - {row[0]}")
        
        # Check customers table
        print("\n=== CUSTOMERS TABLE ===")
        result = conn.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'customers'
            ORDER BY ordinal_position
        """))
        for row in result:
            print(f"  - {row[0]}: {row[1]}")
        
        # Check for cart-related tables
        print("\n=== TABLES WITH 'CART' IN NAME ===")
        result = conn.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public'
            AND table_name LIKE '%cart%'
            ORDER BY table_name
        """))
        found = False
        for row in result:
            print(f"  - {row[0]}")
            found = True
        if not found:
            print("  (No tables found)")
        
        # Check for order-related tables
        print("\n=== TABLES WITH 'ORDER' IN NAME ===")
        result = conn.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public'
            AND table_name LIKE '%order%'
            ORDER BY table_name
        """))
        for row in result:
            print(f"  - {row[0]}")
        
        # Check orders table columns
        print("\n=== ORDERS TABLE COLUMNS ===")
        result = conn.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'orders'
            ORDER BY ordinal_position
        """))
        for row in result:
            print(f"  - {row[0]}: {row[1]}")
        
        # Check checkouts table
        print("\n=== CHECKOUTS TABLE COLUMNS ===")
        result = conn.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'checkouts'
            ORDER BY ordinal_position
        """))
        for row in result:
            print(f"  - {row[0]}: {row[1]}")

check_schema()
