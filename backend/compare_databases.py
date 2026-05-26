#!/usr/bin/env python3
"""
Compare local and Supabase database schemas to identify gaps
"""

import os
import sys
from pathlib import Path

# Add app directory to path
app_path = Path(__file__).parent / "app"
if str(app_path.parent) not in sys.path:
    sys.path.insert(0, str(app_path.parent))

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import reflection
import json

def get_schema_info(database_url, label):
    """Get schema information from a database"""
    print(f"\n{'='*60}")
    print(f"Connecting to {label}...")
    print(f"{'='*60}")
    
    try:
        engine = create_engine(database_url)
        inspector = inspect(engine)
        
        schema_info = {
            'tables': {},
            'foreign_keys': [],
            'indexes': []
        }
        
        # Get all tables
        tables = inspector.get_table_names()
        print(f"Found {len(tables)} tables")
        
        for table in tables:
            columns = inspector.get_columns(table)
            pk = inspector.get_pk_constraint(table)
            fks = inspector.get_foreign_keys(table)
            indexes = inspector.get_indexes(table)
            
            schema_info['tables'][table] = {
                'columns': {col['name']: {
                    'type': str(col['type']),
                    'nullable': col.get('nullable', True),
                    'default': str(col.get('default', 'None'))
                } for col in columns},
                'primary_key': pk.get('constrained_columns', []),
                'foreign_keys': fks,
                'indexes': indexes
            }
            
        return schema_info
        
    except Exception as e:
        print(f"Error connecting to {label}: {e}")
        return None

def compare_schemas(local_info, supabase_info):
    """Compare two schemas and identify differences"""
    print(f"\n{'='*60}")
    print("SCHEMA COMPARISON RESULTS")
    print(f"{'='*60}\n")
    
    if not local_info or not supabase_info:
        print("Cannot compare - one or both databases are not accessible")
        return
    
    local_tables = set(local_info['tables'].keys())
    supabase_tables = set(supabase_info['tables'].keys())
    
    # Tables only in local
    only_in_local = local_tables - supabase_tables
    if only_in_local:
        print(f"❌ TABLES MISSING IN SUPABASE ({len(only_in_local)}):")
        for table in sorted(only_in_local):
            print(f"   - {table}")
    else:
        print("✅ All local tables exist in Supabase")
    
    # Tables only in Supabase
    only_in_supabase = supabase_tables - local_tables
    if only_in_supabase:
        print(f"\n⚠️  TABLES ONLY IN SUPABASE ({len(only_in_supabase)}):")
        for table in sorted(only_in_supabase):
            print(f"   - {table}")
    
    # Compare columns for common tables
    common_tables = local_tables & supabase_tables
    print(f"\n📊 COMPARING COLUMNS FOR {len(common_tables)} COMMON TABLES:\n")
    
    differences_found = False
    for table in sorted(common_tables):
        local_cols = set(local_info['tables'][table]['columns'].keys())
        supabase_cols = set(supabase_info['tables'][table]['columns'].keys())
        
        missing_in_supabase = local_cols - supabase_cols
        extra_in_supabase = supabase_cols - local_cols
        
        if missing_in_supabase or extra_in_supabase:
            differences_found = True
            print(f"\nTable: {table}")
            if missing_in_supabase:
                print(f"  ❌ Missing columns in Supabase: {', '.join(sorted(missing_in_supabase))}")
            if extra_in_supabase:
                print(f"  ⚠️  Extra columns in Supabase: {', '.join(sorted(extra_in_supabase))}")
    
    if not differences_found:
        print("✅ All common tables have matching columns")
    
    return {
        'only_in_local': list(only_in_local),
        'only_in_supabase': list(only_in_supabase),
        'common_tables': list(common_tables)
    }

def main():
    # Local database URL (from environment or default)
    local_db_url = os.getenv(
        'LOCAL_DATABASE_URL',
        'postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing'
    )
    
    # Supabase database URL (from environment)
    supabase_db_url = os.getenv('SUPABASE_DATABASE_URL')
    
    if not supabase_db_url:
        print("❌ Error: SUPABASE_DATABASE_URL environment variable not set")
        print("Please set it to your Supabase connection string, e.g.:")
        print("  postgresql://postgres:[password]@db.[project].supabase.co:5432/postgres")
        sys.exit(1)
    
    print("DATABASE SCHEMA COMPARISON")
    print("=" * 60)
    print(f"Local DB: {local_db_url.split('@')[1] if '@' in local_db_url else 'localhost'}")
    print(f"Supabase: {supabase_db_url.split('@')[1] if '@' in supabase_db_url else 'supabase'}")
    
    # Get schema info from both databases
    local_info = get_schema_info(local_db_url, "Local Database")
    supabase_info = get_schema_info(supabase_db_url, "Supabase Database")
    
    # Compare and report differences
    results = compare_schemas(local_info, supabase_info)
    
    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    if results:
        print(f"Tables only in local: {len(results['only_in_local'])}")
        print(f"Tables only in Supabase: {len(results['only_in_supabase'])}")
        print(f"Common tables: {len(results['common_tables'])}")
        
        if results['only_in_local']:
            print("\n🔧 Action needed: Create missing tables in Supabase")
        else:
            print("\n✅ Schemas are in sync!")
    
if __name__ == "__main__":
    main()
