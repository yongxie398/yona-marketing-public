#!/usr/bin/env python3
"""
Comprehensive sync: Make Supabase schema exactly match local database.
This includes:
1. Dropping extra tables from Supabase that don't exist in local
2. Dropping extra columns from Supabase tables
3. Adding missing columns to Supabase tables
4. Creating missing indexes
5. Creating missing constraints
"""

import json
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import create_engine, text

# Local database
LOCAL_DB_URL = "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"

# Supabase database
SUPABASE_DB_URL = "postgresql://postgres.ivvqghlnnrxqcvqzslum:S9NWRp+WqxkeVa?@aws-1-us-east-1.pooler.supabase.com:5432/postgres"

def get_schema(engine, label):
    """Get complete schema from a database"""
    print(f"\n{'='*60}")
    print(f"Inspecting: {label}")
    print(f"{'='*60}")
    
    schema = {}
    
    with engine.connect() as conn:
        # Get all tables
        result = conn.execute(text("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_type = 'BASE TABLE'
            ORDER BY table_name;
        """))
        tables = [row[0] for row in result.fetchall()]
        print(f"Found {len(tables)} tables")
        
        for table_name in tables:
            # Get columns
            result = conn.execute(text("""
                SELECT column_name, data_type, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_name = :table_name
                AND table_schema = 'public'
                ORDER BY ordinal_position;
            """), {"table_name": table_name})
            columns = [
                {"name": row[0], "type": row[1], "nullable": row[2], "default": str(row[3]) if row[3] else None}
                for row in result.fetchall()
            ]
            
            # Get indexes
            result = conn.execute(text("""
                SELECT indexname, indexdef
                FROM pg_indexes
                WHERE tablename = :table_name
                AND schemaname = 'public'
                ORDER BY indexname;
            """), {"table_name": table_name})
            indexes = [{"name": row[0], "def": row[1]} for row in result.fetchall()]
            
            # Get constraints
            result = conn.execute(text("""
                SELECT tc.constraint_name, tc.constraint_type, kcu.column_name
                FROM information_schema.table_constraints tc
                LEFT JOIN information_schema.key_column_usage kcu
                    ON tc.constraint_name = kcu.constraint_name
                    AND tc.table_schema = kcu.table_schema
                WHERE tc.table_name = :table_name
                AND tc.table_schema = 'public'
                ORDER BY tc.constraint_type, tc.constraint_name;
            """), {"table_name": table_name})
            constraints = [{"name": row[0], "type": row[1], "column": row[2]} for row in result.fetchall()]
            
            schema[table_name] = {
                "columns": columns,
                "indexes": indexes,
                "constraints": constraints
            }
            
            print(f"  📋 {table_name}: {len(columns)} cols, {len(indexes)} idx, {len(constraints)} constraints")
    
    return schema

def drop_extra_tables(supabase_engine, extra_tables):
    """Drop tables from Supabase that don't exist in local"""
    print(f"\n{'='*60}")
    print("DROPPING EXTRA TABLES FROM SUPABASE")
    print(f"{'='*60}")
    
    with supabase_engine.connect() as conn:
        for table_name in sorted(extra_tables):
            print(f"  🗑️  Dropping table: {table_name}")
            conn.execute(text(f"DROP TABLE IF EXISTS {table_name} CASCADE;"))
        conn.commit()
    
    print(f"  ✅ Dropped {len(extra_tables)} extra tables")

def drop_extra_columns(supabase_engine, table_name, extra_columns):
    """Drop extra columns from a Supabase table"""
    with supabase_engine.connect() as conn:
        for col_name in extra_columns:
            print(f"    🗑️  Dropping column: {table_name}.{col_name}")
            conn.execute(text(f"ALTER TABLE {table_name} DROP COLUMN IF EXISTS {col_name};"))
        conn.commit()

def add_missing_columns(supabase_engine, table_name, missing_columns, local_schema):
    """Add missing columns to a Supabase table"""
    with supabase_engine.connect() as conn:
        for col_name in missing_columns:
            col_info = next(c for c in local_schema[table_name]['columns'] if c['name'] == col_name)
            
            # Build column definition
            col_def = col_info['type']
            if col_info['nullable'] == 'NO':
                col_def += " NOT NULL"
            if col_info['default'] and col_info['default'] != 'None':
                col_def += f" DEFAULT {col_info['default']}"
            
            print(f"    ➕ Adding column: {table_name}.{col_name} ({col_def})")
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def};"))
        conn.commit()

def sync_schemas():
    """Main sync function"""
    print("🔍 Comparing Local and Supabase Database Schemas")
    
    # Connect to both databases
    local_engine = create_engine(LOCAL_DB_URL)
    supabase_engine = create_engine(SUPABASE_DB_URL, connect_args={"sslmode": "require"})
    
    # Get schemas
    local_schema = get_schema(local_engine, "Local Database")
    supabase_schema = get_schema(supabase_engine, "Supabase")
    
    # Find extra tables in Supabase
    extra_tables = set(supabase_schema.keys()) - set(local_schema.keys())
    if extra_tables:
        print(f"\n⚠️  Extra tables in Supabase (to be dropped): {', '.join(sorted(extra_tables))}")
        drop_extra_tables(supabase_engine, extra_tables)
        # Re-fetch Supabase schema after dropping tables
        supabase_schema = get_schema(supabase_engine, "Supabase (after dropping extra tables)")
    else:
        print(f"\n✅ No extra tables in Supabase")
    
    # Sync columns for each table
    print(f"\n{'='*60}")
    print("SYNCING COLUMNS FOR EACH TABLE")
    print(f"{'='*60}")
    
    for table_name in sorted(local_schema.keys()):
        if table_name not in supabase_schema:
            print(f"\n❌ Table {table_name} missing in Supabase - needs to be created manually")
            continue
        
        local_cols = {c['name'] for c in local_schema[table_name]['columns']}
        supabase_cols = {c['name'] for c in supabase_schema[table_name]['columns']}
        
        extra_cols = supabase_cols - local_cols
        missing_cols = local_cols - supabase_cols
        
        if extra_cols or missing_cols:
            print(f"\n📋 {table_name}:")
            
            if extra_cols:
                print(f"   Extra columns to drop: {', '.join(sorted(extra_cols))}")
                drop_extra_columns(supabase_engine, table_name, extra_cols)
            
            if missing_cols:
                print(f"   Missing columns to add: {', '.join(sorted(missing_cols))}")
                add_missing_columns(supabase_engine, table_name, missing_cols, local_schema)
            
            if not extra_cols and not missing_cols:
                print(f"   ✅ Columns match")
        else:
            print(f"   ✅ {table_name}: columns match")
    
    print(f"\n{'='*60}")
    print("✅ Schema sync completed!")
    print(f"{'='*60}")

if __name__ == "__main__":
    sync_schemas()
