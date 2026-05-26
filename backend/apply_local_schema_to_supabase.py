#!/usr/bin/env python3
"""
Apply Local Database Schema to Supabase

This script takes the schema from the local database and prepares it for application to Supabase.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

def prepare_schema_for_supabase():
    """Prepare the local database schema for Supabase application"""
    
    print("=== Preparing Local Schema for Supabase ===")
    
    # Load environment variables
    load_dotenv()
    
    # Read the local database schema
    local_schema_file = Path("local_database_schema_actual.sql")
    
    if not local_schema_file.exists():
        print("❌ Local database schema file not found")
        return False
    
    with open(local_schema_file, 'r', encoding='utf-8') as f:
        local_schema = f.read()
    
    print(f"✅ Read local database schema ({len(local_schema)} characters)")
    print("   Found tables:", local_schema.count("--") - 2)  # Subtract header comments
    
    # Prepare the schema for Supabase
    # The schema is already in good shape, but we may need to add some Supabase-specific elements
    supabase_ready_schema = local_schema
    
    # Add RLS policies for multi-tenancy (these are typically needed in Supabase)
    rls_section = '''

-- Row Level Security (RLS) for multi-tenancy
-- Enable RLS on tables that need tenant isolation
ALTER TABLE stores ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE events ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_contexts ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_decisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE fatigue_state ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE products ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE checkouts ENABLE ROW LEVEL SECURITY;
ALTER TABLE revenue_attributions ENABLE ROW LEVEL SECURITY;
ALTER TABLE store_metrics_daily ENABLE ROW LEVEL SECURITY;
ALTER TABLE billing_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_generations ENABLE ROW LEVEL SECURITY;
ALTER TABLE email_delivery_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE content_templates ENABLE ROW LEVEL SECURITY;

-- RLS Policies for tenant isolation
-- These policies assume you're using Supabase Auth and JWT claims
-- The policies restrict access based on the authenticated user's tenant
CREATE POLICY tenant_isolation_policy ON stores FOR ALL USING (
    tenant_id = auth.uid() OR 
    tenant_id = (SELECT user_tenant_id FROM user_tenants WHERE user_id = auth.uid())
);

CREATE POLICY tenant_isolation_policy ON customers FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenant_id FROM user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON events FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenant_id FROM user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON ai_contexts FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON ai_decisions FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON fatigue_state FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenants WHERE user_id = auth.uid()))
);

CREATE POLICY tenant_isolation_policy ON messages FOR ALL USING (
    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid() OR tenant_id IN (SELECT user_tenants WHERE user_id = auth.uid()))
);

-- Add indexes for performance optimization
CREATE INDEX IF NOT EXISTS idx_customers_store_id ON customers(store_id);
CREATE INDEX IF NOT EXISTS idx_events_store_id ON events(store_id);
CREATE INDEX IF NOT EXISTS idx_events_customer_id ON events(customer_id);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_messages_store_id ON messages(store_id);
CREATE INDEX IF NOT EXISTS idx_messages_customer_id ON messages(customer_id);
CREATE INDEX IF NOT EXISTS idx_messages_decision_id ON messages(decision_id);
CREATE INDEX IF NOT EXISTS idx_orders_store_id ON orders(store_id);
CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_products_store_id ON products(store_id);
'''
    
    supabase_ready_schema += rls_section
    
    # Write the Supabase-ready schema
    supabase_schema_file = Path("supabase_ready_schema.sql")
    with open(supabase_schema_file, 'w', encoding='utf-8') as f:
        f.write(supabase_ready_schema)
    
    print(f"✅ Created Supabase-ready schema: {supabase_schema_file}")
    print("   This schema includes RLS policies for multi-tenancy")
    
    # Show instructions for applying to Supabase
    print("\n📋 Instructions to apply this schema to Supabase:")
    print("   1. Go to your Supabase dashboard: https://app.supabase.com/")
    print("   2. Navigate to your project")
    print("   3. Go to 'SQL Editor' in the sidebar")
    print("   4. Paste the contents of the generated SQL file")
    print("   5. Click 'Run' to execute the schema")
    print("\n   Alternatively, you can use the Supabase CLI:")
    print("   supabase db push")
    print("   Or with direct psql:")
    print("   psql -d your_supabase_url -f supabase_ready_schema.sql")
    
    return True

if __name__ == "__main__":
    print("Yona Marketing - Local Schema to Supabase Converter")
    print("=" * 52)
    
    success = prepare_schema_for_supabase()
    
    if success:
        print("\n🎉 Schema preparation completed successfully!")
        print("   The schema is now ready to be applied to your Supabase project.")
    else:
        print("\n❌ Schema preparation failed.")
        exit(1)