#!/usr/bin/env python3
"""
Test database connection for local PostgreSQL or Supabase.
"""

import os
import sys
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

def test_connection():
    """Test the database connection."""
    
    # Get connection mode
    mode = os.getenv("DB_CONNECTION_MODE", "local")
    print(f"Testing database connection (mode: {mode})")
    print("=" * 60)
    
    if mode == "supabase-pooler":
        # Build connection string from Supabase variables
        user = os.getenv("SUPABASE_DB_USER")
        password = os.getenv("SUPABASE_DB_PASSWORD")
        host = os.getenv("SUPABASE_DB_HOST")
        port = os.getenv("SUPABASE_DB_PORT", "6543")
        dbname = os.getenv("SUPABASE_DB_NAME", "postgres")
        
        if not all([user, password, host]):
            print("❌ Error: Missing Supabase environment variables!")
            print("   Required: SUPABASE_DB_USER, SUPABASE_DB_PASSWORD, SUPABASE_DB_HOST")
            return False
        
        database_url = f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}?sslmode=require"
        print(f"✓ Using Supabase connection pooler")
        print(f"  Host: {host}")
        print(f"  Port: {port}")
        print(f"  Database: {dbname}")
        
    elif mode == "supabase-direct":
        database_url = os.getenv("DATABASE_URL")
        if not database_url or "localhost" in database_url:
            print("❌ Error: DATABASE_URL must be set to Supabase connection string!")
            return False
        print(f"✓ Using Supabase direct connection")
        
    else:
        # Local development
        database_url = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing")
        print(f"✓ Using local PostgreSQL")
    
    # Mask password in output
    masked_url = database_url
    if "://" in database_url:
        parts = database_url.split("://")
        if "@" in parts[1]:
            creds_host = parts[1].split("@")
            if ":" in creds_host[0]:
                user_pass = creds_host[0].split(":")
                masked_url = f"{parts[0]}://{user_pass[0]}:****@{creds_host[1]}"
    
    print(f"  URL: {masked_url}")
    print()
    
    # Test connection
    try:
        from sqlalchemy import create_engine, text
        from sqlalchemy.pool import NullPool
        
        # Use NullPool for Supabase pooler
        if mode == "supabase-pooler":
            engine = create_engine(database_url, poolclass=NullPool)
        else:
            engine = create_engine(database_url)
        
        # Test the connection
        with engine.connect() as connection:
            result = connection.execute(text("SELECT version();"))
            version = result.fetchone()[0]
            print(f"✅ Connection successful!")
            print(f"   PostgreSQL version: {version}")
            
            # Test basic query
            result = connection.execute(text("SELECT current_database(), current_user;"))
            db, user = result.fetchone()
            print(f"   Database: {db}")
            print(f"   User: {user}")
            
        return True
        
    except Exception as e:
        print(f"❌ Connection failed!")
        print(f"   Error: {e}")
        return False


def test_app_import():
    """Test that the app can import with current settings."""
    print("\n" + "=" * 60)
    print("Testing app configuration import")
    print("=" * 60)
    
    try:
        from app.core.config import settings
        print(f"✅ App configuration loaded successfully")
        print(f"   DB_CONNECTION_MODE: {settings.DB_CONNECTION_MODE}")
        print(f"   DATABASE_URL: {settings.DATABASE_URL[:50]}...")
        return True
    except Exception as e:
        print(f"❌ App configuration failed!")
        print(f"   Error: {e}")
        return False


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("Database Connection Test")
    print("=" * 60 + "\n")
    
    # Test direct connection
    conn_success = test_connection()
    
    # Test app import
    app_success = test_app_import()
    
    print("\n" + "=" * 60)
    if conn_success and app_success:
        print("✅ All tests passed!")
        sys.exit(0)
    else:
        print("❌ Some tests failed!")
        sys.exit(1)
