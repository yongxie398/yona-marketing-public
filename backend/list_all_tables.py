#!/usr/bin/env python3
"""
List all tables in Supabase across all schemas.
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

print("Listing All Tables in Supabase")
print("=" * 60)

engine = create_engine(database_url, poolclass=NullPool)

try:
    with engine.connect() as connection:
        # Query all tables across all schemas
        result = connection.execute(text("""
            SELECT 
                schemaname,
                tablename,
                tableowner
            FROM pg_tables 
            WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
            ORDER BY schemaname, tablename;
        """))
        
        tables = result.fetchall()
        print(f"\nFound {len(tables)} tables:\n")
        
        current_schema = None
        for schema, table, owner in tables:
            if schema != current_schema:
                current_schema = schema
                print(f"\nSchema: {schema}")
                print("-" * 40)
            print(f"  • {table}")
        
        # Also check for specific billing tables
        print("\n\n" + "=" * 60)
        print("Checking for billing tables:")
        print("=" * 60)
        
        billing_tables = [
            'plans', 'subscriptions', 'payments', 'usage_records',
            'invoices', 'billing_events', 'store_billing_summaries',
            'store_billing_quotas', 'platform_safety_settings',
            'revenue_attributions'
        ]
        
        for table in billing_tables:
            result = connection.execute(text(f"""
                SELECT EXISTS (
                    SELECT FROM pg_tables 
                    WHERE tablename = '{table}'
                    AND schemaname = 'public'
                );
            """))
            exists = result.fetchone()[0]
            status = "✅" if exists else "❌"
            print(f"  {status} {table}")
            
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
