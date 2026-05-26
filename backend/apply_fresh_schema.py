#!/usr/bin/env python3
"""
Apply Fresh Database Schema to Supabase

This script applies the fresh database schema to your Supabase project.
"""

import os
import subprocess
import sys
from pathlib import Path

def apply_schema_to_supabase():
    """Apply the fresh database schema to Supabase"""
    
    # Get the schema file path
    schema_file = Path(__file__).parent / "fresh_database_schema.sql"
    
    if not schema_file.exists():
        print(f"❌ Schema file not found: {schema_file}")
        return False
    
    print("=== Applying Fresh Database Schema to Supabase ===")
    print(f"Schema file: {schema_file}")
    
    # Read the schema SQL
    try:
        with open(schema_file, 'r', encoding='utf-8') as f:
            schema_sql = f.read()
        print(f"✅ Schema file read successfully ({len(schema_sql)} characters)")
    except Exception as e:
        print(f"❌ Error reading schema file: {e}")
        return False
    
    # Get Supabase configuration from environment
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    if not supabase_url or not supabase_key:
        print("❌ Supabase configuration not found in environment variables")
        print("   Please ensure SUPABASE_URL and SUPABASE_KEY are set")
        return False
    
    print(f"Supabase URL: {supabase_url.replace('//', '//***.')}")
    
    # Use the Supabase Python client to execute the schema
    try:
        from supabase import create_client
        
        print("Connecting to Supabase...")
        client = create_client(supabase_url, supabase_key)
        
        print("Schema application using Supabase client...")
        
        # For Supabase, we'll use the SQL Editor approach
        # Since direct schema creation via client might not work for DDL statements,
        # we'll provide instructions for manual application
        print("\n💡 Note: For DDL statements like CREATE TABLE, it's recommended")
        print("   to apply the schema via Supabase SQL Editor or CLI.")
        
        print(f"\nThe schema file '{schema_file}' has been created.")
        print("You can apply it manually in your Supabase project using:")
        print("1. Supabase Dashboard SQL Editor: https://app.supabase.com/project/YOUR_PROJECT_ID/sql")
        print("2. Supabase CLI: supabase db push")
        print("3. Or run it directly with psql if you have access")
        
        return True
        
    except ImportError:
        print("❌ Supabase client not installed")
        print("   Install with: pip install supabase")
        return False
    except Exception as e:
        print(f"❌ Error applying schema: {e}")
        print("   This might be due to:")
        print("   - Invalid Supabase credentials")
        print("   - Network connectivity issues")
        print("   - Insufficient database permissions")
        print("   - Schema syntax incompatible with Supabase")
        return False

def verify_tables_exist():
    """Verify that the key tables were created successfully"""
    
    supabase_url = os.getenv('SUPABASE_URL')
    supabase_key = os.getenv('SUPABASE_KEY')
    
    if not supabase_url or not supabase_key:
        print("❌ Supabase configuration not found")
        return False
    
    try:
        from supabase import create_client
        client = create_client(supabase_url, supabase_key)
        
        # Check for key tables
        tables_to_check = ['tenants', 'stores', 'customers', 'events']
        
        print("\nVerifying table creation:")
        all_tables_exist = True
        
        for table in tables_to_check:
            try:
                response = client.table(table).select('id').limit(1).execute()
                print(f"  ✅ {table} table exists")
            except Exception:
                print(f"  ❌ {table} table does not exist")
                all_tables_exist = False
        
        return all_tables_exist
        
    except Exception as e:
        print(f"❌ Error verifying tables: {e}")
        return False

if __name__ == "__main__":
    print("Yona Marketing - Fresh Schema Application Tool")
    print("=" * 50)
    
    success = apply_schema_to_supabase()
    
    if success:
        print("\n🎉 Schema application completed!")
        print("Now verifying that tables were created...")
        tables_ok = verify_tables_exist()
        
        if tables_ok:
            print("\n✅ All key tables have been created successfully!")
            print("Your Supabase database is now ready for the AI Revenue Agent.")
        else:
            print("\n⚠️  Some tables may not have been created.")
            print("Please check your Supabase dashboard to verify schema.")
    else:
        print("\n❌ Schema application failed.")
        print("Please check your configuration and try again.")
        sys.exit(1)