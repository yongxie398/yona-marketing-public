#!/usr/bin/env python3
"""Test 1: Database Schema Verification"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import text
from app.db import engine

def test_schema():
    print("=" * 60)
    print("TEST 1: Database Schema Verification")
    print("=" * 60)
    
    with engine.connect() as conn:
        # Check table exists
        result = conn.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_name = 'store_metrics_daily'
        """))
        table = result.fetchone()
        print(f"\n✓ Table exists: {table is not None}")
        
        # Check columns
        result = conn.execute(text("""
            SELECT column_name, data_type, is_nullable 
            FROM information_schema.columns 
            WHERE table_name = 'store_metrics_daily'
            ORDER BY ordinal_position
        """))
        columns = result.fetchall()
        print(f"\n✓ Found {len(columns)} columns:")
        for col in columns:
            print(f"  - {col[0]}: {col[1]} (nullable: {col[2]})")
        
        # Check constraints
        result = conn.execute(text("""
            SELECT constraint_name, constraint_type 
            FROM information_schema.table_constraints 
            WHERE table_name = 'store_metrics_daily'
        """))
        constraints = result.fetchall()
        print(f"\n✓ Found {len(constraints)} constraints:")
        for con in constraints:
            print(f"  - {con[0]}: {con[1]}")
        
        # Check indexes
        result = conn.execute(text("""
            SELECT indexname, indexdef 
            FROM pg_indexes 
            WHERE tablename = 'store_metrics_daily'
        """))
        indexes = result.fetchall()
        print(f"\n✓ Found {len(indexes)} indexes:")
        for idx in indexes:
            print(f"  - {idx[0]}")
        
        # Verify expected columns exist
        expected_columns = [
            'store_id', 'date', 'messages_sent', 'emails_sent', 
            'ai_messages_sent', 'revenue_attributed', 'billable_revenue',
            'calculated_fee', 'ai_cost_incurred', 'product_views', 'cart_adds'
        ]
        column_names = [col[0] for col in columns]
        
        print("\n" + "=" * 60)
        print("VERIFICATION:")
        print("=" * 60)
        
        all_present = True
        for expected in expected_columns:
            present = expected in column_names
            status = "✓" if present else "✗"
            print(f"{status} Column '{expected}': {'Present' if present else 'MISSING'}")
            if not present:
                all_present = False
        
        # Check primary key
        pk_result = conn.execute(text("""
            SELECT kcu.column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu 
                ON tc.constraint_name = kcu.constraint_name
            WHERE tc.table_name = 'store_metrics_daily'
            AND tc.constraint_type = 'PRIMARY KEY'
        """))
        pk_columns = [row[0] for row in pk_result.fetchall()]
        print(f"\n✓ Primary key columns: {pk_columns}")
        
        # Check foreign key
        fk_result = conn.execute(text("""
            SELECT kcu.column_name, ccu.table_name AS foreign_table
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu 
                ON tc.constraint_name = kcu.constraint_name
            JOIN information_schema.constraint_column_usage ccu 
                ON tc.constraint_name = ccu.constraint_name
            WHERE tc.table_name = 'store_metrics_daily'
            AND tc.constraint_type = 'FOREIGN KEY'
        """))
        fk_info = fk_result.fetchall()
        if fk_info:
            print(f"✓ Foreign key: {fk_info[0][0]} -> {fk_info[0][1]}")
        else:
            print("✗ No foreign key found")
        
        print("\n" + "=" * 60)
        if all_present:
            print("TEST 1 PASSED: Schema is correct")
        else:
            print("TEST 1 FAILED: Some columns are missing")
        print("=" * 60)
        
        return all_present

if __name__ == "__main__":
    success = test_schema()
    sys.exit(0 if success else 1)
