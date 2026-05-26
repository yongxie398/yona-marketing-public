#!/usr/bin/env python3
"""
Quick schema gap checker - compares specific tables and columns
"""

import os
import sys
from pathlib import Path
from sqlalchemy import create_engine, text

# Add app directory to path
app_path = Path(__file__).parent / "app"
if str(app_path.parent) not in sys.path:
    sys.path.insert(0, str(app_path.parent))

def check_critical_tables():
    """Check if critical tables exist and have required columns"""
    
    # Get database URLs
    local_url = 'postgresql://postgres:postgres@localhost:5432/intelligent_sales_marketing'
    supabase_url = 'postgresql://postgres.ivvqghlnnrxqcvqzslum:S9NWRp+WqxkeVa?@aws-1-us-east-1.pooler.supabase.com:5432/postgres'
    
    # Critical tables and their required columns
    critical_tables = {
        'stores': ['id', 'domain', 'platform_store_id', 'access_token', 'onboarding_step', 'onboarding_complete'],
        'tenants': ['id', 'name', 'plan', 'status'],
        'customers': ['id', 'store_id', 'email', 'first_name', 'last_name'],
        'orders': ['id', 'store_id', 'customer_id', 'total_price', 'order_id'],
        'events': ['id', 'store_id', 'event_type', 'customer_id', 'created_at'],
        'campaigns': ['id', 'store_id', 'name', 'status', 'trigger_type'],
        'subscriptions': ['id', 'store_id', 'plan_id', 'status'],
        'ai_contexts': ['id', 'store_id', 'customer_id', 'context_data'],
        'fatigue_state': ['id', 'store_id', 'customer_id', 'communication_type', 'last_sent'],
        'revenue_attributions': ['id', 'store_id', 'campaign_id', 'order_id', 'attributed_revenue'],
    }
    
    results = {}
    
    for db_name, db_url in [('Local', local_url), ('Supabase', supabase_url)]:
        print(f"\n{'='*60}")
        print(f"Checking {db_name} Database...")
        print(f"{'='*60}")
        
        try:
            engine = create_engine(db_url)
            with engine.connect() as conn:
                results[db_name] = {}
                
                for table, required_cols in critical_tables.items():
                    # Check if table exists
                    result = conn.execute(text(f"""
                        SELECT EXISTS (
                            SELECT FROM information_schema.tables 
                            WHERE table_name = '{table}'
                        );
                    """))
                    table_exists = result.scalar()
                    
                    if not table_exists:
                        print(f"❌ Table '{table}' MISSING")
                        results[db_name][table] = {'exists': False, 'missing_columns': required_cols}
                        continue
                    
                    # Check columns
                    result = conn.execute(text(f"""
                        SELECT column_name 
                        FROM information_schema.columns 
                        WHERE table_name = '{table}';
                    """))
                    existing_cols = {row[0] for row in result}
                    
                    missing_cols = [col for col in required_cols if col not in existing_cols]
                    
                    if missing_cols:
                        print(f"⚠️  Table '{table}' exists but missing columns: {', '.join(missing_cols)}")
                        results[db_name][table] = {'exists': True, 'missing_columns': missing_cols}
                    else:
                        print(f"✅ Table '{table}' OK")
                        results[db_name][table] = {'exists': True, 'missing_columns': []}
                        
        except Exception as e:
            print(f"❌ Error connecting to {db_name}: {e}")
            results[db_name] = {'error': str(e)}
    
    # Compare and show gaps
    print(f"\n{'='*60}")
    print("SCHEMA GAPS SUMMARY")
    print(f"{'='*60}\n")
    
    if 'Local' in results and 'Supabase' in results:
        for table in critical_tables.keys():
            local_status = results['Local'].get(table, {})
            supabase_status = results['Supabase'].get(table, {})
            
            if isinstance(local_status, dict) and isinstance(supabase_status, dict):
                local_missing = set(local_status.get('missing_columns', []))
                supabase_missing = set(supabase_status.get('missing_columns', []))
                
                # Columns in local but not in Supabase
                gaps = local_missing - supabase_missing
                if gaps:
                    print(f"❌ {table}: Supabase missing columns that local has: {', '.join(gaps)}")
                
                # Table exists in local but not Supabase
                if local_status.get('exists') and not supabase_status.get('exists'):
                    print(f"❌ {table}: Table exists in local but MISSING in Supabase")
    
    return results

if __name__ == "__main__":
    check_critical_tables()
