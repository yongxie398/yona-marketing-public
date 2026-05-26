#!/usr/bin/env python3
"""
Strict sync: Make Supabase schema EXACTLY match local database.
This includes:
1. Dropping extra indexes from Supabase
2. Changing timestamp types to match local (without timezone)
3. Fixing column type differences
"""

import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import create_engine, text

# Local database
LOCAL_DB_URL = "postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing"

# Supabase database
SUPABASE_DB_URL = "postgresql://postgres.ivvqghlnnrxqcvqzslum:S9NWRp+WqxkeVa?@aws-1-us-east-1.pooler.supabase.com:5432/postgres"

def get_schema(engine, label):
    """Get complete schema from a database"""
    schema = {}
    
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_type = 'BASE TABLE'
            ORDER BY table_name;
        """))
        tables = [row[0] for row in result.fetchall()]
        
        for table_name in tables:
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
            
            result = conn.execute(text("""
                SELECT indexname, indexdef
                FROM pg_indexes
                WHERE tablename = :table_name
                AND schemaname = 'public'
                ORDER BY indexname;
            """), {"table_name": table_name})
            indexes = [{"name": row[0], "def": row[1]} for row in result.fetchall()]
            
            schema[table_name] = {
                "columns": columns,
                "indexes": indexes
            }
    
    return schema

def drop_extra_indexes(supabase_engine, table_name, extra_indexes):
    """Drop extra indexes from Supabase"""
    with supabase_engine.connect() as conn:
        for idx_name in extra_indexes:
            # Don't drop primary key indexes
            if 'pkey' in idx_name:
                print(f"    ⏭️  Skipping primary key index: {idx_name}")
                continue
            # For unique constraints, drop the constraint instead of the index
            if idx_name.startswith('uq_') or idx_name.startswith('unique_'):
                try:
                    print(f"    🗑️  Dropping constraint: {idx_name}")
                    conn.execute(text(f"ALTER TABLE {table_name} DROP CONSTRAINT IF EXISTS {idx_name};"))
                except Exception as e:
                    print(f"    ⚠️  Could not drop constraint {idx_name}: {e}")
            else:
                try:
                    print(f"    🗑️  Dropping index: {idx_name}")
                    conn.execute(text(f"DROP INDEX IF EXISTS {idx_name};"))
                except Exception as e:
                    print(f"    ⚠️  Could not drop index {idx_name}: {e}")
        conn.commit()

def change_timestamp_type(supabase_engine, table_name, column_name):
    """Change timestamp with time zone to timestamp without time zone"""
    with supabase_engine.connect() as conn:
        try:
            conn.execute(text(f"""
                ALTER TABLE {table_name} 
                ALTER COLUMN {column_name} TYPE timestamp without time zone 
                USING {column_name}::timestamp without time zone;
            """))
            conn.commit()
            print(f"    🔧 Changed {column_name} to timestamp without time zone")
        except Exception as e:
            print(f"    ❌ Error changing {column_name}: {e}")

def main():
    print("🔧 Strict Sync: Making Supabase EXACTLY match Local Database")
    print("="*60)
    
    local_engine = create_engine(LOCAL_DB_URL)
    supabase_engine = create_engine(SUPABASE_DB_URL, connect_args={"sslmode": "require"})
    
    local_schema = get_schema(local_engine, "Local")
    supabase_schema = get_schema(supabase_engine, "Supabase")
    
    for table_name in sorted(local_schema.keys()):
        if table_name not in supabase_schema:
            continue
        
        print(f"\n📋 {table_name}:")
        
        # Check indexes
        local_indexes = {i['name'] for i in local_schema[table_name]['indexes']}
        supabase_indexes = {i['name'] for i in supabase_schema[table_name]['indexes']}
        extra_indexes = supabase_indexes - local_indexes
        
        if extra_indexes:
            print(f"   Dropping extra indexes: {', '.join(sorted(extra_indexes))}")
            drop_extra_indexes(supabase_engine, table_name, extra_indexes)
        
        # Check timestamp columns
        for col in supabase_schema[table_name]['columns']:
            if col['type'] == 'timestamp with time zone':
                # Check if local has this as timestamp without time zone
                local_col = next((c for c in local_schema[table_name]['columns'] if c['name'] == col['name']), None)
                if local_col and local_col['type'] == 'timestamp without time zone':
                    print(f"   Changing {col['name']} from timestamp with time zone to timestamp without time zone")
                    change_timestamp_type(supabase_engine, table_name, col['name'])
    
    print("\n" + "="*60)
    print("✅ Strict sync completed!")
    print("="*60)

if __name__ == "__main__":
    main()
