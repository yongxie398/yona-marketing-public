#!/usr/bin/env python3
"""Check database migration status"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db import engine
from sqlalchemy import text

def check_tables():
    """Check which tables exist in the database"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT table_name FROM information_schema.tables 
            WHERE table_schema = 'public' 
            ORDER BY table_name;
        """))
        tables = [row[0] for row in result.fetchall()]
        return tables

def check_experiments_table():
    """Check if experiments table exists"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND table_name = 'experiments'
            );
        """))
        return result.scalar()

def main():
    print("Checking database migration status...\n")
    
    tables = check_tables()
    print(f"Existing tables ({len(tables)}):")
    for table in tables:
        print(f"  - {table}")
    
    print("\n" + "="*50)
    
    experiments_exists = check_experiments_table()
    if experiments_exists:
        print("\n✅ experiments table exists - migration already applied")
    else:
        print("\n❌ experiments table missing - migration needed")
        print("\nRun the following command to apply migration:")
        print("  python migrations/create_experiments_table.py")
    
    print("\n" + "="*50)
    print("\nPending migrations:")
    if not experiments_exists:
        print("  1. create_experiments_table.py - Create A/B testing experiments table")
    else:
        print("  None - all migrations are up to date")

if __name__ == "__main__":
    main()
