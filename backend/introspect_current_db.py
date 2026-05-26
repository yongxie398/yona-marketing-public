#!/usr/bin/env python3
"""
Introspect Current Database Schema

This script examines the current state of the database to generate schema information.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

def introspect_database():
    """Introspect the current database to see what exists"""
    
    print("=== Introspecting Current Database Schema ===")
    
    # Load environment variables from .env file
    load_dotenv()
    
    # Get Supabase configuration
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    if not supabase_url or not supabase_key:
        print("❌ Supabase configuration not found in environment variables")
        print("   Please ensure SUPABASE_URL and SUPABASE_KEY are set")
        return False
    
    print(f"Supabase URL: {supabase_url.replace('//', '//***.')}")
    
    try:
        from supabase import create_client
        client = create_client(supabase_url, supabase_key)
        
        print("\n🔍 Checking for existing tables in the database...")
        
        # Query the information_schema to see what tables exist
        try:
            result = client.rpc(
                'select', 
                {
                    'query': '''
                        SELECT table_name, table_type 
                        FROM information_schema.tables 
                        WHERE table_schema = 'public' 
                        ORDER BY table_name
                    '''
                }
            ).execute()
            
            tables = result.data if result.data else []
            
            if tables:
                print(f"\n✅ Found {len(tables)} tables in the database:")
                for table in tables:
                    print(f"  - {table['table_name']} ({table['table_type']})")
            else:
                print("\n❌ No tables found in the public schema.")
                print("   This confirms the earlier error that tables don't exist yet.")
        
        except Exception as e:
            # If the RPC doesn't work, try a direct table query approach
            print(f"\n⚠️  Could not query information_schema directly: {e}")
            print("   Attempting to check common tables individually...")
            
            # Check for common tables that should exist
            common_tables = ['tenants', 'stores', 'customers', 'events']
            existing_tables = []
            
            for table_name in common_tables:
                try:
                    # Try to query each table with a simple select
                    response = client.table(table_name).select('id').limit(1).execute()
                    existing_tables.append(table_name)
                    print(f"  ✅ {table_name} table exists")
                except Exception:
                    print(f"  ❌ {table_name} table does not exist")
            
            if not existing_tables:
                print("\n📝 Summary: No expected tables exist in the database yet.")
                print("   This confirms the earlier error: 'Could not find the table in the schema cache'")
        
        # Also check for extensions
        print("\n🔍 Checking for available extensions...")
        try:
            extensions_result = client.rpc(
                'select',
                {
                    'query': '''
                        SELECT extname 
                        FROM pg_extension
                    '''
                }
            ).execute()
            
            extensions = extensions_result.data if extensions_result.data else []
            print(f"Available extensions: {[ext['extname'] for ext in extensions]}")
            
        except Exception as e:
            print(f"⚠️  Could not query extensions: {e}")
        
        return True
        
    except ImportError:
        print("❌ Supabase client not installed")
        print("   Install with: pip install supabase")
        return False
    except Exception as e:
        print(f"❌ Error introspecting database: {e}")
        print("   This might be due to:")
        print("   - Invalid Supabase credentials")
        print("   - Network connectivity issues")
        print("   - Insufficient database permissions")
        return False

def generate_schema_from_existing():
    """Generate schema based on existing tables (if any)"""
    
    print("\n=== Generating Schema Based on Existing Database ===")
    
    # Since we know from testing that no tables exist yet,
    # we'll generate a baseline schema based on the expected structure
    # but adapted to what's currently in the database
    
    # Load environment variables from .env file
    load_dotenv()
    
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    if not supabase_url or not supabase_key:
        print("❌ Supabase configuration not found")
        return False
    
    try:
        from supabase import create_client
        client = create_client(supabase_url, supabase_key)
        
        # Check what exists in the database
        result = client.from_('information_schema.tables').select('table_name').eq('table_schema', 'public').execute()
        existing_tables = result.data if result.data else []
        
        if not existing_tables:
            print("\n📝 No tables currently exist in the database.")
            print("   Creating fresh schema based on application requirements...")
            
            # Generate a fresh schema file that can be applied
            fresh_schema = """-- Fresh Database Schema for AI Revenue Agent for Shopify
-- Generated based on application models and requirements

-- Enable UUID extension for UUID primary keys
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Tenants table - for multi-tenancy support
CREATE TABLE IF NOT EXISTS tenants (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    plan VARCHAR(50) DEFAULT 'free',
    status VARCHAR(50) DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Stores table - for individual Shopify stores
CREATE TABLE IF NOT EXISTS stores (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id),
    platform VARCHAR(50) DEFAULT 'shopify',
    platform_store_id VARCHAR(255) NOT NULL,
    domain VARCHAR(255),
    currency VARCHAR(10) DEFAULT 'USD',
    brand_tone VARCHAR(50) DEFAULT 'friendly',
    status VARCHAR(50) DEFAULT 'active',
    frequency_caps JSONB DEFAULT '{"daily": 1, "weekly": 3}',
    paused BOOLEAN DEFAULT FALSE,
    name VARCHAR(255),
    access_token VARCHAR(255),
    hmac_secret VARCHAR(255),
    config_updated_at TIMESTAMP WITH TIME ZONE,
    installed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Customers table - for customer profiles
CREATE TABLE IF NOT EXISTS customers (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    store_id UUID NOT NULL REFERENCES stores(id),
    external_customer_id VARCHAR(255) NOT NULL,
    email VARCHAR(255),
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    email_opt_in BOOLEAN DEFAULT FALSE,
    sms_opt_in BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Events table - for tracking customer behavior
CREATE TABLE IF NOT EXISTS events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    store_id UUID NOT NULL REFERENCES stores(id),
    customer_id UUID REFERENCES customers(id),
    event_type VARCHAR(100) NOT NULL,
    occurred_at TIMESTAMP WITH TIME ZONE NOT NULL,
    payload JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Indexes for performance optimization
CREATE INDEX IF NOT EXISTS idx_customers_store_id ON customers(store_id);
CREATE INDEX IF NOT EXISTS idx_events_store_id ON events(store_id);
CREATE INDEX IF NOT EXISTS idx_events_customer_id ON events(customer_id);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);

-- Row Level Security (RLS) for multi-tenancy
ALTER TABLE stores ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE events ENABLE ROW LEVEL SECURITY;

-- RLS Policy - restrict access to tenant's own data
CREATE POLICY tenant_isolation_policy ON stores FOR ALL TO authenticated USING (
    tenant_id IN (SELECT id FROM tenants WHERE id = current_setting('app.current_tenant_id', true)::uuid)
);
"""
            
            schema_file_path = Path(__file__).parent / "current_db_schema.sql"
            with open(schema_file_path, 'w', encoding='utf-8') as f:
                f.write(fresh_schema)
            
            print(f"📄 Created schema file: {schema_file_path}")
            print("   This schema reflects the expected structure for your application")
            print("   Apply this to your Supabase project via the SQL editor")
            
        else:
            print(f"\n📋 Found {len(existing_tables)} existing tables in the database.")
            print("   Would generate schema based on these tables...")
            # In a real scenario, we would generate schema from existing tables here
            
        return True
        
    except Exception as e:
        print(f"❌ Error during introspection: {e}")
        return False

if __name__ == "__main__":
    print("Yona Marketing - Database Introspection Tool")
    print("=" * 50)
    
    success = introspect_database()
    
    if success:
        generate_schema_from_existing()
        print("\n✅ Database introspection completed!")
    else:
        print("\n❌ Database introspection failed.")
        sys.exit(1)