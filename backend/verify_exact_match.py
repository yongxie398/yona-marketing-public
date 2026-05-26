#!/usr/bin/env python3
"""
Verify that Supabase schema exactly matches local database.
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
        # Get all tables
        result = conn.execute(text("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_type = 'BASE TABLE'
            ORDER BY table_name;
        """))
        tables = [row[0] for row in result.fetchall()]
        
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
            
            schema[table_name] = {
                "columns": columns,
                "indexes": indexes
            }
    
    return schema

def main():
    print("🔍 Verifying Supabase exactly matches Local Database")
    print("="*60)
    
    # Connect to both databases
    local_engine = create_engine(LOCAL_DB_URL)
    supabase_engine = create_engine(SUPABASE_DB_URL, connect_args={"sslmode": "require"})
    
    # Get schemas
    local_schema = get_schema(local_engine, "Local")
    supabase_schema = get_schema(supabase_engine, "Supabase")
    
    print(f"\n📊 Summary:")
    print(f"   Local tables: {len(local_schema)}")
    print(f"   Supabase tables: {len(supabase_schema)}")
    
    # Check table counts match
    if len(local_schema) != len(supabase_schema):
        print(f"\n❌ TABLE COUNT MISMATCH!")
        local_only = set(local_schema.keys()) - set(supabase_schema.keys())
        supabase_only = set(supabase_schema.keys()) - set(local_schema.keys())
        if local_only:
            print(f"   Only in local: {', '.join(sorted(local_only))}")
        if supabase_only:
            print(f"   Only in Supabase: {', '.join(sorted(supabase_only))}")
        return False
    
    # Check each table
    print(f"\n{'='*60}")
    print("DETAILED COMPARISON")
    print(f"{'='*60}")
    
    all_match = True
    
    for table_name in sorted(local_schema.keys()):
        if table_name not in supabase_schema:
            print(f"\n❌ {table_name}: MISSING in Supabase")
            all_match = False
            continue
        
        local_cols = {(c['name'], c['type']) for c in local_schema[table_name]['columns']}
        supabase_cols = {(c['name'], c['type']) for c in supabase_schema[table_name]['columns']}
        
        local_indexes = {i['name'] for i in local_schema[table_name]['indexes']}
        supabase_indexes = {i['name'] for i in supabase_schema[table_name]['indexes']}
        
        col_diff = local_cols != supabase_cols
        idx_diff = local_indexes != supabase_indexes
        
        if col_diff or idx_diff:
            print(f"\n❌ {table_name}:")
            if col_diff:
                missing_cols = local_cols - supabase_cols
                extra_cols = supabase_cols - local_cols
                if missing_cols:
                    print(f"   Missing columns: {missing_cols}")
                if extra_cols:
                    print(f"   Extra columns: {extra_cols}")
            if idx_diff:
                missing_idx = local_indexes - supabase_indexes
                extra_idx = supabase_indexes - local_indexes
                if missing_idx:
                    print(f"   Missing indexes: {missing_idx}")
                if extra_idx:
                    print(f"   Extra indexes: {extra_idx}")
            all_match = False
        else:
            print(f"✅ {table_name}: {len(local_cols)} cols, {len(local_indexes)} idx")
    
    print(f"\n{'='*60}")
    if all_match:
        print("✅ PERFECT MATCH!")
        print("Supabase schema exactly matches local database.")
    else:
        print("❌ MISMATCHES FOUND")
    print(f"{'='*60}")
    
    return all_match

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
