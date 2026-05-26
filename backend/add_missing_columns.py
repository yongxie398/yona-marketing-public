#!/usr/bin/env python3
"""
Add missing columns directly in Supabase.
"""

import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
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

print("Adding Missing Columns to Supabase")
print("=" * 60)

engine = create_engine(database_url, poolclass=NullPool, isolation_level="AUTOCOMMIT")

# Columns to add to billing_events
billing_events_columns = [
    ("calculated_fee", "NUMERIC(12, 2) NOT NULL DEFAULT 0"),
    ("plan_type", "VARCHAR(20) DEFAULT 'starter'"),
    ("billing_status", "VARCHAR(20) DEFAULT 'pending'"),
    ("created_at", "TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()"),
    ("message_id", "UUID"),
    ("order_id", "UUID"),
    ("attribution_window_days", "INTEGER DEFAULT 7"),
]

# Columns to add to revenue_attributions
revenue_attributions_columns = [
    ("customer_id", "UUID"),
    ("is_billable", "BOOLEAN DEFAULT TRUE"),
    ("attribution_reason", "VARCHAR"),
    ("created_at", "TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()"),
    ("attribution_window_days", "INTEGER DEFAULT 7"),
]

def add_column_if_not_exists(connection, table, column, definition):
    """Add column if it doesn't exist."""
    try:
        # Check if column exists
        result = connection.execute(text(f"""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = '{table}' AND column_name = '{column}';
        """))
        
        if result.fetchone():
            print(f"  ⚠️  {table}.{column} already exists")
            return
        
        # Add column
        connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {definition};"))
        print(f"  ✅ {table}.{column} added")
    except Exception as e:
        print(f"  ❌ {table}.{column}: {e}")

try:
    with engine.connect() as connection:
        print("\nAdding columns to billing_events:")
        for column, definition in billing_events_columns:
            add_column_if_not_exists(connection, "billing_events", column, definition)
        
        print("\nAdding columns to revenue_attributions:")
        for column, definition in revenue_attributions_columns:
            add_column_if_not_exists(connection, "revenue_attributions", column, definition)
        
        print("\n" + "=" * 60)
        print("✅ Missing columns added!")
        
except Exception as e:
    print(f"\n❌ Error: {e}")
    import traceback
    traceback.print_exc()
