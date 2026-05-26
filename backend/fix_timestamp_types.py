#!/usr/bin/env python3
"""
Fix timestamp type mismatches between local and Supabase.
Local uses 'timestamp with time zone', Supabase has 'timestamp without time zone'.
"""

import sys
sys.path.insert(0, 'e:\\workspaces\\ai_revenue_agent\\yona-marketing\\backend')

from sqlalchemy import text
from app.db import engine

# Tables and columns that need timestamp type fix
TIMESTAMP_FIXES = [
    # ai_prompt_templates
    ("ai_prompt_templates", "created_at", "timestamp with time zone"),
    ("ai_prompt_templates", "updated_at", "timestamp with time zone"),
    
    # invoices
    ("invoices", "created_at", "timestamp with time zone"),
    ("invoices", "updated_at", "timestamp with time zone"),
    ("invoices", "shopify_billing_on", "timestamp with time zone"),
    
    # payments
    ("payments", "created_at", "timestamp with time zone"),
    ("payments", "updated_at", "timestamp with time zone"),
    ("payments", "processed_at", "timestamp with time zone"),
    
    # plans
    ("plans", "created_at", "timestamp with time zone"),
    ("plans", "updated_at", "timestamp with time zone"),
    
    # platform_safety_settings
    ("platform_safety_settings", "updated_at", "timestamp with time zone"),
    
    # store_billing_summaries
    ("store_billing_summaries", "created_at", "timestamp with time zone"),
    ("store_billing_summaries", "updated_at", "timestamp with time zone"),
    ("store_billing_summaries", "billing_period_start", "timestamp with time zone"),
    ("store_billing_summaries", "billing_period_end", "timestamp with time zone"),
    
    # stores
    ("stores", "first_sale_recovered_at", "timestamp with time zone"),
    ("stores", "first_sale_celebration_shown_at", "timestamp with time zone"),
    
    # subscriptions
    ("subscriptions", "created_at", "timestamp with time zone"),
    ("subscriptions", "updated_at", "timestamp with time zone"),
    ("subscriptions", "current_period_start", "timestamp with time zone"),
    ("subscriptions", "current_period_end", "timestamp with time zone"),
    ("subscriptions", "cancelled_at", "timestamp with time zone"),
    
    # usage_records
    ("usage_records", "recorded_at", "timestamp with time zone"),
]

def fix_timestamp_type(table_name, column_name, target_type):
    """Fix timestamp type for a column"""
    with engine.connect() as conn:
        try:
            # Check current type
            result = conn.execute(text("""
                SELECT data_type 
                FROM information_schema.columns 
                WHERE table_name = :table_name 
                AND column_name = :column_name;
            """), {"table_name": table_name, "column_name": column_name})
            row = result.fetchone()
            if not row:
                print(f"  ⚠️  Column {table_name}.{column_name} not found")
                return
            
            current_type = row[0]
            if current_type == target_type:
                print(f"  ⏭️  {table_name}.{column_name} already correct ({current_type})")
                return
            
            # Alter column type
            conn.execute(text(f"""
                ALTER TABLE {table_name} 
                ALTER COLUMN {column_name} TYPE {target_type} 
                USING {column_name}::timestamp with time zone;
            """))
            conn.commit()
            print(f"  ✅ Fixed {table_name}.{column_name}: {current_type} -> {target_type}")
        except Exception as e:
            print(f"  ❌ Error fixing {table_name}.{column_name}: {e}")

def main():
    print("🔧 Fixing Timestamp Type Mismatches")
    print("="*60)
    
    for table_name, column_name, target_type in TIMESTAMP_FIXES:
        fix_timestamp_type(table_name, column_name, target_type)
    
    print("\n✅ Timestamp fixes completed!")

if __name__ == "__main__":
    main()
