#!/usr/bin/env python3
"""
Create usage_records table directly in Supabase.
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

print("Creating usage_records table in Supabase")
print("=" * 60)

engine = create_engine(database_url, poolclass=NullPool, isolation_level="AUTOCOMMIT")

try:
    with engine.connect() as connection:
        # Check if table exists
        result = connection.execute(text("""
            SELECT EXISTS (
                SELECT FROM pg_tables 
                WHERE tablename = 'usage_records'
                AND schemaname = 'public'
            );
        """))
        exists = result.fetchone()[0]
        
        if exists:
            print("  ⚠️  usage_records table already exists")
        else:
            # Create usage_records table
            connection.execute(text("""
                CREATE TABLE usage_records (
                    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                    store_id UUID NOT NULL,
                    subscription_id UUID NOT NULL,
                    metric VARCHAR(100) NOT NULL,
                    quantity INTEGER DEFAULT 0,
                    recorded_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                );
            """))
            print("  ✅ usage_records table created successfully")
        
        print("\n" + "=" * 60)
        print("✅ usage_records table setup complete!")
        
except Exception as e:
    print(f"\n❌ Error: {e}")
    import traceback
    traceback.print_exc()
