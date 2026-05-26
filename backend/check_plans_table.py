#!/usr/bin/env python3
"""
Check if plans table exists in any schema.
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

print("Checking for plans table")
print("=" * 60)

engine = create_engine(database_url, poolclass=NullPool)

try:
    with engine.connect() as connection:
        # Check all schemas for plans table
        result = connection.execute(text("""
            SELECT schemaname, tablename 
            FROM pg_tables 
            WHERE tablename = 'plans';
        """))
        
        rows = result.fetchall()
        if rows:
            print(f"Found 'plans' table in:")
            for schema, table in rows:
                print(f"  - {schema}.{table}")
        else:
            print("'plans' table not found in any schema")
        
        # Try to select from plans
        print("\nTrying to query plans table...")
        try:
            result = connection.execute(text("SELECT COUNT(*) FROM plans"))
            count = result.fetchone()[0]
            print(f"  ✅ Plans table exists with {count} rows")
        except Exception as e:
            print(f"  ❌ Error: {e}")
            
        # List all schemas
        print("\n\nAll schemas in database:")
        result = connection.execute(text("SELECT schema_name FROM information_schema.schemata;"))
        for row in result.fetchall():
            print(f"  - {row[0]}")
            
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
