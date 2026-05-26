#!/usr/bin/env python3
"""
Comprehensive schema inspection for local database.
Captures tables, columns, indexes, constraints, and triggers.
"""

import json
import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from app.db import engine

def get_all_tables():
    """Get all tables in the database"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_type = 'BASE TABLE'
            ORDER BY table_name;
        """))
        return [row[0] for row in result.fetchall()]

def get_table_columns(table_name):
    """Get columns for a specific table"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT 
                column_name, 
                data_type, 
                is_nullable, 
                column_default,
                character_maximum_length,
                numeric_precision,
                numeric_scale
            FROM information_schema.columns
            WHERE table_name = :table_name
            AND table_schema = 'public'
            ORDER BY ordinal_position;
        """), {"table_name": table_name})
        return [
            {
                "name": row[0],
                "type": row[1],
                "nullable": row[2],
                "default": str(row[3]) if row[3] else None,
                "max_length": row[4],
                "numeric_precision": row[5],
                "numeric_scale": row[6]
            }
            for row in result.fetchall()
        ]

def get_table_indexes(table_name):
    """Get indexes for a specific table"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT 
                indexname,
                indexdef
            FROM pg_indexes
            WHERE tablename = :table_name
            AND schemaname = 'public'
            ORDER BY indexname;
        """), {"table_name": table_name})
        return [
            {
                "name": row[0],
                "definition": row[1]
            }
            for row in result.fetchall()
        ]

def get_table_constraints(table_name):
    """Get constraints for a specific table"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT 
                tc.constraint_name,
                tc.constraint_type,
                kcu.column_name,
                ccu.table_name AS foreign_table,
                ccu.column_name AS foreign_column
            FROM information_schema.table_constraints tc
            LEFT JOIN information_schema.key_column_usage kcu
                ON tc.constraint_name = kcu.constraint_name
                AND tc.table_schema = kcu.table_schema
            LEFT JOIN information_schema.constraint_column_usage ccu
                ON ccu.constraint_name = tc.constraint_name
                AND ccu.table_schema = tc.table_schema
            WHERE tc.table_name = :table_name
            AND tc.table_schema = 'public'
            ORDER BY tc.constraint_type, tc.constraint_name;
        """), {"table_name": table_name})
        return [
            {
                "name": row[0],
                "type": row[1],
                "column": row[2],
                "foreign_table": row[3],
                "foreign_column": row[4]
            }
            for row in result.fetchall()
        ]

def get_table_triggers(table_name):
    """Get triggers for a specific table"""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT 
                trigger_name,
                event_manipulation,
                action_timing,
                action_statement
            FROM information_schema.triggers
            WHERE event_object_table = :table_name
            AND trigger_schema = 'public'
            ORDER BY trigger_name;
        """), {"table_name": table_name})
        return [
            {
                "name": row[0],
                "event": row[1],
                "timing": row[2],
                "action": row[3]
            }
            for row in result.fetchall()
        ]

def main():
    print("🔍 Inspecting Local Database Schema")
    print("="*60)
    
    schema = {}
    tables = get_all_tables()
    print(f"\nFound {len(tables)} tables:")
    
    for table_name in tables:
        print(f"\n📋 {table_name}")
        
        schema[table_name] = {
            "columns": get_table_columns(table_name),
            "indexes": get_table_indexes(table_name),
            "constraints": get_table_constraints(table_name),
            "triggers": get_table_triggers(table_name)
        }
        
        print(f"   Columns: {len(schema[table_name]['columns'])}")
        print(f"   Indexes: {len(schema[table_name]['indexes'])}")
        print(f"   Constraints: {len(schema[table_name]['constraints'])}")
        print(f"   Triggers: {len(schema[table_name]['triggers'])}")
    
    # Save to file
    output_file = 'local_schema.json'
    with open(output_file, 'w') as f:
        json.dump(schema, f, indent=2, default=str)
    
    print(f"\n✅ Schema saved to {output_file}")
    return schema

if __name__ == "__main__":
    schema = main()
