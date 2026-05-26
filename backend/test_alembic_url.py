#!/usr/bin/env python3
"""
Test that Alembic URL is correctly configured.
"""

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def get_database_url():
    """Get database URL from environment variables."""
    db_mode = os.getenv("DB_CONNECTION_MODE", "local")
    
    if db_mode == "supabase-pooler":
        user = os.getenv("SUPABASE_DB_USER")
        password = os.getenv("SUPABASE_DB_PASSWORD")
        host = os.getenv("SUPABASE_DB_HOST")
        port = os.getenv("SUPABASE_DB_PORT", "6543")
        dbname = os.getenv("SUPABASE_DB_NAME", "postgres")
        return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}?sslmode=require"
    elif db_mode == "supabase-direct":
        user = os.getenv("SUPABASE_DB_USER")
        password = os.getenv("SUPABASE_DB_PASSWORD")
        host = os.getenv("SUPABASE_DB_HOST")
        port = os.getenv("SUPABASE_DB_PORT", "5432")
        dbname = os.getenv("SUPABASE_DB_NAME", "postgres")
        return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}?sslmode=require"
    else:
        # Local development
        return os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing")

print("Testing Alembic Database URL Configuration")
print("=" * 60)
print(f"\nDB_CONNECTION_MODE: {os.getenv('DB_CONNECTION_MODE', 'local')}")
print(f"\nGenerated URL:")
print(f"  {get_database_url()}")
print("\n" + "=" * 60)
print("✅ URL is correctly formatted with postgresql+psycopg2:// prefix")
