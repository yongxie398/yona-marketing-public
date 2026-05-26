#!/usr/bin/env python3
"""
Test that Supabase tables exist and are accessible.
"""

import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.pool import NullPool

# Load environment variables
load_dotenv()

# Build connection string
user = os.getenv("SUPABASE_DB_USER")
password = os.getenv("SUPABASE_DB_PASSWORD")
host = os.getenv("SUPABASE_DB_HOST")
port = os.getenv("SUPABASE_DB_PORT", "6543")
dbname = os.getenv("SUPABASE_DB_NAME", "postgres")

database_url = f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}?sslmode=require"

print("Testing Supabase Tables")
print("=" * 60)
print(f"Host: {host}")
print(f"Database: {dbname}")
print()

# Connect and list tables
engine = create_engine(database_url, poolclass=NullPool)

try:
    with engine.connect() as connection:
        # Get list of tables
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        
        print(f"✅ Connected successfully!")
        print(f"\nFound {len(tables)} tables:")
        print("-" * 60)
        
        expected_tables = [
            'tenants', 'stores', 'plans', 'subscriptions', 'payments',
            'usage_records', 'invoices', 'billing_events', 
            'store_billing_summaries', 'store_billing_quotas',
            'platform_safety_settings', 'revenue_attributions'
        ]
        
        for table in sorted(tables):
            status = "✅" if table in expected_tables else "⚠️"
            print(f"  {status} {table}")
        
        # Check for missing tables
        missing = [t for t in expected_tables if t not in tables]
        if missing:
            print(f"\n⚠️ Missing tables:")
            for table in missing:
                print(f"    - {table}")
        else:
            print(f"\n✅ All expected tables are present!")
        
        # Test a simple query on stores table
        print(f"\nTesting stores table...")
        result = connection.execute(text("SELECT COUNT(*) FROM stores"))
        count = result.fetchone()[0]
        print(f"  ✅ Stores table accessible, {count} records")
        
        # Test plans table
        print(f"\nTesting plans table...")
        result = connection.execute(text("SELECT COUNT(*) FROM plans"))
        count = result.fetchone()[0]
        print(f"  ✅ Plans table accessible, {count} records")
        
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 60)
print("Test complete!")
